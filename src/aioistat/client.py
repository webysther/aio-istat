"""Async client of the territory of ISTAT: offline first, SITUAS on request."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
from typing import TYPE_CHECKING, Self

import aiohttp

from .boundaries import Boundaries, boundaries_url, parse_boundaries
from .const import (
    CODE_CHANGES_SINCE,
    DEFAULT_REQUEST_TIMEOUT,
    REQUEST_INTERVAL,
    ROME_TZ,
)
from .exceptions import IstatConnectionError, IstatOfflineError, IstatParseError
from .situas import SituasReport, parse_territory, report_rows, report_url
from .territory import Territory

if TYPE_CHECKING:
    from .situas import Row

_LOGGER = logging.getLogger(__name__)


class IstatClient:
    """Async client of the territory of Italy: regions, provinces, municipalities.

    Offline by default: :meth:`territory` answers with the table bundled with
    aioistat, of the day of its release, and nothing leaves the machine. With
    ``online=True`` it downloads the territory of any day from SITUAS, the
    ISTAT system of the administrative units.

    Pass the ``aiohttp.ClientSession`` of the application (it is never closed
    by the client), or use the client as an async context manager to let it
    manage its own session, created only when going online.

    The API has two levels, from the simplest:

    - :meth:`territory`: the :class:`aioistat.Territory`, to look up any
      municipality, province or region without I/O.
    - :meth:`boundaries`: the outlines of the regions and provinces, which
      ISTAT publishes apart from SITUAS, once a year.
    - :meth:`get_report`: the rows of a report of SITUAS (online only).
    """

    def __init__(
        self,
        session: aiohttp.ClientSession | None = None,
        *,
        online: bool = False,
        request_timeout: float = DEFAULT_REQUEST_TIMEOUT,
        request_interval: float = REQUEST_INTERVAL,
    ) -> None:
        """Initialize the client.

        ``online`` lets it reach SITUAS. ``request_timeout`` applies to each
        HTTP request, and ``request_interval`` is the pause between two of
        them, both in seconds.
        """
        self.online: bool = online
        """Whether the client reaches SITUAS, rather than the bundled table."""
        self._session = session
        self._close_session = False
        self._request_timeout = request_timeout
        self._request_interval = request_interval
        self._requested = False

    async def __aenter__(self) -> Self:
        """Enter the async context."""
        return self

    async def __aexit__(self, *_exc_info: object) -> None:
        """Exit the async context, closing the session owned by the client."""
        await self.close()

    async def close(self) -> None:
        """Close the session if the client created it."""
        if self._session is not None and self._close_session:
            await self._session.close()
            self._session = None
            self._close_session = False

    async def territory(self, *, on: dt.date | None = None) -> Territory:
        """Return the territory of a day: today by default, in Italy.

        Offline, the territory of the bundled table, read in a worker thread;
        its day is ``valid_on``, and asking for another day raises
        :class:`IstatOfflineError`. Online, the territory of the day from
        SITUAS: five reports, about 6 MB.

        Raises :class:`IstatConnectionError` or :class:`IstatParseError`.
        """
        if not self.online:
            territory = await asyncio.to_thread(Territory.bundled)
            if on is not None and on != territory.valid_on:
                msg = (
                    f"The bundled territory is of {territory.valid_on}, not {on}:"
                    " create the client with online=True"
                )
                raise IstatOfflineError(msg)
            return territory
        on = on or _today()
        rows = {}
        for report in SituasReport:
            rows[report] = await self.get_report(report, on=on)
        return await asyncio.to_thread(
            parse_territory,
            regions=rows[SituasReport.REGIONS],
            provinces=rows[SituasReport.PROVINCES],
            municipalities=rows[SituasReport.MUNICIPALITIES],
            former_names=rows[SituasReport.FORMER_NAMES],
            code_changes=rows[SituasReport.CODE_CHANGES],
            valid_on=on,
        )

    async def boundaries(self, *, year: int | None = None) -> Boundaries:
        """Return the boundaries of the regions and provinces of a year.

        Offline, the boundaries bundled with aioistat, read in a worker
        thread; their year is that of ``valid_on``, and asking for another
        raises :class:`IstatOfflineError`. Online, the boundaries of the year
        (this year by default) from ISTAT: a ZIP of about 11 MB, published
        in the first months of the year, read and simplified in a worker
        thread (about 2 s).

        Raises :class:`IstatConnectionError` or :class:`IstatParseError`, and
        :class:`ValueError` for a year before
        :data:`aioistat.boundaries.BOUNDARIES_SINCE`.
        """
        if not self.online:
            boundaries = await asyncio.to_thread(Boundaries.bundled)
            if year is not None and year != boundaries.valid_on.year:
                msg = (
                    f"The bundled boundaries are of {boundaries.valid_on.year},"
                    f" not {year}: create the client with online=True"
                )
                raise IstatOfflineError(msg)
            return boundaries
        year = year or _today().year
        archive = await self._request(boundaries_url(year))
        return await asyncio.to_thread(parse_boundaries, archive, year=year)

    async def get_report(
        self,
        report: SituasReport,
        *,
        on: dt.date | None = None,
        since: dt.date = CODE_CHANGES_SINCE,
    ) -> tuple[Row, ...]:
        """Return the rows of a report of SITUAS on a day: today by default.

        ``since`` starts the period of a report of a period
        (:attr:`SituasReport.covers_a_period`). Raises
        :class:`IstatOfflineError` when the client is offline,
        :class:`IstatConnectionError` or :class:`IstatParseError`.
        """
        if not self.online:
            msg = "The client is offline: create it with online=True to reach SITUAS"
            raise IstatOfflineError(msg)
        url = report_url(report, on=on or _today(), since=since)
        body = await self._request(url)
        try:
            data: object = await asyncio.to_thread(json.loads, body)
        except ValueError as err:
            msg = f"Invalid JSON from SITUAS report {report.value}"
            raise IstatParseError(msg) from err
        return report_rows(data, report)

    def _get_session(self) -> aiohttp.ClientSession:
        """Return the session, creating one owned by the client if needed."""
        if self._session is None:
            self._session = aiohttp.ClientSession()
            self._close_session = True
        return self._session

    async def _request(self, url: str) -> bytes:
        """Return the body at a URL, after the pause since the previous request.

        Every failure is an :class:`IstatConnectionError`.
        """
        session = self._get_session()
        if self._requested:
            await asyncio.sleep(self._request_interval)
        self._requested = True
        _LOGGER.debug("Fetching %s", url)
        try:
            async with (
                asyncio.timeout(self._request_timeout),
                session.get(url) as response,
            ):
                response.raise_for_status()
                return await response.read()
        except TimeoutError as err:
            msg = f"Timeout fetching {url}"
            raise IstatConnectionError(msg) from err
        except aiohttp.ClientResponseError as err:
            msg = f"HTTP status {err.status} fetching {url}"
            raise IstatConnectionError(msg) from err
        except (aiohttp.ClientError, OSError) as err:
            msg = f"Error fetching {url}: {err!r}"
            raise IstatConnectionError(msg) from err


def _today() -> dt.date:
    """Return the day of today in Italy."""
    return dt.datetime.now(ROME_TZ).date()

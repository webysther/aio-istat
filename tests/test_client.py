"""Tests of the client: the bundled territory, and SITUAS on a local server."""

from __future__ import annotations

import asyncio
import datetime as dt
from typing import TYPE_CHECKING

import aiohttp
import pytest

from aioistat import (
    Boundaries,
    IstatClient,
    IstatConnectionError,
    IstatOfflineError,
    IstatParseError,
    Territory,
)
from aioistat.boundaries import boundaries_url
from aioistat.client import _today
from aioistat.const import ROME_TZ
from aioistat.situas import SituasReport, report_url

from . import BOUNDARIES_EXCERPT, DAY, report_body

if TYPE_CHECKING:
    from .server import FakeSituas


def _serve_reports(situas: FakeSituas) -> None:
    """Serve the fixture of each report for the day of the fixtures."""
    for report in SituasReport:
        situas.add(report_url(report, on=DAY), body=report_body(report))


async def test_offline_territory() -> None:
    """Test that the client is offline by default, with the bundled table."""
    client = IstatClient()
    bundled = Territory.bundled()

    assert client.online is False
    assert await client.territory() is bundled
    assert await client.territory(on=bundled.valid_on) is bundled


async def test_offline_other_day() -> None:
    """Test that an offline client has the territory of one day only."""
    client = IstatClient()

    with pytest.raises(IstatOfflineError, match="create the client with online=True"):
        await client.territory(on=dt.date(2020, 1, 1))
    with pytest.raises(IstatOfflineError, match="The client is offline"):
        await client.get_report(SituasReport.REGIONS)


async def test_online_territory(
    client: IstatClient, situas: FakeSituas, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test the territory of a day from SITUAS, pausing between the requests."""
    _serve_reports(situas)
    sleep = asyncio.sleep
    pauses: list[float] = []

    async def record_sleep(delay: float) -> None:
        pauses.append(delay)
        await sleep(0)

    monkeypatch.setattr("aioistat.client.asyncio.sleep", record_sleep)

    territory = await client.territory(on=DAY)

    assert situas.requests == [report_url(report, on=DAY) for report in SituasReport]
    assert pauses == [0] * (len(SituasReport) - 1)
    assert territory.valid_on == DAY
    assert territory.municipality("Torino").code == "001272"


async def test_today(
    client: IstatClient, situas: FakeSituas, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that the reports are of today in Italy by default."""
    _serve_reports(situas)
    monkeypatch.setattr("aioistat.client._today", lambda: DAY)

    assert (await client.territory()).valid_on == DAY
    assert len(await client.get_report(SituasReport.REGIONS)) == 20


def test_today_in_italy() -> None:
    """Test that today is the day in Italy."""
    assert _today() in {
        dt.datetime.now(ROME_TZ).date(),
        (dt.datetime.now(ROME_TZ) - dt.timedelta(minutes=1)).date(),
    }


async def test_report_of_a_period(client: IstatClient, situas: FakeSituas) -> None:
    """Test that the changes of codes are asked for since a day."""
    since = dt.date(2020, 1, 1)
    url = report_url(SituasReport.CODE_CHANGES, on=DAY, since=since)
    situas.add(url, body=report_body(SituasReport.CODE_CHANGES))

    rows = await client.get_report(SituasReport.CODE_CHANGES, on=DAY, since=since)

    assert "pdatada=01/01/2020" in url
    assert rows


async def test_http_error(client: IstatClient, situas: FakeSituas) -> None:
    """Test that an HTTP error is a connection error."""
    situas.add(report_url(SituasReport.REGIONS, on=DAY), status=500)

    with pytest.raises(IstatConnectionError, match="HTTP status 500"):
        await client.get_report(SituasReport.REGIONS, on=DAY)


async def test_timeout(session: aiohttp.ClientSession, situas: FakeSituas) -> None:
    """Test that a stalled response is a connection error."""
    client = IstatClient(session, online=True, request_timeout=0.05)
    situas.add(report_url(SituasReport.REGIONS, on=DAY), before=situas.hang)

    with pytest.raises(IstatConnectionError, match="Timeout"):
        await client.get_report(SituasReport.REGIONS, on=DAY)


async def test_disconnect(client: IstatClient, situas: FakeSituas) -> None:
    """Test that a dropped connection is a connection error."""
    situas.add(report_url(SituasReport.REGIONS, on=DAY), disconnect=True)

    with pytest.raises(IstatConnectionError, match="Error fetching"):
        await client.get_report(SituasReport.REGIONS, on=DAY)


async def test_unresolvable_host(client: IstatClient, situas: FakeSituas) -> None:
    """Test that a host that does not resolve is a connection error."""
    situas.unresolvable.add("situas-servizi.istat.it")

    with pytest.raises(IstatConnectionError, match="Error fetching"):
        await client.get_report(SituasReport.REGIONS, on=DAY)


@pytest.mark.parametrize(
    ("body", "message"),
    [
        # Measured: what SITUAS answers for a day it cannot read
        (b"", "Invalid JSON from SITUAS report 68"),
        # Measured: what SITUAS answers for an unknown report
        (b"401 Unauthorized", "Invalid JSON from SITUAS report 68"),
        # Measured: report 304 asked for a period before 1991
        (
            b'{"resultset":[{"ERRCODE":"REPORT NON DISPONIBILE"}]}',
            "REPORT NON DISPONIBILE",
        ),
    ],
)
async def test_invalid_report(
    client: IstatClient, situas: FakeSituas, body: bytes, message: str
) -> None:
    """Test that an answer that is not a report is a parse error."""
    situas.add(report_url(SituasReport.REGIONS, on=DAY), body=body)

    with pytest.raises(IstatParseError, match=message):
        await client.get_report(SituasReport.REGIONS, on=DAY)


async def test_own_session(situas: FakeSituas, monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that the client creates its session when online, and closes it."""
    _serve_reports(situas)
    sessions: list[aiohttp.ClientSession] = []

    def client_session() -> aiohttp.ClientSession:
        sessions.append(situas.client_session())
        return sessions[-1]

    monkeypatch.setattr(aiohttp, "ClientSession", client_session)

    async with IstatClient(online=True, request_interval=0) as client:
        await client.get_report(SituasReport.REGIONS, on=DAY)
        await client.get_report(SituasReport.PROVINCES, on=DAY)

    assert len(sessions) == 1
    assert sessions[0].closed


async def test_offline_without_session() -> None:
    """Test that an offline client never creates a session."""
    async with IstatClient() as client:
        await client.territory()

    assert client._session is None


async def test_injected_session(
    client: IstatClient, session: aiohttp.ClientSession, situas: FakeSituas
) -> None:
    """Test that the client never closes the session it is given."""
    _serve_reports(situas)

    async with client:
        await client.get_report(SituasReport.REGIONS, on=DAY)

    assert not session.closed


async def test_offline_boundaries() -> None:
    """Test that an offline client has the bundled boundaries, of their year only."""
    client = IstatClient()
    bundled = Boundaries.bundled()

    assert await client.boundaries() is bundled
    assert await client.boundaries(year=bundled.valid_on.year) is bundled
    with pytest.raises(IstatOfflineError, match="create the client with online=True"):
        await client.boundaries(year=2024)


async def test_online_boundaries(
    client: IstatClient, situas: FakeSituas, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test the boundaries of a year from ISTAT, this year by default."""
    situas.add(boundaries_url(2026), body=BOUNDARIES_EXCERPT.read_bytes())
    monkeypatch.setattr("aioistat.client._today", lambda: DAY)

    boundaries = await client.boundaries()

    assert situas.requests == [boundaries_url(2026)]
    assert boundaries.valid_on == dt.date(2026, 1, 1)
    assert sorted(boundaries.provinces) == ["007", "032", "046"]
    with pytest.raises(ValueError, match="2022 and later"):
        await client.boundaries(year=2021)


async def test_boundaries_not_published(
    client: IstatClient, situas: FakeSituas
) -> None:
    """Test that the boundaries of a year ISTAT has not published are an error."""
    with pytest.raises(IstatConnectionError, match="HTTP status 404"):
        await client.boundaries(year=2027)
    assert situas.requests == [boundaries_url(2027)]

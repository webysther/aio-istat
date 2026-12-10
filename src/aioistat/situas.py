"""The reports of SITUAS and their pure parsing, without I/O.

SITUAS (Sistema Informativo Territoriale delle Unità Amministrative e
Statistiche), the ISTAT system of the administrative units, publishes each
list as a report: JSON ``{"resultset": [...]}``, one object per row, for a
day. Five of its 69 reports make the territory (:class:`SituasReport`). The
parsers take the decoded JSON, so the same rows can come from SITUAS, a file
or a test.
"""

from __future__ import annotations

from enum import IntEnum
from typing import TYPE_CHECKING, Final
from urllib.parse import urlencode

from .const import CODE_CHANGES_SINCE, SITUAS_URL
from .exceptions import IstatParseError
from .models import (
    CodedEnum,
    FormerName,
    GeographicArea,
    Municipality,
    Province,
    ProvinceType,
    Region,
    RegionStatute,
)
from .names import name_key
from .territory import Territory

if TYPE_CHECKING:
    import datetime as dt
    from collections.abc import Iterable, Mapping

type Row = Mapping[str, object]
"""A row of a report: its columns by name."""

ERROR_COLUMN: Final = "ERRCODE"
"""Column of the only row SITUAS answers when it has no report, such as
``"REPORT NON DISPONIBILE"`` for the changes of codes before 1991."""

REGION_CAPITAL_FLAG: Final = "CC_REG"
"""Column of the municipalities set to 1 for the capital of a region."""

PROVINCE_CAPITAL_FLAG: Final = "CC_UTS"
"""Column of the municipalities set to 1 for the capital of a province."""


class SituasReport(IntEnum):
    """A report of SITUAS, by its number (``pfun``)."""

    MUNICIPALITIES = 61
    """The municipalities on a day, with their province and region: 7,894
    rows, 3.4 MB, on 10 December 2026."""
    PROVINCES = 64
    """The provinces and the units ISTAT counts as provinces: 110 rows."""
    REGIONS = 68
    """The regions: 20 rows."""
    FORMER_NAMES = 130
    """The former names of the municipalities, with their code then and now:
    3,021 rows, back to the Unification of Italy."""
    CODE_CHANGES = 304
    """Every code of a municipality since a day, with the code and name it
    has on another day: 9,432 rows from 1991, which merged and renamed
    municipalities map to the municipalities of today."""

    @property
    def covers_a_period(self) -> bool:
        """Return whether the report is of a period, rather than of a day."""
        return self is SituasReport.CODE_CHANGES


def report_url(
    report: SituasReport, *, on: dt.date, since: dt.date = CODE_CHANGES_SINCE
) -> str:
    """Return the address of a report on a day; ``since`` starts a period."""
    days = (
        {"pdatada": _situas_date(since), "pdataa": _situas_date(on)}
        if report.covers_a_period
        else {"pdata": _situas_date(on)}
    )
    return f"{SITUAS_URL}?{urlencode({'pfun': report.value, **days}, safe='/')}"


def report_rows(data: object, report: SituasReport) -> tuple[Row, ...]:
    """Return the rows of the decoded JSON of a report.

    Raises :class:`IstatParseError` for another shape, or for the error row
    SITUAS answers when it has no report.
    """
    rows = data.get("resultset") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        msg = f"SITUAS report {report.value} is not a list of rows"
        raise IstatParseError(msg)
    if rows and ERROR_COLUMN in rows[0]:
        msg = f"SITUAS report {report.value}: {rows[0][ERROR_COLUMN]}"
        raise IstatParseError(msg)
    return tuple(rows)


def parse_regions(rows: Iterable[Row]) -> tuple[Region, ...]:
    """Return the regions of report 68."""
    return tuple(
        Region(
            code=_text(row, "COD_REG"),
            name=_text(row, "DEN_REG"),
            area=_coded(GeographicArea, _number(row, "COD_RIP"), "COD_RIP"),
            statute=_coded(RegionStatute, _number(row, "TIPO_REG"), "TIPO_REG"),
            # Missing for Trentino-Alto Adige, two regions of NUTS 2
            nuts2=_optional_text(row, "COD_NUTS2_2024"),
        )
        for row in rows
    )


def parse_provinces(
    rows: Iterable[Row], regions: Mapping[str, Region]
) -> tuple[Province, ...]:
    """Return the provinces of report 64, in the regions by their code."""
    return tuple(
        Province(
            code=_text(row, "COD_UTS"),
            name=_text(row, "DEN_UTS"),
            type=_coded(ProvinceType, _number(row, "TIPO_UTS"), "TIPO_UTS"),
            region=_member(regions, _text(row, "COD_REG"), "region"),
            car_code=_text(row, "SIGLA_AUTOMOBILISTICA"),
            historical_code=_text(row, "COD_PROV_STORICO"),
            # Missing for the provinces NUTS 2024 does not have yet
            nuts3=_optional_text(row, "COD_NUTS3_2024"),
        )
        for row in rows
    )


def parse_municipalities(
    rows: Iterable[Row], provinces: Mapping[str, Province]
) -> tuple[Municipality, ...]:
    """Return the municipalities of report 61, in the provinces by their code."""
    return tuple(
        Municipality(
            code=_text(row, "PRO_COM_T"),
            name=_text(row, "COMUNE"),
            italian_name=_text(row, "COMUNE_IT"),
            # Only for the municipalities with a name in a second language
            other_name=_optional_text(row, "COMUNE_A"),
            province=_member(provinces, _text(row, "COD_UTS"), "province"),
            cadastral_code=_text(row, "COD_CATASTO"),
            is_region_capital=_number(row, REGION_CAPITAL_FLAG) == 1,
            is_province_capital=_number(row, PROVINCE_CAPITAL_FLAG) == 1,
        )
        for row in rows
    )


def parse_former_names(
    former_names: Iterable[Row],
    code_changes: Iterable[Row],
    municipalities: Mapping[str, Municipality],
) -> tuple[FormerName, ...]:
    """Return the former names of the municipalities of today.

    The names of report 130 and the names of the merged or renamed
    municipalities of report 304. A name of report 130 whose municipality
    has a code of today is followed through report 304; the municipalities
    gone before 1991, with no code of today, are left out. A name that is
    still a name of its municipality is not a former name.
    """
    successors: dict[str, set[str]] = {}
    pairs: set[tuple[str, str]] = set()
    for row in code_changes:
        code = _text(row, "PRO_COM_T_DT_FI")
        successors.setdefault(_text(row, "PRO_COM_T"), set()).add(code)
        pairs.add((_text(row, "COMUNE"), code))
    for row in former_names:
        code = _text(row, "PRO_COM_T_CORRENTE")
        for successor in {code} if code in municipalities else successors.get(code, ()):
            pairs.add((_text(row, "COMUNE"), successor))
    found = [
        FormerName(name=name, municipality=municipalities[code])
        for name, code in pairs
        if code in municipalities
        and name_key(name)
        not in {name_key(item) for item in municipalities[code].names}
    ]
    return tuple(
        sorted(
            found,
            key=lambda item: (name_key(item.name), item.name, item.municipality.code),
        )
    )


def parse_territory(
    *,
    regions: Iterable[Row],
    provinces: Iterable[Row],
    municipalities: Iterable[Row],
    former_names: Iterable[Row],
    code_changes: Iterable[Row],
    valid_on: dt.date,
) -> Territory:
    """Return the territory of the rows of the five reports, on a day."""
    parsed_regions = parse_regions(regions)
    parsed_provinces = parse_provinces(
        provinces, {region.code: region for region in parsed_regions}
    )
    parsed_municipalities = parse_municipalities(
        municipalities, {province.code: province for province in parsed_provinces}
    )
    return Territory(
        regions=parsed_regions,
        provinces=parsed_provinces,
        municipalities=parsed_municipalities,
        former_names=parse_former_names(
            former_names,
            code_changes,
            {item.code: item for item in parsed_municipalities},
        ),
        valid_on=valid_on,
    )


def _situas_date(day: dt.date) -> str:
    """Return a day as SITUAS reads it: ``10/12/2026``."""
    return day.strftime("%d/%m/%Y")


def _text(row: Row, column: str) -> str:
    """Return a text column, never empty."""
    value = row.get(column)
    if not isinstance(value, str) or not value:
        msg = f"SITUAS column {column} is not a text: {value!r}"
        raise IstatParseError(msg)
    return value


def _optional_text(row: Row, column: str) -> str | None:
    """Return a text column that may be missing or empty."""
    if row.get(column) in (None, ""):
        return None
    return _text(row, column)


def _number(row: Row, column: str) -> int:
    """Return a number column, written as a number or as a text of digits."""
    value = row.get(column)
    if isinstance(value, str) and value.isdigit():
        return int(value)
    if not isinstance(value, int) or isinstance(value, bool):
        msg = f"SITUAS column {column} is not a number: {value!r}"
        raise IstatParseError(msg)
    return value


def _coded[T: CodedEnum](kind: type[T], code: int, column: str) -> T:
    """Return the value of an ISTAT code."""
    value = kind.from_code(code)
    if value is None:
        msg = f"SITUAS column {column} has an unknown code: {code}"
        raise IstatParseError(msg)
    return value


def _member[T](members: Mapping[str, T], code: str, what: str) -> T:
    """Return the region or province of a code, which the report must have."""
    try:
        return members[code]
    except KeyError:
        msg = f"SITUAS names an unknown {what}: {code}"
        raise IstatParseError(msg) from None

"""Typed DTOs of the SITUAS reports, exactly as SITUAS publishes them.

Optional: requires ``pip install "aioistat[schema]"`` (msgspec).

The DTOs give the columns of the reports clean, typed names (``name`` for
``"COMUNE"``) and validate them strictly: a missing column or a value of an
unexpected type raises :class:`aioistat.IstatParseError` naming its location,
e.g. ``Object missing required field `COMUNE` - at `$.resultset[1]```. New
columns added by SITUAS are ignored.

That strictness is the point: it detects any change of the format of SITUAS.
The rest of aioistat does not use these DTOs, and reads the reports leniently
(:mod:`aioistat.situas`).

The types and the optional columns were measured on the five whole reports of
10 December 2026: each column has a single type in every row, and SITUAS
leaves out a column only where these DTOs default it to ``None``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final, Literal, overload

try:
    import msgspec
except ImportError as err:
    msg = 'aioistat.schema requires msgspec: pip install "aioistat[schema]"'
    raise ImportError(msg) from err

from msgspec import Struct, field

from .exceptions import IstatParseError
from .situas import SituasReport

if TYPE_CHECKING:
    from collections.abc import Mapping


class RegionRow(Struct, frozen=True):
    """A region of report 68."""

    code: str = field(name="COD_REG")
    """Two digits: ``"01"``."""
    name: str = field(name="DEN_REG")
    area_code: int = field(name="COD_RIP")
    """The geographic area ("ripartizione"), 1 (Nord-ovest) to 5 (Isole)."""
    area_name: str = field(name="DEN_RIP")
    statute_code: str = field(name="TIPO_REG")
    """Written as a text, unlike the other codes: ``"1"`` (ordinary statute)
    or ``"2"`` (special statute)."""
    statute_name: str = field(name="DESC_TIPO_REG")
    tax_code: str = field(name="COD_REG_FISCALE")
    nuts2: str | None = field(name="COD_NUTS2_2024", default=None)
    """Left out for Trentino-Alto Adige/Südtirol."""


class ProvinceRow(Struct, frozen=True):
    """A province, or a unit counted as one, of report 64."""

    code: str = field(name="COD_UTS")
    """Three digits: ``"201"``."""
    name: str = field(name="DEN_UTS")
    type_code: int = field(name="TIPO_UTS")
    type_name: str = field(name="DESC_TIPO_UTS")
    historical_code: str = field(name="COD_PROV_STORICO")
    car_code: str = field(name="SIGLA_AUTOMOBILISTICA")
    region_code: str = field(name="COD_REG")
    region_name: str = field(name="DEN_REG")
    area_code: int = field(name="COD_RIP")
    area_name: str = field(name="DEN_RIP")
    tax_code: str = field(name="COD_PROV_FISCALE")
    nuts3: str | None = field(name="COD_NUTS3_2024", default=None)
    """Left out for the units NUTS 2024 does not have yet (5 of 110)."""


class MunicipalityRow(Struct, frozen=True):
    """A municipality of report 61."""

    code: str = field(name="PRO_COM_T")
    """Six digits: ``"001272"``."""
    number: int = field(name="PRO_COM")
    """The same code as a number: ``1272``."""
    name: str = field(name="COMUNE")
    italian_name: str = field(name="COMUNE_IT")
    cadastral_code: str = field(name="COD_CATASTO")
    tax_code: str = field(name="COD_COM_FISCALE")
    region_capital: int = field(name="CC_REG")
    """1 for the capital of a region, else 0."""
    province_capital: int = field(name="CC_UTS")
    """1 for the capital of a province, else 0."""
    province_code: str = field(name="COD_UTS")
    province_name: str = field(name="DEN_UTS")
    province_type_code: int = field(name="TIPO_UTS")
    historical_province_code: str = field(name="COD_PROV_STORICO")
    car_code: str = field(name="SIGLA_AUTOMOBILISTICA")
    region_code: str = field(name="COD_REG")
    region_name: str = field(name="DEN_REG")
    area_code: int = field(name="COD_RIP")
    area_name: str = field(name="DEN_RIP")
    nuts1: str = field(name="COM_NUTS1_2024")
    nuts2: str = field(name="COM_NUTS2_2024")
    nuts3: str = field(name="COM_NUTS3_2024")
    other_name: str | None = field(name="COMUNE_A", default=None)
    """Only for the municipalities with a name in a second language (124)."""


class FormerNameRow(Struct, frozen=True):
    """A former name of a municipality, of report 130."""

    name: str = field(name="COMUNE")
    code: str = field(name="PRO_COM_T")
    """The code of the municipality when it had the name."""
    province_code: str = field(name="COD_UTS")
    province_car_code: str = field(name="SIGLA_UTS")
    current_name: str = field(name="COMUNE_CORRENTE")
    current_code: str = field(name="PRO_COM_T_CORRENTE")
    current_province_code: str = field(name="COD_UTS_CORRENTE")
    current_province_car_code: str = field(name="SIGLA_UTS_CORRENTE")
    name_code: str | None = field(name="COD_DEN_STORICO", default=None)
    """The code of the name; left out for 36 of the 3,021 rows."""


class CodeChangeRow(Struct, frozen=True):
    """A code of a municipality during a period, of report 304."""

    code: str = field(name="PRO_COM_T")
    name: str = field(name="COMUNE")
    valid: int = field(name="FLAG_VALIDO")
    """1 when the code is still a municipality at the end of the period, 0
    when it was merged or recoded."""
    final_code: str = field(name="PRO_COM_T_DT_FI")
    """The code at the end of the period."""
    final_name: str = field(name="COMUNE_DT_FI")
    final_province_code: str = field(name="COD_UTS_DT_FI")
    final_province_name: str = field(name="DEN_UTS_DT_FI")
    final_region_code: str = field(name="COD_REG_DT_FI")
    final_region_name: str = field(name="DEN_REG_DT_FI")


class RegionsReport(Struct, frozen=True):
    """Report 68: the regions on a day."""

    rows: list[RegionRow] = field(name="resultset")


class ProvincesReport(Struct, frozen=True):
    """Report 64: the provinces on a day."""

    rows: list[ProvinceRow] = field(name="resultset")


class MunicipalitiesReport(Struct, frozen=True):
    """Report 61: the municipalities on a day."""

    rows: list[MunicipalityRow] = field(name="resultset")


class FormerNamesReport(Struct, frozen=True):
    """Report 130: the former names of the municipalities."""

    rows: list[FormerNameRow] = field(name="resultset")


class CodeChangesReport(Struct, frozen=True):
    """Report 304: the codes of the municipalities during a period."""

    rows: list[CodeChangeRow] = field(name="resultset")


type Report = (
    RegionsReport
    | ProvincesReport
    | MunicipalitiesReport
    | FormerNamesReport
    | CodeChangesReport
)
"""The DTO of any report."""

_DECODERS: Final[Mapping[SituasReport, msgspec.json.Decoder[Report]]] = {
    SituasReport.REGIONS: msgspec.json.Decoder(RegionsReport),
    SituasReport.PROVINCES: msgspec.json.Decoder(ProvincesReport),
    SituasReport.MUNICIPALITIES: msgspec.json.Decoder(MunicipalitiesReport),
    SituasReport.FORMER_NAMES: msgspec.json.Decoder(FormerNamesReport),
    SituasReport.CODE_CHANGES: msgspec.json.Decoder(CodeChangesReport),
}


@overload
def decode_report(
    report: Literal[SituasReport.REGIONS], data: bytes | str
) -> RegionsReport: ...
@overload
def decode_report(
    report: Literal[SituasReport.PROVINCES], data: bytes | str
) -> ProvincesReport: ...
@overload
def decode_report(
    report: Literal[SituasReport.MUNICIPALITIES], data: bytes | str
) -> MunicipalitiesReport: ...
@overload
def decode_report(
    report: Literal[SituasReport.FORMER_NAMES], data: bytes | str
) -> FormerNamesReport: ...
@overload
def decode_report(
    report: Literal[SituasReport.CODE_CHANGES], data: bytes | str
) -> CodeChangesReport: ...
@overload
def decode_report(report: SituasReport, data: bytes | str) -> Report: ...
def decode_report(report: SituasReport, data: bytes | str) -> Report:
    """Decode the body of a report, as SITUAS answers it.

    Raises :class:`aioistat.IstatParseError` when it does not match the DTOs.
    """
    try:
        return _DECODERS[report].decode(data)
    except msgspec.ValidationError as err:
        msg = f"SITUAS report {report.value} does not match the schema: {err}"
        raise IstatParseError(msg) from err
    except msgspec.DecodeError as err:
        msg = f"Invalid JSON from SITUAS report {report.value}: {err}"
        raise IstatParseError(msg) from err

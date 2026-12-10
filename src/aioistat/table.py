"""The table of the territory bundled with aioistat, and its format.

The table is the territory on a day, written by ``scripts/build_data.py``
from SITUAS before each release: gzip-compressed JSON whose rows are lists
of columns, without repeating the regions and provinces of the
municipalities. :func:`dump_table` writes it and :func:`load_table` reads
it; both are pure.
"""

from __future__ import annotations

import datetime as dt
import functools
import gzip
import json
from importlib import resources
from typing import TYPE_CHECKING, Any, Final

from .const import ATTRIBUTION, DATA_LICENSE_URL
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
from .territory import Territory

if TYPE_CHECKING:
    from collections.abc import Mapping

FORMAT_VERSION: Final = 1
"""Version of the format of the table: a change of its columns is a new one."""

BUNDLED_TABLE: Final = ("data", "territory.json.gz")
"""Path of the bundled table in the package."""

REGION_CAPITAL: Final = 2
"""Bit of the capital column set for the capital of a region."""

PROVINCE_CAPITAL: Final = 1
"""Bit of the capital column set for the capital of a province."""

COLUMNS: Final[Mapping[str, tuple[str, ...]]] = {
    "regions": ("code", "name", "area", "statute", "nuts2"),
    "provinces": (
        "code",
        "name",
        "type",
        "region",
        "car_code",
        "historical_code",
        "nuts3",
    ),
    "municipalities": (
        "code",
        "name",
        "italian_name",
        "other_name",
        "province",
        "cadastral_code",
        "capital",
    ),
    "former_names": ("name", "municipality"),
}
"""The columns of each list of the table. The codes of the areas, statutes
and types are those of ISTAT; ``italian_name`` is ``null`` when it is the
official name; ``capital`` holds the bits ``PROVINCE_CAPITAL`` and
``REGION_CAPITAL``."""


def dump_table(territory: Territory) -> bytes:
    """Return the table of a territory, gzip-compressed JSON.

    Compressed without a time, so that the same territory gives the same
    bytes.
    """
    table = {
        "format": FORMAT_VERSION,
        "valid_on": territory.valid_on.isoformat(),
        "attribution": ATTRIBUTION,
        "license": DATA_LICENSE_URL,
        "columns": COLUMNS,
        "regions": [
            [r.code, r.name, r.area.code, r.statute.code, r.nuts2]
            for r in territory.regions()
        ],
        "provinces": [
            [
                p.code,
                p.name,
                p.type.code,
                p.region.code,
                p.car_code,
                p.historical_code,
                p.nuts3,
            ]
            for p in territory.provinces()
        ],
        "municipalities": [
            [
                m.code,
                m.name,
                None if m.italian_name == m.name else m.italian_name,
                m.other_name,
                m.province.code,
                m.cadastral_code,
                PROVINCE_CAPITAL * m.is_province_capital
                + REGION_CAPITAL * m.is_region_capital,
            ]
            for m in territory.municipalities()
        ],
        "former_names": [
            [former.name, former.municipality.code]
            for former in territory.former_names()
        ],
    }
    text = json.dumps(table, ensure_ascii=False, separators=(",", ":"))
    return gzip.compress(text.encode(), compresslevel=9, mtime=0)


def load_table(data: bytes) -> Territory:
    """Return the territory of a table written by :func:`dump_table`.

    Raises :class:`IstatParseError` for a table of another format or shape.
    """
    try:
        table: Any = json.loads(gzip.decompress(data))
        _check_format(table["format"])
        regions = {
            row[0]: Region(
                code=row[0],
                name=row[1],
                area=_from_code(GeographicArea, row[2]),
                statute=_from_code(RegionStatute, row[3]),
                nuts2=row[4],
            )
            for row in table["regions"]
        }
        provinces = {
            row[0]: Province(
                code=row[0],
                name=row[1],
                type=_from_code(ProvinceType, row[2]),
                region=regions[row[3]],
                car_code=row[4],
                historical_code=row[5],
                nuts3=row[6],
            )
            for row in table["provinces"]
        }
        municipalities = {
            row[0]: Municipality(
                code=row[0],
                name=row[1],
                italian_name=row[2] or row[1],
                other_name=row[3],
                province=provinces[row[4]],
                cadastral_code=row[5],
                is_region_capital=bool(row[6] & REGION_CAPITAL),
                is_province_capital=bool(row[6] & PROVINCE_CAPITAL),
            )
            for row in table["municipalities"]
        }
        return Territory(
            regions=regions.values(),
            provinces=provinces.values(),
            municipalities=municipalities.values(),
            former_names=[
                FormerName(name=name, municipality=municipalities[code])
                for name, code in table["former_names"]
            ],
            valid_on=dt.date.fromisoformat(table["valid_on"]),
        )
    except IstatParseError:
        raise
    except (OSError, EOFError, ValueError, KeyError, IndexError, TypeError) as err:
        msg = f"Invalid table of the territory: {err!r}"
        raise IstatParseError(msg) from err


def _check_format(version: object) -> None:
    """Raise :class:`IstatParseError` for a table of another format."""
    if version != FORMAT_VERSION:
        msg = f"Table of format {version}, not {FORMAT_VERSION}"
        raise IstatParseError(msg)


@functools.cache
def bundled_territory() -> Territory:
    """Return the territory of the bundled table, read once.

    Reads a file of the package: call it in an executor from an event loop.
    """
    return load_table(resources.files("aioistat").joinpath(*BUNDLED_TABLE).read_bytes())


def _from_code[T: CodedEnum](kind: type[T], code: int) -> T:
    """Return the value of an ISTAT code of the table."""
    value = kind.from_code(code)
    if value is None:
        msg = f"Unknown {kind.__name__} code: {code}"
        raise ValueError(msg)
    return value

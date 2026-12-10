"""Tests of the table of the territory, and of the bundled one."""

from __future__ import annotations

import gzip
import json
from typing import TYPE_CHECKING, Any

import pytest

from aioistat import IstatParseError, ProvinceType, Territory
from aioistat.table import FORMAT_VERSION, dump_table, load_table

if TYPE_CHECKING:
    from collections.abc import Callable


def test_round_trip(territory: Territory) -> None:
    """Test that a territory comes back whole from its table."""
    again = load_table(dump_table(territory))

    assert again.valid_on == territory.valid_on
    assert again.regions() == territory.regions()
    assert again.provinces() == territory.provinces()
    assert again.municipalities() == territory.municipalities()
    assert again.former_names() == territory.former_names()


def test_same_bytes(territory: Territory) -> None:
    """Test that a territory always gives the same bytes."""
    assert dump_table(territory) == dump_table(territory)


def _table(territory: Territory) -> dict[str, Any]:
    """Return the decoded table of a territory."""
    table: dict[str, Any] = json.loads(gzip.decompress(dump_table(territory)))
    return table


def _encoded(table: dict[str, Any]) -> bytes:
    """Return a decoded table encoded again."""
    return gzip.compress(json.dumps(table).encode())


def _set_format(table: dict[str, Any]) -> None:
    table["format"] = FORMAT_VERSION + 1


def _unknown_area(table: dict[str, Any]) -> None:
    table["regions"][0][2] = 9


def _unknown_province(table: dict[str, Any]) -> None:
    table["municipalities"][0][4] = "999"


def _missing_list(table: dict[str, Any]) -> None:
    del table["former_names"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (_set_format, "Table of format 2, not 1"),
        (_unknown_area, "Unknown GeographicArea code: 9"),
        (_unknown_province, "999"),
        (_missing_list, "former_names"),
    ],
)
def test_invalid_table(
    territory: Territory, change: Callable[[dict[str, Any]], None], message: str
) -> None:
    """Test that a table of another format or shape is an error."""
    table = _table(territory)
    change(table)

    with pytest.raises(IstatParseError, match=message):
        load_table(_encoded(table))


def test_not_a_table() -> None:
    """Test that bytes that are not a compressed table are an error."""
    with pytest.raises(IstatParseError, match="Invalid table"):
        load_table(b"not gzip")


def test_bundled_table() -> None:
    """Test the bundled territory: whole, consistent, and read once."""
    bundled = Territory.bundled()
    municipalities = bundled.municipalities()
    provinces = set(bundled.provinces())

    assert Territory.bundled() is bundled
    assert len(bundled.regions()) == 20
    assert len(provinces) == 110
    assert len(municipalities) > 7_800
    assert all(item.province in provinces for item in municipalities)
    assert {province.type for province in provinces} == set(ProvinceType)
    assert sum(item.is_region_capital for item in municipalities) == 20
    assert {former.municipality for former in bundled.former_names()} <= set(
        municipalities
    )
    assert bundled.municipality("Ionadi").name == "Jonadi"
    assert bundled.municipality("Torino").province.region.name == "Piemonte"


@pytest.mark.parametrize(
    ("name", "neighbours", "province"),
    [
        # The homonyms of the alert zones of the Civil Protection
        ("Castro", ["Lovere", "Pisogne"], "BG"),
        ("Castro", ["Otranto", "Tricase"], "LE"),
        ("Peglio", ["Gravedona ed Uniti", "Dongo"], "CO"),
        ("Peglio", ["Urbino", "Urbania"], "PU"),
        ("San Teodoro", ["Olbia", "Budoni"], "OT"),
        ("San Teodoro", ["Cesarò", "Troina"], "ME"),
    ],
)
def test_bundled_homonyms(name: str, neighbours: list[str], province: str) -> None:
    """Test that the neighbours of a zone choose among homonyms."""
    found = Territory.bundled().municipality(name, neighbours=neighbours)

    assert found.province.car_code == province

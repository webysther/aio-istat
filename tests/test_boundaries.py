"""Tests of the boundaries: their parsing, their file and their outlines."""

from __future__ import annotations

import datetime as dt
import gzip
import io
import json
import zipfile
from typing import TYPE_CHECKING, Any

import pytest

from aioistat import (
    Boundaries,
    Extent,
    IstatParseError,
    Outline,
    Territory,
    UnknownAreaError,
)
from aioistat.boundaries import (
    BOUNDARIES_SINCE,
    FORMAT_VERSION,
    MINOR_ISLAND_KM2,
    boundaries_url,
    bundled_boundaries,
    dump_boundaries,
    load_boundaries,
    parse_boundaries,
)

from . import BOUNDARIES_EXCERPT
from .shapefiles import write_zip

if TYPE_CHECKING:
    from collections.abc import Callable

# A square of 0.2 degrees (about 300 km²) and an island of 0.05 (about 20 km²)
MAINLAND = ((12.0, 42.0), (12.2, 42.0), (12.2, 42.2), (12.0, 42.2), (12.0, 42.0))
ISLAND = ((12.5, 41.0), (12.55, 41.0), (12.55, 41.05), (12.5, 41.05), (12.5, 41.0))
HOLE = ((12.05, 42.05), (12.05, 42.1), (12.1, 42.1), (12.1, 42.05), (12.05, 42.05))


@pytest.fixture(scope="module")
def archive() -> bytes:
    """Return the excerpt of the ZIP of the boundaries of 2026."""
    return BOUNDARIES_EXCERPT.read_bytes()


@pytest.fixture(scope="module")
def boundaries(archive: bytes) -> Boundaries:
    """Return the boundaries of the excerpt."""
    return parse_boundaries(archive, year=2026)


def test_parse_boundaries(boundaries: Boundaries) -> None:
    """Test the outlines of the excerpt, by code, in degrees, closed."""
    aosta = boundaries.province("007")

    assert boundaries.valid_on == dt.date(2026, 1, 1)
    assert boundaries.source == boundaries_url(2026)
    assert boundaries.tolerance == 100
    assert sorted(boundaries.regions) == ["02"]
    assert sorted(boundaries.provinces) == ["007", "032", "046"]
    # Valle d'Aosta is a single province: ISTAT draws them a point apart
    assert boundaries.region("02").extent() == aosta.extent()
    assert aosta.extent() == Extent(6.80155, 45.46696, 7.93903, 45.98748)
    assert all(ring[0] == ring[-1] for polygon in aosta.polygons for ring in polygon)


def test_tolerance(archive: bytes, boundaries: Boundaries) -> None:
    """Test that a smaller tolerance keeps more points of ISTAT's outlines."""
    exact = parse_boundaries(archive, year=2026, tolerance=0)

    def points(outline: Outline) -> int:
        return sum(len(ring) for polygon in outline.polygons for ring in polygon)

    assert points(exact.region("02")) > 3 * points(boundaries.region("02"))


def _rewrite(archive: bytes, change: Callable[[str, bytes], dict[str, bytes]]) -> bytes:
    """Return the ZIP with each file changed into the files ``change`` returns."""
    with zipfile.ZipFile(io.BytesIO(archive)) as files:
        changed: dict[str, bytes] = {}
        for name in files.namelist():
            changed |= change(name, files.read(name))
    return write_zip(changed)


def test_layout_of_2022(archive: bytes) -> None:
    """Test the ZIP of 2022, whose layers are in a folder, with a ``.cpg`` file."""

    def as_2022(name: str, data: bytes) -> dict[str, bytes]:
        path = f"Limiti01012022_g/{name.replace('2026', '2022')}"
        cpg = {path.replace(".shp", ".cpg"): b"UTF-8"} if path.endswith(".shp") else {}
        return {path: data} | cpg

    boundaries = parse_boundaries(_rewrite(archive, as_2022), year=2022)

    assert boundaries.valid_on == dt.date(2022, 1, 1)
    assert sorted(boundaries.provinces) == ["007", "032", "046"]


def _replace(suffix: str, data: bytes) -> Callable[[str, bytes], dict[str, bytes]]:
    """Return a change of the file of the ZIP ending with a suffix."""

    def change(name: str, original: bytes) -> dict[str, bytes]:
        return {name: data if name.endswith(suffix) else original}

    return change


def _without(suffix: str) -> Callable[[str, bytes], dict[str, bytes]]:
    """Return a change leaving out the file of the ZIP ending with a suffix."""

    def change(name: str, original: bytes) -> dict[str, bytes]:
        return {} if name.endswith(suffix) else {name: original}

    return change


def _dbf_without_records(name: str, original: bytes) -> dict[str, bytes]:
    """Change the count of the records of the regions to none."""
    if name.endswith("Reg01012026_g_WGS84.dbf"):
        original = original[:4] + bytes(4) + original[8:]
    return {name: original}


def _dbf_without_codes(name: str, original: bytes) -> dict[str, bytes]:
    """Rename the column of the codes of the regions."""
    if name.endswith("Reg01012026_g_WGS84.dbf"):
        original = original.replace(b"COD_REG", b"COD_XXX")
    return {name: original}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (_without("Reg01012026_g_WGS84.prj"), "has no Reg01012026_g_WGS84.prj"),
        (_replace(".prj", b'GEOGCS["GCS_WGS_1984"]'), "is not in UTM zone 32N"),
        (_dbf_without_records, "has 1 shapes and 0 records"),
        (_dbf_without_codes, "has no code in COD_REG"),
    ],
)
def test_invalid_layers(
    archive: bytes, change: Callable[[str, bytes], dict[str, bytes]], message: str
) -> None:
    """Test that a layer missing or of another shape is an error."""
    with pytest.raises(IstatParseError, match=message):
        parse_boundaries(_rewrite(archive, change), year=2026)


def test_invalid_archive(archive: bytes) -> None:
    """Test that what is not a ZIP, or the ZIP of another year, is an error."""
    with pytest.raises(IstatParseError, match="Invalid ZIP"):
        parse_boundaries(b"not a zip", year=2026)
    with pytest.raises(IstatParseError, match=r"has no Reg01012025_g_WGS84\.prj"):
        parse_boundaries(archive, year=2025)


def test_boundaries_url() -> None:
    """Test the address of a year, from 2022 only."""
    assert boundaries_url(2026) == (
        "https://www.istat.it/storage/cartografia/confini_amministrativi/"
        "generalizzati/2026/Limiti01012026_g.zip"
    )
    with pytest.raises(ValueError, match="2022 and later"):
        boundaries_url(BOUNDARIES_SINCE - 1)


def test_unknown_area(boundaries: Boundaries) -> None:
    """Test that a code without an outline is an error."""
    with pytest.raises(UnknownAreaError, match=r"No province has the code '201'"):
        boundaries.province("201")
    with pytest.raises(UnknownAreaError, match=r"No region has the code '01'"):
        boundaries.region("01")


def test_round_trip(boundaries: Boundaries) -> None:
    """Test that the boundaries come back whole from their file, always the same."""
    data = dump_boundaries(boundaries)

    assert load_boundaries(data) == boundaries
    assert dump_boundaries(load_boundaries(data)) == data


def _document(boundaries: Boundaries) -> dict[str, Any]:
    document: dict[str, Any] = json.loads(gzip.decompress(dump_boundaries(boundaries)))
    return document


def test_file(boundaries: Boundaries) -> None:
    """Test that the file says where the boundaries come from, and their license."""
    document = _document(boundaries)

    assert document["valid_on"] == "2026-01-01"
    assert document["source"] == boundaries_url(2026)
    assert "Confini delle unità amministrative" in document["attribution"]
    assert document["license"] == "https://creativecommons.org/licenses/by/4.0/"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"format": FORMAT_VERSION + 1}, "Boundaries of format 2, not 1"),
        ({"regions": {"02": [[[1, 2, 3]]]}}, "Invalid file of boundaries"),
        ({"valid_on": None}, "Invalid file of boundaries"),
    ],
)
def test_invalid_file(
    boundaries: Boundaries, change: dict[str, Any], message: str
) -> None:
    """Test that a file of another format or shape is an error."""
    document = _document(boundaries) | change

    with pytest.raises(IstatParseError, match=message):
        load_boundaries(gzip.compress(json.dumps(document).encode()))
    with pytest.raises(IstatParseError, match="Invalid file of boundaries"):
        load_boundaries(b"not gzip")


def test_minor_islands() -> None:
    """Test that the parts under the threshold are left out, but the largest."""
    outline = Outline(((MAINLAND, HOLE), (ISLAND,)))
    island = Outline(((ISLAND,),))

    assert outline.without_minor_islands() == Outline(((MAINLAND, HOLE),))
    assert outline.extent() == Extent(12.0, 41.0, 12.55, 42.2)
    assert outline.extent(minor_islands=False) == Extent(12.0, 42.0, 12.2, 42.2)
    assert island.without_minor_islands() == island
    assert MINOR_ISLAND_KM2 == 100


def test_geojson() -> None:
    """Test the outline as a GeoJSON MultiPolygon."""
    geometry = Outline(((MAINLAND, HOLE), (ISLAND,))).to_geojson()

    assert geometry["type"] == "MultiPolygon"
    assert geometry["coordinates"][0][1][0] == [12.05, 42.05]
    assert len(geometry["coordinates"][1]) == 1


def test_territory_outline(territory: Territory, boundaries: Boundaries) -> None:
    """Test that the territory joins the boundaries given by code."""
    aosta = territory.province("AO")
    valle_d_aosta = territory.region("Valle d'Aosta")

    assert territory.outline(aosta, boundaries=boundaries) == boundaries.province("007")
    assert territory.outline(valle_d_aosta, boundaries=boundaries) == boundaries.region(
        "02"
    )
    assert (
        territory.extent(valle_d_aosta, minor_islands=False, boundaries=boundaries)
        == boundaries.region("02").extent()
    )
    assert territory.extent(boundaries=boundaries) == boundaries.region("02").extent()
    with pytest.raises(UnknownAreaError, match=r"No province has the code '201'"):
        territory.outline(territory.province("TO"), boundaries=boundaries)


def test_territory_without_boundaries() -> None:
    """Test that the territory never reads the boundaries unless asked for one."""
    bundled_boundaries.cache_clear()
    italy = Territory.bundled()

    italy.municipality("Torino")
    italy.resolve(["Samone", "Ivrea"])
    italy.provinces(italy.region("Piemonte"))

    assert bundled_boundaries.cache_info().currsize == 0
    italy.outline(italy.province("TO"))
    assert bundled_boundaries.cache_info().currsize == 1


def test_bundled_boundaries() -> None:
    """Test the bundled boundaries: of 2026, of every area of the territory."""
    boundaries = Boundaries.bundled()
    italy = Territory.bundled()
    sicilia = italy.region("Sicilia")

    assert Boundaries.bundled() is boundaries
    assert boundaries.valid_on == dt.date(2026, 1, 1)
    assert {region.code for region in italy.regions()} == set(boundaries.regions)
    assert {province.code for province in italy.provinces()} == set(
        boundaries.provinces
    )
    # Lampedusa, at 35.5° N, is left out with the minor islands
    assert italy.extent(sicilia).south < 35.6
    assert italy.extent(sicilia, minor_islands=False).south > 36.6
    assert italy.extent() == boundaries.extent()
    assert italy.extent(minor_islands=False).south > 36.6
    assert italy.extent(italy.province("Torino")) == Extent(
        6.62686, 44.71383, 8.15185, 45.60031
    )

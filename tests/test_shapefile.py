"""Tests of the reading of shapefiles."""

from __future__ import annotations

import struct

import pytest

from aioistat import IstatParseError
from aioistat.shapefile import read_dbf, read_polygons

from .shapefiles import write_dbf, write_shp

SQUARE = ((0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0))
HOLE = ((0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8), (0.2, 0.2))


def test_read_polygons() -> None:
    """Test the rings of each record, and a record without geometry."""
    shp = write_shp([[SQUARE, HOLE], [], [SQUARE]])

    assert read_polygons(shp) == ((SQUARE, HOLE), (), (SQUARE,))


@pytest.mark.parametrize(
    ("shp", "message"),
    [
        (b"", "Not a shapefile"),
        (b"\0" * 100, "Not a shapefile: file code 0"),
        (write_shp([[SQUARE]], shape_type=3), "shape type 3, not polygons"),
        (write_shp([[SQUARE]])[:120], "Truncated shapefile"),
    ],
)
def test_invalid_shapefile(shp: bytes, message: str) -> None:
    """Test that another file, shape type or a truncated file is an error."""
    with pytest.raises(IstatParseError, match=message):
        read_polygons(shp)


def test_record_of_another_type() -> None:
    """Test that a record other than a polygon in a file of polygons is an error."""
    shp = bytearray(write_shp([[SQUARE]]))
    struct.pack_into("<i", shp, 108, 1)

    with pytest.raises(IstatParseError, match="record of shape type 1"):
        read_polygons(bytes(shp))


def test_read_dbf() -> None:
    """Test the attributes in UTF-8, stripped, without the deleted records."""
    dbf = write_dbf(
        [("PRO_COM_T", 6), ("COMUNE", 20)],
        [["001001", "Agliè"], ["001002", "Airasca"], ["001003", "Ala di Stura"]],
        deleted=[1],
    )

    assert read_dbf(dbf) == (
        {"PRO_COM_T": "001001", "COMUNE": "Agliè"},
        {"PRO_COM_T": "001003", "COMUNE": "Ala di Stura"},
    )


@pytest.mark.parametrize(
    ("dbf", "message"),
    [
        (b"\3", "Invalid dBase file"),
        (write_dbf([("COMUNE", 20)], [["Agliè"]])[:-10], "Truncated dBase file"),
        (
            write_dbf([("COMUNE", 20)], [["Agliè"]]).replace("è".encode(), b"\xff\xff"),
            "Invalid",
        ),
    ],
)
def test_invalid_dbf(dbf: bytes, message: str) -> None:
    """Test that a damaged file, or one not in UTF-8, is an error."""
    with pytest.raises(IstatParseError, match=message):
        read_dbf(dbf)

"""Pure reading of the shapefiles of the ISTAT boundaries, without I/O.

Only what ISTAT publishes: polygons (shape type 5) in the ``.shp`` file, and
the attributes of the ``.dbf`` file (dBase III) in UTF-8. The format is the
"ESRI Shapefile Technical Description" (ESRI, July 1998).
"""

from __future__ import annotations

import itertools
import struct
from typing import Final

from .exceptions import IstatParseError

type Point = tuple[float, float]
"""A point of a ring: x and y (easting and northing for ISTAT)."""

type Ring = tuple[Point, ...]
"""A closed ring: its last point is its first."""

SHAPEFILE_CODE: Final = 9994
"""The file code that starts every ``.shp`` file (big-endian)."""

POLYGON: Final = 5
"""Shape type of a polygon, the only one of the ISTAT boundaries."""

NULL_SHAPE: Final = 0
"""Shape type of a record without geometry."""

_FILE_HEADER: Final = struct.Struct(">i20xi")
_SHAPE_TYPE: Final = struct.Struct("<i")
_RECORD_HEADER: Final = struct.Struct(">ii")
_POLYGON_HEADER: Final = struct.Struct("<i32xii")
_HEADER_SIZE: Final = 100
_WORD: Final = 2
"""The ``.shp`` file counts its lengths in 16-bit words."""

_DBF_HEADER: Final = struct.Struct("<4xIHH")
_DBF_FIELD_SIZE: Final = 32
_DBF_FIELD: Final = struct.Struct("<11sc4xB")
_DBF_DELETED: Final = b"*"


def read_polygons(shp: bytes) -> tuple[tuple[Ring, ...], ...]:
    """Return the rings of each record of a ``.shp`` file of polygons.

    A record without geometry has no ring. Raises :class:`IstatParseError`
    for another file or shape type.
    """
    try:
        code, length = _FILE_HEADER.unpack_from(shp)
        (shape_type,) = _SHAPE_TYPE.unpack_from(shp, 32)
    except struct.error as err:
        msg = f"Not a shapefile: {err}"
        raise IstatParseError(msg) from err
    if code != SHAPEFILE_CODE:
        msg = f"Not a shapefile: file code {code}"
        raise IstatParseError(msg)
    if shape_type != POLYGON:
        msg = f"Shapefile of shape type {shape_type}, not polygons ({POLYGON})"
        raise IstatParseError(msg)
    records = []
    offset = _HEADER_SIZE
    end = min(length * _WORD, len(shp))
    try:
        while offset < end:
            _number, content_length = _RECORD_HEADER.unpack_from(shp, offset)
            offset += _RECORD_HEADER.size
            records.append(_polygon(shp, offset))
            offset += content_length * _WORD
    except struct.error as err:
        msg = f"Truncated shapefile: {err}"
        raise IstatParseError(msg) from err
    return tuple(records)


def _polygon(shp: bytes, offset: int) -> tuple[Ring, ...]:
    """Return the rings of the polygon record at an offset."""
    (shape_type,) = _SHAPE_TYPE.unpack_from(shp, offset)
    if shape_type == NULL_SHAPE:
        return ()
    if shape_type != POLYGON:
        msg = f"Shapefile record of shape type {shape_type}, not a polygon"
        raise IstatParseError(msg)
    _type, part_count, point_count = _POLYGON_HEADER.unpack_from(shp, offset)
    offset += _POLYGON_HEADER.size
    parts = struct.unpack_from(f"<{part_count}i", shp, offset)
    offset += 4 * part_count
    coordinates = struct.unpack_from(f"<{2 * point_count}d", shp, offset)
    points = list(zip(coordinates[::2], coordinates[1::2], strict=True))
    bounds = (*parts, point_count)
    return tuple(
        tuple(points[start:stop]) for start, stop in itertools.pairwise(bounds)
    )


def read_dbf(dbf: bytes, *, encoding: str = "utf-8") -> tuple[dict[str, str], ...]:
    """Return the attributes of each record of a ``.dbf`` file, as stripped text.

    Deleted records are left out. ISTAT writes its ``.dbf`` files in UTF-8
    (measured for 2022 to 2026: the "è" of "Agliè" is two bytes), without
    saying so in the file. Raises :class:`IstatParseError` for a damaged file.
    """
    try:
        count, header_size, record_size = _DBF_HEADER.unpack_from(dbf)
        fields = []
        for offset in range(_DBF_FIELD_SIZE, header_size - 1, _DBF_FIELD_SIZE):
            name, _kind, size = _DBF_FIELD.unpack_from(dbf, offset)
            fields.append((name.split(b"\0")[0].decode("ascii"), size))
        records = []
        for index in range(count):
            start = header_size + index * record_size
            record = dbf[start : start + record_size]
            if len(record) < record_size:
                msg = f"Truncated dBase file: record {index} of {count}"
                raise IstatParseError(msg)
            if record[:1] == _DBF_DELETED:
                continue
            values = {}
            position = 1
            for name, size in fields:
                values[name] = (
                    record[position : position + size].decode(encoding).strip()
                )
                position += size
            records.append(values)
    except (struct.error, UnicodeDecodeError) as err:
        msg = f"Invalid dBase file: {err}"
        raise IstatParseError(msg) from err
    return tuple(records)

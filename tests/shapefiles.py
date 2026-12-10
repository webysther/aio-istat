"""Writing of shapefiles and of ZIPs of boundaries, as ISTAT publishes them.

For the tests, and for the excerpt of ``tests/fixtures``: the records are
written as the "ESRI Shapefile Technical Description" says, which
:mod:`aioistat.shapefile` reads.
"""

from __future__ import annotations

import io
import struct
import zipfile
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from aioistat.shapefile import Ring

UTM_32N_PRJ = (
    'PROJCS["WGS_1984_UTM_Zone_32N",GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",'
    'SPHEROID["WGS_1984",6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],'
    'UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],'
    'PARAMETER["False_Easting",500000.0],PARAMETER["False_Northing",0.0],'
    'PARAMETER["Central_Meridian",9.0],PARAMETER["Scale_Factor",0.9996],'
    'PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]'
)
"""The ``.prj`` file of every layer of the ISTAT boundaries."""


def write_shp(records: Sequence[Sequence[Ring]], *, shape_type: int = 5) -> bytes:
    """Return a ``.shp`` file of polygons; a record without rings is a null shape."""
    body = bytearray()
    for number, rings in enumerate(records, start=1):
        if rings:
            points = [point for ring in rings for point in ring]
            parts, start = [], 0
            for ring in rings:
                parts.append(start)
                start += len(ring)
            content = struct.pack(
                f"<i4dii{len(parts)}i{2 * len(points)}d",
                shape_type,
                min(x for x, _y in points),
                min(y for _x, y in points),
                max(x for x, _y in points),
                max(y for _x, y in points),
                len(parts),
                len(points),
                *parts,
                *(value for point in points for value in point),
            )
        else:
            content = struct.pack("<i", 0)
        body += struct.pack(">ii", number, len(content) // 2) + content
    header = struct.pack(">i20xi", 9994, (100 + len(body)) // 2)
    header += struct.pack("<ii", 1000, shape_type) + bytes(64)
    return header + bytes(body)


def write_dbf(
    fields: Sequence[tuple[str, int]],
    rows: Sequence[Sequence[str]],
    *,
    deleted: Sequence[int] = (),
) -> bytes:
    """Return a dBase III file of text fields, in UTF-8.

    ``deleted`` lists the indexes of the rows marked as deleted.
    """
    record_size = 1 + sum(size for _name, size in fields)
    header_size = 32 + 32 * len(fields) + 1
    header = struct.pack("<B3xIHH20x", 3, len(rows), header_size, record_size)
    for name, size in fields:
        header += struct.pack("<11sc4xB15x", name.encode(), b"C", size)
    header += b"\r"
    records = b""
    for index, row in enumerate(rows):
        records += b"*" if index in deleted else b" "
        for (_name, size), value in zip(fields, row, strict=True):
            records += value.encode().ljust(size)
    return header + records + b"\x1a"


def write_zip(files: Mapping[str, bytes]) -> bytes:
    """Return a ZIP of files, by name."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def layer_files(
    name: str,
    records: Sequence[Sequence[Ring]],
    fields: Sequence[tuple[str, int]],
    rows: Sequence[Sequence[str]],
    *,
    folder: str = "",
) -> dict[str, bytes]:
    """Return the files of a layer of the ZIP: ``.shp``, ``.dbf`` and ``.prj``."""
    path = f"{folder}{name.removesuffix('_g_WGS84')}_g/{name}"
    return {
        f"{path}.shp": write_shp(records),
        f"{path}.dbf": write_dbf(fields, rows),
        f"{path}.prj": UTM_32N_PRJ.encode(),
    }

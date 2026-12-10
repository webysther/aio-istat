"""The boundaries of the regions and provinces, separate from the territory.

ISTAT publishes them apart from SITUAS: a ZIP of shapefiles a year, the
limits on 1 January, generalized ("Limiti01012026_g.zip"), projected in
WGS 84 / UTM zone 32N. :func:`parse_boundaries` reads one into
:class:`Boundaries`: each outline simplified (:data:`SIMPLIFY_TOLERANCE_M`)
and in longitude and latitude. :func:`dump_boundaries` writes the file
bundled with aioistat, and :func:`load_boundaries` reads it. All are pure.

The territory joins them by code, only when asked for an outline or an
extent (:meth:`aioistat.Territory.outline`): it never reads them otherwise.
"""

from __future__ import annotations

import datetime as dt
import functools
import gzip
import io
import json
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import resources
from typing import TYPE_CHECKING, Any, Final

from .const import BOUNDARIES_ATTRIBUTION, DATA_LICENSE_URL
from .exceptions import IstatParseError, UnknownAreaError
from .geometry import lonlat_area_km2, polygons, simplify
from .projection import utm_to_lonlat
from .shapefile import Ring, read_dbf, read_polygons

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from .shapefile import Point

BOUNDARIES_URL: Final = (
    "https://www.istat.it/storage/cartografia/confini_amministrativi/"
    "generalizzati/{year}/Limiti0101{year}_g.zip"
)
"""Address of the generalized boundaries of a year, as listed on the page
"Confini delle unità amministrative a fini statistici" of ISTAT
(https://www.istat.it/notizia/confini-delle-unita-amministrative-a-fini-statistici-al-1-gennaio-2018-2/).
Measured on 10 December 2026: 10.5 MB for 2026, 10.4 MB for 2025, 11.9 MB
for 2024 to 2022."""

BOUNDARIES_SINCE: Final = 2022
"""The first year at :data:`BOUNDARIES_URL`. The page lists 2022 to 2026
there; the years 2002 to 2020 are at another address, without the folder
of the year, in files not measured yet (measured on 10 December 2026)."""

SIMPLIFY_TOLERANCE_M: Final = 100.0
"""How far, in metres, a simplified outline may stray from ISTAT's.

Measured on the boundaries of 2026, regions and provinces together: 100 m
keeps 48,018 of their 193,118 points (25%) and changes the area of each by
0.12% at most (Trieste, the smallest); it leaves out 249 rings of islets,
the largest 0.06 km². The bundled file is 190 kB, against 596 kB unsimplified,
250 kB at 50 m and 136 kB at 200 m (0.38% of area). On a map of a province
800 pixels wide, 100 m is about a pixel.
"""

MINOR_ISLAND_KM2: Final = 100.0
"""Area, in km², under which a part of an outline is a minor island.

Measured on the boundaries of 2026: Pantelleria, the largest part left out,
is 84 km²; Elba, the smallest kept, 223 km². The minor islands are also
Lampedusa (21 km²), the Tremiti (2 km²), the Aeolian and Egadi islands,
Ischia and Capri; a few small exclaves on land (Campione d'Italia) count as
well. The largest part of an outline is always kept.
"""

COORDINATE_DECIMALS: Final = 5
"""Decimals of the degrees in the bundled file: 1.1 m at most, a hundredth
of :data:`SIMPLIFY_TOLERANCE_M`."""

FORMAT_VERSION: Final = 1
"""Version of the format of the bundled file: a change of its shape is a new one."""

BUNDLED_BOUNDARIES: Final = ("data", "boundaries.json.gz")
"""Path of the bundled boundaries in the package."""

_UTM_32N: Final = "UTM_Zone_32N"
"""What the ``.prj`` file of each layer says, checked before reading it."""

_LAYERS: Final = {
    "regions": ("Reg0101{year}_g_WGS84", "COD_REG", 2),
    "provinces": ("ProvCM0101{year}_g_WGS84", "COD_UTS", 3),
}
"""The file of each layer of the ZIP, the column of its codes, and their
digits in SITUAS (``"01"``, ``"201"``)."""

type Position = tuple[float, float]
"""A longitude and a latitude, in degrees."""


@dataclass(frozen=True, slots=True)
class Extent:
    """The rectangle of longitudes and latitudes that holds an outline."""

    west: float
    south: float
    east: float
    north: float

    @classmethod
    def of(cls, positions: Iterable[Position]) -> Extent:
        """Return the extent of some positions."""
        longitudes, latitudes = zip(*positions, strict=True)
        return cls(min(longitudes), min(latitudes), max(longitudes), max(latitudes))

    def union(self, other: Extent) -> Extent:
        """Return the extent that holds both."""
        return Extent(
            min(self.west, other.west),
            min(self.south, other.south),
            max(self.east, other.east),
            max(self.north, other.north),
        )


@dataclass(frozen=True, slots=True)
class Outline:
    """The outline of a region or province: its polygons, in degrees.

    Each polygon is its outer ring, counterclockwise, then its holes,
    clockwise, as GeoJSON wants them (RFC 7946): the mainland, each island
    and each exclave are a polygon; what lies within but is not part of it
    is a hole, such as the Vatican City in Lazio.
    """

    polygons: tuple[tuple[Ring, ...], ...]

    def without_minor_islands(self) -> Outline:
        """Return the outline without its parts under :data:`MINOR_ISLAND_KM2`.

        The largest part is always kept, even when smaller.
        """
        areas = [lonlat_area_km2(polygon[0]) for polygon in self.polygons]
        largest = max(areas)
        return Outline(
            tuple(
                polygon
                for polygon, area in zip(self.polygons, areas, strict=True)
                if area >= MINOR_ISLAND_KM2 or area == largest
            )
        )

    def extent(self, *, minor_islands: bool = True) -> Extent:
        """Return the extent of the outline.

        ``minor_islands=False`` leaves out its parts under
        :data:`MINOR_ISLAND_KM2`: Sicily without Pantelleria and Lampedusa,
        Puglia without the Tremiti.
        """
        outline = self if minor_islands else self.without_minor_islands()
        return Extent.of(
            position for polygon in outline.polygons for position in polygon[0]
        )

    def to_geojson(self) -> dict[str, Any]:
        """Return the outline as a GeoJSON geometry: a MultiPolygon."""
        return {
            "type": "MultiPolygon",
            "coordinates": [
                [[list(position) for position in ring] for ring in polygon]
                for polygon in self.polygons
            ],
        }


@dataclass(frozen=True, slots=True, kw_only=True)
class Boundaries:
    """The outlines of the regions and provinces of Italy on a day.

    Their day is 1 January of the year of the boundaries of ISTAT: the codes
    of the territory of a later day may have changed (a new province).
    """

    valid_on: dt.date
    """The day of the boundaries: 1 January of their year."""
    source: str
    """The address of the ZIP of ISTAT they come from."""
    tolerance: float
    """How far the outlines may stray from ISTAT's, in metres."""
    regions: Mapping[str, Outline]
    """The outline of each region, by code (``"01"``)."""
    provinces: Mapping[str, Outline]
    """The outline of each province, by code (``"201"``)."""

    @classmethod
    def bundled(cls) -> Boundaries:
        """Return the boundaries bundled with aioistat.

        Reads a file of the package on the first call only: from an event
        loop, call it in an executor, or use
        :meth:`aioistat.IstatClient.boundaries`, which does.
        """
        return bundled_boundaries()

    def region(self, code: str) -> Outline:
        """Return the outline of a region by its code.

        Raises :class:`UnknownAreaError` for a code without an outline.
        """
        return _outline(self.regions, code, "region", self.valid_on)

    def province(self, code: str) -> Outline:
        """Return the outline of a province by its code.

        Raises :class:`UnknownAreaError` for a code without an outline.
        """
        return _outline(self.provinces, code, "province", self.valid_on)

    def extent(self, *, minor_islands: bool = True) -> Extent:
        """Return the extent of Italy: of all its regions."""
        extents = [
            outline.extent(minor_islands=minor_islands)
            for outline in self.regions.values()
        ]
        return functools.reduce(Extent.union, extents)


def _outline(
    outlines: Mapping[str, Outline], code: str, what: str, valid_on: dt.date
) -> Outline:
    """Return the outline of a code, or raise :class:`UnknownAreaError`."""
    outline = outlines.get(code)
    if outline is None:
        msg = f"No {what} has the code {code!r} in the boundaries of {valid_on}"
        raise UnknownAreaError(msg)
    return outline


def boundaries_url(year: int) -> str:
    """Return the address of the generalized boundaries of a year.

    Raises :class:`ValueError` for a year before :data:`BOUNDARIES_SINCE`.
    """
    if year < BOUNDARIES_SINCE:
        msg = f"ISTAT publishes the boundaries of {BOUNDARIES_SINCE} and later only"
        raise ValueError(msg)
    return BOUNDARIES_URL.format(year=year)


def parse_boundaries(
    archive: bytes, *, year: int, tolerance: float = SIMPLIFY_TOLERANCE_M
) -> Boundaries:
    """Return the boundaries of the ZIP of a year, as ISTAT publishes it.

    Reads the layers of the regions and provinces, wherever they are in the
    ZIP (2022 puts them in a folder), simplifies each ring within
    ``tolerance`` metres, leaving out those narrower, and projects them to
    longitude and latitude. Raises :class:`IstatParseError`.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as files:
            layers = {
                layer: _read_layer(
                    files, name.format(year=year), column, digits, tolerance
                )
                for layer, (name, column, digits) in _LAYERS.items()
            }
    except zipfile.BadZipFile as err:
        msg = f"Invalid ZIP of boundaries: {err}"
        raise IstatParseError(msg) from err
    return Boundaries(
        valid_on=dt.date(year, 1, 1),
        source=BOUNDARIES_URL.format(year=year),
        tolerance=tolerance,
        regions=layers["regions"],
        provinces=layers["provinces"],
    )


def _read_layer(
    files: zipfile.ZipFile, name: str, column: str, digits: int, tolerance: float
) -> dict[str, Outline]:
    """Return the outline of each record of a layer of the ZIP, by code."""
    projection = _member(files, f"{name}.prj").decode("ascii", "replace")
    if _UTM_32N not in projection:
        msg = f"{name} is not in UTM zone 32N: {projection[:80]}"
        raise IstatParseError(msg)
    records = read_polygons(_member(files, f"{name}.shp"))
    attributes = read_dbf(_member(files, f"{name}.dbf"))
    if len(records) != len(attributes):
        msg = f"{name} has {len(records)} shapes and {len(attributes)} records"
        raise IstatParseError(msg)
    outlines = {}
    for rings, row in zip(records, attributes, strict=True):
        try:
            code = f"{int(row[column]):0{digits}d}"
        except (KeyError, ValueError) as err:
            msg = f"{name} has no code in {column}: {row}"
            raise IstatParseError(msg) from err
        outlines[code] = _outline_of(rings, tolerance)
    return outlines


def _member(files: zipfile.ZipFile, suffix: str) -> bytes:
    """Return the file of the ZIP whose name ends with a suffix."""
    name = next(
        (
            name
            for name in files.namelist()
            if name.endswith(f"/{suffix}") or name == suffix
        ),
        None,
    )
    if name is None:
        msg = f"The ZIP of boundaries has no {suffix}"
        raise IstatParseError(msg)
    return files.read(name)


def _outline_of(rings: Sequence[Ring], tolerance: float) -> Outline:
    """Return the outline of the rings of a record, simplified and in degrees."""
    simplified = [kept for ring in rings if (kept := simplify(ring, tolerance))]
    return Outline(
        tuple(
            tuple(tuple(_degrees(point) for point in ring) for ring in polygon)
            for polygon in polygons(simplified)
        )
    )


def _degrees(point: Point) -> Position:
    """Return a point of UTM zone 32N in degrees, rounded as bundled."""
    longitude, latitude = utm_to_lonlat(*point)
    return round(longitude, COORDINATE_DECIMALS), round(latitude, COORDINATE_DECIMALS)


def dump_boundaries(boundaries: Boundaries) -> bytes:
    """Return the bundled file of some boundaries: gzip-compressed JSON.

    Each ring is a list of integers, the degrees times 10 to the
    :data:`COORDINATE_DECIMALS`: the first position, then the difference of
    each next one, without the closing position. Written with ``mtime=0``,
    the same boundaries give the same bytes.
    """
    document = {
        "format": FORMAT_VERSION,
        "valid_on": boundaries.valid_on.isoformat(),
        "source": boundaries.source,
        "attribution": BOUNDARIES_ATTRIBUTION,
        "license": DATA_LICENSE_URL,
        "tolerance_m": boundaries.tolerance,
        "decimals": COORDINATE_DECIMALS,
        "regions": _encode_layer(boundaries.regions),
        "provinces": _encode_layer(boundaries.provinces),
    }
    text = json.dumps(document, ensure_ascii=False, separators=(",", ":"))
    return gzip.compress(text.encode(), compresslevel=9, mtime=0)


def _encode_layer(outlines: Mapping[str, Outline]) -> dict[str, list[list[list[int]]]]:
    """Return the outlines of a layer as lists of encoded rings, by code."""
    return {
        code: [[_encode_ring(ring) for ring in polygon] for polygon in outline.polygons]
        for code, outline in sorted(outlines.items())
    }


def _encode_ring(ring: Ring) -> list[int]:
    """Return a ring as the differences of its integer positions."""
    scale = 10**COORDINATE_DECIMALS
    encoded: list[int] = []
    previous = (0, 0)
    for longitude, latitude in ring[:-1]:
        position = (round(longitude * scale), round(latitude * scale))
        encoded.extend((position[0] - previous[0], position[1] - previous[1]))
        previous = position
    return encoded


def load_boundaries(data: bytes) -> Boundaries:
    """Return the boundaries of a file written by :func:`dump_boundaries`.

    Raises :class:`IstatParseError` for a file of another format or shape.
    """
    try:
        document: Any = json.loads(gzip.decompress(data))
        _check_format(document["format"])
        scale = 10 ** document["decimals"]
        return Boundaries(
            valid_on=dt.date.fromisoformat(document["valid_on"]),
            source=document["source"],
            tolerance=document["tolerance_m"],
            regions=_decode_layer(document["regions"], scale),
            provinces=_decode_layer(document["provinces"], scale),
        )
    except IstatParseError:
        raise
    except (OSError, EOFError, ValueError, KeyError, IndexError, TypeError) as err:
        msg = f"Invalid file of boundaries: {err!r}"
        raise IstatParseError(msg) from err


def _check_format(version: object) -> None:
    """Raise :class:`IstatParseError` for a file of another format."""
    if version != FORMAT_VERSION:
        msg = f"Boundaries of format {version}, not {FORMAT_VERSION}"
        raise IstatParseError(msg)


def _decode_layer(layer: Mapping[str, Any], scale: int) -> dict[str, Outline]:
    """Return the outlines of an encoded layer, by code."""
    return {
        code: Outline(
            tuple(
                tuple(_decode_ring(ring, scale) for ring in polygon)
                for polygon in outline
            )
        )
        for code, outline in layer.items()
    }


def _decode_ring(encoded: Sequence[int], scale: int) -> Ring:
    """Return a ring from the differences of its integer positions, closed."""
    longitude = latitude = 0
    ring = []
    for index in range(0, len(encoded), 2):
        longitude += encoded[index]
        latitude += encoded[index + 1]
        ring.append((longitude / scale, latitude / scale))
    ring.append(ring[0])
    return tuple(ring)


@functools.cache
def bundled_boundaries() -> Boundaries:
    """Return the bundled boundaries, read once.

    Reads a file of the package: call it in an executor from an event loop.
    """
    return load_boundaries(
        resources.files("aioistat").joinpath(*BUNDLED_BOUNDARIES).read_bytes()
    )

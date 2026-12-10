"""Plane geometry of the rings of the boundaries, without I/O.

The rings are closed (their last point is their first) and their points are
pairs: easting and northing in metres while the boundaries are built, then
longitude and latitude in degrees.
"""

from __future__ import annotations

import itertools
import math
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .shapefile import Point, Ring

MINIMUM_RING: Final = 4
"""Points of the smallest ring: a triangle, closed."""

EARTH_RADIUS_M: Final = 6_371_007.2
"""Radius of the sphere of the same area as the WGS 84 ellipsoid (authalic
radius), in metres: for the areas of :func:`lonlat_area_km2`."""

_SQUARE_METRES_PER_KM2: Final = 1_000_000


def simplify(ring: Ring, tolerance: float) -> Ring | None:
    """Return a ring with the points within ``tolerance`` of it left out.

    The algorithm of Ramer, Douglas and Peucker, from the first point of the
    ring and the point farthest from it. ``None`` when less than a closed
    triangle remains: a ring narrower than the tolerance.
    """
    if len(ring) < MINIMUM_RING:
        return None
    points = ring[:-1]
    first = points[0]
    farthest = max(
        range(len(points)), key=lambda index: _distance(first, points[index])
    )
    if farthest == 0:
        return None
    kept = {0, farthest, len(points)}
    closed = (*points, first)
    _keep(closed, 0, farthest, tolerance, kept)
    _keep(closed, farthest, len(points), tolerance, kept)
    simplified = tuple(closed[index] for index in sorted(kept))
    return simplified if len(simplified) >= MINIMUM_RING else None


def _keep(
    points: Sequence[Point], start: int, end: int, tolerance: float, kept: set[int]
) -> None:
    """Add to ``kept`` the points between two that a line within tolerance needs."""
    stack = [(start, end)]
    while stack:
        start, end = stack.pop()
        if end - start < 2:  # noqa: PLR2004 - no point between them
            continue
        index, distance = max(
            (
                (index, _segment_distance(points[index], points[start], points[end]))
                for index in range(start + 1, end)
            ),
            key=lambda pair: pair[1],
        )
        if distance > tolerance:
            kept.add(index)
            stack.extend(((start, index), (index, end)))


def _distance(first: Point, second: Point) -> float:
    """Return the distance between two points."""
    return math.hypot(second[0] - first[0], second[1] - first[1])


def _segment_distance(point: Point, start: Point, end: Point) -> float:
    """Return the distance of a point from a segment."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    length_squared = dx * dx + dy * dy
    if length_squared == 0:
        return _distance(point, start)
    along = ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length_squared
    along = min(1.0, max(0.0, along))
    return _distance(point, (start[0] + along * dx, start[1] + along * dy))


def signed_area(ring: Ring) -> float:
    """Return the area of a ring, positive when its points turn counterclockwise."""
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in itertools.pairwise(ring)) / 2


def contains(ring: Ring, point: Point) -> bool:
    """Return whether a point is inside a ring (even-odd rule)."""
    x, y = point
    inside = False
    for (x1, y1), (x2, y2) in itertools.pairwise(ring):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def polygons(rings: Sequence[Ring]) -> tuple[tuple[Ring, ...], ...]:
    """Return the polygons of the rings of a shapefile record.

    A shapefile turns the outer rings clockwise and the holes
    counterclockwise, in any order: each hole goes to the outer ring that
    contains it. The polygons turn as GeoJSON wants them (RFC 7946): each
    outer ring counterclockwise, first, then its holes clockwise.
    """
    outers = [ring[::-1] for ring in rings if signed_area(ring) < 0]
    holes: list[list[Ring]] = [[] for _outer in outers]
    for ring in rings:
        if signed_area(ring) > 0:
            owner = next(
                (
                    index
                    for index, outer in enumerate(outers)
                    if contains(outer, ring[0])
                ),
                None,
            )
            if owner is not None:
                holes[owner].append(ring[::-1])
    return tuple((outer, *inner) for outer, inner in zip(outers, holes, strict=True))


def lonlat_area_km2(ring: Ring) -> float:
    """Return the area of a ring of longitudes and latitudes, in km².

    On the sphere of the same area as the Earth, projected at the mean
    latitude of the ring: within 0.5% of the geodesic area (pyproj 3.8) for
    every part of a region of Italy above 1 km², measured on the boundaries
    of 2026 (Pantelleria: 84.22 km² for 84.26 km²).
    """
    latitude = math.radians(sum(point[1] for point in ring) / len(ring))
    scale = math.radians(1) * EARTH_RADIUS_M
    projected = tuple(
        (lon * scale * math.cos(latitude), lat * scale) for lon, lat in ring
    )
    return abs(signed_area(projected)) / _SQUARE_METRES_PER_KM2

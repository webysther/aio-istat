"""Tests of the geometry of the rings."""

from __future__ import annotations

import math

import pytest

from aioistat.geometry import (
    _segment_distance,
    contains,
    lonlat_area_km2,
    polygons,
    signed_area,
    simplify,
)

# The rings of a shapefile: the outer clockwise, the holes counterclockwise
OUTER = ((0.0, 0.0), (0.0, 10.0), (10.0, 10.0), (10.0, 0.0), (0.0, 0.0))
HOLE = ((2.0, 2.0), (4.0, 2.0), (4.0, 4.0), (2.0, 4.0), (2.0, 2.0))
ISLAND = ((20.0, 0.0), (20.0, 2.0), (22.0, 2.0), (22.0, 0.0), (20.0, 0.0))
STRAY_HOLE = ((40.0, 40.0), (41.0, 40.0), (41.0, 41.0), (40.0, 41.0), (40.0, 40.0))


def test_signed_area() -> None:
    """Test that a clockwise ring has a negative area."""
    assert signed_area(OUTER) == -100
    assert signed_area(HOLE) == 4


def test_contains() -> None:
    """Test points inside and outside a ring."""
    assert contains(OUTER, (5.0, 5.0))
    assert not contains(OUTER, (15.0, 5.0))
    assert not contains(OUTER, (5.0, 15.0))


def test_polygons() -> None:
    """Test that each hole goes to its outer ring, turned as GeoJSON wants."""
    found = polygons([OUTER, ISLAND, HOLE, STRAY_HOLE])

    assert found == ((OUTER[::-1], HOLE[::-1]), (ISLAND[::-1],))
    assert all(signed_area(polygon[0]) > 0 for polygon in found)
    assert signed_area(found[0][1]) < 0


def test_simplify() -> None:
    """Test that the points within the tolerance are left out, and the others kept."""
    # A square with a point 0.1 off its top side, and one 0.03 off its bottom
    ring = (
        (0.0, 0.0),
        (0.0, 10.0),
        (5.0, 10.1),
        (10.0, 10.0),
        (10.0, 0.0),
        (5.0, -0.03),
        (0.0, 0.0),
    )

    assert simplify(ring, 0.2) == (
        (0.0, 0.0),
        (0.0, 10.0),
        (10.0, 10.0),
        (10.0, 0.0),
        (0.0, 0.0),
    )
    assert simplify(ring, 0.05) == (*ring[:5], ring[6])
    assert simplify(ring, 0.0) == ring


@pytest.mark.parametrize(
    "ring",
    [
        ((0.0, 0.0), (1.0, 0.0), (0.0, 0.0)),
        ((0.0, 0.0), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0)),
        ((0.0, 0.0), (0.0, 1.0), (0.05, 2.0), (0.0, 0.0)),
    ],
)
def test_simplify_to_nothing(ring: tuple[tuple[float, float], ...]) -> None:
    """Test that a ring narrower than the tolerance, or not a ring, is left out."""
    assert simplify(ring, 0.1) is None


def test_segment_of_a_single_point() -> None:
    """Test the distance from a segment whose ends are the same point."""
    assert _segment_distance((3.0, 4.0), (0.0, 0.0), (0.0, 0.0)) == 5


def test_lonlat_area() -> None:
    """Test the area of a square of 0.1 degrees at the latitude of Rome."""
    side = math.radians(0.1) * 6_371_007.2 / 1000
    ring = ((12.4, 41.85), (12.5, 41.85), (12.5, 41.95), (12.4, 41.95), (12.4, 41.85))

    assert lonlat_area_km2(ring) == pytest.approx(
        side * side * math.cos(math.radians(41.89)), rel=1e-3
    )

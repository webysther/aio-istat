"""Tests of the projection of the boundaries: UTM zone 32N and back."""

from __future__ import annotations

import pytest

from aioistat.projection import lonlat_to_utm, utm_to_lonlat

# Positions and their UTM zone 32N, by PROJ (pyproj 3.8, EPSG:4326 to 32632)
REFERENCES = [
    ((9.0, 45.0), (500_000.0, 4_982_950.4)),
    ((12.5, 41.9), (790_334.84, 4_644_599.535)),
    ((18.5, 40.1), (1_310_360.06, 4_482_347.372)),
    ((7.0, 45.7), (344_301.284, 5_062_661.569)),
    ((12.6, 35.5), (826_565.661, 3_934_455.702)),
]


@pytest.mark.parametrize(("position", "utm"), REFERENCES)
def test_utm_to_lonlat(position: tuple[float, float], utm: tuple[float, float]) -> None:
    """Test the positions of points of UTM zone 32N, within 1 mm of PROJ."""
    longitude, latitude = utm_to_lonlat(*utm)

    # 1e-8 degrees is about 1 mm
    assert longitude == pytest.approx(position[0], abs=1e-8)
    assert latitude == pytest.approx(position[1], abs=1e-8)


@pytest.mark.parametrize(("position", "utm"), REFERENCES)
def test_lonlat_to_utm(position: tuple[float, float], utm: tuple[float, float]) -> None:
    """Test the UTM zone 32N of positions, within 1 mm of PROJ."""
    easting, northing = lonlat_to_utm(*position)

    assert easting == pytest.approx(utm[0], abs=1e-3)
    assert northing == pytest.approx(utm[1], abs=1e-3)


def test_other_zone() -> None:
    """Test a central meridian of another zone: 15° E for zone 33."""
    longitude, latitude = utm_to_lonlat(500_000.0, 4_982_950.4, central_meridian=15.0)

    assert longitude == pytest.approx(15.0)
    assert latitude == pytest.approx(45.0)

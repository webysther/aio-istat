"""Tests of the models."""

from __future__ import annotations

import pytest

from aioistat import GeographicArea, ProvinceType, RegionStatute, Territory


@pytest.mark.parametrize("kind", [GeographicArea, RegionStatute, ProvinceType])
def test_codes(kind: type[GeographicArea | RegionStatute | ProvinceType]) -> None:
    """Test that every value has a code, distinct, that gives it back."""
    codes = [member.code for member in kind]

    assert len(set(codes)) == len(codes)
    assert all(kind.from_code(member.code) is member for member in kind)
    assert kind.from_code(0) is None


def test_municipality(territory: Territory) -> None:
    """Test the names, region and text of a municipality."""
    bolzano = territory.municipality("021008")
    rome = territory.municipality("Roma")

    assert bolzano.names == ("Bolzano/Bozen", "Bolzano", "Bozen")
    assert rome.names == ("Roma",)
    assert rome.region.name == "Lazio"
    assert (rome.is_region_capital, rome.is_province_capital) == (True, True)
    assert (bolzano.is_region_capital, bolzano.is_province_capital) == (False, True)
    assert str(rome) == "Roma"
    assert str(rome.province) == "Roma"
    assert str(rome.region) == "Lazio"


def test_historical_provinces(territory: Territory) -> None:
    """Test that only the former provinces of Friuli-Venezia Giulia are historical."""
    historical = [item for item in territory.provinces() if item.is_historical]

    assert sorted(item.name for item in historical) == [
        "Gorizia",
        "Pordenone",
        "Trieste",
        "Udine",
    ]
    assert {item.region.name for item in historical} == {"Friuli-Venezia Giulia"}
    assert not territory.province("TO").is_historical

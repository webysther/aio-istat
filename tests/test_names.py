"""Tests of the keys of the names."""

from __future__ import annotations

import pytest

from aioistat.names import dropped_key, name_key


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Torino", "torino"),
        ("Alà dei Sardi", "ala dei sardi"),
        ("  SANT'ANGELO  ", "sant angelo"),
        ("Sant\u2019Angelo", "sant angelo"),
        ("Castegnero-Nanto", "castegnero nanto"),
        ("Bolzano/Bozen", "bolzano bozen"),
        ("Eppan an der Weinstraße", "eppan an der weinstrasse"),
        ("Savogna d'Isonzo-Sovodnje ob Soči", "savogna d isonzo sovodnje ob soci"),
    ],
)
def test_name_key(name: str, key: str) -> None:
    """Test that case, accents, apostrophes and dashes do not count."""
    assert name_key(name) == key


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Alà dei Sardi", "al dei sardi"),
        ("Sant\u2019Angelo", "sant angelo"),
        ("Torino", "torino"),
    ],
)
def test_dropped_key(name: str, key: str) -> None:
    """Test the key of a name written without its letters outside ASCII."""
    assert dropped_key(name) == key

"""Tests of the lookups of the territory."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from aioistat import (
    AmbiguousMunicipalityError,
    UnknownAreaError,
    UnknownMunicipalityError,
)

from . import DAY

if TYPE_CHECKING:
    from aioistat import Territory


def test_valid_on(territory: Territory) -> None:
    """Test the day of the territory."""
    assert territory.valid_on == DAY


@pytest.mark.parametrize(
    "key", ["04", "Trentino-Alto Adige/Südtirol", "trentino alto adige", "Südtirol"]
)
def test_region(territory: Territory, key: str) -> None:
    """Test a region by its code, its name, and its name in one language."""
    assert territory.region(key).code == "04"


@pytest.mark.parametrize("key", ["021", "BZ", "bz", "Bolzano/Bozen", "Bozen"])
def test_province(territory: Territory, key: str) -> None:
    """Test a province by its code, plate code, and names."""
    assert territory.province(key).code == "021"


def test_unknown_area(territory: Territory) -> None:
    """Test a code or name of no region or province."""
    with pytest.raises(UnknownAreaError, match="region"):
        territory.region("Atlantide")
    with pytest.raises(UnknownAreaError, match="province"):
        territory.province("XX")


def test_lists(territory: Territory) -> None:
    """Test the regions, and the provinces and municipalities of an area."""
    piemonte = territory.region("Piemonte")
    turin = territory.province("TO")

    assert len(territory.regions()) == 20
    assert [region.code for region in territory.regions()][:2] == ["01", "02"]
    assert len(territory.provinces(piemonte)) == 8
    assert {item.name for item in territory.municipalities(turin)} == {
        "Leini",
        "Samone",
        "Torino",
        "Val di Chy",
        "Valchiusa",
    }
    assert len(territory.municipalities(piemonte)) == 6  # Calliano Monferrato too
    assert len(territory.municipalities()) == 19


@pytest.mark.parametrize(
    ("name", "found"),
    [
        ("001272", "Torino"),
        ("L219", "Torino"),
        ("l219", "Torino"),
        ("TORINO", "Torino"),
        ("Bozen", "Bolzano/Bozen"),
        ("bolzano", "Bolzano/Bozen"),
        ("Sèn Jan", "San Giovanni di Fassa-Sèn Jan"),
        # The letters DPC drops
        ("Al dei Sardi", "Alà dei Sardi"),
        # j as i
        ("Ionadi", "Jonadi"),
        ("Montebello Ionico", "Montebello Jonico"),
        # Former names, and the name of a merged municipality
        ("Leyni", "Leini"),
        ("Vico Canavese", "Valchiusa"),
        ("Salorno", "Salorno sulla strada del vino/Salurn an der Weinstraße"),
        ("Salurn", "Salorno sulla strada del vino/Salurn an der Weinstraße"),
        # A name now and a name before: now wins
        ("Torino", "Torino"),
        ("Calliano", "Calliano"),
    ],
)
def test_municipality(territory: Territory, name: str, found: str) -> None:
    """Test a municipality by code, name, other spellings and former names."""
    assert territory.municipality(name).name == found


def test_unknown_municipality(territory: Territory) -> None:
    """Test a name and a code of no municipality."""
    with pytest.raises(UnknownMunicipalityError, match="'Atlantide'") as error:
        territory.municipality("Atlantide")
    assert error.value.name == "Atlantide"
    with pytest.raises(UnknownMunicipalityError):
        territory.municipality("999999")
    # The name is not of a municipality of the region
    with pytest.raises(UnknownMunicipalityError):
        territory.municipality("Torino", region="Sicilia")


def test_homonyms(territory: Territory) -> None:
    """Test that a name of two municipalities needs a hint."""
    with pytest.raises(AmbiguousMunicipalityError, match="Castro") as error:
        territory.municipality("Castro")

    assert [item.code for item in error.value.candidates] == [
        "016065",
        "075096",
        "060023",  # Castro dei Volsci, formerly Castro
    ]
    assert str(error.value) == (
        "'Castro' names several municipalities: Castro (BG), Castro (LE),"
        " Castro dei Volsci (FR)"
    )
    assert territory.municipality("Castro", province="LE").code == "075096"
    assert territory.municipality("Castro", region="Lombardia").code == "016065"
    region = territory.region("Puglia")
    assert territory.municipality("Castro", region=region).code == "075096"


def test_neighbours(territory: Territory) -> None:
    """Test that the neighbours choose by province, then by region."""
    assert territory.municipality("Samone", neighbours=["Torino"]).code == "001235"
    assert territory.municipality("Samone", neighbours=["Bozen"]).code == "022165"
    # Calliano of Trento, or Calliano Monferrato: Asti is in Piemonte
    assert (
        territory.municipality("Calliano", neighbours=["Leini", "Torino"]).code
        == "005014"
    )
    # Neighbours that choose nothing: the name of today wins
    assert territory.municipality("Calliano", neighbours=["Roma"]).code == "022035"
    with pytest.raises(AmbiguousMunicipalityError):
        territory.municipality("Samone", neighbours=["Roma", "Atlantide", "Castro"])


def test_candidates(territory: Territory) -> None:
    """Test the municipalities of a name: those named so now first."""
    assert [item.name for item in territory.candidates("Calliano")] == [
        "Calliano",
        "Calliano Monferrato",
    ]
    assert territory.candidates("Atlantide") == ()


def test_resolve(territory: Territory) -> None:
    """Test the names of a zone, each choosing with the others."""
    result = territory.resolve(
        ["Torino", "Leini", "Samone", "Samone", "Atlantide", "Castro"]
    )

    assert {name: item.code for name, item in result.found.items()} == {
        "Torino": "001272",
        "Leini": "001130",
        "Samone": "001235",
    }
    assert result.unknown == ("Atlantide",)
    assert [item.code for item in result.ambiguous["Castro"]] == [
        "016065",
        "075096",
        "060023",
    ]
    assert result.region == territory.region("Piemonte")
    assert result.regions == (territory.region("Piemonte"),)


def test_resolve_nothing(territory: Territory) -> None:
    """Test a list of no municipality."""
    result = territory.resolve(["Atlantide"])

    assert result.region is None
    assert result.regions == ()

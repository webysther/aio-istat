"""Tests of the reports of SITUAS and their parsing."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any

import pytest

from aioistat import (
    GeographicArea,
    IstatParseError,
    ProvinceType,
    RegionStatute,
    SituasReport,
)
from aioistat.situas import (
    parse_former_names,
    parse_municipalities,
    parse_provinces,
    parse_regions,
    report_rows,
    report_url,
)

from . import DAY, rows

if TYPE_CHECKING:
    from aioistat import Territory


def test_report_url() -> None:
    """Test the address of a report of a day, and of one of a period."""
    assert report_url(SituasReport.MUNICIPALITIES, on=DAY) == (
        "https://situas-servizi.istat.it/publish/reportspooljson"
        "?pfun=61&pdata=10/12/2026"
    )
    assert report_url(SituasReport.CODE_CHANGES, on=DAY) == (
        "https://situas-servizi.istat.it/publish/reportspooljson"
        "?pfun=304&pdatada=01/01/1991&pdataa=10/12/2026"
    )
    assert report_url(
        SituasReport.CODE_CHANGES, on=DAY, since=dt.date(2020, 1, 1)
    ).endswith("pdatada=01/01/2020&pdataa=10/12/2026")


@pytest.mark.parametrize(
    "data",
    [[], {"rows": []}, {"resultset": {}}, {"resultset": [1]}],
)
def test_report_of_another_shape(data: object) -> None:
    """Test that a report that is not a list of rows is an error."""
    with pytest.raises(IstatParseError, match="not a list of rows"):
        report_rows(data, SituasReport.REGIONS)


def test_report_not_available() -> None:
    """Test the error row SITUAS answers when it has no report."""
    data = {"resultset": [{"ERRCODE": "REPORT NON DISPONIBILE"}]}

    with pytest.raises(IstatParseError, match="304: REPORT NON DISPONIBILE"):
        report_rows(data, SituasReport.CODE_CHANGES)


def test_empty_report() -> None:
    """Test that a report may have no row."""
    assert report_rows({"resultset": []}, SituasReport.REGIONS) == ()


def test_regions() -> None:
    """Test the regions, and the one without a code of NUTS 2."""
    regions = {
        region.code: region for region in parse_regions(rows(SituasReport.REGIONS))
    }

    assert len(regions) == 20
    assert regions["01"].name == "Piemonte"
    assert regions["01"].area is GeographicArea.NORTH_WEST
    assert regions["01"].statute is RegionStatute.ORDINARY
    assert regions["01"].nuts2 == "ITC1"
    # Two regions of NUTS 2, its autonomous provinces
    assert regions["04"].nuts2 is None
    assert regions["20"].area is GeographicArea.ISLANDS
    assert regions["20"].statute is RegionStatute.SPECIAL


def test_provinces(territory: Territory) -> None:
    """Test the provinces and the units ISTAT counts as provinces."""
    provinces = territory.provinces()
    types = {province.type for province in provinces}
    turin = territory.province("201")

    assert len(provinces) == 110
    assert types == set(ProvinceType)
    assert turin.name == "Torino"
    assert turin.type is ProvinceType.METROPOLITAN_CITY
    assert turin.car_code == "TO"
    assert turin.historical_code == "001"
    assert turin.nuts3 == "ITC11"
    assert turin.region.name == "Piemonte"
    # Created in 2025, not yet in NUTS 2024
    assert territory.province("Gallura Nord-Est Sardegna").nuts3 is None


def test_municipalities(territory: Territory) -> None:
    """Test a municipality and its names in two languages."""
    fassa = territory.municipality("022250")

    assert fassa.name == "San Giovanni di Fassa-Sèn Jan"
    assert fassa.italian_name == "San Giovanni di Fassa"
    assert fassa.other_name == "Sèn Jan"
    assert fassa.cadastral_code == "M390"
    assert fassa.province.name == "Trento"
    assert territory.municipality("001272").other_name is None


def test_former_names(territory: Territory) -> None:
    """Test the former names of the municipalities of today.

    Through the changes of codes when their code is gone, never those still
    their names, nor those of municipalities gone before 1991.
    """
    former = {(item.name, item.municipality.name) for item in territory.former_names()}

    assert ("Leyni", "Leini") in former
    # Merged in Valchiusa in 2019: through the changes of codes
    assert ("Vico", "Valchiusa") in former
    assert ("Vico Canavese", "Valchiusa") in former
    assert ("Alice Superiore", "Val di Chy") in former
    # Gone before 1991
    assert not any(name == "Abbadia" for name, _municipality in former)
    # Still the name of Torino
    assert ("Torino", "Torino") not in former
    assert [item.name for item in territory.former_names()][:3] == [
        "Alà",
        "Alice Superiore",
        "Calliano",
    ]


def test_former_name_of_an_unknown_code() -> None:
    """Test that a change to a code that is not of today is left out."""
    changes = [
        {"PRO_COM_T": "999001", "COMUNE": "Nowhere", "PRO_COM_T_DT_FI": "999002"}
    ]

    assert parse_former_names([], changes, {}) == ()


def _region_row(**changes: object) -> dict[str, Any]:
    """Return the row of Piemonte in report 68, with some columns changed."""
    row = dict(rows(SituasReport.REGIONS)[0])
    row.update(changes)
    return row


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"DEN_REG": ""}, "DEN_REG is not a text"),
        ({"COD_REG": 1}, "COD_REG is not a text"),
        ({"COD_RIP": True}, "COD_RIP is not a number"),
        ({"COD_RIP": "one"}, "COD_RIP is not a number"),
        ({"COD_RIP": None}, "COD_RIP is not a number"),
        ({"COD_RIP": 9}, "COD_RIP has an unknown code: 9"),
        ({"COD_NUTS2_2024": 7}, "COD_NUTS2_2024 is not a text"),
    ],
)
def test_invalid_columns(changes: dict[str, Any], message: str) -> None:
    """Test that a column of an unexpected type or value is an error."""
    with pytest.raises(IstatParseError, match=message):
        parse_regions([_region_row(**changes)])


def test_unknown_region_and_province() -> None:
    """Test that a row naming a region or province of no row is an error."""
    with pytest.raises(IstatParseError, match="unknown region: 01"):
        parse_provinces(rows(SituasReport.PROVINCES), {})
    with pytest.raises(IstatParseError, match="unknown province: 201"):
        parse_municipalities(rows(SituasReport.MUNICIPALITIES), {})

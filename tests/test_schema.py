"""Tests of the optional strict DTOs of the SITUAS reports."""

from __future__ import annotations

import importlib
import json
import sys

import pytest

from aioistat import IstatParseError, SituasReport
from aioistat.schema import (
    CodeChangesReport,
    FormerNamesReport,
    MunicipalitiesReport,
    ProvincesReport,
    RegionsReport,
    decode_report,
)

from . import report_body


def test_regions() -> None:
    """Test the DTO of the real report of the regions."""
    report = decode_report(SituasReport.REGIONS, report_body(SituasReport.REGIONS))

    assert isinstance(report, RegionsReport)
    assert len(report.rows) == 20
    piemonte = report.rows[0]
    assert (piemonte.code, piemonte.name, piemonte.statute_code, piemonte.nuts2) == (
        "01",
        "Piemonte",
        "1",
        "ITC1",
    )
    # SITUAS leaves the column out for Trentino-Alto Adige/Südtirol
    assert [row.name for row in report.rows if row.nuts2 is None] == [
        "Trentino-Alto Adige/Südtirol"
    ]


def test_provinces() -> None:
    """Test the DTO of the real report of the provinces."""
    report = decode_report(SituasReport.PROVINCES, report_body(SituasReport.PROVINCES))

    assert isinstance(report, ProvincesReport)
    assert len(report.rows) == 110
    torino = next(row for row in report.rows if row.code == "201")
    assert (torino.name, torino.type_code, torino.car_code) == ("Torino", 3, "TO")
    assert sum(row.nuts3 is None for row in report.rows) == 5


def test_municipalities() -> None:
    """Test the DTO of the report of the municipalities."""
    report = decode_report(
        SituasReport.MUNICIPALITIES, report_body(SituasReport.MUNICIPALITIES)
    )

    assert isinstance(report, MunicipalitiesReport)
    leini = next(row for row in report.rows if row.code == "001130")
    assert (leini.name, leini.number, leini.cadastral_code, leini.other_name) == (
        "Leini",
        1130,
        "E518",
        None,
    )
    assert any(row.other_name for row in report.rows)


def test_former_names() -> None:
    """Test the DTO of the report of the former names."""
    report = decode_report(
        SituasReport.FORMER_NAMES, report_body(SituasReport.FORMER_NAMES)
    )

    assert isinstance(report, FormerNamesReport)
    leyni = next(row for row in report.rows if row.name == "Leyni")
    assert (leyni.current_name, leyni.current_code) == ("Leini", "001130")


def test_code_changes() -> None:
    """Test the DTO of the report of the changes of codes."""
    report = decode_report(
        SituasReport.CODE_CHANGES, report_body(SituasReport.CODE_CHANGES)
    )

    assert isinstance(report, CodeChangesReport)
    torino = next(row for row in report.rows if row.code == "001272")
    assert (torino.valid, torino.final_code, torino.final_region_name) == (
        1,
        "001272",
        "Piemonte",
    )


def test_new_columns_are_ignored() -> None:
    """Test that columns added by SITUAS do not break the DTOs."""
    data = json.loads(report_body(SituasReport.REGIONS))
    data["resultset"][0]["NUOVA_COLONNA"] = 1

    assert decode_report(SituasReport.REGIONS, json.dumps(data)).rows


def test_renamed_column() -> None:
    """Test that a renamed column is reported with its location."""
    data = json.loads(report_body(SituasReport.MUNICIPALITIES))
    row = data["resultset"][1]
    row["NOME_COMUNE"] = row.pop("COMUNE")

    with pytest.raises(
        IstatParseError,
        match=r"report 61 .* missing required field `COMUNE` - at `\$.resultset\[1\]`",
    ):
        decode_report(SituasReport.MUNICIPALITIES, json.dumps(data))


def test_unexpected_type() -> None:
    """Test that a value of another type is reported."""
    data = json.loads(report_body(SituasReport.PROVINCES))
    data["resultset"][0]["TIPO_UTS"] = "1"

    with pytest.raises(IstatParseError, match="Expected `int`, got `str`"):
        decode_report(SituasReport.PROVINCES, json.dumps(data))


def test_error_row() -> None:
    """Test the only row SITUAS answers when it has no report."""
    data = {"resultset": [{"ERRCODE": "REPORT NON DISPONIBILE"}]}

    with pytest.raises(IstatParseError, match="missing required field"):
        decode_report(SituasReport.CODE_CHANGES, json.dumps(data))


def test_invalid_json() -> None:
    """Test that invalid JSON raises a parse error."""
    with pytest.raises(IstatParseError, match="Invalid JSON from SITUAS report 68"):
        decode_report(SituasReport.REGIONS, b"{not json")


def test_msgspec_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test the hint given when the optional dependency is missing."""
    monkeypatch.setitem(sys.modules, "msgspec", None)
    monkeypatch.delitem(sys.modules, "aioistat.schema", raising=False)

    with pytest.raises(ImportError, match=r"pip install \"aioistat\[schema\]\""):
        importlib.import_module("aioistat.schema")

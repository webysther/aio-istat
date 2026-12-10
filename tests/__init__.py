"""Tests of aioistat."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import TYPE_CHECKING, Final

from aioistat.situas import SituasReport, parse_territory, report_rows

if TYPE_CHECKING:
    from aioistat import Territory
    from aioistat.situas import Row

FIXTURES: Final = Path(__file__).parent / "fixtures"

DAY: Final = dt.date(2026, 12, 10)
"""The day of the fixtures: the reports of SITUAS on 10 December 2026."""

REPORT_FILES: Final = {
    SituasReport.MUNICIPALITIES: "situas_61_excerpt.json",
    SituasReport.PROVINCES: "real/situas_64_20261210.json",
    SituasReport.REGIONS: "real/situas_68_20261210.json",
    SituasReport.FORMER_NAMES: "situas_130_excerpt.json",
    SituasReport.CODE_CHANGES: "situas_304_excerpt.json",
}
"""The fixture of each report: the reports of the regions and provinces
whole, as SITUAS answered; excerpts of the others, with real rows."""


def report_body(report: SituasReport) -> bytes:
    """Return the fixture of a report, as SITUAS answers it."""
    return (FIXTURES / REPORT_FILES[report]).read_bytes()


def rows(report: SituasReport) -> tuple[Row, ...]:
    """Return the rows of the fixture of a report."""
    return report_rows(json.loads(report_body(report)), report)


def fixture_territory() -> Territory:
    """Return the territory of the fixtures."""
    return parse_territory(
        regions=rows(SituasReport.REGIONS),
        provinces=rows(SituasReport.PROVINCES),
        municipalities=rows(SituasReport.MUNICIPALITIES),
        former_names=rows(SituasReport.FORMER_NAMES),
        code_changes=rows(SituasReport.CODE_CHANGES),
        valid_on=DAY,
    )


BOUNDARIES_EXCERPT: Final = FIXTURES / "boundaries_2026_excerpt.zip"
"""An excerpt of the boundaries of 2026, as ISTAT publishes them: the real
records of Valle d'Aosta, and of the provinces of Aosta, Trieste and Lucca,
in the layers of the regions and provinces (scripts outside the repository
wrote it from ``Limiti01012026_g.zip``)."""

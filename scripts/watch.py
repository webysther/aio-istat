"""Watch SITUAS and ISTAT for what aioistat does not expect, or has not bundled.

    pip install --editable ".[schema]"
    python scripts/watch.py [--issues]

Reads the five reports of SITUAS of today, and the boundaries of the years
after the bundled ones, and reports:

- a report cannot be downloaded, or its format changed: the strict DTOs of
  ``aioistat.schema`` reject it;
- aioistat cannot read the territory of today, or the boundaries of a year;
- the territory of today is not the bundled one: the regions, provinces,
  municipalities and former names that changed, for a release to bundle;
- the boundaries of a year after the bundled ones are published, for a
  release to bundle.

Each problem is printed. With ``--issues`` each one opens a GitHub issue
labeled "watch", unless an open issue has its title: the title says what is
wrong, the body what changed. The titles name the bundled day or year, so the
same change opens one issue until a release bundles it. ``gh`` opens them,
with the token in ``GH_TOKEN``. The workflow ``.github/workflows/watch.yml``
runs it once a day.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import datetime as dt
import json
import os
import subprocess
import sys
import traceback
from dataclasses import dataclass
from http import HTTPStatus
from typing import TYPE_CHECKING, Final, Protocol

import aiohttp

from aioistat import (
    Boundaries,
    IstatParseError,
    Province,
    Region,
    SituasReport,
    Territory,
)
from aioistat.boundaries import boundaries_url, parse_boundaries
from aioistat.const import ROME_TZ
from aioistat.schema import decode_report
from aioistat.situas import parse_territory, report_rows, report_url

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from _typeshed import DataclassInstance

    from aioistat.situas import Row

    class Coded(DataclassInstance, Protocol):
        """A region, province or municipality: a dataclass with an ISTAT code."""

        @property
        def code(self) -> str:
            """Return the ISTAT code."""


LABEL: Final = "watch"
"""The label of the issues the watch opens, and of those it looks for."""

TRIES: Final = 3
"""Downloads of a file before it is reported, waiting RETRY_SECONDS between."""
RETRY_SECONDS: Final = 30.0
REQUEST_SECONDS: Final = 120.0
"""Time to download a file: the largest, the boundaries of a year, is about
11 MB."""
REQUEST_INTERVAL: Final = 1.0
"""Pause between two requests, as the client of aioistat makes."""

LISTED_CHANGES: Final = 30
"""Changes listed in an issue; the rest are counted. The body of an issue
holds at most 65,536 characters."""


@dataclass(frozen=True, slots=True)
class Problem:
    """Something aioistat does not expect, or has not bundled: an issue to open."""

    title: str
    """What is wrong, the same each time it is found: the title of its issue."""
    details: str
    """What was found, and where."""


def problem_of(title: str, *lines: str) -> Problem:
    """Return a problem, its details one per line."""
    return Problem(title, "\n".join(lines))


def failure(err: BaseException) -> str:
    """Return an error as a block of the body of an issue."""
    return f"```\n{type(err).__name__}: {err}\n```"


async def download(session: aiohttp.ClientSession, url: str) -> bytes | None:
    """Return a file, trying again after a failure; None if it does not exist.

    The last failure is raised.
    """
    for attempt in range(1, TRIES + 1):
        await asyncio.sleep(REQUEST_INTERVAL)
        try:
            async with session.get(
                url, timeout=aiohttp.ClientTimeout(total=REQUEST_SECONDS)
            ) as response:
                if response.status == HTTPStatus.NOT_FOUND:
                    return None
                response.raise_for_status()
                return await response.read()
        except (aiohttp.ClientError, TimeoutError):
            if attempt == TRIES:
                raise
            await asyncio.sleep(RETRY_SECONDS)
    raise AssertionError  # pragma: no cover - the loop returns or raises


async def read_report(
    session: aiohttp.ClientSession,
    report: SituasReport,
    today: dt.date,
    problems: list[Problem],
) -> tuple[Row, ...] | None:
    """Return the rows of a report of today, adding its problems."""
    url = report_url(report, on=today)
    name = f"SITUAS report {report.value} ({report.name.lower()})"
    try:
        body = await download(session, url)
    except (aiohttp.ClientError, TimeoutError) as err:
        problems.append(problem_of(f"{name} cannot be downloaded", url, failure(err)))
        return None
    if body is None:
        problems.append(problem_of(f"{name} is not found", url))
        return None
    try:
        decode_report(report, body)
    except IstatParseError as err:
        problems.append(problem_of(f"{name} changed its format", url, failure(err)))
    try:
        return report_rows(json.loads(body), report)
    except (ValueError, IstatParseError) as err:
        problems.append(problem_of(f"aioistat cannot read {name}", url, failure(err)))
        return None


async def watch_territory(
    session: aiohttp.ClientSession, today: dt.date, problems: list[Problem]
) -> None:
    """Read the territory of today, and compare it with the bundled one."""
    rows: dict[SituasReport, tuple[Row, ...]] = {}
    for report in SituasReport:
        report_rows_of_today = await read_report(session, report, today, problems)
        if report_rows_of_today is not None:
            rows[report] = report_rows_of_today
    if len(rows) < len(SituasReport):
        return
    try:
        territory = parse_territory(
            regions=rows[SituasReport.REGIONS],
            provinces=rows[SituasReport.PROVINCES],
            municipalities=rows[SituasReport.MUNICIPALITIES],
            former_names=rows[SituasReport.FORMER_NAMES],
            code_changes=rows[SituasReport.CODE_CHANGES],
            valid_on=today,
        )
    except IstatParseError as err:
        problems.append(
            problem_of(
                "aioistat cannot read the territory of SITUAS",
                f"The territory of {today}.",
                failure(err),
            )
        )
        return
    bundled = Territory.bundled()
    if found := changes(bundled, territory):
        problems.append(
            problem_of(
                f"The territory changed since the bundled one of {bundled.valid_on}",
                f"SITUAS on {today}, against the table of aioistat:",
                "",
                listed(found),
                "",
                "A release bundles the territory of its day"
                " (`scripts/build_data.py territory`).",
            )
        )


def changes(old: Territory, new: Territory) -> list[str]:
    """Return what changed from a territory to another, one line each."""
    found = [
        *changed("Region", by_code(old.regions()), by_code(new.regions())),
        *changed("Province", by_code(old.provinces()), by_code(new.provinces())),
        *changed(
            "Municipality",
            by_code(old.municipalities()),
            by_code(new.municipalities()),
        ),
    ]
    old_names = {(item.name, item.municipality.code) for item in old.former_names()}
    new_names = {(item.name, item.municipality.code) for item in new.former_names()}
    found += [
        f"- New former name {name!r} of {code}"
        for name, code in sorted(new_names - old_names)
    ]
    found += [
        f"- Former name {name!r} of {code} is gone"
        for name, code in sorted(old_names - new_names)
    ]
    return found


def by_code(items: Iterable[Coded]) -> dict[str, Coded]:
    """Return regions, provinces or municipalities by their ISTAT code."""
    return {item.code: item for item in items}


def changed(kind: str, old: Mapping[str, Coded], new: Mapping[str, Coded]) -> list[str]:
    """Return the items added, gone and changed between two sets, by code."""
    lines = [
        f"- New {kind.lower()} {code} {new[code]}"
        for code in sorted(new.keys() - old.keys())
    ]
    lines += [
        f"- {kind} {code} {old[code]} is gone"
        for code in sorted(old.keys() - new.keys())
    ]
    for code in sorted(old.keys() & new.keys()):
        differences = [
            f"{field.name} {before!r} → {after!r}"
            for field in dataclasses.fields(old[code])
            if (before := plain(getattr(old[code], field.name)))
            != (after := plain(getattr(new[code], field.name)))
        ]
        if differences:
            lines.append(f"- {kind} {code} {old[code]}: {', '.join(differences)}")
    return lines


def plain(value: object) -> object:
    """Return a value to compare: a region or province by its code."""
    if isinstance(value, (Region, Province)):
        return value.code
    return value


def listed(lines: Sequence[str]) -> str:
    """Return the first LISTED_CHANGES lines, counting the rest."""
    more = len(lines) - LISTED_CHANGES
    return "\n".join(lines[:LISTED_CHANGES]) + (
        f"\n\nAnd {more} more changes." if more > 0 else ""
    )


async def watch_boundaries(
    session: aiohttp.ClientSession, today: dt.date, problems: list[Problem]
) -> None:
    """Look for the boundaries of the years after the bundled ones."""
    bundled = Boundaries.bundled().valid_on.year
    for year in range(bundled + 1, today.year + 1):
        url = boundaries_url(year)
        try:
            archive = await download(session, url)
        except (aiohttp.ClientError, TimeoutError) as err:
            problems.append(
                problem_of(
                    f"The boundaries of {year} cannot be downloaded", url, failure(err)
                )
            )
            continue
        if archive is None:
            continue
        try:
            boundaries = parse_boundaries(archive, year=year)
        except IstatParseError as err:
            problems.append(
                problem_of(
                    f"aioistat cannot read the boundaries of {year}", url, failure(err)
                )
            )
            continue
        problems.append(
            problem_of(
                f"The boundaries of {year} are published",
                url,
                "",
                f"{len(boundaries.regions)} regions and {len(boundaries.provinces)}"
                f" provinces, against the bundled ones of {bundled}. A release"
                " bundles the latest boundaries (`scripts/build_data.py boundaries`).",
            )
        )


async def watch() -> list[Problem]:
    """Return what aioistat does not expect, or has not bundled."""
    today = dt.datetime.now(ROME_TZ).date()
    problems: list[Problem] = []
    async with aiohttp.ClientSession() as session:
        await watch_territory(session, today, problems)
        await watch_boundaries(session, today, problems)
    return problems


def run_details() -> str:
    """Return a link to the run of the workflow, when the watch runs in one."""
    server, repository, run = (
        os.environ.get(name)
        for name in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID")
    )
    if server and repository and run:
        return f"\n\nFound by the [watch]({server}/{repository}/actions/runs/{run})."
    return "\n\nFound by `python scripts/watch.py`."


def gh(*arguments: str) -> str:
    """Run the GitHub CLI and return what it prints."""
    return subprocess.run(  # noqa: S603 - fixed arguments, no shell
        ["gh", *arguments],  # noqa: S607 - gh from the PATH of the runner
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def open_issues(problems: Sequence[Problem]) -> None:
    """Open an issue for each problem, unless an open issue has its title."""
    gh(
        "label",
        "create",
        LABEL,
        "--force",
        "--color",
        "D93F0B",
        "--description",
        "Found by the watch of the ISTAT territory",
    )
    open_titles = {
        issue["title"]
        for issue in json.loads(
            gh(
                "issue",
                "list",
                "--label",
                LABEL,
                "--state",
                "open",
                "--limit",
                "500",
                "--json",
                "title",
            )
        )
    }
    for problem in problems:
        if problem.title in open_titles:
            print(f"Already open: {problem.title}")
            continue
        url = gh(
            "issue",
            "create",
            "--label",
            LABEL,
            "--title",
            problem.title,
            "--body",
            problem.details + run_details(),
        )
        open_titles.add(problem.title)
        print(f"Opened {url.strip()}: {problem.title}")


def main() -> None:
    """Watch SITUAS and ISTAT, and report what aioistat does not expect."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--issues", action="store_true", help="open a GitHub issue for each problem"
    )
    arguments = parser.parse_args()
    try:
        problems = asyncio.run(watch())
    except Exception as err:  # noqa: BLE001 - any failure of aioistat is a problem to report
        problems = [
            problem_of(
                f"The watch failed: {type(err).__name__}",
                "```",
                traceback.format_exc().rstrip(),
                "```",
            )
        ]
    for problem in problems:
        print(f"\n{problem.title}\n{problem.details}")
    print(f"\n{len(problems)} problems." if problems else "\nNothing unexpected.")
    if arguments.issues:
        open_issues(problems)
    elif problems:
        sys.exit(1)


if __name__ == "__main__":
    main()

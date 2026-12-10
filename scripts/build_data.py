"""Write the data bundled with aioistat: the territory and the boundaries.

Run both steps before each release (``publish.sh`` does):

    python scripts/build_data.py territory              # the territory of today
    python scripts/build_data.py territory 2027-01-01   # of another day
    python scripts/build_data.py boundaries             # the latest boundaries
    python scripts/build_data.py boundaries 2025        # of a year
    python scripts/build_data.py territory --output /tmp/territory.json.gz

The territory comes from five reports of SITUAS (about 6 MB, a second apart)
and is written to ``src/aioistat/data/territory.json.gz``. The boundaries come
from the ZIP of a year of ISTAT (about 11 MB) and are written to
``src/aioistat/data/boundaries.json.gz``; the latest are those of this year,
or of last year until ISTAT publishes them (in the first months of a year).
``--output`` writes another file instead.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import gzip
from importlib import resources
from pathlib import Path

from aioistat import IstatClient, IstatConnectionError
from aioistat.boundaries import BUNDLED_BOUNDARIES, dump_boundaries
from aioistat.const import ROME_TZ
from aioistat.table import BUNDLED_TABLE, dump_table


def _bundled(path: tuple[str, ...]) -> Path:
    """Return the path of a file bundled in the package."""
    return Path(str(resources.files("aioistat").joinpath(*path)))


def _write(path: Path, data: bytes, summary: str) -> None:
    """Write a file and print what it holds."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    print(
        f"{path}: {summary}; {len(data) / 1000:.0f} kB"
        f" ({len(gzip.decompress(data)) / 1000:.0f} kB of JSON)"
    )


async def build_territory(on: dt.date | None, output: Path | None) -> None:
    """Download the territory of a day and write it as a table."""
    async with IstatClient(online=True) as istat:
        territory = await istat.territory(on=on)
    _write(
        output or _bundled(BUNDLED_TABLE),
        dump_table(territory),
        f"the territory of {territory.valid_on},"
        f" {len(territory.regions())} regions,"
        f" {len(territory.provinces())} provinces,"
        f" {len(territory.municipalities())} municipalities,"
        f" {len(territory.former_names())} former names",
    )


async def build_boundaries(year: int | None, output: Path | None) -> None:
    """Download the boundaries of a year, the latest by default, and write them."""
    async with IstatClient(online=True) as istat:
        if year is None:
            this_year = dt.datetime.now(ROME_TZ).year
            try:
                boundaries = await istat.boundaries(year=this_year)
            except IstatConnectionError as err:
                print(f"No boundaries of {this_year} yet ({err}): the year before")
                boundaries = await istat.boundaries(year=this_year - 1)
        else:
            boundaries = await istat.boundaries(year=year)
    points = sum(
        len(ring)
        for layer in (boundaries.regions, boundaries.provinces)
        for outline in layer.values()
        for polygon in outline.polygons
        for ring in polygon
    )
    _write(
        output or _bundled(BUNDLED_BOUNDARIES),
        dump_boundaries(boundaries),
        f"the boundaries of {boundaries.valid_on},"
        f" {len(boundaries.regions)} regions, {len(boundaries.provinces)} provinces,"
        f" {points} points within {boundaries.tolerance:.0f} m",
    )


def main() -> None:
    """Read the step from the command line and build its file."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    steps = parser.add_subparsers(dest="step", required=True)
    territory = steps.add_parser("territory", help="the table of the territory")
    territory.add_argument(
        "day",
        nargs="?",
        type=dt.date.fromisoformat,
        help="the day of the territory, YYYY-MM-DD (default: today in Italy)",
    )
    boundaries = steps.add_parser("boundaries", help="the boundaries")
    boundaries.add_argument(
        "year",
        nargs="?",
        type=int,
        help="the year of the boundaries (default: the latest published)",
    )
    for step in (territory, boundaries):
        step.add_argument(
            "--output",
            type=Path,
            help="the file to write (default: the one bundled with aioistat)",
        )
    arguments = parser.parse_args()
    if arguments.step == "territory":
        asyncio.run(build_territory(arguments.day, arguments.output))
    else:
        asyncio.run(build_boundaries(arguments.year, arguments.output))


if __name__ == "__main__":
    main()

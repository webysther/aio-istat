# aioistat

Async Python client for the territory of Italy published by ISTAT (Istituto
Nazionale di Statistica): its 20 regions, 110 provinces and about 7,900
municipalities, with their codes, and the former names of the municipalities.

It answers where a municipality is (its province and region), what a region or
province holds, and which municipality a name means, even when the name is
written without its accents, in another language (`"Bozen"`), as it was before
a merger (`"Vico Canavese"`), or shared by several municipalities (`"Castro"`).
It also draws the outline of a region or province, and the extent to frame it
on a map, with or without its minor islands.

- **Offline first.** Each release bundles the table of the territory of its
  day (122 kB) and the boundaries of the regions and provinces of its year
  (190 kB): by default nothing leaves the machine.
- **Online on request.** `IstatClient(online=True)` reads the territory of any
  day from [SITUAS](https://situas.istat.it/) (Sistema Informativo
  Territoriale delle Unità Amministrative e Statistiche), the ISTAT system of
  the administrative units, and the boundaries of any year since 2022 from
  ISTAT.

It is built on `asyncio` and `aiohttp` and is fully typed.

## Installation

```bash
pip install aioistat
```

Python 3.13 or later is required.

## Usage

Every example is a complete script: copy, paste and run it. The outputs shown
are real, run on 10 December 2026 with the table of that day.

### A municipality

```python
import asyncio

from aioistat import IstatClient


async def main() -> None:
    async with IstatClient() as istat:  # offline: the table bundled with aioistat
        italy = await istat.territory()

    torino = italy.municipality("Torino")
    print(torino, torino.code, torino.cadastral_code)
    print(torino.province.name, torino.province.type, torino.region.name)
    print(italy.municipality("Bozen").names)
    print(italy.municipality("Leyni"))  # a former name
    print(italy.municipality("L219"))  # a cadastral code
    print(f"{len(italy.municipalities())} municipalities on {italy.valid_on}")


asyncio.run(main())
```

```text
Torino 001272 L219
Torino metropolitan_city Piemonte
('Bolzano/Bozen', 'Bolzano', 'Bozen')
Leini
Torino
7894 municipalities on 2026-12-10
```

A name matches whatever its case, accents, apostrophes and dashes (`"FORLI"`
is Forlì). When no municipality has it, the name is also tried without the
letters other data cannot write (`"Al dei Sardi"` for Alà dei Sardi), then
with `j` read as `i` (`"Ionadi"` for Jonadi).

### Homonyms

A few names belong to several municipalities, now or before. `region`,
`province` or `neighbours` (the names of municipalities near it) choose among
them; failing that, `AmbiguousMunicipalityError` lists them.

```python
import asyncio

from aioistat import AmbiguousMunicipalityError, IstatClient


async def main() -> None:
    async with IstatClient() as istat:
        italy = await istat.territory()

    try:
        italy.municipality("Castro")
    except AmbiguousMunicipalityError as err:
        print(err)

    print(italy.municipality("Castro", province="LE").province.name)
    print(italy.municipality("Castro", region="Lombardia").province.name)
    print(italy.municipality("Castro", neighbours=["Otranto", "Tricase"]).province.name)


asyncio.run(main())
```

```text
'Castro' names several municipalities: Castro (BG), Castro (LE), Castro dei Volsci (FR)
Lecce
Bergamo
Lecce
```

Castro dei Volsci is a candidate because it was named Castro once. With
neighbours, the candidate in the province most of them are in wins, then the
one in their region; then the one whose name it is today.

### A list of names

`resolve()` reads a list of names, such as the municipalities of an alert zone
of the Civil Protection, each name choosing among its homonyms with the
others as neighbours.

```python
import asyncio

from aioistat import IstatClient


async def main() -> None:
    async with IstatClient() as istat:
        italy = await istat.territory()

    # The names of an alert zone of the Civil Protection, as its bulletin lists them
    zone = ["Samone", "Ivrea", "Banchette", "Pavone Canavese", "Colleretto Giacosa"]
    resolution = italy.resolve(zone)
    for name, municipality in resolution.found.items():
        print(f"{name}: {municipality.code} ({municipality.province.car_code})")
    print(resolution.region, resolution.unknown, dict(resolution.ambiguous))


asyncio.run(main())
```

```text
Samone: 001235 (TO)
Ivrea: 001125 (TO)
Banchette: 001020 (TO)
Pavone Canavese: 001181 (TO)
Colleretto Giacosa: 001092 (TO)
Piemonte () {}
```

### Regions and provinces

```python
import asyncio

from aioistat import IstatClient


async def main() -> None:
    async with IstatClient() as istat:
        italy = await istat.territory()

    sardegna = italy.region("Sardegna")
    print(sardegna, sardegna.area, sardegna.statute, sardegna.nuts2)
    for province in italy.provinces(sardegna):
        print(f"  {province.code} {province.car_code} {province.name}: {province.type}")
    capitals = [item.name for item in italy.municipalities() if item.is_region_capital]
    print(len(capitals), "region capitals:", ", ".join(capitals[:5]), "...")
    historical = [item.name for item in italy.provinces() if item.is_historical]
    print("Historical:", ", ".join(historical))


asyncio.run(main())
```

```text
Sardegna islands special ITG2
  113 OT Gallura Nord-Est Sardegna: province
  114 NU Nuoro: province
  115 OR Oristano: province
  116 OG Ogliastra: province
  117 VS Medio Campidano: province
  119 SU Sulcis Iglesiente: province
  312 SS Sassari: metropolitan_city
  318 CA Cagliari: metropolitan_city
20 region capitals: Torino, Aosta, Genova, Milano, Trento ...
Historical: Udine, Gorizia, Trieste, Pordenone
```

`region()` and `province()` take a code (`"20"`, `"113"`), a name in any of its
languages (`"Valle d'Aosta"`, `"Bozen"`), or for a province its plate code
(`"OT"`). The provinces are the supra-municipal territorial units of ISTAT
(UTS): provinces, autonomous provinces, metropolitan cities, the free
consortia of Sicily and the four non-administrative units of
Friuli-Venezia Giulia (`ProvinceType`). Those four are the former provinces
of Friuli-Venezia Giulia, abolished by the region and kept by ISTAT for its
statistics: `Province.is_historical` is true for them only, useful for old
material that names them. `municipalities()` takes a region or a province.

<details>
<summary>Without asyncio, or from an executor</summary>

The territory of the bundled table is also `Territory.bundled()`. It reads a
file of the package on the first call (about 0.15 s) and returns the same
territory afterwards: from an event loop, call it in an executor, as
`IstatClient.territory()` does.

```python
from aioistat import Territory

italy = Territory.bundled()  # reads the table on the first call only
print(italy.municipality("Jonadi").province.name)
print(italy.municipality("Ionadi"))  # j read as i
print(italy.municipality("Al dei Sardi"))  # letters dropped
```

```text
Vibo Valentia
Jonadi
Alà dei Sardi
```

</details>

### Outlines and extents

The boundaries of the regions and provinces are bundled apart from the
territory, and read only when an outline or an extent is asked for. They are
the generalized boundaries ISTAT publishes each year (on 1 January),
simplified within 100 m, in longitude and latitude (WGS 84).

```python
import asyncio

from aioistat import IstatClient


async def main() -> None:
    async with IstatClient() as istat:  # offline: the files bundled with aioistat
        italy = await istat.territory()
        boundaries = await istat.boundaries()  # read in a worker thread

    sicilia = italy.region("Sicilia")
    print(f"Boundaries of {boundaries.valid_on}, within {boundaries.tolerance:.0f} m")
    print(italy.extent(sicilia, boundaries=boundaries))
    print(italy.extent(sicilia, minor_islands=False, boundaries=boundaries))
    torino = italy.outline(italy.province("TO"), boundaries=boundaries)
    print(len(torino.polygons), torino.to_geojson()["type"])
    print(italy.extent(minor_islands=False, boundaries=boundaries))


asyncio.run(main())
```

```text
Boundaries of 2026-01-01, within 100 m
Extent(west=11.92705, south=35.49363, east=15.65219, north=38.81195)
Extent(west=12.42543, south=36.64771, east=15.65219, north=38.30125)
1 MultiPolygon
Extent(west=6.62686, south=36.64771, east=18.52019, north=47.09146)
```

`minor_islands=False` leaves out the parts under 100 km²: Sicily without
Pantelleria and Lampedusa, Puglia without the Tremiti, Campania without Ischia
and Capri; Elba (223 km²) stays. Without `boundaries`, `outline()` and
`extent()` read the bundled ones on their first call (about 0.05 s): from an
event loop, read them first with `await istat.boundaries()`, as above. An
outline is a GeoJSON MultiPolygon (`to_geojson()`); each polygon is its outer
ring, then its holes, such as the Vatican City in Lazio.

### Another day, online

The bundled table is the territory of the day of the release
(`Territory.valid_on`); asking an offline client for another day raises
`IstatOfflineError`. Online, the client reads the territory of any day from
SITUAS: five reports, about 6 MB, a second apart. The boundaries of another
year, from 2022, come from the ZIP ISTAT publishes for it (about 11 MB, read
in about 2 s); the codes of the territory of a later day may differ from
theirs (Sardinia had 5 provinces in 2022, 8 since 2025).

```python
import asyncio
import datetime as dt

from aioistat import IstatClient, SituasReport


async def main() -> None:
    async with IstatClient(online=True) as istat:  # reaches SITUAS and ISTAT
        italy = await istat.territory(on=dt.date(2018, 12, 31))
        provinces = await istat.get_report(SituasReport.PROVINCES)
        boundaries = await istat.boundaries(year=2022)

    print(f"{len(italy.municipalities())} municipalities on {italy.valid_on}")
    print(italy.municipality("Vico Canavese").code)  # Valchiusa since 2019
    print(len(provinces), provinces[0]["DEN_UTS"], provinces[0]["SIGLA_AUTOMOBILISTICA"])
    print(boundaries.valid_on, len(boundaries.provinces), boundaries.province("201").extent())


asyncio.run(main())
```

```text
7954 municipalities on 2018-12-31
001297
110 Vercelli VC
2022-01-01 107 Extent(west=6.62686, south=44.71378, east=8.15185, north=45.60226)
```

Pass the `aiohttp.ClientSession` of the application as the first argument:
the client never closes a session it is given. `get_report()` returns the raw
rows of a report of SITUAS, and `aioistat.situas` parses them without I/O.

### Raw SITUAS reports

With `aioistat[schema]`, the reports of SITUAS are available as typed DTOs,
with clean names for their columns (`name` for `"DEN_REG"`). The DTOs are
strict, which is their purpose: when SITUAS changes its format they raise
`IstatParseError` saying where, e.g.
``Object missing required field `COMUNE` - at `$.resultset[1]` ``. New
columns are ignored. The rest of aioistat does not use them, and reads the
reports leniently.

```python
import asyncio
import datetime as dt

import aiohttp

from aioistat import SituasReport
from aioistat.schema import decode_report
from aioistat.situas import report_url


async def main() -> None:
    url = report_url(SituasReport.REGIONS, on=dt.date(2026, 12, 10))
    async with aiohttp.ClientSession() as session, session.get(url) as response:
        report = decode_report(SituasReport.REGIONS, await response.read())
    for row in report.rows[:4]:
        print(row.code, row.name, "|", row.statute_name, "|", row.nuts2)


asyncio.run(main())
```

```text
01 Piemonte | Regione a Statuto ordinario | ITC1
02 Valle d'Aosta/Vallée d'Aoste | Regione a Statuto speciale | ITC2
03 Lombardia | Regione a Statuto ordinario | ITC4
04 Trentino-Alto Adige/Südtirol | Regione a Statuto speciale | None
```

(Run on 10 December 2026.)

### Errors

Every error is an `IstatError`:

- `UnknownMunicipalityError` and `AmbiguousMunicipalityError` for a name, and
  `UnknownAreaError` for a region or province, or one the boundaries do not
  have (all three also `LookupError`);
- `IstatOfflineError` for what only an online client can do;
- `IstatConnectionError` and `IstatParseError` for SITUAS, or a damaged table.

## The bundled files

`aioistat/data/territory.json.gz` is the territory of the day of the release,
written from SITUAS by
[`scripts/build_data.py`](https://github.com/webysther/aio-istat/blob/main/scripts/build_data.py)
before each release: 20 regions, 110 provinces, 7,894 municipalities and
2,565 former names on 10 December 2026, 122 kB compressed (466 kB of JSON).
The same territory always gives the same bytes, so a release whose territory
did not change differs only in its day.

The former names come from two reports of SITUAS: the former names of the
municipalities (report 130) and the changes of codes since 1991 (report 304),
which lead the names of the municipalities merged since then to the
municipality of today. Names of municipalities gone before 1991 lead nowhere,
and are left out.

`aioistat/data/boundaries.json.gz` holds the boundaries of the regions and
provinces of the year of the release, written by the same script from the
generalized boundaries of ISTAT
([`Limiti01012026_g.zip`](https://www.istat.it/storage/cartografia/confini_amministrativi/generalizzati/2026/Limiti01012026_g.zip),
10.5 MB): 48,018 points, 190 kB compressed (451 kB of JSON). aioistat reads
the shapefiles itself, in pure Python: ISTAT projects them in UTM zone 32N
(metres), which aioistat converts to longitude and latitude within 0.5 mm of
PROJ, and simplifies each ring within 100 m, which changes the area of a
region or province by 0.12% at most. The file says its year, its source and
its license.

## Data source and attribution

The data is published by ISTAT on [SITUAS](https://situas.istat.it/), and the
boundaries on the page
[Confini delle unità amministrative a fini statistici](https://www.istat.it/notizia/confini-delle-unita-amministrative-a-fini-statistici-al-1-gennaio-2018-2/),
under the
[Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/)
license ([legal notes](https://www.istat.it/note-legali/)). Applications
showing the data must credit:

> ISTAT - Istituto Nazionale di Statistica, SITUAS

and for the outlines:

> ISTAT - Istituto Nazionale di Statistica, Confini delle unità amministrative a fini statistici

The texts are available as `aioistat.ATTRIBUTION` and
`aioistat.BOUNDARIES_ATTRIBUTION`. This project is not
affiliated with or endorsed by ISTAT.

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install --editable . --group dev   # pip >= 25.1
ruff format --check . && ruff check .
mypy
pytest --cov
```

The tests never reach SITUAS: a local HTTPS server answers for it.
`tests/fixtures/real` holds unmodified reports of SITUAS to guard the data
format.

The live data is watched instead: once a day, the
[watch workflow](https://github.com/webysther/aio-istat/blob/main/.github/workflows/watch.yml)
reads the territory of the day from SITUAS and looks for the boundaries of the
years after the bundled ones, and opens an issue, labeled `watch`, for what
aioistat does not expect or has not bundled: a report it cannot download or
read, a change of format (the strict DTOs of `aioistat.schema`), a territory
that is not the bundled one, with what changed, or new boundaries. To run it
by hand:

```bash
pip install --editable ".[schema]"
python scripts/watch.py   # prints the problems; --issues opens them with gh
```

To release, set `__version__` in `src/aioistat/__init__.py`, describe the
changes in a `## [X.Y.Z] - Unreleased` section of
[CHANGELOG.md](https://github.com/webysther/aio-istat/blob/main/CHANGELOG.md),
commit, then run `./publish.sh X.Y.Z` (`--dry-run` first to preview). It
builds the territory of the day and the latest boundaries again
(`python scripts/build_data.py territory` and `boundaries`), commits them
with the dated changelog, and creates the GitHub release; the release
workflow publishes to PyPI.

## Credits

aioistat is written by Webysther Sperandio, for
[aiodpc](https://github.com/webysther/aiodpc). The data is ISTAT's (see
[Data source and attribution](#data-source-and-attribution)).

## Citation

To cite aioistat, use
[`CITATION.cff`](https://github.com/webysther/aio-istat/blob/main/CITATION.cff)
("Cite this repository" on GitHub).

## License

The code is under the MIT license
([LICENSE](https://github.com/webysther/aio-istat/blob/main/LICENSE)); the
bundled data of ISTAT is under CC BY 4.0
([LICENSE-DATA](https://github.com/webysther/aio-istat/blob/main/LICENSE-DATA)).

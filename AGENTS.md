# AGENTS.md: aioistat

Guidance for AI coding agents and contributors working on this repository.
`CLAUDE.md` imports this file. The first part holds the working rules; the
second, [Evaluation](#evaluation-december-2026), is reference material: what
was measured before writing aioistat 0.1, and why it is built as it is.

aioistat is an async Python client (asyncio, aiohttp) for the territory of
Italy published by ISTAT: regions, provinces (the supra-municipal territorial
units, UTS), municipalities and the former names of the municipalities, and
the outlines of the regions and provinces. It is offline first: each release
bundles the territory of its day and the boundaries of its year, and the
client reaches SITUAS (Sistema Informativo Territoriale delle Unità
Amministrative e Statistiche), the ISTAT system of the administrative units,
or the boundaries of ISTAT, only when created with `online=True`. It is fully typed
and published to PyPI.

Names: the GitHub repository is `aio-istat`, the only place with a hyphen; the
PyPI distribution and the import are `aioistat`.

Its first user is [aiodpc](https://github.com/webysther/aiodpc), which will
use it offline to read the municipalities of the alert zones of the Civil
Protection, and the frames of its maps. Keep the offline path pure, fast,
typed and usable from an executor.

## Ground rules

- **Do not commit, amend, push, tag, publish or move branches** (`reset`,
  `branch -f`, `rebase`). Leave every change uncommitted in the working tree;
  the maintainer reviews and commits it. Read-only git commands are fine.
- Ask before anything that leaves the machine: releases, PRs, issues,
  comments.
- Reply in the language the person writes in. Code, comments, docstrings,
  docs, the changelog and commit messages are in English.
- Check instead of guessing: answer data questions by measuring the live
  SITUAS data or the boundaries with a throwaway script outside the
  repository, and write the measurement in the docstring of the constant it
  sets. Downloaded files are untrusted: keep them in their own directory and
  run Python on them with `-I`. PROJ (pyproj) and shapely are fine in such a
  script, to check aioistat against; never as dependencies.
- No curated aliases of other data in aioistat: it matches the names ISTAT
  publishes, now or before, and nothing else. The misspellings of the Civil
  Protection ("Lein" for Leinì, "Puegnago sul Garda") belong to aiodpc.

## Layout: a layered API

From the simplest to the rawest.

```text
src/aioistat/
  territory.py   Territory: the lookups, without I/O (region, province,
                 municipality, candidates, resolve, the lists); Resolution;
                 outline() and extent(), which join the boundaries by code
  client.py      IstatClient: territory() and boundaries(), offline (the
                 bundled files, in a worker thread) or online (five reports
                 of SITUAS; the ZIP of a year of ISTAT); get_report(), the
                 rows of a report, online only
  situas.py      SituasReport, report_url() and the pure parsers of the reports
  schema.py      optional strict DTOs of the reports (msgspec, the "schema"
                 extra): decode_report() rejects any change of format
  table.py       the bundled territory: dump_table(), load_table(),
                 bundled_territory() (read once, functools.cache)
  boundaries.py  Boundaries, Outline, Extent; parse_boundaries() of a ZIP of
                 ISTAT; dump_boundaries(), load_boundaries(),
                 bundled_boundaries() (read once, functools.cache)
  shapefile.py   read_polygons() (.shp) and read_dbf() (.dbf), pure Python
  projection.py  utm_to_lonlat() and lonlat_to_utm(), UTM zone 32N / WGS 84
  geometry.py    simplify() (Ramer-Douglas-Peucker), polygons() (holes to
                 their outer ring), contains(), areas
  data/          territory.json.gz and boundaries.json.gz, written by
                 scripts/build_data.py
  names.py       name_key(), dropped_key(): how names match
  models.py      frozen dataclasses and coded enums; exceptions.py; const.py
scripts/
  build_data.py  writes the bundled files: "territory" from SITUAS (the day
                 of the release), "boundaries" from ISTAT (the latest year)
  watch.py       reads SITUAS and ISTAT for what aioistat does not expect or
                 has not bundled, and opens an issue for each (watch.yml)
tests/           pytest; tests/server.py is a local HTTPS server standing in
                 for SITUAS and www.istat.it; tests/shapefiles.py writes
                 shapefiles and ZIPs of boundaries
publish.sh       releases, run by the maintainer
CITATION.cff     how to cite aioistat ("Cite this repository" on GitHub)
```

The public API is what `aioistat/__init__.py` exports in `__all__`, plus the
documented modules `situas`, `schema`, `table`, `names`, `boundaries`,
`shapefile`, `projection` and `geometry`.

## Checks

```bash
python -m venv .venv && . .venv/bin/activate
pip install --editable . --group dev   # pip >= 25.1
ruff format --check . && ruff check .  # every rule ("ALL"), see pyproject.toml
mypy                                   # strict: src, tests and scripts
pytest --cov                           # the gate is 100%, with branches
npx prettier --check .                 # the YAML of the workflows
```

The dotfiles say how each file is written: `.editorconfig` (LF, UTF-8,
indentation), `.prettierrc` (Prettier for the YAML, `printWidth` 100;
`.prettierignore` leaves out the Markdown and the JSON), `.gitattributes` (LF;
`tests/fixtures/real` byte for byte; the bundled files and the ZIP fixture
binary, the bundled files collapsed in diffs) and `.python-version` (3.14,
the newest version CI tests).

CI runs the same on Python 3.13 and 3.14 (`tests.yml`). Warnings are errors in
pytest. Once a day, `watch.yml` runs `scripts/watch.py` on the live data.

## Tests

- Never reach SITUAS or ISTAT: `tests/server.py` answers for their hosts over
  HTTPS (certificates from trustme), serving `tests/fixtures`.
- `tests/fixtures/real` holds whole, unmodified reports of SITUAS (64, the
  provinces, and 68, the regions, of 10 December 2026): never edit them. The
  other fixtures are excerpts of real reports (61, 130, 304), a few rows each,
  chosen for a case: a homonym, a former name, a merger, a split.
  `boundaries_2026_excerpt.zip` is an excerpt of the ZIP of the boundaries of
  2026: the real records of Valle d'Aosta (region) and of Aosta, Trieste and
  Lucca (provinces), with all their attributes and the real `.prj`, written
  again by `tests/shapefiles.py` (47 kB of shapes, a 37 kB ZIP). Other cases (holes,
  islands, damaged files, the layout of 2022) are built in the tests with
  `tests/shapefiles.py`.
- Never depend on the current date: pass `on=` or patch `aioistat.client._today`.
- `tests/test_table.py` checks the bundled table itself: whole, consistent,
  and the homonyms of the alert zones chosen by their neighbours.
  `tests/test_boundaries.py` checks the bundled boundaries: of every region
  and province of the bundled territory, and never read by the territory
  until an outline is asked for.
- The reference points of `tests/test_projection.py` come from PROJ
  (pyproj 3.8): aioistat is within 1 mm of them.
- The live data is watched instead (`scripts/watch.py`, once a day): an issue
  labeled `watch` is either a change of format to handle here, with a fixture
  of the new format, or a territory or boundaries that a release bundles.
  Its title names the bundled day or year, so a change opens one issue until
  a release bundles it.
- `aioistat.schema` is the strict side: its DTOs say which columns SITUAS
  always writes and of which type (measured on the five whole reports of
  10 December 2026). Change them only with a report that shows the change.

## The bundled files

Two files, from two publications of ISTAT, kept apart: the territory never
reads the boundaries unless an outline or an extent is asked for.

| File | Content | Compressed | JSON | Load |
|---|---|---|---|---|
| `data/territory.json.gz` | the territory of 2026-12-10: 20 regions, 110 provinces, 7,894 municipalities, 2,565 former names | 121,669 B | 466 kB | 0.14 s |
| `data/boundaries.json.gz` | the boundaries of 2026-01-01: 20 regions, 110 provinces, 48,018 points | 189,626 B | 451 kB | 0.05 s |

- `territory.json.gz` is the territory of one day (`Territory.valid_on`):
  gzip of compact JSON, rows in the order of `table.COLUMNS`. A change of its
  shape needs a new `table.FORMAT_VERSION`.
- `boundaries.json.gz` is the boundaries of a year (`Boundaries.valid_on`,
  1 January), with their source (the address of the ZIP), attribution,
  license and tolerance inside. Each ring is a list of integers: the degrees
  times 10⁵, the first position then the difference of each next one,
  without the closing position. A change of its shape needs a new
  `boundaries.FORMAT_VERSION`.
- Both are written with `mtime=0`: the same data gives the same bytes.
- Before each release, `./publish.sh` writes both again
  (`python scripts/build_data.py territory`, then `boundaries`) and commits
  them with the dated changelog. To check a build without touching the
  bundled file: `--output FILE`.
- Loading a file reads it from the package, once per process
  (`functools.cache`). From an event loop, call `Territory.bundled()` and
  `Boundaries.bundled()` in an executor, or use `IstatClient.territory()`
  and `IstatClient.boundaries()`.

## SITUAS data

Facts that are easy to get wrong (measured on 10 December 2026):

- Every report is `reportspooljson?pfun=<report>&pdata=DD/MM/YYYY`, and a
  period (report 304) `pdatada=`/`pdataa=`. The answer is JSON
  `{"resultset": [...]}`, one object per row, with HTTP 200 even for errors:
  an empty body for a day it cannot read, `401 Unauthorized` as text for an
  unknown report, and `[{"ERRCODE": "REPORT NON DISPONIBILE"}]` for a period
  that starts before 1 January 1991 (`CODE_CHANGES_SINCE`). A day in the
  future answers rows too.
- Codes are text and keep their zeros (`"001272"`, `"01"`); `COD_RIP` and
  `TIPO_UTS` are numbers, `TIPO_REG` is the text `"1"` or `"2"`. The parsers
  take both.
- Trentino-Alto Adige has no NUTS 2 code (its two autonomous provinces have
  them), and five UTS have no NUTS 3 code of 2024 (113 Gallura, 116 Ogliastra,
  117 Medio Campidano, 119 Sulcis Iglesiente, 312 Sassari): `nuts2` and
  `nuts3` are optional.
- `TIPO_UTS`: 83 provinces, 2 autonomous provinces, 15 metropolitan cities,
  6 free consortia, 4 non-administrative units (Friuli-Venezia Giulia).
- 124 municipalities have a name in another language (`COMUNE_A`). The
  official name joins the two with `/` (116) or `-` (8, such as
  `"San Giovanni di Fassa-Sèn Jan"`).
- Report 130 (former names) has 3,021 rows: 2,393 lead to a current code,
  73 to a code that changed since 1991 (followed through report 304), and
  555 to municipalities gone before 1991, left out. It also lists names of
  Istria. Report 304 maps an old code to several new ones for a split.
- Homonyms today: Samone, Livo, Peglio, Castro, San Teodoro. Former names add
  more (Calliano, Valverde, Castro dei Volsci was "Castro").

## Boundaries data

Facts that are easy to get wrong (measured on 10 December 2026):

- ISTAT publishes them apart from SITUAS, once a year (the limits on
  1 January, published in the first months of the year: March for 2026), on
  the page "Confini delle unità amministrative a fini statistici". aioistat
  reads the generalized ZIP (`_g`) of 2022 and later, at
  `generalizzati/{year}/Limiti0101{year}_g.zip` (`BOUNDARIES_URL`); 2002 to
  2020 are at another address, not supported yet.
- Layers: `Reg` (regions, `COD_REG`), `ProvCM` (provinces, `COD_UTS`), `Com`
  (municipalities, 12.7 MB of shapes, not read) and `RipGeo` (areas). The
  codes are numbers in the `.dbf`: zero-pad them (2 digits for regions, 3 for
  provinces) to the codes of SITUAS.
- The ZIP of 2026 and 2025 has the layers at its root; 2022 puts them in a
  folder `Limiti01012022_g/`, with `.cpg` files: find each file by the end of
  its name.
- The files are named `_WGS84` but are projected in WGS 84 / UTM zone 32N
  (metres), even for the east of Italy, in zones 33 and 34: read the `.prj`
  and convert.
- The `.dbf` files are UTF-8 (`"Agliè"`); 2025 and 2026 have no `.cpg` file
  to say so, 2022 has one.
- Shape type 5 (polygon) only. The outer rings turn clockwise, the holes
  counterclockwise, in any order; GeoJSON wants the opposite, which
  `geometry.polygons()` gives.
- Regions and provinces are drawn separately: Valle d'Aosta and its single
  province differ by a point.
- The codes are of 1 January: the territory of a later day may have more or
  other provinces (Sardinia had 5 in 2022, 8 since 2025).

## Versioning and releases

- Semantic Versioning: before 1.0 a minor version may change the API; a patch
  fixes behaviour. A release that only refreshes the bundled files is a patch.
- To prepare a release, add a `## [X.Y.Z] - Unreleased` section to
  `CHANGELOG.md` ([Keep a Changelog](https://keepachangelog.com/en/1.1.0/):
  Added, Changed, Fixed, Removed), written for the users of the library, with
  its compare link at the end of the file, and set `__version__` in
  `src/aioistat/__init__.py` to `X.Y.Z` in the same change.
- The maintainer commits and runs `./publish.sh X.Y.Z [--dry-run]`. It builds
  the territory of the day and the latest boundaries, dates the section,
  commits them together, creates the GitHub release with its notes, and the
  release workflow tests, builds, checks that the wheel bundles both files,
  and publishes to PyPI (trusted publishing, environment `pypi`).
  `./publish.sh list` shows the releases on GitHub and `./publish.sh next`
  the next patch, minor and major version, marking the one in `__version__`.

## Documentation

- The README is also the PyPI page: link the repository files with absolute
  GitHub URLs.
- Every Python example of the README is a complete script that works when
  copied and pasted. Run each one before changing it, and show its real
  output, with the day it was run.
- The data is CC BY 4.0: keep the attributions (`ATTRIBUTION`,
  `BOUNDARIES_ATTRIBUTION`) and `LICENSE-DATA` with the package
  (`license = "MIT AND CC-BY-4.0"`).

## Code style

- Readable, descriptive code over clever code: descriptive names, typed models
  and enums instead of raw dicts, small focused helpers, docstrings that say
  what and why.
- No magic numbers: a `Final` constant whose docstring says where its value
  comes from (see `CODE_CHANGES_SINCE`).
- Parsing and lookups stay pure and I/O stays in the client: no network in
  `territory`, `situas`, `table`, `names`, `boundaries`, `shapefile`,
  `projection` or `geometry`. No dependency but aiohttp: the shapefiles, the
  projection and the simplification are pure Python, checked against PROJ.
- Every coded value has a numeric `code` and `from_code()`, the code ISTAT
  publishes.
- mypy strict, ruff with every rule. A `# noqa` or `# type: ignore[code]`
  needs a reason.
- Comments explain why, not what.

## Deferred

- The boundaries of the municipalities (the `Com` layer, 12.7 MB of shapes),
  and which municipality a point is in.
- The boundaries of 2002 to 2020 (another address, not measured).
- Simplification that keeps the borders of neighbours shared: each outline is
  simplified alone, so neighbours may overlap or leave gaps of up to 100 m.
- Report 73 of SITUAS (altitude, coastal and urbanisation classes of each
  municipality) and the statistical data of SDMX.
- How often to refresh the territory: it changes a few times a year, mostly
  with mergers on 1 January. Each release bundles the territory of its day,
  and the watch opens an issue when SITUAS no longer matches it: whether
  each such issue gets a patch release is the maintainer's call.
- The online `IstatClient.boundaries()` asks for this year, which fails
  (HTTP 404) until ISTAT publishes it, while `scripts/build_data.py` falls
  back to last year. Whether the client falls back too is open.

---

## Evaluation (December 2026)

What was measured on 10 December 2026, before writing aioistat 0.1, to choose
its sources and its shape. The numbers are of that day.

### The need

aiodpc reads the alert zones of the Civil Protection, which list their
municipalities by name only: no code, province or region. It needs to know
which municipality each name is (homonyms, former names, names in German or
without accents), and in which province and region, without a network request
for each place. Other projects need the same list of the territory, with
codes, offline.

### Libraries

| Library | License | Dependencies | What it does | Fit |
|---|---|---|---|---|
| opensdmx | MIT | httpx, lxml, numpy, pandas, polars, pyarrow, plotnine, rich, ... | SDMX client for many agencies, with caching, a CLI and AI helpers | Statistical data; heavy; synchronous |
| istatapi | Apache-2.0 | fastcore, pandas, requests, matplotlib, pyopenssl | ISTAT SDMX datasets as pandas (nbdev) | Statistical data; synchronous; last commit May 2026 |
| pyistat 1.2.2 | MPL-2.0 | requests | Search and get ISTAT SDMX datasets | Statistical data; synchronous; untyped |
| pysdmx | Apache-2.0 | httpx, msgspec, parsy | Generic SDMX toolkit of the BIS | Generic SDMX; no territory model |

None of them models the territory (municipality, province, region, former
names), none is async on aiohttp, and all reach the SDMX service, not SITUAS.
The names `aioistat` and `aio-istat` were free on PyPI.

### Sources

| Source | What | Size | Verdict |
|---|---|---|---|
| SITUAS report 61 | municipalities of a day | 7,894 rows, 3.4 MB, 2.3 s | used |
| SITUAS report 64 | UTS (provinces) of a day | 110 rows, 31 kB, 0.2 s | used |
| SITUAS report 68 | regions of a day | 20 rows, 4 kB, 0.13 s | used |
| SITUAS report 130 | former names | 3,021 rows, 713 kB, 0.6 s | used |
| SITUAS report 304 | changes of codes since 1 January 1991 | 9,432 rows, 2.2 MB, 1.4 s | used |
| SITUAS report 73 | characteristics of the municipalities | 7,894 rows, 4.4 MB | deferred |
| "Elenco dei comuni italiani" (istat.it) | municipalities of today | CSV 1.1 MB, XLSX 1.2 MB | the same as report 61, today only |
| "Variazioni amministrative" (istat.it) | changes since 1991 | ZIP 227 kB (CSV, XLSX) | the same as report 304 |
| SDMX `CL_ITTER107` (IT1, 1.0) | territory code list | 12,471 codes, JSON 2.3 MB, XML 9.1 MB | dropped |
| Boundaries 2026, generalised | shapefiles of the limits | ZIP 10.5 MB | used (regions, provinces) |

SITUAS answers JSON for any day, at a stable address with no key, and was
not throttled by 12 requests 1 to 3 s apart.

### Why SDMX was dropped

- `CL_ITTER107` mixes 12,471 codes of every level (NUTS, regions, provinces,
  municipalities) in one flat list. Its 9,380 six-digit codes are the 7,894
  municipalities of today and 1,486 that no longer exist, with nothing that
  tells them apart: no validity dates, only an `ORDER` annotation and a NUTS 3
  parent (`001297` Vico Canavese, merged into Valchiusa in 2019, is listed
  like `001318` Valchiusa).
- It has no former names, no names in other languages, no cadastral or plate
  codes, and no type of province.
- Requests to the SDMX service timed out several times during the evaluation,
  and each answer is large (9.1 MB of XML for the code list).
- The statistical data of SDMX is not the need of aiodpc. An SDMX client can
  come later, on its own, if a user needs the data.

### Boundaries

- The generalised limits of 1 January 2026 are a 10.5 MB ZIP of shapefiles:
  municipalities (12.7 MB `.shp`, 7,896 records: two mergers happened during
  2026), provinces (2.0 MB), regions (1.1 MB) and geographic areas.
- The files are named `_WGS84`, but their projection is WGS 84 / UTM zone 32N
  (metres, `.prj`), not longitude and latitude: they need a reprojection.
- The `.dbf` files are UTF-8, without a `.cpg` file to say so.
- They are CC BY 4.0, as all ISTAT data ([legal notes](https://www.istat.it/note-legali/)).
- They are a yearly snapshot (1 January), unlike SITUAS, which answers any
  day, and the ZIP is 85 times the size of the bundled table.
- First deferred, then added at the maintainer's request (December 2026): the
  regions and provinces only, simplified, in their own bundled file; see the
  decisions below.
- Measured for the bundled file (regions and provinces of 2026, 193,118
  points):

  | Tolerance | Points | Compressed | Largest area change |
  |---|---|---|---|
  | none | 193,118 | 596 kB | 0 |
  | 50 m | 65,716 | 249 kB | 0.06% |
  | **100 m** | **48,018** | **190 kB** | **0.12%** (Trieste) |
  | 200 m | 32,773 | 136 kB | 0.38% |
  | 500 m | 17,748 | 79 kB | 1.30% |

  The area change is against the geodesic area (pyproj) of the unsimplified
  outline. At 100 m, 249 rings of islets disappear, the largest 0.06 km².
- The projection of aioistat is within 0.44 mm of PROJ over the 65,740
  points of the regions (6.6° to 18.5° E); reading and simplifying the ZIP
  takes about 2 s.
- The minor islands, by area (km², 2026): Elba 223, Pantelleria 84, Asinara
  52, San Pietro 51, Ischia 47, Lipari 38, Lampedusa 21, the largest of the
  Tremiti 2. The threshold, 100 km², leaves out Pantelleria and keeps Elba.

### Matching the names of the Civil Protection

The names of the two zone tables of aiodpc (`data/2026-Q3/zones`) were
resolved with the bundled table, each zone resolving its names with the
others as neighbours (`Territory.resolve()`):

| Bulletin | Zones | Names | Resolved | Unknown | Time |
|---|---|---|---|---|---|
| Criticality | 187 | 7,891 | 7,891 | none | 0.07 s |
| Vigilance | 71 | 8,048 | 8,046 | 2 | 0.09 s |

- Every criticality zone resolves to a single region.
- The homonyms are all chosen right by their neighbours: Castro (BG, LE),
  Livo (CO, TN), Peglio (CO, PU), Samone (TN, TO), San Teodoro (ME, OT);
  Calliano is Calliano (TN) in Trentino and Calliano Monferrato (AT), its
  former name, in Piedmont; Valverde is Valverde (CT) in Sicily and Colli
  Verdi (PV), into which Valverde merged in 2019, in Lombardy.
- What each rule brings: the former names (report 130 followed through
  report 304) resolve `"Salorno"`, `"Leyni"` and the merged municipalities;
  each part of a name with `/` resolves `"Bolzano"` and `"Bozen"`; the
  dropped letters resolve the vigilance spellings (`"Al dei Sardi"`); `j`
  read as `i` resolves `"Ionadi"` (Jonadi) and `"Montebello Ionico"`
  (Montebello Jonico), with no collision among the 45 names with a `j`.
- The two unknown names are misspellings of the vigilance bulletin, in no
  report of SITUAS: `"Lein"` (Leinì, written without the `ì`, Leini for
  ISTAT) and `"Puegnago sul Garda"` (Puegnago del Garda).

### Decisions

- **SITUAS only**, five reports: it is the source of the codes, answers any
  day, and has the former names and the changes of codes.
- **Offline first**: a table of 122 kB (466 kB of JSON) bundled in each
  release, loaded in about 0.15 s; the client goes online only with
  `online=True`. aiodpc needs no request to read its zones.
- **The table is gzip JSON** of rows, written with `mtime=0`: deterministic,
  readable with the standard library, and diffable once decompressed.
- **Neighbours choose the homonyms**, then the name of today: a zone lists
  municipalities that are close, and the measurement above has no miss.
- **Python 3.13 or later**, as aiodpc; MIT for the code, CC BY 4.0 for the
  data.
- **No curated aliases**: the two vigilance misspellings stay unknown here;
  aiodpc handles them (the maintainer's decision).
- **The non-administrative units stay provinces**, marked
  `Province.is_historical`: they frame their municipalities and old material
  names them (the maintainer's decision).
- **Boundaries apart**: another publication, another rhythm (yearly) and
  another size; the territory joins them by code only when asked, so that
  its users never pay for them. Pure Python (no GDAL, pyproj or shapely):
  aioistat stays a single-dependency package, and the reading, projection
  and simplification are small and checked against PROJ.
- **Simplified within 100 m**, measured above: a pixel at the zoom of a
  province, 190 kB.
- **Minor islands by area** (100 km²), measured above, with the largest part
  always kept.

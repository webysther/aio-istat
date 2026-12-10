# Changelog

All notable changes to aioistat. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/): before 1.0, a minor version may
change the API.

## [0.1.0] - Unreleased

### Added

- `Territory`: the regions, provinces and municipalities of Italy on a day,
  with the former names of the municipalities, to look up without I/O:
  `region()`, `province()`, `municipality()`, `candidates()`, `resolve()`,
  and the lists `regions()`, `provinces(region)` and
  `municipalities(region or province)`.
- Names match whatever their case, accents, apostrophes and dashes, in any
  language of the municipality (`"Bozen"`), and by a former name
  (`"Vico Canavese"` is Valchiusa); then without the letters other data
  cannot write (`"Al dei Sardi"`), then with `j` read as `i` (`"Ionadi"`).
  Homonyms are chosen by `region`, `province` or `neighbours`, or raise
  `AmbiguousMunicipalityError` with the candidates.
- The territory of the day of the release, bundled with the package (122 kB):
  `Territory.bundled()`, and `IstatClient.territory()`, offline by default.
- `IstatClient(online=True)`: the territory of any day from SITUAS, and the
  rows of its reports (`get_report()`); `aioistat.situas` parses them without
  I/O.
- `Region`, `Province` (with `ProvinceType`), `Municipality` and `FormerName`,
  frozen dataclasses; `GeographicArea`, `RegionStatute` and `ProvinceType`
  with the numeric codes of ISTAT (`code`, `from_code()`).
  `Province.is_historical` marks the former provinces of Friuli-Venezia
  Giulia, which ISTAT keeps for its statistics.
- The outlines of the regions and provinces: `Territory.outline()` and
  `Territory.extent()`, with `minor_islands=False` to frame an area without
  its islands under 100 km² (Pantelleria, Lampedusa, the Tremiti). They come
  from the generalized boundaries ISTAT publishes each year, bundled apart
  (190 kB, the boundaries of 2026) and read only when asked for, or
  downloaded for a year since 2022 with `IstatClient(online=True).boundaries()`.
  An `Outline` is a GeoJSON MultiPolygon (`to_geojson()`), in longitude and
  latitude, simplified within 100 m. `aioistat.shapefile` and
  `aioistat.projection` read the shapefiles of ISTAT in pure Python.
- `aioistat.schema`, with `pip install "aioistat[schema]"`: strict, typed
  DTOs of the five reports of SITUAS (`decode_report()`), which raise
  `IstatParseError` saying where SITUAS changed its format.

[0.1.0]: https://github.com/webysther/aio-istat/releases/tag/v0.1.0

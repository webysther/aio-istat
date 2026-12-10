"""Async client for the Italian territory of ISTAT, offline first.

It answers where a municipality is (its province and region), what a region
or province holds, and which municipality a former or misspelt name means,
from a table of the territory bundled with each release; and the outline and
extent of a region or province, from boundaries bundled apart. Online, it reads
the territory of any day from SITUAS, the ISTAT system of the administrative
units.
"""

from .boundaries import Boundaries, Extent, Outline
from .client import IstatClient
from .const import ATTRIBUTION, BOUNDARIES_ATTRIBUTION, DATA_LICENSE_URL
from .exceptions import (
    AmbiguousMunicipalityError,
    IstatConnectionError,
    IstatError,
    IstatOfflineError,
    IstatParseError,
    UnknownAreaError,
    UnknownMunicipalityError,
)
from .models import (
    FormerName,
    GeographicArea,
    Municipality,
    Province,
    ProvinceType,
    Region,
    RegionStatute,
)
from .situas import SituasReport
from .territory import Resolution, Territory

__version__ = "0.1.0"

__all__ = [
    "ATTRIBUTION",
    "BOUNDARIES_ATTRIBUTION",
    "DATA_LICENSE_URL",
    "AmbiguousMunicipalityError",
    "Boundaries",
    "Extent",
    "FormerName",
    "GeographicArea",
    "IstatClient",
    "IstatConnectionError",
    "IstatError",
    "IstatOfflineError",
    "IstatParseError",
    "Municipality",
    "Outline",
    "Province",
    "ProvinceType",
    "Region",
    "RegionStatute",
    "Resolution",
    "SituasReport",
    "Territory",
    "UnknownAreaError",
    "UnknownMunicipalityError",
]

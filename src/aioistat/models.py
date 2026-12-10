"""The administrative units of Italy: regions, provinces and municipalities."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Self

if TYPE_CHECKING:
    from collections.abc import Mapping


class CodedEnum(StrEnum):
    """A value named in English, with the numeric code ISTAT gives it."""

    @property
    def code(self) -> int:
        """Return the code of the value, as ISTAT publishes it."""
        return _CODES[type(self)][self]

    @classmethod
    def from_code(cls, code: int) -> Self | None:
        """Return the value of a code; None when no value has it."""
        return next((member for member in cls if member.code == code), None)


class GeographicArea(CodedEnum):
    """The five areas of Italy of ISTAT ("ripartizioni geografiche")."""

    NORTH_WEST = "north_west"
    """1, "Nord-ovest"."""
    NORTH_EAST = "north_east"
    """2, "Nord-est"."""
    CENTRE = "centre"
    """3, "Centro"."""
    SOUTH = "south"
    """4, "Sud"."""
    ISLANDS = "islands"
    """5, "Isole"."""


class RegionStatute(CodedEnum):
    """The statute of a region."""

    ORDINARY = "ordinary"
    """1, "Regione a Statuto ordinario"."""
    SPECIAL = "special"
    """2, "Regione a Statuto speciale"."""


class ProvinceType(CodedEnum):
    """The kind of a province, or of the unit ISTAT counts as one.

    ISTAT calls them the supra-municipal territorial units ("unità
    territoriali sovracomunali", UTS).
    """

    PROVINCE = "province"
    """1, "Provincia"."""
    AUTONOMOUS_PROVINCE = "autonomous_province"
    """2, "Provincia autonoma": Trento and Bolzano/Bozen."""
    METROPOLITAN_CITY = "metropolitan_city"
    """3, "Città metropolitana"."""
    FREE_CONSORTIUM = "free_consortium"
    """4, "Libero consorzio di comuni": the former provinces of Sicily."""
    NON_ADMINISTRATIVE_UNIT = "non_administrative_unit"
    """5, "Unità non amministrativa": the former provinces of Friuli-Venezia
    Giulia, kept by ISTAT for its statistics."""


_CODES: Final[Mapping[type[CodedEnum], Mapping[CodedEnum, int]]] = {
    GeographicArea: {
        GeographicArea.NORTH_WEST: 1,
        GeographicArea.NORTH_EAST: 2,
        GeographicArea.CENTRE: 3,
        GeographicArea.SOUTH: 4,
        GeographicArea.ISLANDS: 5,
    },
    RegionStatute: {RegionStatute.ORDINARY: 1, RegionStatute.SPECIAL: 2},
    ProvinceType: {
        ProvinceType.PROVINCE: 1,
        ProvinceType.AUTONOMOUS_PROVINCE: 2,
        ProvinceType.METROPOLITAN_CITY: 3,
        ProvinceType.FREE_CONSORTIUM: 4,
        ProvinceType.NON_ADMINISTRATIVE_UNIT: 5,
    },
}
"""The ISTAT code of each value (``COD_RIP``, ``TIPO_REG``, ``TIPO_UTS``)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Region:
    """A region of Italy."""

    code: str
    """ISTAT code, two digits: ``"01"`` (Piemonte) to ``"20"`` (Sardegna)."""
    name: str
    """Name, as ISTAT writes it: ``"Trentino-Alto Adige/Südtirol"``."""
    area: GeographicArea
    statute: RegionStatute
    nuts2: str | None
    """Code of the region in the European NUTS 2024 classification: ``"ITC1"``.

    ``None`` for Trentino-Alto Adige/Südtirol, whose two autonomous provinces
    are each a region of NUTS 2 (``"ITH1"``, ``"ITH2"``).
    """

    def __str__(self) -> str:
        """Return the name of the region."""
        return self.name


@dataclass(frozen=True, slots=True, kw_only=True)
class Province:
    """A province, or a unit ISTAT counts as one (:class:`ProvinceType`)."""

    code: str
    """ISTAT code, three digits: ``"201"`` (Torino)."""
    name: str
    """Name: ``"Torino"``."""
    type: ProvinceType
    region: Region
    car_code: str
    """Abbreviation of the province on vehicle plates ("sigla
    automobilistica"): ``"TO"``."""
    historical_code: str
    """ISTAT code of the province it continues ("codice storico"): ``"001"``
    for the metropolitan city of Torino, ``"201"``."""
    nuts3: str | None
    """Code in the NUTS 2024 classification, ``None`` for the units it does
    not have yet (four provinces of Sardinia and Sassari, created in 2025)."""

    @property
    def is_historical(self) -> bool:
        """Return whether the province no longer exists but for statistics.

        True only for the former provinces of Friuli-Venezia Giulia (Gorizia,
        Pordenone, Trieste, Udine), abolished by the region and kept by ISTAT
        as non-administrative units (:attr:`ProvinceType.NON_ADMINISTRATIVE_UNIT`)
        so that its series stay comparable. Their municipalities belong to no
        province today; the units still frame them, and old material names
        them.
        """
        return self.type is ProvinceType.NON_ADMINISTRATIVE_UNIT

    def __str__(self) -> str:
        """Return the name of the province."""
        return self.name


@dataclass(frozen=True, slots=True, kw_only=True)
class Municipality:
    """A municipality ("comune")."""

    code: str
    """ISTAT code, six digits ("PRO_COM_T"): ``"001272"`` (Torino)."""
    name: str
    """Official name, in each official language: ``"Bolzano/Bozen"``."""
    italian_name: str
    """Name in Italian: ``"Bolzano"``; the official name in Italian only."""
    other_name: str | None
    """Name in the other official language: ``"Bozen"``; ``None`` when the
    municipality has its name in Italian only."""
    province: Province
    cadastral_code: str
    """Code of the land registry ("codice catastale"), also part of the
    Italian tax code: ``"L219"``."""
    is_region_capital: bool
    """Whether it is the capital of its region."""
    is_province_capital: bool
    """Whether it is the capital of its province."""

    @property
    def region(self) -> Region:
        """Return the region of the municipality."""
        return self.province.region

    @property
    def names(self) -> tuple[str, ...]:
        """Return every name of the municipality: official, Italian, other."""
        names = (self.name, self.italian_name, self.other_name)
        return tuple(dict.fromkeys(name for name in names if name))

    def __str__(self) -> str:
        """Return the official name of the municipality."""
        return self.name


@dataclass(frozen=True, slots=True, kw_only=True)
class FormerName:
    """A former name of a municipality of today, or of one merged into it.

    ``"Calliano"`` leads to Calliano Monferrato.
    """

    name: str
    municipality: Municipality
    """The municipality of today the name leads to."""

"""The territory of Italy on a day, to look up without I/O."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from .boundaries import Boundaries
from .exceptions import (
    AmbiguousMunicipalityError,
    UnknownAreaError,
    UnknownMunicipalityError,
)
from .models import Municipality, Province, Region
from .names import dropped_key, name_key

if TYPE_CHECKING:
    import datetime as dt
    from collections.abc import Iterable, Sequence

    from .boundaries import Extent, Outline
    from .models import FormerName

MUNICIPALITY_CODE: Final = re.compile(r"\d{6}")
"""An ISTAT code of a municipality: six digits (``"001272"``)."""

CADASTRAL_CODE: Final = re.compile(r"[A-Z]\d{3}", re.IGNORECASE)
"""A cadastral code of a municipality: a letter and three digits (``"L219"``)."""

NAME_PARTS: Final = re.compile(r"\s*/\s*")
"""What separates the names of a region or province in its languages:
``"Trentino-Alto Adige/Südtirol"``, ``"Bolzano/Bozen"``."""


@dataclass(frozen=True, slots=True)
class Resolution:
    """The municipalities a list of names names, such as the list of a zone."""

    found: Mapping[str, Municipality]
    """The municipality of each name that names one."""
    unknown: tuple[str, ...]
    """The names of no municipality, now or before."""
    ambiguous: Mapping[str, tuple[Municipality, ...]]
    """The names left to several municipalities, with them."""

    @property
    def regions(self) -> tuple[Region, ...]:
        """Return the regions of the municipalities found, the most frequent first."""
        counts = Counter(item.region for item in self.found.values())
        return tuple(region for region, _count in counts.most_common())

    @property
    def region(self) -> Region | None:
        """Return the region most of the municipalities found belong to.

        ``None`` when no name was found.
        """
        return next(iter(self.regions), None)


class Territory:
    """The regions, provinces and municipalities of Italy on a day.

    Every lookup is pure and fast: build it once, with
    :meth:`bundled` or :meth:`aioistat.IstatClient.territory`, and ask it
    anything. Names match whatever their case, accents, apostrophes and
    dashes (:mod:`aioistat.names`), and the former names of the
    municipalities lead to the municipalities of today. The outlines and
    extents of the regions and provinces come from the boundaries, a
    separate file read only when one is asked for (:meth:`outline`).
    """

    def __init__(
        self,
        *,
        regions: Iterable[Region],
        provinces: Iterable[Province],
        municipalities: Iterable[Municipality],
        former_names: Iterable[FormerName],
        valid_on: dt.date,
    ) -> None:
        """Initialize the territory and its indexes."""
        self.valid_on: dt.date = valid_on
        """The day the territory is of."""
        self._regions = tuple(sorted(regions, key=lambda item: item.code))
        self._provinces = tuple(sorted(provinces, key=lambda item: item.code))
        self._municipalities = tuple(sorted(municipalities, key=lambda item: item.code))
        self._former_names = tuple(former_names)
        self._regions_by_key = _index(
            (key, region)
            for region in self._regions
            for key in (region.code, *_area_keys(region.name))
        )
        self._provinces_by_key = _index(
            (key, province)
            for province in self._provinces
            for key in (
                province.code,
                province.car_code.casefold(),
                *_area_keys(province.name),
            )
        )
        self._by_code = _index(
            (key, item)
            for item in self._municipalities
            for key in (item.code, item.cadastral_code.casefold())
        )
        self._names = _Names(
            (name, item) for item in self._municipalities for name in item.names
        )
        self._former = _Names(
            (part, former.municipality)
            for former in self._former_names
            for part in _name_parts(former.name)
        )

    @classmethod
    def bundled(cls) -> Territory:
        """Return the territory of the table bundled with aioistat.

        Reads the table, a file of the package, on the first call only: from
        an event loop, call it in an executor (``asyncio.to_thread``), or use
        :meth:`aioistat.IstatClient.territory`, which does.
        """
        # The table makes territories: importing it at the top is a cycle.
        from .table import bundled_territory  # noqa: PLC0415

        return bundled_territory()

    def regions(self) -> tuple[Region, ...]:
        """Return the regions, by code."""
        return self._regions

    def provinces(self, region: Region | None = None) -> tuple[Province, ...]:
        """Return the provinces, by code; those of a region with ``region``."""
        return tuple(
            province
            for province in self._provinces
            if region is None or province.region == region
        )

    def municipalities(
        self, area: Region | Province | None = None
    ) -> tuple[Municipality, ...]:
        """Return the municipalities, by code; those of a region or province."""
        return tuple(
            item
            for item in self._municipalities
            if area is None or area in (item.province, item.region)
        )

    def former_names(self) -> tuple[FormerName, ...]:
        """Return the former names of the municipalities of today, by name."""
        return self._former_names

    def outline(
        self, area: Region | Province, *, boundaries: Boundaries | None = None
    ) -> Outline:
        """Return the outline of a region or province.

        From the boundaries bundled with aioistat unless ``boundaries`` are
        given (:meth:`aioistat.IstatClient.boundaries`). The bundled ones are
        read on the first call only: from an event loop, read them first in
        an executor (``await client.boundaries()``) or pass them. Raises
        :class:`UnknownAreaError` for an area the boundaries do not have, such
        as a province created after their year.
        """
        boundaries = boundaries or Boundaries.bundled()
        if isinstance(area, Region):
            return boundaries.region(area.code)
        return boundaries.province(area.code)

    def extent(
        self,
        area: Region | Province | None = None,
        *,
        minor_islands: bool = True,
        boundaries: Boundaries | None = None,
    ) -> Extent:
        """Return the extent of a region or province, or of Italy without one.

        ``minor_islands=False`` leaves out the parts under
        :data:`aioistat.boundaries.MINOR_ISLAND_KM2`, such as Pantelleria and
        Lampedusa for Sicily. The boundaries are read as :meth:`outline` does.
        """
        if area is None:
            boundaries = boundaries or Boundaries.bundled()
            return boundaries.extent(minor_islands=minor_islands)
        outline = self.outline(area, boundaries=boundaries)
        return outline.extent(minor_islands=minor_islands)

    def region(self, key: str) -> Region:
        """Return a region by its code (``"01"``) or name (``"Piemonte"``).

        A name in one of the languages of the region is enough
        (``"Trentino-Alto Adige"``, ``"Valle d'Aosta"``). Raises
        :class:`UnknownAreaError`.
        """
        return _area(self._regions_by_key, key, "region")

    def province(self, key: str) -> Province:
        """Return a province by its code (``"201"``), plate code or name.

        The plate code is ``"TO"`` for Torino; a name in one of the languages
        of the province is enough (``"Bozen"``). Raises
        :class:`UnknownAreaError`.
        """
        return _area(self._provinces_by_key, key, "province")

    def candidates(self, name: str) -> tuple[Municipality, ...]:
        """Return the municipalities a name names, now or before.

        Those whose name it is come first, then those that had it.
        """
        current, former = self._matches(name)
        return tuple(dict.fromkeys((*current, *former)))

    def municipality(
        self,
        name: str,
        *,
        region: Region | str | None = None,
        province: Province | str | None = None,
        neighbours: Iterable[str] = (),
    ) -> Municipality:
        """Return the municipality of a name, code or cadastral code.

        A name a municipality had leads to it (``"Calliano"`` is Calliano
        Monferrato, too). When several municipalities have, or had, the name,
        ``region`` or ``province`` choose among them, then ``neighbours``:
        the names of municipalities near it, such as the others of its alert
        zone, choose the one in the province, then the region, most of them
        are in. Failing that, the one whose name it is now is chosen.

        Raises :class:`UnknownMunicipalityError` or
        :class:`AmbiguousMunicipalityError`, and :class:`UnknownAreaError`
        for an unknown ``region`` or ``province``.
        """
        if MUNICIPALITY_CODE.fullmatch(name) or CADASTRAL_CODE.fullmatch(name):
            found = self._by_code.get(name.casefold(), ())
            if not found:
                raise UnknownMunicipalityError(name)
            return found[0]
        return self._choose(
            name,
            region=self.region(region) if isinstance(region, str) else region,
            province=self.province(province) if isinstance(province, str) else province,
            neighbourhood=self._neighbourhood(neighbours),
        )

    def resolve(self, names: Iterable[str]) -> Resolution:
        """Return the municipalities of a list of names, as an alert zone lists them.

        Each name is chosen as :meth:`municipality` does, the other names of
        the list being its neighbours.
        """
        names = tuple(dict.fromkeys(names))
        neighbourhood = self._neighbourhood(names)
        found: dict[str, Municipality] = {}
        unknown: list[str] = []
        ambiguous: dict[str, tuple[Municipality, ...]] = {}
        for name in names:
            try:
                found[name] = self._choose(
                    name, region=None, province=None, neighbourhood=neighbourhood
                )
            except UnknownMunicipalityError:
                unknown.append(name)
            except AmbiguousMunicipalityError as err:
                ambiguous[name] = err.candidates
        return Resolution(found=found, unknown=tuple(unknown), ambiguous=ambiguous)

    def _neighbourhood(self, names: Iterable[str]) -> _Neighbourhood:
        """Return where the names that name a single municipality are.

        A name counts when a single municipality has it now or, when none
        has, when a single one had it: ``"Torino"`` is Torino, although Torino
        di Sangro was once named so.
        """
        found = []
        for name in names:
            current, former = self._matches(name)
            named = current or former
            if len(named) == 1:
                found.append(named[0])
        return _Neighbourhood.of(found)

    def _matches(
        self, name: str
    ) -> tuple[tuple[Municipality, ...], tuple[Municipality, ...]]:
        """Return the municipalities with the name now, and those that had it.

        The name is matched whole, then with letters dropped, then with ``j``
        read as ``i`` (:class:`_Names`), until a municipality has it.
        """
        key = name_key(name)
        for tier in _Names.TIERS:
            current, former = self._names.find(key, tier), self._former.find(key, tier)
            if current or former:
                return current, former
        return (), ()

    def _choose(
        self,
        name: str,
        *,
        region: Region | None,
        province: Province | None,
        neighbourhood: _Neighbourhood,
    ) -> Municipality:
        """Return the one municipality a name names, with what may choose it."""
        current, former = self._matches(name)
        candidates = tuple(
            item
            for item in dict.fromkeys((*current, *former))
            if region in (None, item.region) and province in (None, item.province)
        )
        if not candidates:
            raise UnknownMunicipalityError(name)
        if len(candidates) == 1:
            return candidates[0]
        chosen = neighbourhood.choose(candidates)
        if chosen is not None:
            return chosen
        named_now = [item for item in candidates if item in current]
        if len(named_now) == 1:
            return named_now[0]
        raise AmbiguousMunicipalityError(name, candidates)


class _Names:
    """The municipalities of names, matched in tiers from the strictest.

    0. The key of the name (:func:`aioistat.names.name_key`).
    1. The key of a name without its letters outside ASCII
       (:func:`aioistat.names.dropped_key`): ``"Al dei Sardi"``.
    2. The key with ``j`` read as ``i``, its old spelling in Italian names:
       ``"Ionadi"`` is Jonadi, ``"Montebello Ionico"`` Montebello Jonico.
       No two municipalities of 10 December 2026 differ only by it.
    """

    TIERS: Final = (0, 1, 2)

    def __init__(self, pairs: Iterable[tuple[str, Municipality]]) -> None:
        """Index the municipality of each name."""
        exact: list[tuple[str, Municipality]] = []
        dropped: list[tuple[str, Municipality]] = []
        with_i: list[tuple[str, Municipality]] = []
        for name, item in pairs:
            key = name_key(name)
            exact.append((key, item))
            # A name in ASCII has no letter to drop, nor a key without j
            if not name.isascii():
                dropped.append((dropped_key(name), item))
            if "j" in key:
                with_i.append((_with_i(key), item))
        self._exact = _index(exact)
        self._dropped = _index(dropped)
        self._with_i = _index(with_i)

    def find(self, key: str, tier: int) -> tuple[Municipality, ...]:
        """Return the municipalities of a key in a tier."""
        if tier == 0:
            return self._exact.get(key, ())
        if tier == 1:
            return self._dropped.get(key, ())
        # Either spelling may be the one of ISTAT
        found = (
            *self._exact.get(_with_i(key), ()),
            *self._with_i.get(_with_i(key), ()),
        )
        return tuple(dict.fromkeys(found))


def _with_i(key: str) -> str:
    """Return a key with ``j`` read as ``i``."""
    return key.replace("j", "i")


@dataclass(frozen=True, slots=True)
class _Neighbourhood:
    """Where the neighbours of a municipality are: their provinces and regions."""

    provinces: Counter[Province]
    regions: Counter[Region]

    @classmethod
    def of(cls, neighbours: Iterable[Municipality]) -> _Neighbourhood:
        """Return where some municipalities are."""
        found = tuple(neighbours)
        return cls(
            provinces=Counter(item.province for item in found),
            regions=Counter(item.region for item in found),
        )

    def choose(self, candidates: Sequence[Municipality]) -> Municipality | None:
        """Return the candidate whose province, then region, has most neighbours.

        ``None`` when none has more than the others.
        """
        for scored in (
            [(self.provinces[item.province], item) for item in candidates],
            [(self.regions[item.region], item) for item in candidates],
        ):
            scores = sorted(scored, key=_first)
            best, chosen = scores[-1]
            if best and scores[-2][0] < best:
                return chosen
        return None


def _first(pair: tuple[int, Municipality]) -> int:
    """Return the score of a scored candidate."""
    return pair[0]


def _index[T](pairs: Iterable[tuple[str, T]]) -> Mapping[str, tuple[T, ...]]:
    """Return the values of each key, without repeating one."""
    index: dict[str, dict[T, None]] = {}
    for key, value in pairs:
        index.setdefault(key, {})[value] = None
    return {key: tuple(values) for key, values in index.items()}


def _name_parts(name: str) -> tuple[str, ...]:
    """Return a name whole and in each of its languages: ``"Salorno/Salurn"``."""
    return tuple(dict.fromkeys((name, *NAME_PARTS.split(name))))


def _area_keys(name: str) -> tuple[str, ...]:
    """Return the keys of the name of an area, whole and in each language."""
    return tuple(dict.fromkeys(name_key(part) for part in _name_parts(name)))


def _area[T](index: Mapping[str, tuple[T, ...]], key: str, what: str) -> T:
    """Return the area of a code or name."""
    found = index.get(key.strip()) or index.get(name_key(key), ())
    if not found:
        msg = f"No {what} has the code or name {key!r}"
        raise UnknownAreaError(msg)
    return found[0]

"""Exceptions raised by aioistat."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import Municipality


class IstatError(Exception):
    """Base class of the aioistat errors."""


class IstatConnectionError(IstatError):
    """SITUAS could not be reached: network error, HTTP error status or timeout."""


class IstatParseError(IstatError):
    """SITUAS or the bundled table gave data of an unexpected shape."""


class IstatOfflineError(IstatError):
    """The client is offline and the answer needs SITUAS.

    Create the client with ``online=True`` to reach SITUAS.
    """


class UnknownAreaError(IstatError, LookupError):
    """No region or province has the given code or name."""


class UnknownMunicipalityError(IstatError, LookupError):
    """No municipality has, or had, the given name or code."""

    def __init__(self, name: str) -> None:
        """Initialize the error with the name looked up."""
        super().__init__(f"No municipality is named {name!r}")
        self.name = name


class AmbiguousMunicipalityError(IstatError, LookupError):
    """Several municipalities have, or had, the given name.

    Give a region, a province or the names of neighbouring municipalities to
    choose among ``candidates``.
    """

    def __init__(self, name: str, candidates: tuple[Municipality, ...]) -> None:
        """Initialize the error with the name and the municipalities it names."""
        listed = ", ".join(
            f"{item.name} ({item.province.car_code})" for item in candidates
        )
        super().__init__(f"{name!r} names several municipalities: {listed}")
        self.name = name
        self.candidates = candidates

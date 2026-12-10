"""The names of the municipalities, as written by people and by other data.

A name matches whatever its case, accents, apostrophes and dashes:
``"Sant'Angelo"``, ``"SANT ANGELO"``, and the same name with the typographic
apostrophe (U+2019), are the same key.
Some data drops the letters it cannot write instead of their accents, as the
weather vigilance bulletin of the Civil Protection, which writes
``"Al dei Sardi"`` for Alà dei Sardi; :func:`dropped_key` matches those.
"""

from __future__ import annotations

import unicodedata
from typing import Final

SEPARATORS: Final = frozenset("'’‘`´-‐‑‒–—/.,")  # noqa: RUF001 - the apostrophes and dashes people write
"""Characters read as a space: apostrophes, dashes, slashes, dots and commas.
``"Castegnero-Nanto"`` is ``"Castegnero Nanto"``."""


_AS_SPACES: Final = str.maketrans(dict.fromkeys(SEPARATORS, " "))


def name_key(name: str) -> str:
    """Return the key of a name: without accents and separators, folded.

    ``"Alà dei Sardi"`` is ``"ala dei sardi"``; ``"Weinstraße"`` is
    ``"weinstrasse"``, as German writes it without the sharp s.
    """
    if not name.isascii():
        decomposed = unicodedata.normalize("NFKD", name)
        name = "".join(
            character
            for character in decomposed
            if not unicodedata.combining(character)
        )
    return " ".join(name.translate(_AS_SPACES).casefold().split())


def dropped_key(name: str) -> str:
    """Return the key of a name written without its letters outside ASCII.

    ``"Alà dei Sardi"`` is ``"al dei sardi"``, the key of ``"Al dei Sardi"``.
    The separators outside ASCII, such as the typographic apostrophe, still
    part words. For a name in ASCII, it is its :func:`name_key`.
    """
    return name_key(
        "".join(
            character
            for character in name
            if character.isascii() or character in SEPARATORS
        )
    )

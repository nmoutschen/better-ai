"""The width of a character that does not come from a font's table: the drawings of every skill count it the same way."""

from __future__ import annotations

import functools
import unicodedata


@functools.lru_cache(maxsize=4096)
def own_width(char: str) -> float | None:
    """The width of `char` in ems where it does not depend on the font: 1 for a full-width character (Chinese, Japanese,
    Korean, emoji), 0 for one that adds nothing to the text before it (a combining mark, a joiner). None for any other:
    its width is the font's."""
    if char < "\u0300":
        return None
    if unicodedata.category(char) in ("Mn", "Me", "Cf"):
        return 0.0
    if unicodedata.east_asian_width(char) in ("W", "F") or "\U0001f000" <= char <= "\U0001faff":
        return 1.0
    return None

"""What the structure kinds (tree, structure, decision, timeline) share for labels that must fit.

A label that cannot wrap has a widest measured width. `too_wide` refuses a longer one saying how much shorter it must
be; `fit_text` builds a label of up to `n` characters that mixes ordinary words with runs of wide letters and still fits.
"""

from __future__ import annotations

import math
import random

from ..problem import Problem
from ..scene import text_width

WORDS = ("reader", "needs", "exact", "values", "Results", "Method", "the", "question", "events", "Component")


def too_wide(path: str, text: str, size: float, weight: int, cap: float) -> Problem | None:
    """A problem when `text` at this size is wider than `cap` units."""
    w = text_width(text, size, weight)
    if w <= cap:
        return None
    per = w / max(len(text), 1)
    cut = math.ceil((w - cap) / per)
    return Problem(
        path,
        f"{text!r} is {w:.0f} units wide, {w - cap:.0f} more than fits ({cap:.0f})",
        f"shorten it by about {cut} characters, or use narrower letters",
    )


def fit_text(rng: random.Random, n: int, size: float, weight: int, cap: float) -> str:
    """Up to `n` characters of ordinary words with a run of W and M in them, trimmed to fit `cap` units."""
    parts = []
    while sum(len(p) + 1 for p in parts) < n:
        parts.append(rng.choice(WORDS))
        if rng.random() < 0.35:
            parts.append("".join(rng.choice("WM") for _ in range(rng.randint(2, 6))))
    s = " ".join(parts)[:n].strip()
    while s and text_width(s, size, weight) > cap:
        s = s[:-1].rstrip()
    return s or "W"

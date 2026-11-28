"""The random text and data of the kinds' samples, shared by every kind: words, the longest and widest labels, labels
that differ, texts that fit a width, and the loops that settle on data the kind's check accepts.

Samples reach every limit (lesson L3): the longest labels, in the widest letters the font draws (W and M), as well as
ordinary words. The banks differ by kind family only so that each family's samples keep their own look; the rules are
one.
"""

from __future__ import annotations

import random

from ..scene import text_width

# The table-like kinds (matrix, sets, adjacency, table, figure).
BANK = (
    "run model case judge page record source check cost time budget review trial option flow agent "
    "unreadable internationalisation configuration reproducibility dependency"
).split()
WIDE = ["WWWWWWWWWW", "MMMMMMMM", "WMWMWMWM", "WWW", "MWWWMW"]


def words(
    rng: random.Random, low: int, high: int, cap: int, wide: bool | None = None, bank=BANK, wide_bank=WIDE
) -> str:
    """Random words, `low` to `high` of them, at most `cap` characters, never empty. About one text in four is made of
    wide letters (W and M), the widest the font draws; `wide` forces it or forbids it."""
    if wide is None:
        wide = rng.random() < 0.25
    out = " ".join(rng.choice(wide_bank if wide else bank) for _ in range(rng.randint(low, high)))
    return (out[:cap].rstrip() or "a")[:cap]


def plain(rng: random.Random, cap: int, bank=BANK) -> str:
    """Ordinary words filling exactly `cap` characters."""
    out = ""
    while len(out) < cap:
        out += rng.choice(bank) + " "
    return out[:cap].rstrip().ljust(cap, "e")


def longest(rng: random.Random, cap: int, ordinary: float = 0.0, bank=BANK, wide_bank=WIDE) -> str:
    """A text of exactly `cap` characters: ordinary words (a share `ordinary` of the time), else wide letters, as one
    word or as words of different lengths."""
    if ordinary and rng.random() < ordinary:
        return plain(rng, cap, bank)
    if rng.random() < 0.5:
        return ("WM" * cap)[:cap]
    out = ""
    while len(out) < cap:
        out += rng.choice(wide_bank) + " "
    out = out[:cap]
    return out[:-1] + "W" if out.endswith(" ") else out


def unique(rng: random.Random, n: int, cap: int, full: bool = False) -> list[str]:
    """`n` different labels of varied length, each at most `cap` characters; `full` makes each as long as allowed."""
    out: list[str] = []
    while len(out) < n:
        suffix = f" {len(out) + 1}"
        if full:
            w = longest(rng, cap - len(suffix)) + suffix
        else:
            w = words(rng, 1, 5 if rng.random() < 0.7 else 8, rng.choice([8, 14, 24, cap]))
            w = w[: cap - len(suffix)].rstrip() + suffix
        if w not in out:
            out.append(w)
    return out


FILLER = "Weekly active users digest of the enterprise onboarding flow and the service level target"


def wide(rng, n, share=1.0):
    """A text of n characters for samples at a limit: a run of the widest characters (W and M) of `share` of the length,
    then ordinary words."""
    k = round(n * share)
    run = "".join(rng.choice("WM") for _ in range(k))
    starts = [i for i in range(len(FILLER) - n + 1) if i == 0 or FILLER[i - 1] == " "]
    start = rng.choice(starts)
    text = (run + FILLER[start : start + n - k])[:n]
    return text[:-1] + "x" if text.endswith(" ") else text


FIT_WORDS = ("reader", "needs", "exact", "values", "Results", "Method", "the", "question", "events", "Component")


def fit_text(rng: random.Random, n: int, size: float, weight: int, cap: float) -> str:
    """Up to `n` characters of ordinary words with a run of W and M in them, trimmed to fit `cap` units."""
    parts = []
    while sum(len(p) + 1 for p in parts) < n:
        parts.append(rng.choice(FIT_WORDS))
        if rng.random() < 0.35:
            parts.append("".join(rng.choice("WM") for _ in range(rng.randint(2, 6))))
    s = " ".join(parts)[:n].strip()
    while s and text_width(s, size, weight) > cap:
        s = s[:-1].rstrip()
    return s or "W"


def settle(make, check):
    """Data from `make(share)` with the widest text the check still accepts: all W and M runs first, then less."""
    for share in (1.0, 0.7, 0.4, 0.2, 0.1, 0.0):
        data = make(share)
        if not check(data):
            return data
    return data


def settle_draws(rng, make, check, tries=25):
    """Data from `make(rng, easy)` that `check` accepts: the first of `tries` draws that does, else an easy draw."""
    for _ in range(tries):
        data = make(rng, False)
        if not check(data):
            return data
    return make(rng, True)


NOTE_WIDE = "WMwm@%&Q"  # the widest characters: a text of these is the widest a label of that length can be


def note_words(rng, bank, max_words=12, max_len=12):
    """A note of up to `max_words` words from `bank`, often the most words and the widest ones."""
    n = max_words if rng.random() < 0.3 else rng.randint(1, max_words)
    wide = rng.random() < 0.3
    return " ".join(
        "".join(rng.choice(NOTE_WIDE) for _ in range(max_len)) if wide else rng.choice(bank)[:max_len] for _ in range(n)
    )

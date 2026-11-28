"""Helpers shared by the spread kinds (scatter, units, distribution, quantile, quadrant): numbers, ticks, labels."""

from __future__ import annotations

import math
from decimal import Decimal

from .. import scene as sc
from ..problem import Problem

__all__ = ["Problem"]


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def fmt(v):
    """A number as the reader writes it: no exponent, no trailing zeros."""
    if isinstance(v, int) or float(v).is_integer():
        return f"{int(v):,}"
    near = round(float(v), 10)  # the shortest decimal that is this float: no 2.4000000002 from the binary value
    whole, _, frac = format(Decimal(repr(near)), "f").partition(".")
    frac = frac.rstrip("0")
    sign, digits = ("-", whole[1:]) if whole.startswith("-") else ("", whole)
    if not frac:
        return f"{int(near):,}"
    return f"{sign}{int(digits):,}.{frac}"


def nice_ticks(lo, hi, n=4):
    """Round tick values that cover lo..hi, about n steps apart."""
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw)
    ticks, t = [], math.floor(lo / step) * step
    while t <= hi + step * 0.001:
        ticks.append(round(t, 10))
        t += step
    if ticks[-1] < hi:
        ticks.append(round(ticks[-1] + step, 10))
    return ticks


def _apart(ticks, length, size):
    widest = max(sc.text_width(fmt(t), size, 500) for t in ticks)
    return len(ticks) == 1 or (length / (len(ticks) - 1)) >= widest + 12


def ticks_fitting(lo, hi, length, size=14):
    """Ticks over lo..hi whose labels do not crowd each other along `length` units."""
    for n in (5, 4, 3, 2, 1):
        ticks = nice_ticks(lo, hi, n)
        if _apart(ticks, length, size):
            return ticks
    return ticks


def axis_fitting(lo, hi, left, right, frame, pad, size=14):
    """`(ticks, left, right)` of an axis from `left` to `right` whose values run from `pad` inside each end: the ends
    move in so the outer tick labels stay inside the frame margin, and the ticks are thinned again, by their measured
    width, over the shorter axis that leaves."""
    length = right - left - 2 * pad
    for _ in range(6):
        ticks = ticks_fitting(lo, hi, length, size)
        a = max(left, frame.x + sc.FRAME_MARGIN + 2 + sc.text_width(fmt(ticks[0]), size, 500) / 2 - pad)
        b = min(right, frame.x + frame.w - sc.FRAME_MARGIN - 2 - sc.text_width(fmt(ticks[-1]), size, 500) / 2 + pad)
        if _apart(ticks, b - a - 2 * pad, size) or b - a - 2 * pad >= length:
            return ticks, a, b
        length = b - a - 2 * pad
    return ticks, a, b


def percentile(sorted_values, p):
    """Linear interpolation between closest ranks."""
    k = (len(sorted_values) - 1) * p
    i = math.floor(k)
    j = min(i + 1, len(sorted_values) - 1)
    return sorted_values[i] + (sorted_values[j] - sorted_values[i]) * (k - i)


def _around(cx, cy, r, tw, size):
    """Places for a label beside a round mark, nearest first: (x, baseline y, anchor). The farthest is one line away."""
    out = []
    gap = 6
    mid = cy + 0.3 * size
    for k in (0, 1):
        up, down = cy - r - gap - 0.2 * size - k * 0.9 * size, cy + r + gap + 0.8 * size + k * 0.9 * size
        if k == 0:
            out += [(cx + r + gap, mid, "start"), (cx - r - gap, mid, "end")]
        out += [
            (cx, up, "middle"),
            (cx, down, "middle"),
            (cx + r + gap, up, "start"),
            (cx - r - gap, up, "end"),
            (cx + r + gap, down, "start"),
            (cx - r - gap, down, "end"),
        ]
    return out


def _distance(box, x, y):
    """How far the point (x, y) is from the box (0 inside it)."""
    return math.hypot(max(box.x - x, 0, x - box.x - box.w), max(box.y - y, 0, y - box.y - box.h))


def place_label(scene, cx, cy, r, text, size=15, weight=400, fill="ink", own=None, attrs=None, role=None, bounds=None):
    """Add `text` beside the round mark at (cx, cy) in the first place with no text within 4 units, no line through
    it, no other mark under it, inside the bounds and the frame margin, and with no other mark nearer to it than its
    own. Returns the text, or None when no place is clean: a label is never cut, forced or left ambiguous, the caller
    leaves it out and its check refuses the data."""
    others = [(s, b) for s, b in scene.boxes() if isinstance(s, (sc.Circle, sc.Mark)) and s is not own]
    tw = sc.text_width(text, size, weight)
    for x, y, anchor in _around(cx, cy, r, tw, size):
        shape = sc.Text(x, y, text, size, weight, fill=fill, anchor=anchor, role=role, attrs=dict(attrs or {}))
        b = sc.shape_box(shape)
        if bounds and (
            b.x < bounds.x or b.y < bounds.y or b.x + b.w > bounds.x + bounds.w or b.y + b.h > bounds.y + bounds.h
        ):
            continue
        if any(
            b.x < m.x + m.w + 2 and m.x < b.x + b.w + 2 and b.y < m.y + m.h + 2 and m.y < b.y + b.h + 2
            for _, m in others
        ):
            continue
        mine = _distance(b, cx, cy)
        if any(_distance(b, m.x + m.w / 2, m.y + m.h / 2) <= mine for _, m in others):
            continue  # another mark is as near to this label as its own
        scene.add(shape)
        if not any(f"text {text!r}" in p for p in sc.problems(scene)):
            return shape
        scene.shapes.pop()
    return None


def too_wide(path, text, size, weight, room, what="text"):
    """A Problem when `text` at this size is wider than `room` units, saying how much shorter it must be."""
    width = sc.text_width(text, size, weight)
    if width <= room:
        return None
    over = width - room
    fewer = math.ceil(over / (width / max(len(text), 1)))
    return Problem(
        path, f"{what} {text!r} is {over:.0f} units too wide for its place", f"about {fewer} fewer characters"
    )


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


def settle(make, check):
    """Data from `make(share)` with the widest text the check still accepts: all W and M runs first, then less."""
    for share in (1.0, 0.7, 0.4, 0.2, 0.1, 0.0):
        data = make(share)
        if not check(data):
            return data
    return data


def name_list(values) -> list[str]:
    """Names for a kind's `highlights`: in order, each once, without the empty ones."""
    return list(dict.fromkeys(str(v) for v in values if v is not None and str(v) != ""))

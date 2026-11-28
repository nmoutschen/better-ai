"""Helpers shared by the spread kinds (scatter, units, distribution, quantile, quadrant): numbers, ticks, labels."""

from __future__ import annotations

import math
import textwrap
from dataclasses import dataclass

from .. import scene as sc

try:
    from ..spec import Problem
except ImportError:  # spec.py is built by another task; the same fields until it lands

    @dataclass(frozen=True)
    class Problem:
        path: str
        reason: str
        allowed: str | None = None


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def fmt(v):
    """A number as the reader writes it: no exponent, no trailing zeros."""
    if isinstance(v, int) or float(v).is_integer():
        return str(int(v))
    return f"{round(v, 10):.10f}".rstrip("0").rstrip(".")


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


def ticks_fitting(lo, hi, length, size=14):
    """Ticks over lo..hi whose labels do not crowd each other along `length` units."""
    for n in (5, 4, 3, 2, 1):
        ticks = nice_ticks(lo, hi, n)
        widest = max(sc.text_width(fmt(t), size, 500) for t in ticks)
        if len(ticks) == 1 or (length / (len(ticks) - 1)) >= widest + 12:
            return ticks
    return ticks


def percentile(sorted_values, p):
    """Linear interpolation between closest ranks."""
    k = (len(sorted_values) - 1) * p
    i = math.floor(k)
    j = min(i + 1, len(sorted_values) - 1)
    return sorted_values[i] + (sorted_values[j] - sorted_values[i]) * (k - i)


def clip_text(text, size, weight, width):
    """`text` cut with an ellipsis to fit `width` units."""
    if sc.text_width(text, size, weight) <= width:
        return text
    while len(text) > 1 and sc.text_width(text + "…", size, weight) > width:
        text = text[:-1]
    return text + "…"


def _around(cx, cy, r, tw, size):
    """Places for a label of width tw beside a round mark, nearest first: (x, baseline y, anchor)."""
    out = []
    gap = 6
    mid = cy + 0.3 * size
    for k in (0, 1, 2, 3, 4):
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


def place_label(scene, cx, cy, r, text, size=15, weight=400, fill="ink", own=None, attrs=None, role=None, bounds=None):
    """Add `text` beside the round mark at (cx, cy): the first place with no text within 4 units, no line through it,
    no other mark under it and inside the frame margin; a long label is cut when no place fits."""
    f = scene.frame
    marks = [b for s, b in scene.boxes() if isinstance(s, (sc.Circle, sc.Mark)) and s is not own]
    room = (bounds.w if bounds else f.w) - 2 * sc.FRAME_MARGIN
    label = text
    while True:
        tw = sc.text_width(label, size, weight)
        for x, y, anchor in _around(cx, cy, r, tw, size):
            shape = sc.Text(x, y, label, size, weight, fill=fill, anchor=anchor, role=role, attrs=dict(attrs or {}))
            b = sc.shape_box(shape)
            if bounds and (
                b.x < bounds.x or b.y < bounds.y or b.x + b.w > bounds.x + bounds.w or b.y + b.h > bounds.y + bounds.h
            ):
                continue
            if any(
                b.x < m.x + m.w + 2 and m.x < b.x + b.w + 2 and b.y < m.y + m.h + 2 and m.y < b.y + b.h + 2
                for m in marks
            ):
                continue
            scene.add(shape)
            if not any(f"text {label!r}" in p for p in sc.problems(scene)):
                return shape
            scene.shapes.pop()
        if len(label) <= 3 or tw <= 24:
            break
        label = clip_text(label, size, weight, min(room, tw) - 12)
    shape = sc.Text(cx + r + 6, cy + 0.3 * size, label, size, weight, fill=fill, role=role, attrs=dict(attrs or {}))
    return scene.add(shape)


def wrap(line, width):
    return textwrap.wrap(line, width) or [""]

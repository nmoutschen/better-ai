"""The drawing helpers every kind shares: axes, names, Markdown tables, labels beside marks, text wrapped to a width, text
put by its top, the terracotta outline of what the point names, and the one rule that refuses text too wide for its
place. Numbers and ticks are in `_numbers.py`, the
random text of samples in `_sample.py`."""

from __future__ import annotations

import math
import textwrap

from ...page.widths import own_width
from .. import scene as sc
from ..problem import Problem
from ._numbers import apart, fit_ticks, fmt

__all__ = ["Problem"]


def axis_fitting(lo, hi, left, right, frame, pad, size=14):
    """`(ticks, left, right)` of an axis from `left` to `right` whose values run from `pad` inside each end: the ends
    move in so the outer tick labels stay inside the frame margin, and the ticks are thinned again, by their measured
    width, over the shorter axis that leaves."""
    length = right - left - 2 * pad
    for _ in range(6):
        ticks = fit_ticks(lo, hi, length, size, 5, 500)
        a = max(left, frame.x + sc.FRAME_MARGIN + 2 + sc.text_width(fmt(ticks[0]), size, 500) / 2 - pad)
        b = min(right, frame.x + frame.w - sc.FRAME_MARGIN - 2 - sc.text_width(fmt(ticks[-1]), size, 500) / 2 + pad)
        if apart(ticks, b - a - 2 * pad, size, 500) or b - a - 2 * pad >= length:
            return ticks, a, b
        length = b - a - 2 * pad
    return ticks, a, b


def _around(cx, cy, r, size):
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
    for x, y, anchor in _around(cx, cy, r, size):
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


def too_wide(path, text, size, weight, room, what=None):
    """A Problem when `text` at this size is wider than `room` units, saying how much shorter it must be: the one rule
    for text that cannot wrap. `what` names the text in the reason, such as "the axis title"."""
    width = sc.text_width(text, size, weight)
    if width <= room:
        return None
    over = width - room
    fewer = math.ceil(over / (width / max(len(text), 1)))
    name = f"{what} {text!r}" if what else repr(text)
    return Problem(
        path,
        f"{name} is {width:.0f} units wide, {over:.0f} more than fits ({room:.0f})",
        f"shorten it by about {fewer} characters, or use narrower letters",
    )


class Fixed(str):
    """A line of a text equivalent that is laid out in columns: it is never wrapped to the width."""


# ---------- text in lines, put by its top ----------

PITCH = 5  # the gap added to a text size for the next line


def wrap(text: str, size: float, width: float, weight: int = 400) -> list[str]:
    """`text` in lines no wider than `width`, broken at spaces; a word wider than a line is broken inside, with a hyphen
    except after a full-width character, whose scripts have none."""

    def part(word: str, end: int) -> str:
        return word[:end] if own_width(word[end - 1]) == 1 else word[:end] + "-"

    lines, line = [], ""
    for word in str(text).split():
        while sc.text_width(word, size, weight) > width and len(word) > 1:
            fit = len(word) - 1
            while fit > 1 and sc.text_width(part(word, fit), size, weight) > width:
                fit -= 1
            if line:
                lines.append(line)
                line = ""
            lines.append(part(word, fit))
            word = word[fit:]
        trial = f"{line} {word}".strip()
        if line and sc.text_width(trial, size, weight) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    return lines or [""]


def put(scene, x, top, s, size, **kw):
    """A text whose box starts at `top`; returns the next free `top` below it."""
    scene.add(sc.Text(x, top + 0.8 * size, s, size, **kw))
    return top + size + PITCH


def put_lines(scene, x, top, lines, size, **kw):
    for line in lines:
        top = put(scene, x, top, line, size, **kw)
    return top


def block_height(lines, size):
    return len(lines) * (size + PITCH) - PITCH


def text_wrap(text: str, width: int, indent: str = "") -> list[str]:
    """A line of a kind's text equivalent in lines of at most `width` characters, the later ones indented."""
    return textwrap.wrap(text, width, subsequent_indent=indent)


def outline(scene, box, width=2):
    """The terracotta outline of the item a point names: the only terracotta a kind draws."""
    scene.add(sc.Rect(box.x, box.y, box.w, box.h, fill=None, stroke="highlight", width=width))


class Names(list):
    """The names a highlight accepts, each once; `twice` holds those that name more than one item."""

    twice: frozenset = frozenset()


def _shared(items) -> dict:
    """`{name: (first item, later item, position)}` for each name that two items use. An item is its names."""
    seen, out = {}, {}
    for i, names in enumerate(items):
        for k, name in enumerate(names):
            if name is not None and seen.setdefault(name, i) != i:
                out.setdefault(name, (seen[name], i, k))
    return out


def name_list(items) -> Names:
    """Names for a kind's `highlights`, in order, without the empty ones. Each element is one item: its name, or a tuple
    of the names it goes by, such as an id and a label."""
    groups = [[str(v) for v in (x if isinstance(x, tuple) else (x,)) if v is not None and str(v) != ""] for x in items]
    names = Names(dict.fromkeys(name for group in groups for name in group))
    names.twice = frozenset(_shared(groups))
    return names


def duplicate_names(key, items) -> list[Problem]:
    """The one rule for names: a label or id names one item only, so a highlight, change or note finds that item."""
    fields = ("label", "id")
    return [
        Problem(
            f"{key}[{i}].{fields[k]}",
            f"{name!r} also names {key}[{first}]",
            "a label and an id that name no other item",
        )
        for name, (first, i, k) in _shared([[it.get(f) for f in fields] for it in items]).items()
    ]


def missing_labels(scene, labels) -> list[str]:
    """The labels the drawing found no clean place for."""
    placed = {t.text for t in scene.shapes if isinstance(t, sc.Text) and t.role == "label"}
    return [label for label in labels if label not in placed]


def markdown_table(headers, rows, numeric=()) -> list[str]:
    """A Markdown table; the columns whose index is in `numeric` are aligned right."""

    def line(cells):
        escaped = (" ".join(str(c).splitlines()).replace("\\", "\\\\").replace("|", "\\|") for c in cells)
        return "| " + " | ".join(escaped) + " |"

    rule = "|" + "|".join(" ---: " if j in numeric else " --- " for j in range(len(headers))) + "|"
    return [Fixed(x) for x in (line(headers), rule, *map(line, rows))]

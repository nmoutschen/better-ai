"""Helpers the numeric kinds (bars, dotplot, slope, line, multiples) share: text
blocks, the text equivalent's table, and fitting a drawing to its frame. Wrapping, names and the width rule are the shared
ones of `_common.py`, numbers and ticks those of `_numbers.py`; the random text of samples is in `_sample.py`.

A kind lays its drawing out in local units from (0, 0) at the frame's width and the height the data needs, then
`place` puts it at the frame's origin in a frame as large as the content needs, never smaller than the one given.
"""

from __future__ import annotations

from .. import scene as sc
from ..problem import Problem
from ._common import markdown_table, wrap

__all__ = ["Problem"]  # the kinds' problems, as `c.Problem`

PAD = 16  # the space kept inside the frame: twice the 6-unit margin
SANS_SIZE = {"label": 15, "note": 13, "tick": 13, "value": 14, "total": 16, "head": 15}
LINE_H = 1.6  # a text line's pitch in text sizes: boxes stay over 4 units apart (7.8 at size 13)


def width(text, size, weight=400):
    return sc.text_width(text, size, weight)


def add_text(scene, x, y, text, size, **kw):
    return scene.add(sc.Text(x, y, text, size, **kw))


def caption(scene, text, size, x, y_top, frame_w, anchor="start", role="axis-unit", fill="muted"):
    """A short text at `x` that wraps to the frame's width and is moved inside it; returns its bottom."""
    lines = wrap(text, size, frame_w - 2 * PAD)
    w = max(width(line, size) for line in lines)
    if anchor == "end":
        x = max(x, PAD + w)
    elif anchor == "middle":
        x = min(max(x, PAD + w / 2), frame_w - PAD - w / 2)
    else:
        x = min(x, frame_w - PAD - w)
    return lines_block(scene, x, y_top, lines, size, anchor=anchor, fill=fill, role=role)


def lines_block(scene, x, y_top, lines, size, **kw):
    """Several text lines from `y_top`; returns the bottom."""
    for i, line in enumerate(lines):
        add_text(scene, x, y_top + size * 0.8 + i * size * LINE_H, line, size, **kw)
    return y_top + len(lines) * size * LINE_H


def spread(ys, gap, lo, hi):
    """Move label positions apart to at least `gap`, keeping their order, inside [lo, hi]; as little as possible."""
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    pos = [ys[i] for i in order]
    for _ in range(50):
        moved = False
        for j in range(1, len(pos)):
            d = pos[j] - pos[j - 1]
            if d < gap - 1e-9:
                push = (gap - d) / 2
                pos[j - 1] -= push
                pos[j] += push
                moved = True
        pos = [min(max(p, lo + k * gap), hi - (len(pos) - 1 - k) * gap) for k, p in enumerate(pos)]
        if not moved:
            break
    out = [0.0] * len(ys)
    for k, i in enumerate(order):
        out[i] = pos[k]
    return out


def ref(item, point):
    """Is the item named by the point? An item is named by its id, or its label when it has none."""
    return item.get("id", item["label"]) in point or item["label"] in point


def place(scene_local, frame, nat_w, nat_h):
    """Put a drawing laid out from (0, 0) at scale 1 into a frame that fits it: as wide as the frame given or wider,
    and as tall as the content."""
    out = sc.Scene(sc.Box(frame.x, frame.y, max(frame.w, nat_w), nat_h), direction=scene_local.direction)
    for s in scene_local.shapes:
        out.add(_move(s, 1.0, frame.x, frame.y))
    return out


def _move(s, k, dx, dy):
    P = lambda x, y: (x * k + dx, y * k + dy)  # noqa: E731
    if isinstance(s, sc.Text):
        s.x, s.y = P(s.x, s.y)
        s.size *= k
    elif isinstance(s, sc.Line):
        s.x1, s.y1 = P(s.x1, s.y1)
        s.x2, s.y2 = P(s.x2, s.y2)
    elif isinstance(s, sc.Path):
        s.points = [P(x, y) for x, y in s.points]
    elif isinstance(s, sc.Rect):
        s.x, s.y = P(s.x, s.y)
        s.w *= k
        s.h *= k
    else:
        s.cx, s.cy = P(s.cx, s.cy)
        s.r *= k
    return s


def table_lines(headers, rows, markdown):
    """A table as text lines: a markdown table, or columns aligned with spaces."""
    if markdown:
        return markdown_table(headers, rows)
    rows = [[str(c) for c in r] for r in rows]
    headers = [str(h) for h in headers]
    widths = (
        [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)] if rows else [len(h) for h in headers]
    )
    fmt_row = lambda r: "  ".join(c.ljust(widths[i]) for i, c in enumerate(r)).rstrip()  # noqa: E731
    return [fmt_row(headers)] + [fmt_row(r) for r in rows]


POOL = [
    "round",
    "review",
    "missing",
    "error",
    "states",
    "labels",
    "keyboard",
    "order",
    "wording",
    "layout",
    "small",
    "late",
    "runs",
    "cases",
    "cost",
    "wave",
]  # noqa: E501
WIDE = "WMwm@%&Q"  # the widest characters: a text of these is the widest a label of that length can be


def rng_label(rng, lo, hi, pool=POOL):
    """A label of lo..hi characters made of pool words."""
    target = rng.randint(lo, max(lo, hi))
    out = rng.choice(pool)
    while len(out) < target:
        out += " " + rng.choice(pool)
    return out[:target].rstrip() or pool[0]


def label(rng, i, limit=40):
    """A label ending in ` <i+1>` of up to `limit` characters: often as long and as wide as allowed."""
    suffix = f" {i + 1}"
    room = max(1, limit - len(suffix))
    r = rng.random()
    if r < 0.2:
        base = "".join(rng.choice(WIDE) for _ in range(room))
    elif r < 0.35:
        base = " ".join("".join(rng.choice(WIDE) for _ in range(rng.randint(3, 9))) for _ in range(6))[:room].rstrip()
    elif r < 0.5:
        base = rng_label(rng, room, room)
    else:
        base = rng_label(rng, 3, min(room, 24))
    return (base or "a") + suffix


def name(rng, limit):
    """A short text of 1..limit characters, sometimes the longest and widest allowed."""
    r = rng.random()
    if r < 0.25:
        return "".join(rng.choice(WIDE) for _ in range(limit))
    return rng_label(rng, 1, limit)


def count(rng, lo, hi):
    """A count: the limit a quarter of the time, the least a tenth, else anywhere between."""
    r = rng.random()
    return hi if r < 0.25 else lo if r < 0.35 else rng.randint(lo, hi)


def number(rng, scale, places=(0, 1, 2)):
    """A value up to `scale`; now and then one with as many digits as the drawing allows."""
    if rng.random() < 0.1:
        return round(rng.uniform(0.1, 1) * 1e8, 2)
    return round(rng.uniform(0, scale), rng.choice(places))

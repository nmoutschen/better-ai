"""Quadrant, for options on two judged scales: items on two scales from 0 to 1, split at the middle of each."""

from __future__ import annotations

import math
import random

from .. import scene as sc
from ._common import (
    Problem,
    duplicate_names,
    markdown_table,
    missing_labels,
    name_list,
    place_label,
    text_wrap,
    too_wide,
)
from ._numbers import fmt
from ._sample import settle, wide

KIND = "quadrant"
NAME = "Quadrant"
TASK = "options on two judged scales"
SIZE = (560, 440)
ORDER = 20  # the kind's place in the library
LIMITS = {"items": 12, "label": 30}
# What each field of the data means, by its path.
MEANINGS = {
    "x": "the horizontal scale",
    "x.label": "what the scale judges",
    "x.low": "the left end",
    "x.high": "the right end",
    "y": "the vertical scale",
    "y.label": "what the scale judges",
    "y.low": "the bottom end",
    "y.high": "the top end",
    "items": "the options placed",
    "items.id": "a short name a highlight can use",
    "items.label": "the option",
    "items.x": "its place on the horizontal scale, 0 at the left end",
    "items.y": "its place on the vertical scale, 0 at the bottom end",
    "corners": "names for the four quarters",
    "corners.top_left": "the top-left quarter",
    "corners.top_right": "the top-right quarter",
    "corners.bottom_left": "the bottom-left quarter",
    "corners.bottom_right": "the bottom-right quarter",
}

_SCALE = {
    "type": "object",
    "additionalProperties": False,
    "required": ["label", "low", "high"],
    "properties": {
        "label": {"type": "string", "minLength": 1, "maxLength": 24},
        "low": {"type": "string", "minLength": 1, "maxLength": 12},
        "high": {"type": "string", "minLength": 1, "maxLength": 12},
    },
}
_CORNER = {"type": "string", "minLength": 1, "maxLength": 18}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["x", "y", "items"],
    "properties": {
        "x": _SCALE,
        "y": _SCALE,
        "items": {
            "type": "array",
            "minItems": 1,
            "maxItems": LIMITS["items"],
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["label", "x", "y"],
                "properties": {
                    "id": {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]},
                    "label": {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]},
                    "x": {"type": "number", "minimum": 0, "maximum": 1},
                    "y": {"type": "number", "minimum": 0, "maximum": 1},
                },
            },
        },
        "corners": {
            "type": "object",
            "additionalProperties": False,
            "properties": {k: _CORNER for k in ("top_left", "top_right", "bottom_left", "bottom_right")},
        },
    },
}

R, PAD, SPLIT, NUDGE, MIN_APART = 8, 18, 0.5, 0.03, 0.05


def nudged(v):
    """`v`, or the nearest value NUDGE away from the split line when it is closer than that."""
    if abs(v - SPLIT) < NUDGE:
        return SPLIT + NUDGE if v >= SPLIT else SPLIT - NUDGE
    return v


def check(data, where):
    items = data["items"]
    out = duplicate_names("items", items)
    for i, it in enumerate(items):
        for axis in ("x", "y"):
            if not 0 <= it[axis] <= 1:
                out.append(Problem(f"items[{i}].{axis}", f"{fmt(it[axis])} is off the scale", "0 to 1"))
    if out:
        return out
    for i, a in enumerate(items):
        for b in items[:i]:
            if abs(nudged(a["x"]) - nudged(b["x"])) < MIN_APART and abs(nudged(a["y"]) - nudged(b["y"])) < MIN_APART:
                out.append(
                    Problem(
                        f"items[{i}]",
                        f"{a['label']!r} lies on top of {b['label']!r}",
                        f"scores at least {fmt(MIN_APART)} apart on one scale",
                    )
                )
    out += _widths(data)
    if out:
        return out
    # the drawing must place every label cleanly on the preferred frame
    drawn = scene(data, sc.Box(0, 0, *SIZE), [])
    left = unnamed(data, drawn, [])
    found = sc.problems(drawn)
    if left or found:
        what = f"the labels of {', '.join(map(repr, left))} cannot be placed" if left else found[0]
        out.append(Problem("items", what, "fewer items, shorter labels, or items further apart"))
    return out


def unnamed(data, drawn, point):
    """The items the drawing could not name: a quadrant names every item."""
    return missing_labels(drawn, [it["label"] for it in data["items"]])


def _plot(data, f):
    """The plot's left, top, right and bottom: room on the left for the y axis title and its low and high."""
    ya = data["y"]
    left = (
        f.x
        + 22
        + max(
            sc.text_width(ya["label"], 15, 700), sc.text_width(ya["low"], 14, 500), sc.text_width(ya["high"], 14, 500)
        )
    )
    return left, f.y + 14, f.x + f.w - 14, f.y + f.h - 82


def _widths(data):
    """Refusals for text that is too wide for its place on the preferred frame, each saying how much shorter."""
    f = sc.Box(0, 0, *SIZE)
    left, _, right, _ = _plot(data, f)
    xa, ya, out = data["x"], data["y"], []
    for path, text, size, weight, room, what in (
        ("y.label", ya["label"], 15, 700, 232, "the y axis title"),
        ("y.low", ya["low"], 14, 500, 232, "the y axis low end"),
        ("y.high", ya["high"], 14, 500, 232, "the y axis high end"),
    ):
        problem = too_wide(path, text, size, weight, room, what)
        if problem:
            out.append(problem)
    row = right - left - 16
    problem = too_wide("x.label", xa["label"], 15, 700, row, "the x axis title")
    if problem:
        out.append(problem)
    both = sc.text_width(xa["low"], 14, 500) + sc.text_width(xa["high"], 14, 500) + 24
    if both > row:
        key = "low" if sc.text_width(xa["low"], 14, 500) >= sc.text_width(xa["high"], 14, 500) else "high"
        problem = too_wide(f"x.{key}", xa[key], 14, 500, (row - 24) / 2, "the x axis end text")
        if problem:
            out.append(problem)
    corners = data.get("corners") or {}
    for pair in (("top_left", "top_right"), ("bottom_left", "bottom_right")):
        widths = {k: sc.text_width(corners[k][0].upper() + corners[k][1:], 13, 700) for k in pair if k in corners}
        if sum(widths.values()) + 40 > right - left:
            key = max(widths, key=widths.get)
            room = (right - left - 40) / len(widths)
            problem = too_wide(f"corners.{key}", corners[key], 13, 700, room, "the corner name")
            if problem:
                out.append(problem)
    return out


def scene(data, frame, point):
    s = sc.Scene(frame)
    f, xa, ya = frame, data["x"], data["y"]
    names = set(point)
    left, top, right, bot = _plot(data, f)
    s.add(sc.Rect(left, top, right - left, bot - top, "background", "border", 1, role="plot"))

    def X(v):
        return left + PAD + v * (right - left - 2 * PAD)

    def Y(v):
        return bot - PAD - v * (bot - top - 2 * PAD)

    s.add(sc.Line(X(SPLIT), top, X(SPLIT), bot, "border", 1, dash="5 4", role="grid"))
    s.add(sc.Line(left, Y(SPLIT), right, Y(SPLIT), "border", 1, dash="5 4", role="grid"))

    def clear(p, line, span):
        """`p`, or the place a dot's radius and a unit off the split line at `line` when it is nearer than that (a
        short plot makes NUDGE less than a radius), and how far that moves it in values."""
        if abs(p - line) >= R + 1:
            return p, 0.0
        q = line + R + 1 if p >= line else line - R - 1
        return q, abs(q - p) / span

    dots = []
    for it in data["items"]:
        nx, ny = nudged(it["x"]), nudged(it["y"])
        cx, ex = clear(X(nx), X(SPLIT), right - left - 2 * PAD)
        cy, ey = clear(Y(ny), Y(SPLIT), bot - top - 2 * PAD)
        attrs = {
            "data-value": f"{it['label']}: {data['x']['label']} {fmt(it['x'])}, {data['y']['label']} {fmt(it['y'])}"
        }
        moves = [(n, abs(b - a) + e) for n, a, b, e in (("x", it["x"], nx, ex), ("y", it["y"], ny, ey)) if a != b or e]
        if moves:
            most = max(NUDGE, math.ceil(max(m for _, m in moves) * 1000) / 1000)
            which = " and ".join(n for n, _ in moves)
            attrs["data-nudged"] = f"{which} moved by at most {fmt(most)} off the split line"
        dots.append((it, cx, cy, attrs))

    corners = data.get("corners") or {}
    where = {
        "top_left": (left + 8, top + 18, "start", 1),
        "top_right": (right - 8, top + 18, "end", 1),
        "bottom_left": (left + 8, bot - 8, "start", -1),
        "bottom_right": (right - 8, bot - 8, "end", -1),
    }
    for key, (x, y, anchor, direction) in where.items():
        if key not in corners:
            continue
        for k in range(4):
            t = sc.Text(
                x,
                y + direction * k * 24,
                corners[key][0].upper() + corners[key][1:],
                13,
                700,
                fill="muted",
                anchor=anchor,
            )
            b = sc.shape_box(t)
            if not any(
                abs(cx - (b.x + b.w / 2)) < b.w / 2 + R + 6 and abs(cy - (b.y + b.h / 2)) < b.h / 2 + R + 6
                for _, cx, cy, _ in dots
            ):
                break
        s.add(t)

    s.add(sc.Text(left, bot + 22, xa["low"], 14, 500, fill="muted"))
    s.add(sc.Text(right, bot + 22, xa["high"], 14, 500, fill="muted", anchor="end"))
    s.add(sc.Text((left + right) / 2, bot + 44, xa["label"], 15, 700, anchor="middle", role="axis-unit"))
    s.add(sc.Text(left - 10, top + PAD + 5, ya["high"], 14, 500, fill="muted", anchor="end"))
    s.add(sc.Text(left - 10, bot - PAD + 5, ya["low"], 14, 500, fill="muted", anchor="end"))
    s.add(sc.Text(left - 10, (top + bot) / 2 + 5, ya["label"], 15, 700, anchor="end", role="axis-unit"))
    inner = sc.Box(left + 4, top + 4, right - left - 8, bot - top - 8)
    marked = []
    for it, cx, cy, attrs in sorted(dots, key=lambda d: d[0]["label"] in names or d[0].get("id") in names):
        hot = it["label"] in names or it.get("id") in names
        c = s.add(
            sc.Circle(
                cx, cy, R, "series-1", "highlight" if hot else None, 3, role="point" if hot else None, attrs=attrs
            )
        )
        if hot:
            marked.append((c, it))
    for c, it in marked:
        place_label(s, c.cx, c.cy, R + 1.5, it["label"], 15, 700, own=c, bounds=inner, role="label")
    for c in [c for c in s.shapes if isinstance(c, sc.Circle) and c.role != "point"]:
        item = next(i for i, cx, cy, a in dots if a is c.attrs)
        place_label(s, c.cx, c.cy, R, item["label"], 15, 400, own=c, bounds=inner, role="label")

    s.add(sc.Text(f.x + 12, f.y + f.h - 14, "dashed lines: the middle of each scale", 13, 400, fill="muted"))
    return s


def text(data, width, markdown):
    xa, ya = data["x"], data["y"]

    def side(v, scale):
        return scale["high"] if v >= SPLIT else scale["low"]

    rows = [
        (
            it["label"],
            fmt(it["x"]),
            fmt(it["y"]),
            f"{side(it['x'], xa)} {xa['label']}, {side(it['y'], ya)} {ya['label']}",
        )
        for it in data["items"]
    ]
    head = f"Items on two scales from 0 ({xa['low']}, {ya['low']}) to 1 ({xa['high']}, {ya['high']}), split at 0.5."
    if markdown:
        return [head, "", *markdown_table(("Item", xa["label"], ya["label"], "Where"), rows, (1, 2))]
    lines = [head]
    for a, b, c, d in rows:
        line = f"- {a}: {xa['label']} {b}, {ya['label']} {c} ({d})"
        lines += text_wrap(line, width, "  ")
    return lines


def _attempt(rng, limit):
    long_labels = limit and rng.random() < 0.5
    n = rng.randint(1, 3) if long_labels else (LIMITS["items"] if limit else rng.choice([1, 2, 4, 6, 9, 12]))
    spots = []
    for i in range(n):
        near = rng.random() < 0.15
        x = round(rng.uniform(0.47, 0.53) if near else rng.random(), 2)
        y = round(rng.uniform(0.47, 0.53) if near and rng.random() < 0.5 else rng.random(), 2)
        if long_labels:  # a long label only fits across the middle of the plot
            x, y = round(rng.uniform(0.4, 0.6), 2), round((i + rng.uniform(0.2, 0.8)) / n, 2)
        elif n > 6:  # many items are placed in two columns, a label's width apart
            x = round([0.1, 0.66][i % 2] + rng.uniform(0, 0.08), 2)
            y = round(min(0.97, (i // 2 + 0.3) / (n / 2) + rng.uniform(0, 0.05)), 2)
        spots.append((x, y))
    stems = ["Pinch zoom", "Arrange mode", "Text export", "Themes", "A", "Weekly active users digest"]
    stems = stems[:5] if n > 6 else stems  # many items are labelled briefly
    picked = [rng.choice(stems) for _ in range(n)]
    label_len = rng.choice([LIMITS["label"], 20, 14])
    lows, highs = rng.choice(["cheap", "low"]), rng.choice(["costly", "high"])
    titles = rng.choice([("effort", "value"), ("Implementation effort", "Customer value")])
    corner_set = [k for k in ("top_left", "bottom_right") if rng.random() < 0.5]
    corner_ordinary = rng.choice(["Quick wins", "Do first", "Thankless tasks"])

    def make(share):
        items = []
        for i, (x, y) in enumerate(spots):
            tail = f" {i + 1}"
            room = (label_len if long_labels else LIMITS["label"]) - len(tail)
            stem = wide(rng, room, share) if limit and long_labels else picked[i][:room]
            items.append({"label": stem + tail, "x": x, "y": y})

        def axis(label, low, high):
            if limit:
                s = share * 0.15  # the axis texts take what is left of the width
                return {"label": wide(rng, 24, s), "low": wide(rng, 12, s), "high": wide(rng, 12, s)}
            return {"label": label, "low": low, "high": high}

        data = {"x": axis(titles[0], lows, highs), "y": axis(titles[1], "small", "large"), "items": items}
        if corner_set:
            data["corners"] = {k: wide(rng, 18, share * 0.3) if limit else corner_ordinary for k in corner_set}
        return data

    data = settle(make, lambda d: check(d, ""))
    return data if not check(data, "") else None


def sample(rng: random.Random):
    limit = rng.random() < 0.3  # at every limit: the most items, the longest labels with runs of wide characters
    for _ in range(40):
        data = _attempt(rng, limit)
        if data:
            return data
    return {
        "x": {"label": "effort", "low": "low", "high": "high"},
        "y": {"label": "value", "low": "low", "high": "high"},
        "items": [{"label": "A", "x": 0.2, "y": 0.8}],
    }


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: an item, by its id or label."""
    return name_list((it.get("id"), it["label"]) for it in data["items"])

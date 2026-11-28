"""Quadrant, for options on two judged scales: items on two scales from 0 to 1, split at the middle of each."""

from __future__ import annotations

import random

from .. import scene as sc
from ._common import Problem, fmt, place_label

KIND = "quadrant"
NAME = "Quadrant"
TASK = "options on two judged scales"
SIZE = (560, 440)
LIMITS = {"items": 12, "label": 24}

_SCALE = {
    "type": "object",
    "additionalProperties": False,
    "required": ["label", "low", "high"],
    "properties": {
        "label": {"type": "string", "minLength": 1, "maxLength": 16},
        "low": {"type": "string", "minLength": 1, "maxLength": 12},
        "high": {"type": "string", "minLength": 1, "maxLength": 12},
    },
}
_CORNER = {"type": "string", "minLength": 1, "maxLength": 20}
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
    out, seen = [], {}
    items = data["items"]
    for i, it in enumerate(items):
        for key in ("label", "id"):
            name = it.get(key)
            if name is None:
                continue
            if name in seen:
                out.append(Problem(f"{where}.items[{i}].{key}", f"{name!r} names two items", "a label of its own"))
            seen[name] = i
    for i, it in enumerate(items):
        for axis in ("x", "y"):
            if not 0 <= it[axis] <= 1:
                out.append(Problem(f"{where}.items[{i}].{axis}", f"{fmt(it[axis])} is off the scale", "0 to 1"))
    if out:
        return out
    for i, a in enumerate(items):
        for b in items[:i]:
            if abs(nudged(a["x"]) - nudged(b["x"])) < MIN_APART and abs(nudged(a["y"]) - nudged(b["y"])) < MIN_APART:
                out.append(
                    Problem(
                        f"{where}.items[{i}]",
                        f"{a['label']!r} lies on top of {b['label']!r}",
                        f"scores at least {fmt(MIN_APART)} apart on one scale",
                    )
                )
    return out


def scene(data, frame, point):
    s = sc.Scene(frame)
    f, xa, ya = frame, data["x"], data["y"]
    names = set(point)
    left = (
        f.x
        + 22
        + max(
            sc.text_width(ya["label"], 15, 700), sc.text_width(ya["low"], 14, 500), sc.text_width(ya["high"], 14, 500)
        )
    )
    top, right, bot = f.y + 14, f.x + f.w - 14, f.y + f.h - 64
    s.add(sc.Rect(left, top, right - left, bot - top, "cream", "sand", 1, role="plot"))

    def X(v):
        return left + PAD + v * (right - left - 2 * PAD)

    def Y(v):
        return bot - PAD - v * (bot - top - 2 * PAD)

    s.add(sc.Line(X(SPLIT), top, X(SPLIT), bot, "sand", 1, dash="5 4"))
    s.add(sc.Line(left, Y(SPLIT), right, Y(SPLIT), "sand", 1, dash="5 4"))

    dots = []
    for it in data["items"]:
        nx, ny = nudged(it["x"]), nudged(it["y"])
        attrs = {"data-value": f"{it['label']}: {fmt(it['x'])}, {fmt(it['y'])}"}
        moved = [n for n, a, b in (("x", it["x"], nx), ("y", it["y"], ny)) if a != b]
        if moved:
            attrs["data-nudged"] = f"{' and '.join(moved)} moved by at most {fmt(NUDGE)} off the split line"
        dots.append((it, X(nx), Y(ny), attrs))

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
            t = sc.Text(x, y + direction * k * 24, corners[key].upper(), 12, 700, fill="muted", anchor=anchor)
            b = sc.shape_box(t)
            if not any(
                abs(cx - (b.x + b.w / 2)) < b.w / 2 + R + 6 and abs(cy - (b.y + b.h / 2)) < b.h / 2 + R + 6
                for _, cx, cy, _ in dots
            ):
                break
        s.add(t)

    s.add(sc.Text(left, bot + 22, xa["low"], 14, 500, fill="muted"))
    s.add(sc.Text(right, bot + 22, xa["high"], 14, 500, fill="muted", anchor="end"))
    s.add(sc.Text((left + right) / 2, bot + 22, xa["label"], 15, 700, anchor="middle", role="axis-unit"))
    s.add(sc.Text(left - 10, top + PAD + 5, ya["high"], 14, 500, fill="muted", anchor="end"))
    s.add(sc.Text(left - 10, bot - PAD + 5, ya["low"], 14, 500, fill="muted", anchor="end"))
    s.add(sc.Text(left - 10, (top + bot) / 2 + 5, ya["label"], 15, 700, anchor="end", role="axis-unit"))
    inner = sc.Box(left + 4, top + 4, right - left - 8, bot - top - 8)
    marked = []
    for it, cx, cy, attrs in sorted(dots, key=lambda d: d[0]["label"] in names or d[0].get("id") in names):
        hot = it["label"] in names or it.get("id") in names
        c = s.add(
            sc.Circle(cx, cy, R, "umber", "terracotta" if hot else None, 3, role="point" if hot else None, attrs=attrs)
        )
        if hot:
            marked.append((c, it))
    for c, it in marked:
        place_label(s, c.cx, c.cy, R + 1.5, it["label"], 15, 700, own=c, bounds=inner)
    for c in [c for c in s.shapes if isinstance(c, sc.Circle) and c.role != "point"]:
        item = next(i for i, cx, cy, a in dots if a is c.attrs)
        place_label(s, c.cx, c.cy, R, item["label"], 15, 400, own=c, bounds=inner)

    s.add(sc.Text(f.x + 12, f.y + f.h - 14, "dashed lines: the middle (median) of each scale", 13, 400, fill="muted"))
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
        return [head, "", f"| Item | {xa['label']} | {ya['label']} | Where |", "| --- | ---: | ---: | --- |"] + [
            f"| {a} | {b} | {c} | {d} |" for a, b, c, d in rows
        ]
    lines = [head]
    for a, b, c, d in rows:
        line = f"- {a}: {xa['label']} {b}, {ya['label']} {c} ({d})"
        lines.append(line if len(line) <= width else line[: width - 1] + "…")
    return lines


def sample(rng: random.Random):
    words = [
        "Pinch zoom",
        "Arrange mode",
        "Source passages",
        "Text export",
        "Minimap",
        "Themes",
        "A",
        "Sync across devices of every user",
    ]
    for _ in range(60):
        n = rng.choice([1, 2, 4, 6, 9, 12])
        items = []
        for i in range(n):
            label = f"{rng.choice(words)} {i + 1}"[: LIMITS["label"]]
            near = rng.random() < 0.15
            x = round(rng.uniform(0.47, 0.53) if near else rng.random(), 2)
            y = round(rng.uniform(0.47, 0.53) if near and rng.random() < 0.5 else rng.random(), 2)
            items.append({"label": label, "x": x, "y": y})
        corners = {
            k: rng.choice(["cheap and valuable", "do first", "skip"])
            for k in ("top_left", "bottom_right")
            if rng.random() < 0.5
        }
        data = {
            "x": {
                "label": rng.choice(["effort", "cost to build"]),
                "low": rng.choice(["cheap", "low"]),
                "high": rng.choice(["costly", "high"]),
            },
            "y": {"label": rng.choice(["value", "value to readers"]), "low": "small", "high": "large"},
            "items": items,
        }
        if corners:
            data["corners"] = corners
        if not check(data, "data"):
            return data
    return {
        "x": {"label": "effort", "low": "low", "high": "high"},
        "y": {"label": "value", "low": "low", "high": "high"},
        "items": [{"label": "A", "x": 0.2, "y": 0.8}],
    }

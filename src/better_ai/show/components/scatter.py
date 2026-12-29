"""Scatterplot, for two measures across items: points on two numeric axes, the few the point names ringed."""

from __future__ import annotations

import random

from .. import scene as sc
from ._common import (
    Problem,
    axis_fitting,
    duplicate_names,
    markdown_table,
    missing_labels,
    name_list,
    place_label,
    text_wrap,
    too_wide,
)
from ._numbers import fmt, in_range, nice_ticks
from ._sample import settle, wide

KIND = "scatter"
NAME = "Scatterplot"
TASK = "two measures across items"
SIZE = (560, 400)
ORDER = 100  # the kind's place in the library
LIMITS = {"items": 30, "label": 30}
# What each field of the data means, by its path.
MEANINGS = {
    "x": "the horizontal measure",
    "x.label": "what it measures",
    "x.unit": "its unit",
    "x.min": "where the axis starts, when not at the lowest value",
    "x.max": "where the axis ends, when not at the highest value",
    "y": "the vertical measure",
    "y.label": "what it measures",
    "y.unit": "its unit",
    "y.min": "where the axis starts, when not at the lowest value",
    "y.max": "where the axis ends, when not at the highest value",
    "points": "one point per item",
    "points.id": "a short name a highlight can use",
    "points.label": "the item",
    "points.x": "its horizontal value",
    "points.y": "its vertical value",
}

_AXIS = {
    "type": "object",
    "additionalProperties": False,
    "required": ["label", "unit"],
    "properties": {
        "label": {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]},
        "unit": {"type": "string", "minLength": 1, "maxLength": 20},
        "min": {"type": "number"},
        "max": {"type": "number"},
    },
}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["x", "y", "points"],
    "properties": {
        "x": _AXIS,
        "y": _AXIS,
        "points": {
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
                    "x": {"type": "number"},
                    "y": {"type": "number"},
                },
            },
        },
    },
}

R, R_POINT, PAD = 7, 9, 12


def _range(data, axis):
    values = [p[axis] for p in data["points"]]
    spec = data[axis]
    lo = spec.get("min", min(values))
    hi = spec.get("max", max(values))
    return lo, hi


def check(data, where):
    out = duplicate_names("points", data.get("points", []))
    for i, p in enumerate(data.get("points", [])):
        at = f"points[{i}]"
        for axis in ("x", "y"):
            v = p.get(axis)
            if not in_range(out, f"{at}.{axis}", v):
                continue
            spec = data[axis]
            if v < spec.get("min", v) or v > spec.get("max", v):
                out.append(
                    Problem(
                        f"{at}.{axis}",
                        f"{fmt(v)} is outside the axis range {fmt(spec.get('min', v))} to {fmt(spec.get('max', v))}",
                        f"a value from {fmt(spec.get('min', v))} to {fmt(spec.get('max', v))}, or widen the range",
                    )
                )
    for axis, room in (("x", SIZE[0] - 54), ("y", SIZE[0] - 32)):
        title = f"{data[axis]['label']} ({data[axis]['unit']})"
        problem = too_wide(f"{axis}.label", title, 15, 500, room, "the axis title")
        if problem:
            out.append(problem)
    for axis in ("x", "y"):
        spec = data[axis]
        for end in ("min", "max"):
            if end in spec:
                in_range(out, f"{axis}.{end}", spec[end])
        if "min" in spec and "max" in spec and spec["min"] >= spec["max"]:
            out.append(Problem(f"{axis}.max", "max is not above min", "a max above the min"))
    return out


def _named(point, names):
    return point["label"] in names or point.get("id") in names


def scene(data, frame, point):
    s = sc.Scene(frame)
    f = frame
    xlo, xhi = _range(data, "x")
    ylo, yhi = _range(data, "y")
    size = 14
    yt = nice_ticks(ylo, yhi, 4)
    top, bot = f.y + 44, f.y + f.h - 56
    ywide = max(sc.text_width(fmt(t), size, 500) for t in yt)
    left = f.x + 12 + ywide + 10
    right = f.x + f.w - 22
    # the end labels of the x axis must fit inside the frame
    xt, left, right = axis_fitting(xlo, xhi, left, right, f, PAD, size)
    # tick values stay inside the plot: the axis spans the ticks, points sit inside it by PAD
    x0, x1, y0, y1 = xt[0], xt[-1], yt[0], yt[-1]

    def X(v):
        return left + PAD + (v - x0) / ((x1 - x0) or 1) * (right - left - 2 * PAD)

    def Y(v):
        return bot - PAD - (v - y0) / ((y1 - y0) or 1) * (bot - top - 2 * PAD)

    s.add(sc.Line(left, bot, right, bot, "ink", 1, role="axis"))
    s.add(sc.Line(left, top, left, bot, "ink", 1, role="axis"))
    for t in xt:
        s.add(sc.Line(X(t), bot, X(t), bot + 6, "ink", 1, role="axis"))
        s.add(sc.Text(X(t), bot + 22, fmt(t), size, 500, fill="muted", anchor="middle"))
    for t in yt:
        s.add(sc.Line(left - 6, Y(t), left, Y(t), "ink", 1, role="axis"))
        s.add(sc.Text(left - 10, Y(t) + 5, fmt(t), size, 500, fill="muted", anchor="end"))
    xt_label = f"{data['x']['label']} ({data['x']['unit']})"
    yt_label = f"{data['y']['label']} ({data['y']['unit']})"
    s.add(sc.Text(f.x + f.w - 48, f.y + f.h - 12, xt_label, 15, 500, fill="muted", anchor="end", role="axis-unit"))
    s.add(sc.Line(f.x + f.w - 42, f.y + f.h - 17, f.x + f.w - 12, f.y + f.h - 17, "muted", 1.5, arrow=True))
    s.add(sc.Line(f.x + 14, f.y + 40, f.x + 14, f.y + 16, "muted", 1.5, arrow=True))
    s.add(sc.Text(f.x + 26, f.y + 28, yt_label, 15, 500, fill="muted", role="axis-unit"))

    names = set(point)
    pts = data["points"]
    marked = []
    for p in sorted(pts, key=lambda q: _named(q, names)):
        hot = _named(p, names)
        attrs = {"data-value": f"{p['label']}: {data['x']['label']} {fmt(p['x'])}, {data['y']['label']} {fmt(p['y'])}"}
        if hot:
            c = s.add(sc.Circle(X(p["x"]), Y(p["y"]), R_POINT, "series-1", "highlight", 3, role="point", attrs=attrs))
            marked.append((c, p))
        else:
            s.add(sc.Circle(X(p["x"]), Y(p["y"]), R, "series-1", None, attrs=attrs))
    for c, p in marked:
        place_label(s, c.cx, c.cy, R_POINT + 1.5, p["label"], 16, 700, own=c, role="label")
    return s


def unnamed(data, drawn, point):
    """The points the point names that the drawing could not name."""
    names = set(point)
    return missing_labels(drawn, [p["label"] for p in data["points"] if _named(p, names)])


def text(data, width, markdown):
    xl = f"{data['x']['label']} ({data['x']['unit']})"
    yl = f"{data['y']['label']} ({data['y']['unit']})"
    n = len(data["points"])
    head = f"{n} points: {yl} against {xl}."
    if markdown:
        rows = [(p["label"], fmt(p["x"]), fmt(p["y"])) for p in data["points"]]
        return [head, "", *markdown_table(("Point", xl, yl), rows, (1, 2))]
    lines = [head]
    for p in data["points"]:
        line = f"- {p['label']}: {data['x']['label']} {fmt(p['x'])}, {data['y']['label']} {fmt(p['y'])}"
        lines += text_wrap(line, width, "  ")
    return lines


def sample(rng: random.Random):
    limit = rng.random() < 0.3  # at every limit: most points, the longest labels with runs of the widest characters
    n = LIMITS["items"] if limit else rng.choice([1, 2, 3, 5, 8, 12, 20, 30])
    scale = rng.choice([1, 10, 100, 1000, 0.01, 100000])
    xo, yo = rng.choice([0, 0, -50, 100]) * scale, rng.choice([0, 0, -20, 300]) * scale
    xw, yw = rng.choice([1, 5, 40]) * scale, rng.choice([1, 8, 90]) * scale
    k = rng.choice([0.3, 1, 2])
    xy = []
    for _ in range(n):
        x = xo + rng.random() * xw
        y = yo + (x - xo) * k * yw / xw * rng.choice([0.5, 1]) + rng.gauss(0, yw * 0.15)
        xy.append((round(x, 3), round(y, 3)))

    def make(share):
        def label(i):
            tail = f" {i}"
            room = LIMITS["label"] - len(tail)
            ordinary = rng.choice(["run", "model", "case", "tool", "Enterprise customers", "a longer name of it"])
            return (wide(rng, room, share) if limit else ordinary[:room]) + tail

        def axis(names, units):
            if limit:
                return {"label": wide(rng, LIMITS["label"], share), "unit": wide(rng, 20, share)}
            return {"label": rng.choice(names), "unit": rng.choice(units)}

        return {
            "x": axis(["cost per run", "x", "Implementation effort"], ["$", "min", "USD per run"]),
            "y": axis(["score", "findings", "Customer value"], ["of 100", "count", "%"]),
            "points": [{"label": label(i + 1), "x": x, "y": y} for i, (x, y) in enumerate(xy)],
        }

    return settle(make, lambda d: check(d, ""))


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: a point, by its id or label."""
    return name_list((it.get("id"), it["label"]) for it in data["points"])

"""Strip and box, for the spread of values: a strip of dots and a box per group, on one shared scale."""

from __future__ import annotations

import random

from .. import scene as sc
from ._common import (
    axis_fitting,
    duplicate_names,
    markdown_table,
    name_list,
    text_wrap,
    too_wide,
)
from ._numbers import fmt, in_range, percentile
from ._sample import settle, wide

KIND = "distribution"
NAME = "Strip and box"
TASK = "the spread of values"
SIZE = (560, 400)
ORDER = 120  # the kind's place in the library
LIMITS = {"groups": 6, "values": 60, "label": 30}
# What each field of the data means, by its path.
MEANINGS = {
    "unit": "the unit of the values",
    "groups": "one strip and box per group, on one scale",
    "groups.label": "the group",
    "groups.values": "every value observed in the group",
}

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["unit", "groups"],
    "properties": {
        "unit": {"type": "string", "minLength": 1, "maxLength": 20},
        "groups": {
            "type": "array",
            "minItems": 1,
            "maxItems": LIMITS["groups"],
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["label", "values"],
                "properties": {
                    "label": {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]},
                    "values": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": LIMITS["values"],
                        "items": {"type": "number"},
                    },
                },
            },
        },
    },
}

R, LANE = 4, 10


def check(data, where):
    out = duplicate_names("groups", data.get("groups", []))
    for i, g in enumerate(data.get("groups", [])):
        at = f"groups[{i}]"
        if all([in_range(out, f"{at}.values[{j}]", v) for j, v in enumerate(g["values"])]):
            for path, text, size, weight, what in (
                (f"{at}.label", g["label"], 16, 700, "the group label"),
                (
                    "unit",
                    _stat_line(g, _stats(g["values"])[1], data["unit"]),
                    14,
                    500,
                    "the line under the group label",
                ),
            ):
                problem = too_wide(path, text, size, weight, SIZE[0] - 24, what)
                if problem:
                    out.append(problem)
    return out


def _stat_line(g, med, unit):
    return f"n = {len(g['values'])}, median {fmt(med)} {unit}"


def _values(g):
    return ", ".join(fmt(v) for v in sorted(g["values"]))


def _stats(values):
    s = sorted(values)
    return percentile(s, 0.25), percentile(s, 0.5), percentile(s, 0.75)


def scene(data, frame, point):
    s = sc.Scene(frame)
    f = frame
    unit, groups, names = data["unit"], data["groups"], set(point)
    size = 14
    allv = [v for g in groups for v in g["values"]]
    left = f.x + 12
    right = f.x + f.w - 24
    pad = 10
    ticks, left, right = axis_fitting(min(allv), max(allv), left, right, f, pad, size)
    lo, hi = ticks[0], ticks[-1]

    def X(v):
        return left + pad + (v - lo) / ((hi - lo) or 1) * (right - left - 2 * pad)

    top = f.y + 12
    # the group label and its figures share a line when they fit, else the figures take a line under it
    two = any(
        sc.text_width(g["label"], 16, 700) + 16 + sc.text_width(_stat_line(g, _stats(g["values"])[1], unit), 14, 500)
        > f.w - 24
        for g in groups
    )
    head = 40 if two else 22
    # rows share the frame's height, but never so little that a row's label and figures reach the next row
    row_h = max(head + 14 + 4, min(72 + (18 if two else 0), (f.h - 76 - 8 - 12) / len(groups)))
    axis = top + len(groups) * row_h + 8
    s.frame = sc.Box(f.x, f.y, f.w, axis + 76 - f.y)  # the frame fits its content
    bh = max(14, min(56, row_h - head - 2))
    lanes = max(1, int((bh - 2 * R) // LANE) + 1)
    order = sorted(range(lanes), key=lambda i: abs(i - (lanes - 1) / 2))  # lanes fill from the box centre outwards
    overlap = False
    for k, g in enumerate(groups):
        row = top + k * row_h
        box_top = row + head
        cy = box_top + bh / 2
        q1, med, q3 = _stats(g["values"])
        hot = g["label"] in names
        s.add(sc.Text(f.x + 12, row + 14, g["label"], 16, 700))
        stats = _stat_line(g, med, unit)
        if two:
            s.add(sc.Text(f.x + 12, row + 34, stats, size, 500))
        else:
            s.add(sc.Text(f.x + f.w - 12, row + 14, stats, size, 500, anchor="end"))
        edge = ("highlight", 2.5, "point") if hot else ("border", 1, None)
        s.add(
            sc.Rect(
                X(float(q1)),
                box_top,
                max(X(float(q3)) - X(float(q1)), 1),
                bh,
                "surface",
                edge[0],
                edge[1],
                role=edge[2],
                attrs={
                    "data-box": g["label"],
                    "data-value": f"{g['label']}: middle half {fmt(q1)} to {fmt(q3)} {unit}",
                },
            )
        )
        last = [-1e9] * lanes
        for v in sorted(g["values"]):
            x = X(v)
            free = [i for i in order if x - last[i] >= 2 * R + 1]
            overlap = overlap or not free
            lane = free[0] if free else max(order, key=lambda i: x - last[i])
            last[lane] = x
            y = cy + (lane - (lanes - 1) / 2) * LANE
            s.add(sc.Circle(x, y, R, "series-1", attrs={"data-value": f"{g['label']}: {fmt(v)} {unit}"}))
        s.add(
            sc.Rect(
                X(float(med)) - 1.5,
                box_top,
                3,
                bh,
                "ink",
                None,
                attrs={"data-median": g["label"], "data-value": f"{g['label']}: median {fmt(med)} {unit}"},
            )
        )
    s.add(sc.Line(left, axis, right, axis, "ink", 1, role="axis"))
    for t in ticks:
        s.add(sc.Line(X(t), axis, X(t), axis + 6, "ink", 1, role="axis"))
        s.add(sc.Text(X(t), axis + 22, fmt(t), size, 500, fill="muted", anchor="middle"))
    s.add(sc.Text(right, axis + 42, unit, size, 500, fill="muted", anchor="end", role="axis-unit"))
    dot = "dot: one value, some dots overlap" if overlap else "dot: one value"
    s.add(sc.Text(f.x + 12, axis + 64, f"{dot}; box: middle half; line: median", 13, 400, fill="muted"))
    return s


def text(data, width, markdown):
    unit = data["unit"]
    rows = []
    for g in data["groups"]:
        q1, med, q3 = _stats(g["values"])
        rows.append((g["label"], len(g["values"]), fmt(med), fmt(q1), fmt(q3)))
    if markdown:
        lines = [f"Values in {unit}, per group.", ""]
        cells = [(a, n, m, f"{lo} to {hi}") for a, n, m, lo, hi in rows]
        lines += markdown_table(("Group", "n", "Median", "Middle half"), cells, (1, 2))
        lines += ["", "Values, lowest first:"]
        return lines + [f"- {g['label']}: {_values(g)}" for g in data["groups"]]
    lines = [f"Values in {unit}, per group."]
    for (a, n, m, lo, hi), g in zip(rows, data["groups"], strict=True):
        line = f"- {a}: n = {n}, median {m}, middle half {lo} to {hi}"
        lines += text_wrap(line, width, "  ")
        lines += text_wrap(f"  values, lowest first: {_values(g)}", width, "    ")
    return lines


def sample(rng: random.Random):
    limit = (
        rng.random() < 0.3
    )  # at every limit: most groups and values, the longest labels with runs of wide characters
    scale = rng.choice([1, 10, 0.1, 1000, 100000])
    shapes = []
    for _ in range(LIMITS["groups"] if limit else rng.choice([1, 2, 3, 4, 6])):
        n = LIMITS["values"] if limit else rng.choice([1, 2, 5, 13, 30, 60])
        mid = rng.uniform(5, 40) * scale
        spread = rng.choice([0, 0.1, 0.4, 1.5]) * mid
        shapes.append([round(mid + rng.gauss(0, spread), rng.choice([0, 1, 2])) for _ in range(n)])
    stems = ["v", "ver ", "version ", "Enterprise customers", "Enterprise onboarding flow", "baseline ", "x"]

    def make(share):
        groups = []
        for i, values in enumerate(shapes):
            tail = str(i + 1)
            room = LIMITS["label"] - len(tail)
            stem = wide(rng, room, share) if limit else rng.choice(stems)[:room]
            groups.append({"label": stem + tail, "values": values})
        unit = wide(rng, 20, share) if limit else rng.choice(["minutes", "$ per run", "tokens", "minutes per task"])
        return {"unit": unit, "groups": groups}

    return settle(make, lambda d: check(d, ""))


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: a group, by its label."""
    return name_list(g["label"] for g in data["groups"])

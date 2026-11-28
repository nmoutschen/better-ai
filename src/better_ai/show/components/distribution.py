"""Strip and box, for the spread of values: a strip of dots and a box per group, on one shared scale."""

from __future__ import annotations

import random

from .. import scene as sc
from ._common import Problem, fmt, is_num, percentile, ticks_fitting, wide

KIND = "distribution"
NAME = "Strip and box"
TASK = "the spread of values"
SIZE = (560, 400)
LIMITS = {"groups": 6, "values": 60, "label": 16}

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["unit", "groups"],
    "properties": {
        "unit": {"type": "string", "minLength": 1, "maxLength": 12},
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
    out, seen = [], set()
    for i, g in enumerate(data.get("groups", [])):
        at = f"groups[{i}]"
        if g["label"] in seen:
            out.append(Problem(f"{at}.label", f"{g['label']!r} names two groups", "give each group its own label"))
        seen.add(g["label"])
        for j, v in enumerate(g["values"]):
            if not is_num(v):
                out.append(Problem(f"{at}.values[{j}]", f"{v!r} is not a finite number", "a number"))
    return out


def _stats(values):
    s = sorted(values)
    return percentile(s, 0.25), percentile(s, 0.5), percentile(s, 0.75)


def scene(data, frame, point):
    s = sc.Scene(frame)
    f = frame
    unit, groups, names = data["unit"], data["groups"], set(point)
    size = 14
    allv = [v for g in groups for v in g["values"]]
    label_w = max(sc.text_width(g["label"], 16, 700) for g in groups)
    left = f.x + 12 + label_w + 12
    right = f.x + f.w - 24
    pad = 10
    ticks = ticks_fitting(min(allv), max(allv), right - left - 2 * pad, size=size)
    right = min(right, f.x + f.w - sc.FRAME_MARGIN - 2 - sc.text_width(fmt(ticks[-1]), size, 500) / 2 + pad)
    left = max(left, f.x + sc.FRAME_MARGIN + 2 + sc.text_width(fmt(ticks[0]), size, 500) / 2 - pad)
    lo, hi = ticks[0], ticks[-1]

    def X(v):
        return left + pad + (v - lo) / ((hi - lo) or 1) * (right - left - 2 * pad)

    top = f.y + 12
    row_h = min(72, (f.h - 76 - 8 - 12) / len(groups))
    axis = top + len(groups) * row_h + 8
    s.frame = sc.Box(f.x, f.y, f.w, axis + 76 - f.y)  # the frame fits its content
    bh = max(14, min(56, row_h - 24))
    lanes = max(1, int((bh - 2 * R) // LANE) + 1)
    order = sorted(range(lanes), key=lambda i: abs(i - (lanes - 1) / 2))  # lanes fill from the box centre outwards
    for k, g in enumerate(groups):
        row = top + k * row_h
        box_top = row + 22
        cy = box_top + bh / 2
        q1, med, q3 = _stats(g["values"])
        hot = g["label"] in names
        s.add(sc.Text(left - 12, cy + 5, g["label"], 16, 700, anchor="end"))
        s.add(
            sc.Text(
                f.x + 12,
                row + 14,
                f"n = {len(g['values'])}, median {fmt(round(med, 4))} {unit}",
                size,
                500,
            )
        )
        edge = ("terracotta", 2.5, "point") if hot else ("sand", 1, None)
        s.add(
            sc.Rect(
                X(q1),
                box_top,
                max(X(q3) - X(q1), 1),
                bh,
                "linen",
                edge[0],
                edge[1],
                role=edge[2],
                attrs={
                    "data-box": g["label"],
                    "data-value": f"{g['label']}: middle half {fmt(round(q1, 4))} to {fmt(round(q3, 4))} {unit}",
                },
            )
        )
        last = [-1e9] * lanes
        for v in sorted(g["values"]):
            x = X(v)
            free = [i for i in order if x - last[i] >= 2 * R + 1]
            lane = free[0] if free else max(order, key=lambda i: x - last[i])
            last[lane] = x
            y = cy + (lane - (lanes - 1) / 2) * LANE
            s.add(sc.Circle(x, y, R, "umber", attrs={"data-value": f"{g['label']}: {fmt(v)} {unit}"}))
        s.add(
            sc.Rect(
                X(med) - 1.5,
                box_top,
                3,
                bh,
                "ink",
                None,
                attrs={"data-median": g["label"], "data-value": f"{g['label']}: median {fmt(round(med, 4))} {unit}"},
            )
        )
    s.add(sc.Line(left, axis, right, axis, "ink", 1, role="axis"))
    for t in ticks:
        s.add(sc.Line(X(t), axis, X(t), axis + 6, "ink", 1, role="axis"))
        s.add(sc.Text(X(t), axis + 22, fmt(t), size, 500, fill="muted", anchor="middle"))
    s.add(sc.Text(right, axis + 42, unit, size, 500, fill="muted", anchor="end", role="axis-unit"))
    s.add(sc.Text(f.x + 12, axis + 64, "dot: one value; box: middle half; line: median", 13, 400, fill="muted"))
    return s


def text(data, width, markdown):
    unit = data["unit"]
    rows = []
    for g in data["groups"]:
        q1, med, q3 = _stats(g["values"])
        rows.append((g["label"], len(g["values"]), fmt(round(med, 4)), fmt(round(q1, 4)), fmt(round(q3, 4))))
    if markdown:
        lines = [
            f"Values in {unit}, per group.",
            "",
            "| Group | n | Median | Middle half |",
            "| --- | ---: | ---: | --- |",
        ]
        return lines + [f"| {a} | {n} | {m} | {lo} to {hi} |" for a, n, m, lo, hi in rows]
    lines = [f"Values in {unit}, per group."]
    for a, n, m, lo, hi in rows:
        line = f"- {a}: n = {n}, median {m}, middle half {lo} to {hi}"
        lines.append(line if len(line) <= width else line[: width - 1] + "…")
    return lines


def sample(rng: random.Random):
    limit = rng.random() < 0.3  # at every limit: most groups, most values, the longest and widest labels
    scale = rng.choice([1, 10, 0.1, 1000, 100000])
    unit = wide(rng, 12) if limit else rng.choice(["minutes", "$ per run", "tokens"])
    groups = []
    for i in range(LIMITS["groups"] if limit else rng.choice([1, 2, 3, 4, 6])):
        n = LIMITS["values"] if limit else rng.choice([1, 2, 5, 13, 30, 60])
        mid = rng.uniform(5, 40) * scale
        spread = rng.choice([0, 0.1, 0.4, 1.5]) * mid
        values = [round(mid + rng.gauss(0, spread), rng.choice([0, 1, 2])) for _ in range(n)]
        tail = str(i + 1)
        room = LIMITS["label"] - len(tail)
        stem = (
            wide(rng, room)
            if limit
            else rng.choice(
                ["v", "ver ", "version ", "old ", "new run ", "baseline of run ", "the second ", "baseline ", "x"]
            )[:room]
        )
        groups.append({"label": stem + tail, "values": values})
    return {"unit": unit, "groups": groups}

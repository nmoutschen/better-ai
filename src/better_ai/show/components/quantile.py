"""Quantile dots, for an uncertain outcome: each dot one equal share of the outcomes, past a threshold filled."""

from __future__ import annotations

import random

from .. import scene as sc
from ._common import Problem, axis_fitting, name_list, too_wide
from ._numbers import fmt, in_range
from ._sample import settle, wide

KIND = "quantile"
NAME = "Quantile dots"
TASK = "an uncertain outcome"
SIZE = (560, 400)
ORDER = 130  # the kind's place in the library
LIMITS = {"items": 30, "label": 30}
# What each field of the data means, by its path.
MEANINGS = {
    "unit": "the unit of the outcome",
    "values": "the outcomes, each one equal share of the chances",
    "threshold": "the line the reader judges the outcomes against",
    "threshold.value": "where it lies",
    "threshold.label": "what it is, such as a target",
}

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["unit", "values", "threshold"],
    "properties": {
        "unit": {"type": "string", "minLength": 1, "maxLength": 20},
        "values": {"type": "array", "minItems": 2, "maxItems": LIMITS["items"], "items": {"type": "number"}},
        "threshold": {
            "type": "object",
            "additionalProperties": False,
            "required": ["value"],
            "properties": {
                "value": {"type": "number"},
                "label": {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]},
            },
        },
    },
}

R_MAX, R_MIN, PAD = 13, 3, 16
HEAD = 44  # room above the dots for the threshold's value


def _layout(values, X, r):
    """Level of each sorted value so that no two dots of radius r touch, and how many levels it takes."""
    last, levels = [], []
    for v in sorted(values):
        x = X(v)
        for i, end in enumerate(last):
            if x - end >= 2 * r + 2:
                last[i] = x
                levels.append(i)
                break
        else:
            last.append(x)
            levels.append(len(last) - 1)
    return levels, len(last)


def _fit(values, X, avail):
    """The largest radius whose stacks fit in `avail` units of height, or None."""
    for r in range(R_MAX, R_MIN - 1, -1):
        levels, count = _layout(values, X, r)
        if count * (2 * r + 2) <= avail:
            return r, levels
    return None


def _scale(data, frame):
    f = frame
    t = data["threshold"]["value"]
    lo, hi = min(min(data["values"]), t), max(max(data["values"]), t)
    left, right = f.x + 24, f.x + f.w - 24
    ticks, left, right = axis_fitting(lo, hi, left, right, f, PAD)
    span = (ticks[-1] - ticks[0]) or 1

    def X(v):
        return left + PAD + (v - ticks[0]) / span * (right - left - 2 * PAD)

    return ticks, left, right, X


def _avail(frame):
    return frame.h - 76 - 2 - HEAD


def check(data, where):
    out = []
    if len(data["values"]) < 2:
        out.append(Problem("values", "one value is no spread of outcomes", "at least 2 values"))
    for j, v in enumerate(data["values"]):
        in_range(out, f"values[{j}]", v)
    if not in_range(out, "threshold.value", data["threshold"]["value"]):
        return out
    name = data["threshold"].get("label") or f"{fmt(data['threshold']['value'])} {data['unit']}"
    problem = too_wide("threshold.label", name, 15, 700, 255, "the threshold label")
    if problem:
        out.append(problem)
    if out:
        return out
    frame = sc.Box(0, 0, *SIZE)
    _, _, _, X = _scale(data, frame)
    if _fit(data["values"], X, _avail(frame)) is None:
        out.append(
            Problem(
                "values",
                "too many values fall at nearly the same place for their dots not to overlap",
                "fewer values, or values that differ more; or use distribution for many values",
            )
        )
    return out


def scene(data, frame, point):
    f = frame
    unit, values = data["unit"], data["values"]
    thr = data["threshold"]
    ticks, left, right, X = _scale(data, frame)
    r, levels = _fit(values, X, _avail(frame)) or (R_MIN, _layout(values, X, R_MIN)[0])
    stacks = max(levels) + 1
    axis = f.y + HEAD + stacks * (2 * r + 2) + 2  # the frame fits its content
    s = sc.Scene(sc.Box(f.x, f.y, f.w, axis + 76 - f.y))
    name = thr.get("label") or f"{fmt(thr['value'])} {unit}"
    # the point names the line by "threshold", its label or its value
    hot = bool({"threshold", name, fmt(thr["value"])} & set(point))
    lx = X(thr["value"])
    dots = []
    for v, lv in zip(sorted(values), levels, strict=True):
        late = v > thr["value"]
        cy = axis - 2 - r - lv * (2 * r + 2)
        dots.append(
            s.add(
                sc.Circle(
                    X(v),
                    cy,
                    r,
                    "series-1" if late else "background",
                    "series-1",
                    1.5,
                    attrs={"data-value": f"outcome: {fmt(v)} {unit}"},
                )
            )
        )
    # the threshold line stays in the gaps between the dots it passes
    blocked = sorted((d.cy - d.r - 1.5, d.cy + d.r + 1.5) for d in dots if abs(d.cx - lx) < d.r + 1.5)
    y, spans = f.y + 12, []
    for a, b in blocked:
        if a - y >= 4:
            spans.append((y, a))
        y = max(y, b)
    if axis - y >= 4:
        spans.append((y, axis))
    for a, b in spans:
        s.add(
            sc.Line(
                lx,
                a,
                lx,
                b,
                "highlight" if hot else "ink",
                2 if hot else 1.5,
                dash="5 4",
                role="point" if hot else None,
                attrs={"data-threshold": name, "data-value": f"threshold {fmt(thr['value'])} {unit}"},
            )
        )
    if lx + 8 + sc.text_width(name, 15, 700) <= f.x + f.w - 12:
        s.add(sc.Text(lx + 8, f.y + 26, name, 15, 700))
    else:
        s.add(sc.Text(lx - 8, f.y + 26, name, 15, 700, anchor="end"))
    s.add(sc.Line(left, axis, right, axis, "ink", 1, role="axis"))
    for t in ticks:
        s.add(sc.Line(X(t), axis, X(t), axis + 6, "ink", 1, role="axis"))
        s.add(sc.Text(X(t), axis + 22, fmt(t), 14, 500, fill="muted", anchor="middle"))
    s.add(sc.Text(right, axis + 42, unit, 14, 500, fill="muted", anchor="end", role="axis-unit"))
    key = f"each dot: 1 of {len(values)} equally likely; filled: past {name}"
    if sc.text_width(key, 13) > f.w - 36:
        key = f"each dot: 1 of {len(values)} equally likely; filled: past the line"
    s.add(sc.Text(f.x + 12, axis + 64, key, 13, 400, fill="muted"))
    return s


def text(data, width, markdown):
    values, unit, thr = sorted(data["values"]), data["unit"], data["threshold"]
    past = sum(v > thr["value"] for v in values)
    name = thr.get("label") or f"{fmt(thr['value'])} {unit}"
    said = unit if not thr.get("label") else f"{fmt(thr['value'])} {unit}"
    head = f"{past} of {len(values)} equally likely outcomes are past {name} ({said})."
    if markdown:
        return [head, "", "Outcomes, lowest first: " + ", ".join(fmt(v) for v in values) + "."]
    lines = [head, "Outcomes, lowest first:"]
    row = ""
    for v in values:
        piece = fmt(v) + ","
        if len(row) + len(piece) + 1 > width:
            lines.append(row)
            row = ""
        row = f"{row} {piece}".strip()
    return lines + [row.rstrip(",")]


def _attempt(rng, limit):
    n = LIMITS["items"] if limit else rng.choice([2, 3, 5, 10, 20, 30])
    mid = rng.uniform(5, 60) * rng.choice([1, 10, 0.1, 10000])
    spread = rng.choice([0.05, 0.2, 0.5]) * mid
    values = [round(mid + rng.gauss(0, spread), rng.choice([0, 1, 2])) for _ in range(n)]
    value = round(rng.uniform(min(values), max(values)), 1)
    has_label = limit or rng.random() < 0.7
    ordinary = rng.choice(["limit", "18 min", "cap", "Service level target", "the deadline"])

    def make(share):
        thr = {"value": value}
        if has_label:
            thr["label"] = wide(rng, LIMITS["label"], share) if limit else ordinary
        unit = wide(rng, 20, share) if limit else rng.choice(["minutes", "$", "tokens", "USD per run"])
        return {"unit": unit, "values": values, "threshold": thr}

    data = settle(make, lambda d: check(d, ""))
    return data if not check(data, "") else None


def sample(rng: random.Random):
    limit = rng.random() < 0.3  # at every limit: most values, the longest labels with runs of wide characters
    for _ in range(30):
        data = _attempt(rng, limit)
        if data:
            return data
    return {"unit": "minutes", "values": [float(i) for i in range(10)], "threshold": {"value": 6.5}}


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: the threshold, as `threshold`, by its label, or by its value as drawn,
    such as 1 or 0.25."""
    thr = data["threshold"]
    return name_list([("threshold", thr.get("label") or f"{fmt(thr['value'])} {data['unit']}", fmt(thr["value"]))])

"""Small multiples, for several series.

One small panel per series on the same scales, side by side to compare: every panel has the same value ticks and shows
its first and last step, and the metric with its unit is named once above them all.
"""

from __future__ import annotations

import random

from .. import scene as sc
from . import _common as c
from .bars import MIN_W, POOL

KIND = "multiples"
NAME = "Small multiples"
TASK = "several series"
SIZE = (600, 700)
LIMITS = {"series": 12, "points": 40, "label": 40, "x": 10}

_NAME = {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["metric", "unit", "x", "series"],
    "properties": {
        "metric": _NAME,
        "unit": {"type": "string", "minLength": 1, "maxLength": 20},
        "x": {
            "type": "array",
            "minItems": 2,
            "maxItems": LIMITS["points"],
            "items": {"type": ["string", "number"]},
        },
        "series": {
            "type": "array",
            "minItems": 1,
            "maxItems": LIMITS["series"],
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["label", "values"],
                "properties": {
                    "id": _NAME,
                    "label": _NAME,
                    "values": {
                        "type": "array",
                        "minItems": 2,
                        "maxItems": LIMITS["points"],
                        "items": {"type": "number"},
                    },
                },
            },
        },
    },
}
TS, TITLE = 12, 15
GAP = 14


def check(data, where):
    out = []
    xs = [str(v) for v in data.get("x") or []]
    if len(xs) < 2:
        out.append(c.Problem(f"{where}.x", f"{len(xs)} step", "at least 2 steps"))
    if len(set(xs)) != len(xs):
        out.append(c.Problem(f"{where}.x", "a step appears twice", "a different label for each step"))
    for i, v in enumerate(xs):
        if len(v) > LIMITS["x"]:
            out.append(
                c.Problem(
                    f"{where}.x[{i}]",
                    f"{len(v)} characters",
                    f"at most {LIMITS['x']} characters: a panel shows the first and the last step",
                )
            )
    series = data.get("series") or []
    c.unique_names(out, where, "series", series)
    for i, s in enumerate(series):
        vals = s.get("values") or []
        if len(vals) != len(xs):
            out.append(
                c.Problem(
                    f"{where}.series[{i}].values",
                    f"{len(vals)} values for {len(xs)} steps",
                    "one value for each step of x",
                )
            )
        for j, v in enumerate(vals):
            c.need_finite(out, f"{where}.series[{i}].values[{j}]", v)
    return out


def _build(data, W, point, extra):
    xs = [str(v) for v in data["x"]]
    series = data["series"]
    n = len(series)
    s = sc.Scene(sc.Box(0, 0, W, 10))
    vals = [v for sr in series for v in sr["values"]]
    ticks = c.nice_ticks(min(vals), max(vals), 3)
    ymin, ymax = ticks[0], ticks[-1]
    tickw = max(c.width(c.fmt(t), TS) for t in ticks)
    cols = 1 if n == 1 else 2
    pw = (W - 2 * c.PAD - GAP * (cols - 1)) / cols
    pitch = TITLE * c.LINE_H
    lasts = [c.fmt(sr["values"][-1]) for sr in series]
    titles = [
        c.wrap(sr["label"], TITLE, pw - 34 - c.width(v, TITLE, 700), 700) for sr, v in zip(series, lasts, strict=True)
    ]
    title_h = max(len(t) for t in titles) * pitch - (pitch - TITLE)
    plot_h = 90 + extra
    ph = 10 + title_h + 16 + plot_h + 12 + TS + 12
    y = c.PAD
    c.add_text(s, c.PAD, y + 13 * 0.8, f"{data['metric']} ({data['unit']})", 13, fill="muted", role="axis-unit")
    y += 13 + 16
    for k, sr in enumerate(series):
        px = c.PAD + (k % cols) * (pw + GAP)
        py = y + (k // cols) * (ph + GAP)
        s.add(sc.Rect(px, py, pw, ph, fill="cream", stroke="sand", role="panel"))
        if c.ref(sr, point):
            s.add(sc.Rect(px - 3, py - 3, pw + 6, ph + 6, fill=None, stroke="terracotta", width=2, role="point"))
        c.lines_block(s, px + 12, py + 10, titles[k], TITLE, weight=700, fill="heading")
        c.add_text(s, px + pw - 12, py + 10 + TITLE * 0.8, lasts[k], TITLE, weight=700, anchor="end", fill="heading")
        x0, x1 = px + 12 + tickw + 8, px + pw - 16
        top = py + 10 + title_h + 16
        bot = top + plot_h
        X = lambda i, x0=x0, x1=x1: x0 + i / (len(xs) - 1) * (x1 - x0)  # noqa: E731
        Y = lambda v, bot=bot: bot - (v - ymin) / (ymax - ymin) * plot_h  # noqa: E731
        for t in ticks:
            yy = Y(t)
            if t != ymin:
                s.add(sc.Line(x0, yy, x1, yy, stroke="line", width=1, role="grid"))
            c.add_text(s, x0 - 6, yy + TS * 0.3, c.fmt(t), TS, fill="muted", anchor="end", role="tick")
        s.add(sc.Line(x0, top, x0, bot, stroke="ink", width=1, role="axis"))
        s.add(sc.Line(x0, bot, x1, bot, stroke="ink", width=1, role="axis"))
        c.add_text(s, x0, bot + 10 + TS * 0.8, xs[0], TS, fill="muted", anchor="start", role="x-tick")
        c.add_text(s, x1, bot + 10 + TS * 0.8, xs[-1], TS, fill="muted", anchor="end", role="x-tick")
        pts = [(X(i), Y(v)) for i, v in enumerate(sr["values"])]
        s.add(
            sc.Path(
                pts,
                stroke="umber",
                width=2.5,
                role="value",
                attrs={"data-label": sr["label"], "data-value": ", ".join(c.fmt(v) for v in sr["values"])},
            )
        )
        for i in (0, len(pts) - 1):
            s.add(
                sc.Circle(
                    *pts[i],
                    3.5,
                    fill="umber",
                    role="value",
                    attrs={"data-value": c.fmt(sr["values"][i]), "data-label": xs[i]},
                )
            )
    rows = (n + cols - 1) // cols
    return s, y + rows * ph + (rows - 1) * GAP + c.PAD


def scene(data, frame, point):
    W = max(frame.w, MIN_W)
    fh = frame.h * W / frame.w
    s, h = _build(data, W, point, 0)
    if h < fh:
        rows = (len(data["series"]) + (1 if len(data["series"]) == 1 else 2) - 1) // (
            1 if len(data["series"]) == 1 else 2
        )
        s, h = _build(data, W, point, min((fh - h) / rows, 120))
    return c.place(s, frame, W, h)


def text(data, width, markdown):
    xs = [str(v) for v in data["x"]]
    head = [""] + xs
    rows = [[sr["label"]] + [c.fmt(v) for v in sr["values"]] for sr in data["series"]]
    return [f"{data['metric']} ({data['unit']}); one panel per series on the same scale."] + c.table_lines(
        head, rows, markdown
    )


def sample(rng: random.Random):
    n = rng.randint(1, LIMITS["series"])
    m = rng.randint(2, 12)
    base = rng.choice([1, 10, 100, 5000])
    xs = [f"v{i + 1}" for i in range(m)] if rng.random() < 0.5 else [str(2000 + i) for i in range(m)]
    series = []
    for j in range(n):
        v, vals = rng.uniform(0, base), []
        for _ in range(m):
            v += rng.uniform(-0.2, 0.2) * base
            vals.append(round(v, rng.choice([0, 1])))
        sr = {"label": c.rng_label(rng, 3, 36, POOL) + f" {j + 1}", "values": vals}
        if rng.random() < 0.3:
            sr["id"] = f"s{j + 1}"
        series.append(sr)
    return {"metric": c.rng_label(rng, 3, 30, POOL), "unit": c.rng_label(rng, 1, 12, POOL), "x": xs, "series": series}

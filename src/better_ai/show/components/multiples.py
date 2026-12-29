"""Small multiples, for several series.

One small panel per series on the same scales, side by side to compare: every panel has the same value ticks and shows
its first and last step, and the metric with its unit is named once above them all.
"""

from __future__ import annotations

import random

from .. import scene as sc
from . import _numbers as num
from . import _series as c
from ._common import duplicate_names, name_list, wrap
from ._sample import settle_draws

KIND = "multiples"
NAME = "Small multiples"
TASK = "several series"
SIZE = (600, 700)
ORDER = 140  # the kind's place in the library
LIMITS = {"series": 12, "x": 40, "values": 40, "label": 40}
# What each field of the data means, by its path.
MEANINGS = {
    "metric": "what is measured, named once above the panels",
    "unit": "its unit",
    "x": "the steps, in order, the same in every panel",
    "series": "one panel per series, on the same scales",
    "series.id": "a short name a highlight can use",
    "series.label": "the series",
    "series.values": "one value per step of `x`",
}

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
            "maxItems": LIMITS["x"],
            "items": {"type": ["string", "number"], "maxLength": 24},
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
                        "maxItems": LIMITS["values"],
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
        out.append(c.Problem("x", f"{len(xs)} step", "at least 2 steps"))
    if len(set(xs)) != len(xs):
        out.append(c.Problem("x", "a step appears twice", "a different label for each step"))
    series = data.get("series") or []
    out += duplicate_names("series", series)
    for i, s in enumerate(series):
        vals = s.get("values") or []
        if len(vals) != len(xs):
            out.append(
                c.Problem(
                    f"series[{i}].values",
                    f"{len(vals)} values for {len(xs)} steps",
                    "one value for each step of x",
                )
            )
        for j, v in enumerate(vals):
            num.in_range(out, f"series[{i}].values[{j}]", v)
    if not out:
        _, _, tickw, span = _panel(data, SIZE[0])
        w0, wl = c.width(xs[0], TS), c.width(xs[-1], TS)
        if w0 + wl + 12 > span:
            longer = 0 if w0 >= wl else len(xs) - 1
            per = max(w0, wl) / max(1, len(xs[longer]))
            over = round((w0 + wl + 12 - span) / per) + 1
            out.append(
                c.Problem(
                    f"x[{longer}]",
                    f"the first and last labels, {xs[0]!r} and {xs[-1]!r}, are {w0 + wl:.0f} units wide together; "
                    f"a panel's plot is {span:.0f} wide",
                    f"about {over} characters shorter in all",
                )
            )
    return out


def _panel(data, W):
    """Columns, panel width, the shared ticks, their widest label and the plot's width in a panel."""
    series = data["series"]
    vals = [v for sr in series for v in sr["values"]]
    ticks = num.nice_ticks(min(vals), max(vals), 3)
    tickw = max(c.width(num.fmt(t), TS) for t in ticks)
    cols = 1 if len(series) == 1 else 2
    pw = (W - 2 * c.PAD - GAP * (cols - 1)) / cols
    return cols, pw, tickw, pw - 36 - tickw


def _build(data, W, point, extra):
    xs = [str(v) for v in data["x"]]
    series = data["series"]
    n = len(series)
    s = sc.Scene(sc.Box(0, 0, W, 10))
    vals = [v for sr in series for v in sr["values"]]
    ticks = num.nice_ticks(min(vals), max(vals), 3)
    ymin, ymax = ticks[0], ticks[-1]
    cols, pw, tickw, _ = _panel(data, W)
    pitch = TITLE * c.LINE_H
    lasts = [num.fmt(sr["values"][-1]) for sr in series]
    titles = [
        wrap(sr["label"], TITLE, pw - 34 - c.width(v, TITLE, 700), 700) for sr, v in zip(series, lasts, strict=True)
    ]
    title_h = max(len(t) for t in titles) * pitch - (pitch - TITLE)
    plot_h = 90 + extra
    ph = 10 + title_h + 16 + plot_h + 12 + TS + 12
    y = c.PAD
    y = c.caption(s, f"{data['metric']} ({data['unit']})", 13, c.PAD, y, W) + 16
    for k, sr in enumerate(series):
        px = c.PAD + (k % cols) * (pw + GAP)
        py = y + (k // cols) * (ph + GAP)
        s.add(sc.Rect(px, py, pw, ph, fill="background", stroke="border", role="panel"))
        if c.ref(sr, point):
            s.add(sc.Rect(px - 3, py - 3, pw + 6, ph + 6, fill=None, stroke="highlight", width=2, role="point"))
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
                s.add(sc.Line(x0, yy, x1, yy, stroke="rule", width=1, role="grid"))
            c.add_text(s, x0 - 6, yy + TS * 0.3, num.fmt(t), TS, fill="muted", anchor="end", role="tick")
        s.add(sc.Line(x0, top, x0, bot, stroke="ink", width=1, role="axis"))
        s.add(sc.Line(x0, bot, x1, bot, stroke="ink", width=1, role="axis"))
        c.add_text(s, x0, bot + 10 + TS * 0.8, xs[0], TS, fill="muted", anchor="start", role="x-tick")
        c.add_text(s, x1, bot + 10 + TS * 0.8, xs[-1], TS, fill="muted", anchor="end", role="x-tick")
        pts = [(X(i), Y(v)) for i, v in enumerate(sr["values"])]
        s.add(
            sc.Path(
                pts,
                stroke="series-1",
                width=2.5,
                role="value",
                attrs={
                    "data-label": sr["label"],
                    "data-value": f"{sr['label']}: " + ", ".join(num.fmt(v) for v in sr["values"]),
                },
            )
        )
        for i in (0, len(pts) - 1):
            s.add(
                sc.Circle(
                    *pts[i],
                    3.5,
                    fill="series-1",
                    role="value",
                    attrs={"data-value": f"{sr['label']}, {xs[i]}: {num.fmt(sr['values'][i])}", "data-label": xs[i]},
                )
            )
    rows = (n + cols - 1) // cols
    return s, y + rows * ph + (rows - 1) * GAP + c.PAD


def scene(data, frame, point):
    W = max(frame.w, SIZE[0])  # the width `check` measures at: a narrower frame grows to it
    s, h = _build(data, W, point, 0)
    return c.place(s, frame, W, h)


def text(data, width, markdown):
    xs = [str(v) for v in data["x"]]
    head = [""] + xs
    rows = [[sr["label"]] + [num.fmt(v) for v in sr["values"]] for sr in data["series"]]
    return [f"{data['metric']} ({data['unit']}); one panel per series on the same scale."] + c.table_lines(
        head, rows, markdown
    )


def sample(rng: random.Random):
    return settle_draws(rng, _make, lambda data: check(data, "data"))


def _make(rng, easy):
    n = c.count(rng, 1, LIMITS["series"])
    m = c.count(rng, 2, LIMITS["x"])
    base = rng.choice([1, 10, 100, 5000, 10**8])
    r = 0 if easy else rng.random()
    if r < 0.3:
        xs = [f"v{i + 1}" for i in range(m)]
    elif r < 0.5:
        xs = ["".join(rng.choice(c.WIDE) for _ in range(4)) + f"{i:02d}" for i in range(m)]
    elif r < 0.7:
        xs = [f"Week of {i + 1} Jan" for i in range(m)]
    elif r < 0.85:
        months = [
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ]
        xs = [f"{months[i % 12]} {2025 + i // 12}" for i in range(m)]
    else:
        xs = [str(2000 + i) for i in range(m)]
    series = []
    for j in range(n):
        v, vals = rng.uniform(0, base), []
        for _ in range(m):
            v += rng.uniform(-0.2, 0.2) * base
            vals.append(round(v, rng.choice([0, 1])))
        sr = {"label": c.label(rng, j, LIMITS["label"]), "values": vals}
        if rng.random() < 0.3:
            sr["id"] = f"s{j + 1}"
        series.append(sr)
    return {"metric": c.name(rng, LIMITS["label"]), "unit": c.name(rng, 20), "x": xs, "series": series}


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: a series, by its id or label."""
    return name_list((it.get("id"), it["label"]) for it in data["series"])

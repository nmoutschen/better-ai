"""Line chart with notes, for a trend.

One to four series over an ordered axis whose steps are evenly spaced, each named at its end, with notes at chosen
points, tick values and a unit text on both axes.
"""

from __future__ import annotations

import random

from .. import scene as sc
from . import _numbers as num
from . import _series as c
from ._common import duplicate_names, name_list, wrap
from ._sample import note_words, settle_draws

KIND = "line"
NAME = "Line with notes"
TASK = "a trend"
SIZE = (600, 440)
ORDER = 90  # the kind's place in the library
LIMITS = {"series": 4, "x": 40, "values": 40, "notes": 6, "label": 40}
# What each field of the data means, by its path.
MEANINGS = {
    "unit": "the unit of the values",
    "x_name": "what the steps of the horizontal axis are, such as months",
    "x": "the steps, in order, evenly spaced",
    "series": "one line per series",
    "series.id": "a short name a highlight or a note can use",
    "series.label": "the series, named at its end",
    "series.values": "one value per step of `x`",
    "notes": "notes at chosen points",
    "notes.line": "the `id` or `label` of the series",
    "notes.at": "the step, one of the values of `x`",
    "notes.text": "the note",
}

_NAME = {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]}
_X = {"type": ["string", "number"]}
_XS = {"type": ["string", "number"], "maxLength": 24}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["unit", "x_name", "x", "series"],
    "properties": {
        "unit": _NAME,
        "x_name": _NAME,
        "x": {"type": "array", "minItems": 2, "maxItems": LIMITS["x"], "items": _XS},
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
        "notes": {
            "type": "array",
            "maxItems": LIMITS["notes"],
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["line", "at", "text"],
                "properties": {"line": _NAME, "at": _X, "text": {"type": "string", "minLength": 1, "maxLength": 160}},
            },
        },
    },
}
# Series colours: terracotta is the highlight's only, so the fourth series is linen drawn over an ink casing.
COLOURS = ["series-1", "series-2", "series-3", "series-4"]
TS, NS, LS, R = 13, 13, 14, 3.5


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
    for i, n in enumerate(data.get("notes") or []):
        if _series(series, n["line"]) is None:
            out.append(c.Problem(f"notes[{i}].line", f"no series {n['line']!r}", "the id or label of a series"))
        if str(n["at"]) not in xs:
            out.append(c.Problem(f"notes[{i}].at", f"{n['at']!r} is not a step of x", "one of the values of x"))
    if not out:
        _, x0, x1 = _axes(data, SIZE[0])
        w0, wl = c.width(xs[0], TS), c.width(xs[-1], TS)
        room = x1 - x0 - 12
        if (w0 + wl) / 2 > room:
            longer = 0 if w0 >= wl else len(xs) - 1
            per = max(w0, wl) / max(1, len(xs[longer]))
            over = round(((w0 + wl) / 2 - room) * 2 / per) + 1
            out.append(
                c.Problem(
                    f"x[{longer}]",
                    f"the first and last labels, {xs[0]!r} and {xs[-1]!r}, are {w0 + wl:.0f} units wide together; "
                    f"the plot is {x1 - x0:.0f} wide",
                    f"about {over} characters shorter in all",
                )
            )
    return out


def _series(series, name):
    for s in series:
        if name in (s.get("id"), s["label"]):
            return s
    return None


def _xticks(xs, X, x0, x1, size):
    """Indices of the steps whose labels are written: the first and last, and as many between as fit."""
    n = len(xs)
    wmax = max(c.width(str(v), size) for v in xs)
    pitch = (x1 - x0) / (n - 1)
    step = max(1, int((wmax + 16) / pitch) + (1 if (wmax + 16) % pitch else 0))
    idx = list(range(0, n, step))
    while len(idx) > 1 and X(n - 1) - X(idx[-1]) < wmax + 16:
        idx.pop()
    if idx[-1] != n - 1:
        idx.append(n - 1)
    return idx


def _gap(a, b):
    return max(a.x - (b.x + b.w), b.x - (a.x + a.w), a.y - (b.y + b.h), b.y - (a.y + a.h))


def _inflate(b, m):
    return sc.Box(b.x - m, b.y - m, b.w + 2 * m, b.h + 2 * m)


def _place_note(text, size, P, region, texts, segs, dots, leaders):
    """The best free box for a note beside the point P, and the leader to it; None when no place is free."""
    w, h = c.width(text, size, 700), size
    px, py = P
    for dist in (14, 26, 40, 56, 76, 100):
        spots = []
        for side in (-1, 1):
            y = py - dist - h if side < 0 else py + dist
            spots += [(px - w / 2, y), (px - 4, y), (px - w + 4, y)]
        spots += [(px + dist, py - h / 2), (px - dist - w, py - h / 2)]
        for bx, by in spots:
            box = sc.Box(bx, by, w, h)
            if bx < region.x or by < region.y or bx + w > region.x + region.w or by + h > region.y + region.h:
                continue
            if any(_gap(box, t) < 6 for t in texts):
                continue
            fat = _inflate(box, 2)
            if any(sc._clip(p, q, fat) for p, q in segs):
                continue
            if any(_gap(box, d) < 3 for d in dots):
                continue
            if any(sc._clip(a, b, fat) for a, b in leaders):
                continue
            ex, ey = min(max(px, bx), bx + w), min(max(py, by), by + h)
            if any(
                sc._clip((px, py), (ex, ey), d)
                for d in dots
                if abs(d.x + d.w / 2 - px) > 0.1 or abs(d.y + d.h / 2 - py) > 0.1
            ):
                continue
            ex, ey = min(max(px, bx), bx + w), min(max(py, by), by + h)
            vx, vy = ex - px, ey - py
            n = (vx * vx + vy * vy) ** 0.5 or 1
            start = (px + vx / n * (R + 1), py + vy / n * (R + 1))
            if any(sc._clip(start, (ex, ey), _inflate(t, -1)) for t in texts):
                continue
            if any(_cross(start, (ex, ey), a, b) for a, b in leaders):
                continue
            return box, start, (ex, ey)
    return None


def _cross(p1, p2, p3, p4):
    def ccw(a, b, c_):
        return (c_[1] - a[1]) * (b[0] - a[0]) - (b[1] - a[1]) * (c_[0] - a[0])

    d1, d2 = ccw(p1, p2, p3), ccw(p1, p2, p4)
    d3, d4 = ccw(p3, p4, p1), ccw(p3, p4, p2)
    return d1 * d2 < 0 and d3 * d4 < 0


def _axes(data, W):
    """The series name lines and the x of the plot's two sides: the layout the drawing and `check` share."""
    xs = [str(v) for v in data["x"]]
    vals = [v for sr in data["series"] for v in sr["values"]]
    ticks = num.nice_ticks(min(vals), max(vals), 4)
    tickw = max(c.width(num.fmt(t), TS) for t in ticks)
    lab = [wrap(sr["label"], LS, 0.24 * W, 700) for sr in data["series"]]
    rw = max(c.width(line, LS, 700) for ls in lab for line in ls)
    x0 = c.PAD + max(tickw + 12, c.width(xs[0], TS) / 2)
    x1 = W - c.PAD - max(rw + 16, c.width(xs[-1], TS) / 2)
    return lab, x0, x1


def _build(data, W, point, plot_h):
    xs = data["x"]
    series = data["series"]
    n = len(xs)
    s = sc.Scene(sc.Box(0, 0, W, 10))
    vals = [v for sr in series for v in sr["values"]]
    ticks = num.nice_ticks(min(vals), max(vals), 4)
    ymin, ymax = ticks[0], ticks[-1]
    hl = [c.ref(sr, point) for sr in series]
    lab, x0, x1 = _axes(data, W)
    X = lambda i: x0 + i / (n - 1) * (x1 - x0)  # noqa: E731
    pitch = LS * c.LINE_H
    hs = [len(ls) * pitch - (pitch - LS) for ls in lab]
    plot_h = max(plot_h, sum(hs) + 8 * (len(series) + 1))
    top = c.caption(s, data["unit"], TS, c.PAD, c.PAD, W) + 14
    bot = top + plot_h
    Y = lambda v: bot - (v - ymin) / (ymax - ymin) * plot_h  # noqa: E731
    texts, segs, dots = [], [], []
    for t in ticks:
        yy = Y(t)
        if t != ymin:
            s.add(sc.Line(x0, yy, x1, yy, stroke="rule", width=1, role="grid"))
        s.add(sc.Line(x0 - 4, yy, x0, yy, stroke="ink", width=1, role="axis"))
        tx = c.add_text(s, x0 - 8, yy + TS * 0.3, num.fmt(t), TS, fill="muted", anchor="end", role="tick")
        texts.append(sc.shape_box(tx))
    s.add(sc.Line(x0, top, x0, bot, stroke="ink", width=1, role="axis"))
    s.add(sc.Line(x0, bot, x1, bot, stroke="ink", width=1, role="axis"))
    for i in _xticks(xs, X, x0, x1, TS):
        s.add(sc.Line(X(i), bot, X(i), bot + 4, stroke="ink", width=1, role="axis"))
        tx = c.add_text(s, X(i), bot + 16 + TS * 0.8, str(xs[i]), TS, fill="muted", anchor="middle", role="x-tick")
        texts.append(sc.shape_box(tx))
    y_end = c.caption(s, data["x_name"], TS, x1, bot + 16 + TS + 10, W, anchor="end")

    single = len(series) == 1
    for k, sr in enumerate(series):
        pts = [(X(i), Y(v)) for i, v in enumerate(sr["values"])]
        colour = "highlight" if hl[k] else COLOURS[k % len(COLOURS)]
        segs += list(zip(pts, pts[1:], strict=False))
        if colour == "series-4":
            s.add(sc.Path(pts, stroke="ink", width=4.5))  # the casing that shows a linen line on cream
        s.add(
            sc.Path(
                pts,
                stroke=colour,
                width=3.5 if hl[k] else 2.5,
                role="point" if hl[k] else "value",
                attrs={
                    "data-label": sr["label"],
                    "data-value": f"{sr['label']}: " + ", ".join(num.fmt(v) for v in sr["values"]),
                },
            )
        )  # noqa: E501
        if single:
            for (px, py), v, xl in zip(pts, sr["values"], xs, strict=True):
                s.add(
                    sc.Circle(
                        px,
                        py,
                        R,
                        fill="series-1",
                        role="value",
                        attrs={"data-value": f"{sr['label']}, {xl}: {num.fmt(v)}", "data-label": str(xl)},
                    )
                )
                dots.append(sc.Box(px - R, py - R, 2 * R, 2 * R))
    # series names at their ends
    from .slope import _dodge

    ends = [Y(sr["values"][-1]) for sr in series]
    ys = _dodge(ends, hs, top, bot)
    for k in range(len(series)):
        if abs(ys[k] - ends[k]) > 1:
            s.add(sc.Line(x1 + 4, ends[k], x1 + 13, ys[k], stroke="border", width=1))
        for j, line in enumerate(lab[k]):
            tx = c.add_text(
                s,
                x1 + 14,
                ys[k] - hs[k] / 2 + j * pitch + LS * 0.8,
                line,
                LS,
                weight=700 if hl[k] else 400,
                fill="heading" if hl[k] else "ink",
            )
            texts.append(sc.shape_box(tx))
    # notes at points, beside them where there is room, else listed under the chart
    region = sc.Box(x0 + 3, top, x1 - x0 - 3, plot_h - 3)
    leaders, listed = [], []
    for note in data.get("notes") or []:
        sr = _series(series, note["line"])
        i = [str(v) for v in xs].index(str(note["at"]))
        P = (X(i), Y(sr["values"][i]))
        found = _place_note(note["text"], NS, P, region, texts, segs, dots, leaders)
        if not found:
            of = "" if len(series) == 1 else f" ({sr['label']})"
            listed.append(f"{note['at']}{of}: {note['text']}")
            continue
        box, a, b = found
        s.add(sc.Line(a[0], a[1], b[0], b[1], stroke="ink", width=1))
        leaders.append((a, b))
        tx = c.add_text(s, box.x, box.y + NS * 0.8, note["text"], NS, weight=700, fill="heading", role="note")
        texts.append(sc.shape_box(tx))
    for line in listed:
        y_end = c.lines_block(s, c.PAD, y_end + 6, wrap(line, NS, W - 2 * c.PAD), NS, fill="ink", role="note") - 0
    return s, y_end + c.PAD


def scene(data, frame, point):
    W = max(frame.w, SIZE[0])  # the width `check` measures at: a narrower frame grows to it
    s, h = _build(data, W, point, 260)
    return c.place(s, frame, W, h)


def text(data, width, markdown):
    xs = [str(v) for v in data["x"]]
    head = [data["x_name"]] + [sr["label"] for sr in data["series"]]
    rows = [[xs[i]] + [num.fmt(sr["values"][i]) for sr in data["series"]] for i in range(len(xs))]
    out = [f"Unit: {data['unit']}."] + c.table_lines(head, rows, markdown)
    for n in data.get("notes") or []:
        out.append(f"At {n['at']} ({_series(data['series'], n['line'])['label']}): {n['text']}")
    return out


def sample(rng: random.Random):
    return settle_draws(rng, _make, lambda data: check(data, "data"))


def _make(rng, easy):
    n = c.count(rng, 2, LIMITS["x"])
    k = c.count(rng, 1, LIMITS["series"])
    base = rng.choice([1, 10, 100, 5000, 10**8])
    r = 0 if easy else rng.random()
    if r < 0.3:
        xs = [str(i + 1) for i in range(n)]
    elif r < 0.5:
        xs = ["".join(rng.choice(c.WIDE) for _ in range(9)) + str(i % 10) + str(i // 10) for i in range(n)]
    elif r < 0.7:
        xs = [f"2025-01-{i + 1:02d}T10:00" for i in range(n)]
    elif r < 0.85:
        xs = [f"Week of {i + 1} Jan" for i in range(n)]
    else:
        xs = [c.rng_label(rng, 2, 14) + f" {i}" for i in range(n)]
    xs = [x[:24] for x in xs]
    series = []
    for j in range(k):
        v, vals = rng.uniform(0, base), []
        for _ in range(n):
            v += rng.uniform(-0.2, 0.2) * base
            vals.append(round(v, rng.choice([0, 1])))
        sr = {"label": c.label(rng, j, LIMITS["label"]), "values": vals}
        if rng.random() < 0.3:
            sr["id"] = f"s{j + 1}"
        series.append(sr)
    notes = []
    for _ in range(c.count(rng, 0, LIMITS["notes"])):
        sr = rng.choice(series)
        notes.append({"line": sr.get("id", sr["label"]), "at": rng.choice(xs), "text": note_words(rng, c.POOL, 12, 12)})
    return {
        "unit": c.name(rng, LIMITS["label"]),
        "x_name": c.name(rng, LIMITS["label"]),
        "x": xs,
        "series": series,
        "notes": notes,
    }


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: a series, by its id or label."""
    return name_list((it.get("id"), it["label"]) for it in data["series"])

"""Slope chart, for change between two states.

One line per item from its value in the first state to its value in the second, the name and value at both ends, the
change on the right label, and the metric with its unit named at the top. Labels that would touch are moved apart and
joined to their line's end by a short leader.
"""

from __future__ import annotations

import random

from .. import scene as sc
from . import _numbers as num
from . import _series as c
from ._common import duplicate_names, name_list, wrap
from ._sample import settle_draws

KIND = "slope"
NAME = "Slope chart"
TASK = "change between two states"
SIZE = (600, 560)
ORDER = 80  # the kind's place in the library
LIMITS = {"items": 30, "label": 40}
# What each field of the data means, by its path.
MEANINGS = {
    "metric": "what is measured",
    "unit": "its unit",
    "from": "the first state, such as a year",
    "to": "the second state",
    "items": "one line per item",
    "items.id": "a short name a highlight can use",
    "items.label": "the item",
    "items.before": "its value in the first state",
    "items.after": "its value in the second state",
}

_NAME = {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["metric", "unit", "from", "to", "items"],
    "properties": {
        "metric": _NAME,
        "unit": {"type": "string", "minLength": 1, "maxLength": 20},
        "from": {"type": "string", "minLength": 1, "maxLength": 24},
        "to": {"type": "string", "minLength": 1, "maxLength": 24},
        "items": {
            "type": "array",
            "minItems": 1,
            "maxItems": LIMITS["items"],
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["label", "before", "after"],
                "properties": {
                    "id": _NAME,
                    "label": _NAME,
                    "before": {"type": "number"},
                    "after": {"type": "number"},
                },
            },
        },
    },
}
SIZE_LABEL = 14
GAP = 8


def check(data, where):
    out = []
    items = data.get("items") or []
    out += duplicate_names("items", items)
    for i, it in enumerate(items):
        for key in ("before", "after"):
            num.in_range(out, f"items[{i}].{key}", it.get(key))
    if data.get("from") == data.get("to"):
        out.append(c.Problem("to", "names the same state as from", "two different states"))
    if not out:
        _, _, xa, xb = _columns(data, SIZE[0])
        wf, wt = (c.width(data[k], SIZE_LABEL, 700) for k in ("from", "to"))
        room = xb - xa - 12
        if (wf + wt) / 2 > room:
            longer = "from" if wf >= wt else "to"
            per = max(wf, wt) / max(1, len(data[longer]))
            over = round(((wf + wt) / 2 - room) * 2 / per) + 1
            out.append(
                c.Problem(
                    longer,
                    f"the two state names are {wf + wt:.0f} units wide as column heads; the columns are {xb - xa:.0f} apart",
                    f"about {over} characters shorter in all, as short names for the states",
                )
            )
    return out


def _dodge(centres, heights, lo, hi):
    """Block centres moved apart to keep GAP between blocks, in order, inside [lo, hi] when they fit there."""
    order = sorted(range(len(centres)), key=lambda i: centres[i])
    pos = {}
    prev = None
    for i in order:
        p = max(centres[i], lo + heights[i] / 2)
        if prev is not None:
            p = max(p, pos[prev] + (heights[prev] + heights[i]) / 2 + GAP)
        pos[i], prev = p, i
    nxt = None
    for i in reversed(order):
        p = min(pos[i], hi - heights[i] / 2)
        if nxt is not None:
            p = min(p, pos[nxt] - (heights[nxt] + heights[i]) / 2 - GAP)
        pos[i], nxt = p, i
    return [pos[i] for i in range(len(centres))]


def _columns(data, W):
    """The label lines at both ends and the x of the two columns: the layout the drawing and `check` share."""
    items = data["items"]
    S = SIZE_LABEL
    cap = 0.34 * W
    deltas = [num.difference(it["before"], it["after"]) for it in items]
    left = [f"{it['label']}  {num.fmt(it['before'])}" for it in items]
    right = [f"{num.fmt(it['after'])}  {it['label']}  {num.signed(d)}" for it, d in zip(items, deltas, strict=True)]
    lw_lines = [wrap(t, S, cap, 700) for t in left]
    rw_lines = [wrap(t, S, cap, 700) for t in right]
    lw = max(c.width(line, S, 700) for ls in lw_lines for line in ls)
    rw = max(c.width(line, S, 700) for ls in rw_lines for line in ls)
    xa = max(c.PAD + lw + 12, c.PAD + c.width(data["from"], S, 700) / 2)
    xb = min(W - c.PAD - rw - 12, W - c.PAD - c.width(data["to"], S, 700) / 2)
    return lw_lines, rw_lines, xa, xb


def _build(data, W, point, ph_min):
    items = data["items"]
    S = SIZE_LABEL
    s = sc.Scene(sc.Box(0, 0, W, 10))
    pitch = S * c.LINE_H
    lw_lines, rw_lines, xa, xb = _columns(data, W)

    y = c.PAD
    y = c.caption(s, f"{data['metric']} ({data['unit']})", 13, (xa + xb) / 2, y, W, anchor="middle") + 14
    c.add_text(s, xa, y + S * 0.8, data["from"], S, weight=700, anchor="middle", fill="heading")
    c.add_text(s, xb, y + S * 0.8, data["to"], S, weight=700, anchor="middle", fill="heading")
    top = y + S + 14
    lh = [len(ls) * pitch - (pitch - S) for ls in lw_lines]
    rh = [len(ls) * pitch - (pitch - S) for ls in rw_lines]
    need = max(sum(lh), sum(rh)) + GAP * (len(items) + 1)
    ph = max(ph_min, need, 200)
    bot = top + ph
    vals = [v for it in items for v in (it["before"], it["after"])]
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1
    Y = lambda v: bot - (v - lo) / span * (bot - top) if hi != lo else (top + bot) / 2  # noqa: E731
    s.add(sc.Line(xa, top - 6, xa, bot + 6, stroke="rule", width=1, role="axis"))
    s.add(sc.Line(xb, top - 6, xb, bot + 6, stroke="rule", width=1, role="axis"))
    ly = _dodge([Y(it["before"]) for it in items], lh, top, bot)
    ry = _dodge([Y(it["after"]) for it in items], rh, top, bot)
    for i, it in enumerate(items):
        hl = c.ref(it, point)
        ya, yb = Y(it["before"]), Y(it["after"])
        s.add(
            sc.Line(
                xa,
                ya,
                xb,
                yb,
                stroke="highlight" if hl else "series-1",
                width=3 if hl else 2,
                role="point" if hl else "value",
                attrs={
                    "data-value": f"{it['label']}: {num.fmt(it['before'])} to {num.fmt(it['after'])}",
                    "data-label": it["label"],
                },
            )
        )  # noqa: E501
        for lines, yy, yc, x, anchor, sign in (
            (lw_lines[i], ya, ly[i], xa - 10, "end", -1),
            (rw_lines[i], yb, ry[i], xb + 10, "start", 1),
        ):
            h = len(lines) * pitch - (pitch - S)
            if abs(yc - yy) > 1:
                s.add(sc.Line(xa + sign * 2 if sign < 0 else xb + 2, yy, x + sign * 1, yc, stroke="border", width=1))
            for j, line in enumerate(lines):
                c.add_text(
                    s,
                    x,
                    yc - h / 2 + j * pitch + S * 0.8,
                    line,
                    S,
                    anchor=anchor,
                    weight=700 if hl else 400,
                    fill="heading" if hl else "ink",
                )
    return s, bot + 6 + c.PAD


def scene(data, frame, point):
    W = max(frame.w, SIZE[0])  # the width `check` measures at: a narrower frame grows to it
    s, h = _build(data, W, point, 0)
    return c.place(s, frame, W, h)


def text(data, width, markdown):
    rows = []
    for it in sorted(data["items"], key=lambda it: -abs(num.difference(it["before"], it["after"]))):
        change = num.signed(num.difference(it["before"], it["after"]))
        rows.append([it["label"], num.fmt(it["before"]), num.fmt(it["after"]), change])
    head = ["Item", data["from"], data["to"], "Change"]
    return [
        f"{data['metric']} ({data['unit']}), {data['from']} to {data['to']}; largest change first."
    ] + c.table_lines(head, rows, markdown)


def sample(rng: random.Random):
    return settle_draws(rng, _make, lambda data: check(data, "data"))


def _make(rng, easy):
    n = c.count(rng, 1, LIMITS["items"])
    base = rng.choice([1, 10, 100, 5000, 10**7])
    items = []
    for i in range(n):
        a = round(rng.uniform(-0.3, 1) * base, rng.choice([0, 1]))
        b = round(a + rng.uniform(-0.4, 0.4) * base, rng.choice([0, 1])) if rng.random() < 0.9 else a
        if rng.random() < 0.1:
            a, b = c.number(rng, base), -c.number(rng, base)
        it = {"label": c.label(rng, i, LIMITS["label"] if not easy else 20), "before": a, "after": b}
        if rng.random() < 0.3:
            it["id"] = f"item{i + 1}"
        items.append(it)
    long = c.rng_label(rng, 24, 24)
    states = [
        ("Before", "After"),
        ("v1", "v2"),
        ("2024", "2025"),
        (c.name(rng, 8), c.name(rng, 7) + "!"),
        (long, "Now"),
        ("Then", long[::-1].strip() or "x"),
    ]
    a, b = rng.choice(states[:3] if easy else states)
    return {
        "metric": c.name(rng, LIMITS["label"]),
        "unit": c.name(rng, 20),
        "from": a,
        "to": b,
        "items": items,
    }


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: an item, by its id or label."""
    return name_list((it.get("id"), it["label"]) for it in data["items"])

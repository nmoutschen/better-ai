"""Dot plot, for values compared across items.

One dot per item on a shared value axis from zero, sorted by value unless the data says to keep its order, with the
value at each dot and the unit on the axis.
"""

from __future__ import annotations

import random

from .. import scene as sc
from . import _numbers as num
from . import _series as c
from ._common import duplicate_names, name_list, wrap

KIND = "dotplot"
NAME = "Dot plot"
TASK = "values compared across items"
SIZE = (600, 560)
ORDER = 60  # the kind's place in the library
LIMITS = {"items": 30, "label": 40}
# What each field of the data means, by its path.
MEANINGS = {
    "unit": "the unit of the values",
    "keep_order": "`true` to keep the items in the order given instead of sorting them by value",
    "items": "one dot per item",
    "items.id": "a short name a highlight can use",
    "items.label": "the item",
    "items.value": "its value",
}

_NAME = {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["unit", "items"],
    "properties": {
        "unit": _NAME,
        "keep_order": {"type": "boolean"},
        "items": {
            "type": "array",
            "minItems": 1,
            "maxItems": LIMITS["items"],
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["label", "value"],
                "properties": {"id": _NAME, "label": _NAME, "value": {"type": "number", "minimum": 0}},
            },
        },
    },
}


def check(data, where):
    out = []
    items = data.get("items") or []
    out += duplicate_names("items", items)
    for i, it in enumerate(items):
        if num.in_range(out, f"items[{i}].value", it.get("value")) and it["value"] < 0:
            out.append(
                c.Problem(
                    f"items[{i}].value",
                    f"{it['value']} is below zero",
                    "a value of 0 or more: the axis starts at zero",
                )
            )
    return out


def _ordered(data):
    items = list(data["items"])
    return items if data.get("keep_order") else sorted(items, key=lambda it: -it["value"])


def _build(data, W, point, gap):
    items = _ordered(data)
    LS, TS, VS, R, RING = 15, 13, 15, 6, 11
    s = sc.Scene(sc.Box(0, 0, W, 10))
    ticks = num.nice_ticks(0, max(it["value"] for it in items) or 1, 4)
    top = ticks[-1]
    lab = [wrap(it["label"], LS, 0.36 * W, 700) for it in items]
    lw = max(c.width(line, LS, 700) for ls in lab for line in ls)
    vw = max(c.width(num.fmt(it["value"]), VS, 700) for it in items)
    x0 = c.PAD + lw + 14
    x1 = W - c.PAD - max(RING + 6 + vw, c.width(num.fmt(ticks[-1]), TS) / 2)
    L = x1 - x0
    ticks = num.fit_ticks(0, max(it["value"] for it in items) or 1, L * 0.9, TS)
    top = ticks[-1]
    pitch = LS * c.LINE_H
    rows, y = [], c.PAD + 4
    for ls in lab:
        h = max(len(ls) * pitch, 2 * RING)
        rows.append(y + h / 2)
        y += h + gap
    y -= gap
    axis_y = y + 10
    for v in ticks[1:]:
        x = x0 + v / top * L
        s.add(sc.Line(x, c.PAD, x, axis_y, stroke="rule", width=1, role="grid"))
    for i, it in enumerate(items):
        cy = rows[i]
        block = cy - len(lab[i]) * pitch / 2
        hl = c.ref(it, point)
        for j, line in enumerate(lab[i]):
            c.add_text(
                s,
                x0 - 14,
                block + j * pitch + LS * 0.8,
                line,
                LS,
                anchor="end",
                weight=700 if hl else 400,
                fill="heading" if hl else "ink",
            )
        cx = x0 + it["value"] / top * L
        s.add(sc.Line(x0, cy, cx, cy, stroke="border", width=1.5))
        s.add(
            sc.Circle(
                cx,
                cy,
                R,
                fill="series-1",
                role="value",
                attrs={"data-value": f"{it['label']}: {num.fmt(it['value'])} {data['unit']}"},
            )
        )
        if hl:
            s.add(sc.Circle(cx, cy, RING, fill=None, stroke="highlight", width=2, role="point"))
        c.add_text(s, cx + RING + 6, cy + VS * 0.35, num.fmt(it["value"]), VS, weight=700, fill="heading")
    s.add(sc.Line(x0, c.PAD, x0, axis_y, stroke="ink", width=1.5, role="axis"))
    s.add(sc.Line(x0, axis_y, x1, axis_y, stroke="ink", width=1, role="axis"))
    for v in ticks:
        x = x0 + v / top * L
        s.add(sc.Line(x, axis_y, x, axis_y + 5, stroke="ink", width=1, role="axis"))
        c.add_text(s, x, axis_y + 9 + TS * 0.8, num.fmt(v), TS, fill="muted", anchor="middle", role="tick")
    bottom = c.caption(s, data["unit"], TS, x1, axis_y + 9 + TS + 12, W, anchor="end")
    return s, bottom + c.PAD


def scene(data, frame, point):
    W = max(frame.w, SIZE[0])  # the width `check` measures at: a narrower frame grows to it
    s, h = _build(data, W, point, 10)
    return c.place(s, frame, W, h)


def text(data, width, markdown):
    rows = [[it["label"], num.fmt(it["value"])] for it in _ordered(data)]
    note = "kept in the order given" if data.get("keep_order") else "largest first"
    return [f"Unit: {data['unit']}. Axis starts at zero; {note}."] + c.table_lines(["Item", "Value"], rows, markdown)


def sample(rng: random.Random):
    n = c.count(rng, 1, LIMITS["items"])
    scale = rng.choice([5, 31, 100, 2500])
    items = []
    for i in range(n):
        it = {"label": c.label(rng, i, LIMITS["label"]), "value": c.number(rng, scale)}
        if rng.random() < 0.3:
            it["id"] = f"item{i + 1}"
        items.append(it)
    data = {"unit": c.name(rng, LIMITS["label"]), "items": items}
    if rng.random() < 0.3:
        data["keep_order"] = True
    return data


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: an item, by its id or label."""
    return name_list((it.get("id"), it["label"]) for it in data["items"])

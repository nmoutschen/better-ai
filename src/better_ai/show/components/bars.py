"""Segmented bars, for a total and its make-up.

Items with one value, or segments over a fixed ordered category list with a legend; the value on each segment, the
total at the bar's end, a note under each bar, an item with value null drawn as a short dashed bar marked pending
(never zero), a zero baseline and a value axis with its unit, and an optional change bracket between two totals.
"""

from __future__ import annotations

import random
from decimal import ROUND_CEILING

from .. import scene as sc
from . import _numbers as num
from . import _series as c
from ._common import duplicate_names, name_list, wrap
from ._sample import note_words, settle_draws

KIND = "bars"
NAME = "Segmented bars"
TASK = "a total and its make-up"
SIZE = (600, 640)
ORDER = 70  # the kind's place in the library
LIMITS = {"items": 30, "label": 40, "note": 12, "categories": 4, "segments": 4}
# What each field of the data means, by its path.
MEANINGS = {
    "unit": "the unit of the values",
    "categories": "the parts each bar is split into, in order, when the bars have `segments`",
    "items": "one bar per item",
    "items.id": "a short name a highlight or `change` can use",
    "items.label": "the item",
    "items.value": "the bar's total when it is not split; `null` for a value still pending, drawn dashed",
    "items.segments": "the value of each part, in the order of `categories`, instead of `value`",
    "items.note": "a note under the bar",
    "change": "a bracket between two bars that shows the change from one total to the other",
    "change.from": "the `id` or `label` of the first bar",
    "change.to": "the `id` or `label` of the second bar",
}

_ID = {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["unit", "items"],
    "properties": {
        "unit": {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]},
        "categories": {
            "type": "array",
            "minItems": 2,
            "maxItems": LIMITS["categories"],
            "items": {"type": "string", "minLength": 1, "maxLength": 20},
        },
        "items": {
            "type": "array",
            "minItems": 1,
            "maxItems": LIMITS["items"],
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["label"],
                "properties": {
                    "id": _ID,
                    "label": _ID,
                    "value": {"type": ["number", "null"], "minimum": 0},
                    "segments": {
                        "type": "array",
                        "maxItems": LIMITS["segments"],
                        "items": {"type": "number", "minimum": 0},
                    },
                    "note": {"type": "string", "maxLength": 160},
                },
            },
        },
        "change": {
            "type": "object",
            "additionalProperties": False,
            "required": ["from", "to"],
            "properties": {"from": _ID, "to": _ID},
        },
    },
}

FILLS = ["series-1", "series-3", "series-4", "series-2"]  # the categories in order
ON = {"series-1": "on-primary", "series-2": "on-primary", "series-3": "heading", "series-4": "ink"}
BAR_H = 26


def _total(it):
    """The bar's total as written, exact, or None when pending."""
    if "segments" in it:
        return num.total(it["segments"])
    return None if it.get("value") is None else num.exact(it["value"])


def _find(items, name):
    for it in items:
        if name in (it.get("id"), it["label"]):
            return it
    return None


def check(data, where):
    out = []
    items = data.get("items") or []
    cats = data.get("categories") or []
    if len(set(cats)) != len(cats):
        out.append(c.Problem("categories", "a category name appears twice", "a different name for each"))
    out += duplicate_names("items", items)
    totals = []
    for i, it in enumerate(items):
        at = f"items[{i}]"
        has_v, has_s = "value" in it, "segments" in it
        if has_v == has_s:
            out.append(c.Problem(at, "has both value and segments, or neither", "one of value or segments"))
            continue
        if has_v:
            v = it["value"]
            if v is None:
                continue
            if not num.in_range(out, f"{at}.value", v):
                continue
            if v < 0:
                out.append(c.Problem(f"{at}.value", f"{v} is below zero", "a value of 0 or more: bars start at zero"))
            else:
                totals.append(v)
            continue
        seg = it["segments"]
        if not isinstance(seg, list) or len(seg) != len(cats):
            out.append(
                c.Problem(
                    f"{at}.segments",
                    f"{len(seg) if isinstance(seg, list) else seg!r} segments for {len(cats)} categories",
                    "one segment per category, in the order of categories",
                )
            )
            continue
        ok = all(num.in_range(out, f"{at}.segments[{j}]", v) for j, v in enumerate(seg))
        if ok and any(v < 0 for v in seg):
            out.append(c.Problem(f"{at}.segments", "a segment is below zero", "segments of 0 or more"))
        elif ok:
            totals.append(sum(seg))
    change = data.get("change")
    if change:
        for end in ("from", "to"):
            it = _find(items, change[end])
            if it is None:
                out.append(c.Problem(f"change.{end}", f"no item {change[end]!r}", "the id or label of an item"))
            elif _total(it) is None:
                out.append(c.Problem(f"change.{end}", f"{change[end]!r} is pending", "an item with a value"))
        if change["from"] == change["to"] or (
            _find(items, change["from"]) is not None and _find(items, change["from"]) is _find(items, change["to"])
        ):
            out.append(c.Problem("change.to", "is the item change.from names", "two different items"))
    if not out:
        out += _narrow(data)
    return out


def _narrow(data):
    """A segment too narrow to hold its value, measured as the drawing lays it out at the kind's width."""
    m = _metrics(data, SIZE[0])
    out = []
    for i, it in enumerate(data["items"]):
        for j, v in enumerate(it.get("segments") or []):
            w = v / m["axis_max"] * m["L"]
            if v > 0 and w < _need(v):
                out.append(
                    c.Problem(
                        f"items[{i}].segments[{j}]",
                        f"{num.fmt(v)} is drawn {w:.0f} units wide, too narrow for its value ({_need(v):.0f} needed)",
                        f"at least {num.fmt(_least(data, i, j))}, fewer digits, or its own bar",
                    )
                )
    return out


def _need(v):
    return c.width(num.fmt(v), VS, 700) + 6


def _least(data, i, j):
    """A value, of two digits, that fits in place of segment `j` of item `i`: measured again with it in place, as a
    longer segment can lengthen the axis and a longer text needs more room."""
    value = data["items"][i]["segments"][j]
    for _ in range(20):
        items = list(data["items"])
        segments = list(items[i]["segments"])
        segments[j] = value
        items[i] = {**items[i], "segments": segments}
        m = _metrics({**data, "items": items}, SIZE[0])
        if value / m["axis_max"] * m["L"] >= _need(value):
            break
        least = num.exact(max(_need(value) / m["L"] * m["axis_max"], value * 1.05))
        value = float(least.quantize(num.exact(1).scaleb(least.adjusted() - 1), rounding=ROUND_CEILING))
    return value


LS, NS, TS, VS, TOT = 15, 13, 13, 14, 16


def _metrics(data, W):
    """The horizontal layout the drawing and `check` share: label column, bar area, ticks and the room right of it."""
    items = data["items"]
    totals = [_total(it) for it in items]
    top = float(max([t for t in totals if t is not None] + [0])) or 1
    ticks = num.nice_ticks(0, top, 4)
    lab = [wrap(it["label"], LS, 0.36 * W, 700) for it in items]
    lw = max(c.width(line, LS, 700) for ls in lab for line in ls)
    texts = ["pending" if t is None else num.fmt(t) for t in totals]
    tw = max(c.width(t, TOT, 700) for t in texts)
    change = data.get("change")
    bx_off, delta_text = 0, ""
    if change:
        a, b = _find(items, change["from"]), _find(items, change["to"])
        delta_text = num.signed(_total(b) - _total(a))
        bx_off = 18 + 8 + c.width(delta_text, TOT, 700)
    right = 8 + tw + 5 + bx_off
    x0 = c.PAD + lw + 14
    x1 = W - c.PAD - max(right, c.width(num.fmt(ticks[-1]), TS) / 2)
    L = x1 - x0
    ticks = num.fit_ticks(0, top, L * 0.9, TS)
    return {
        "totals": totals, "lab": lab, "texts": texts, "tw": tw, "delta": delta_text,
        "x0": x0, "x1": x1, "L": L, "ticks": ticks, "axis_max": ticks[-1],
    }  # fmt: skip


def _build(data, W, point, gap):
    items = data["items"]
    cats = data.get("categories") or []
    unit = data["unit"]
    s = sc.Scene(sc.Box(0, 0, W, 10))
    m = _metrics(data, W)
    totals, lab, texts, tw, delta_text = m["totals"], m["lab"], m["texts"], m["tw"], m["delta"]
    x0, x1, L, ticks, axis_max = m["x0"], m["x1"], m["L"], m["ticks"], m["axis_max"]
    change = data.get("change")

    y = c.PAD
    if any("segments" in it for it in items):
        x = c.PAD
        for k, name in enumerate(cats):
            w = 20 + c.width(name, NS) + 18
            if x + w > W - c.PAD and x > c.PAD:
                x, y = c.PAD, y + 22
            s.add(sc.Rect(x, y, 14, 14, fill=FILLS[k], stroke="border", role="legend"))
            c.add_text(s, x + 20, y + 11.5, name, NS)
            x += w
        y += 22 + 10
    y_top = y
    note_w = x1 + 8 + tw - x0 - 6
    ends = {}
    for i, it in enumerate(items):
        pitch = LS * c.LINE_H
        label_h = len(lab[i]) * pitch
        note = wrap(it["note"], NS, note_w) if it.get("note") else []
        note_extra = 6 + len(note) * NS * c.LINE_H if note else 0
        off = max(0.0, (label_h - BAR_H) / 2)
        top = y + off
        mid = top + BAR_H / 2
        block = mid - label_h / 2
        for j, line in enumerate(lab[i]):
            c.add_text(s, x0 - 14, block + j * pitch + LS * 0.8, line, LS, weight=700, anchor="end", fill="heading")
        total = totals[i]
        if total is None:
            pw = max(24.0, 0.1 * L)
            s.add(
                sc.Rect(
                    x0,
                    top,
                    pw,
                    BAR_H,
                    fill=None,
                    stroke="ink",
                    width=1.5,
                    dash="5 4",
                    role="value",
                    attrs={"data-value": f"{it['label']}: pending"},
                )
            )
            end = x0 + pw
        elif "segments" in it:
            x = x0
            for k, v in enumerate(it["segments"]):
                if v <= 0:
                    continue
                w = v / axis_max * L
                s.add(
                    sc.Rect(
                        x,
                        top,
                        w,
                        BAR_H,
                        fill=FILLS[k],
                        stroke="border",
                        role="value",
                        attrs={"data-value": f"{it['label']}, {cats[k]}: {num.fmt(v)}", "data-category": cats[k]},
                    )
                )
                c.add_text(s, x + w / 2, mid + VS * 0.3, num.fmt(v), VS, weight=700, fill=ON[FILLS[k]], anchor="middle")
                x += w
            end = x
        else:
            w = float(total) / axis_max * L
            if w > 0:
                s.add(
                    sc.Rect(
                        x0,
                        top,
                        w,
                        BAR_H,
                        fill="series-1",
                        stroke="border",
                        role="value",
                        attrs={"data-value": f"{it['label']}: {num.fmt(total)}"},
                    )
                )
            end = x0 + w
        tx = end + 8
        c.add_text(
            s,
            tx,
            mid + TOT * 0.35,
            texts[i],
            TOT,
            weight=700,
            fill="heading" if total is not None else "muted",
            role="value",
            attrs={"data-value": f"{it['label']}: {num.fmt(total) if total is not None else 'pending'}"},
        )
        trect = (tx - 5, mid - TOT * 0.5 - 3, c.width(texts[i], TOT, 700) + 10, TOT + 6)
        if c.ref(it, point):
            s.add(sc.Rect(*trect, fill=None, stroke="highlight", width=2, role="point"))
        ends[it.get("id", it["label"])] = (tx + c.width(texts[i], TOT, 700) + 5, mid)
        ends[it["label"]] = ends[it.get("id", it["label"])]
        if note:
            c.lines_block(s, x0 + 6, top + BAR_H + 6, note, NS, fill="muted")
        y += max(off + BAR_H + note_extra, label_h) + gap
    y -= gap

    if change:
        (sx1, y1), (sx2, y2) = ends[change["from"]], ends[change["to"]]
        bx = x1 + 8 + tw + 5 + 18
        named = all(c.ref(_find(items, change[k]), point) for k in ("from", "to"))
        s.add(
            sc.Path(
                [(sx1, y1), (bx, y1), (bx, y2), (sx2, y2)],
                stroke="highlight" if named else "ink",
                width=2 if named else 1.5,
                role="point" if named else "bracket",
            )
        )
        c.add_text(s, bx + 8, (y1 + y2) / 2 + TOT * 0.35, delta_text, TOT, weight=700, fill="heading")

    axis_y = y + 14
    s.add(sc.Line(x0, y_top, x0, axis_y, stroke="ink", width=1.5, role="axis"))
    s.add(sc.Line(x0, axis_y, x1, axis_y, stroke="ink", width=1, role="axis"))
    for v in ticks:
        x = x0 + v / axis_max * L
        s.add(sc.Line(x, axis_y, x, axis_y + 5, stroke="ink", width=1, role="axis"))
        c.add_text(s, x, axis_y + 9 + TS * 0.8, num.fmt(v), TS, fill="muted", anchor="middle", role="tick")
    bottom = c.caption(s, unit, TS, x1, axis_y + 9 + TS + 12, W, anchor="end")
    return s, bottom + c.PAD


def scene(data, frame, point):
    W = max(frame.w, SIZE[0])  # the width `check` measures at: a narrower frame grows to it
    s, h = _build(data, W, point, 14)
    return c.place(s, frame, W, h)


def text(data, width, markdown):
    items = data["items"]
    cats = data.get("categories") or []
    head = ["Item"] + cats + ["Total", "Note"] if cats else ["Item", "Value", "Note"]
    rows = []
    for it in items:
        t = _total(it)
        total = "pending" if t is None else num.fmt(t)
        if cats:
            seg = [num.fmt(v) for v in it["segments"]] if "segments" in it else [""] * len(cats)
            rows.append([it["label"]] + seg + [total, it.get("note", "")])
        else:
            rows.append([it["label"], total, it.get("note", "")])
    out = [f"Unit: {data['unit']}. Bars start at zero."] + c.table_lines(head, rows, markdown)
    if data.get("change"):
        a, b = _find(items, data["change"]["from"]), _find(items, data["change"]["to"])
        out.append(f"Change from {a['label']} to {b['label']}: {num.signed(_total(b) - _total(a))} {data['unit']}.")
    return out


POOL = c.POOL


def sample(rng: random.Random):
    return settle_draws(rng, _make, lambda data: check(data, "data"))


def _make(rng, easy):
    n = c.count(rng, 1, LIMITS["items"])
    segmented = rng.random() < 0.55 and not easy
    cats = [c.label(rng, k, 20) for k in range(c.count(rng, 2, LIMITS["categories"]))] if segmented else []
    scale = rng.choice([5, 12, 40, 300, 1000]) if segmented else rng.choice([5, 12, 40, 300, 1000, 10**7])
    items = []
    for i in range(n):
        it = {"label": c.label(rng, i, LIMITS["label"])}
        if rng.random() < 0.3:
            it["id"] = f"item{i + 1}"
        if rng.random() < 0.15 and i:
            it["value"] = None
        elif segmented:
            it["segments"] = [0 if rng.random() < 0.15 else rng.randint(max(1, scale // 4), scale) for _ in cats]
        else:
            it["value"] = 0 if rng.random() < 0.05 else c.number(rng, scale)
        if rng.random() < 0.5:
            it["note"] = note_words(rng, c.POOL, LIMITS["note"], 12)
        items.append(it)
    data = {"unit": c.name(rng, LIMITS["label"]), "items": items}
    if segmented:
        data["categories"] = cats
    have = [it for it in items if _total(it) is not None]
    if len(have) >= 2 and rng.random() < 0.5:
        a, b = rng.sample(have, 2)
        data["change"] = {"from": a.get("id", a["label"]), "to": b.get("id", b["label"])}
    return data


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: a bar, by its id or label; a change is drawn in terracotta when both its
    bars are named."""
    return name_list((it.get("id"), it["label"]) for it in data["items"])

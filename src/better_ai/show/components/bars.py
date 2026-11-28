"""Segmented bars, for a total and its make-up.

Items with one value, or segments over a fixed ordered category list with a legend; the value on each segment, the
total at the bar's end, a note under each bar, an item with value null drawn as a short dashed bar marked pending
(never zero), a zero baseline and a value axis with its unit, and an optional change bracket between two totals.
"""

from __future__ import annotations

import random

from .. import scene as sc
from . import _common as c

KIND = "bars"
NAME = "Segmented bars"
TASK = "a total and its make-up"
SIZE = (600, 640)
LIMITS = {"items": 12, "label": 40, "note": 12, "categories": 4}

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
                    "segments": {"type": "array", "items": {"type": "number", "minimum": 0}},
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

FILLS = ["umber", "sand", "linen", "moss-dark"]  # the categories in order
ON = {"umber": "cream", "moss-dark": "cream", "sand": "heading", "linen": "ink"}
BAR_H = 26
MIN_SEGMENT = 0.025  # a nonzero segment is at least this share of the longest bar
MIN_W = 480  # the drawing is laid out at least this wide, then scaled to a narrower frame


def _total(it):
    if "segments" in it:
        return sum(it["segments"])
    return it.get("value")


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
        out.append(c.Problem(f"{where}.categories", "a category name appears twice", "a different name for each"))
    c.unique_names(out, where, "items", items)
    totals = []
    for i, it in enumerate(items):
        at = f"{where}.items[{i}]"
        has_v, has_s = "value" in it, "segments" in it
        if has_v == has_s:
            out.append(c.Problem(at, "has both value and segments, or neither", "one of value or segments"))
            continue
        if has_v:
            v = it["value"]
            if v is None:
                continue
            if c.need_finite(out, f"{at}.value", v) and v < 0:
                out.append(c.Problem(f"{at}.value", f"{v} is below zero", "a value of 0 or more: bars start at zero"))
            elif c.is_finite(v):
                totals.append(v)
            continue
        seg = it["segments"]
        if len(seg) != len(cats):
            out.append(
                c.Problem(
                    f"{at}.segments",
                    f"{len(seg)} segments for {len(cats)} categories",
                    "one segment per category, in the order of categories",
                )
            )
            continue
        ok = all(c.need_finite(out, f"{at}.segments[{j}]", v) for j, v in enumerate(seg))
        if ok and any(v < 0 for v in seg):
            out.append(c.Problem(f"{at}.segments", "a segment is below zero", "segments of 0 or more"))
        elif ok:
            totals.append(sum(seg))
    top = max(totals) if totals else 0
    for i, it in enumerate(items):
        for j, v in enumerate(it.get("segments") or []):
            if c.is_finite(v) and v > 0 and top and v < MIN_SEGMENT * top and len(it["segments"]) == len(cats):
                out.append(
                    c.Problem(
                        f"{where}.items[{i}].segments[{j}]",
                        f"{c.fmt(v)} is too small to draw beside a total of {c.fmt(top)}",
                        f"at least {MIN_SEGMENT:.1%} of the longest total ({c.fmt(top * MIN_SEGMENT)})",
                    )
                )
    change = data.get("change")
    if change:
        for end in ("from", "to"):
            it = _find(items, change[end])
            if it is None:
                out.append(c.Problem(f"{where}.change.{end}", f"no item {change[end]!r}", "the id or label of an item"))
            elif _total(it) is None:
                out.append(c.Problem(f"{where}.change.{end}", f"{change[end]!r} is pending", "an item with a value"))
    return out


def _build(data, W, point, gap):
    items = data["items"]
    cats = data.get("categories") or []
    unit = data["unit"]
    LS, NS, TS, VS, TOT = 15, 13, 13, 14, 16
    s = sc.Scene(sc.Box(0, 0, W, 10))
    totals = [_total(it) for it in items]
    ticks = c.nice_ticks(0, max([t for t in totals if t is not None] + [0]) or 1, 4)
    axis_max = ticks[-1]

    lab = [c.wrap(it["label"], LS, 0.36 * W, 700) for it in items]
    lw = max(c.width(line, LS, 700) for ls in lab for line in ls)
    texts = ["pending" if t is None else c.fmt(t) for t in totals]
    tw = max(c.width(t, TOT, 700) for t in texts)
    change = data.get("change")
    bx_off, delta_text = 0, ""
    if change:
        a, b = _find(items, change["from"]), _find(items, change["to"])
        delta_text = c.signed(_total(b) - _total(a))
        bx_off = 18 + 8 + c.width(delta_text, TOT, 700)
    right = 8 + tw + 5 + bx_off
    x0 = c.PAD + lw + 14
    x1 = W - c.PAD - max(right, c.width(c.fmt(ticks[-1]), TS) / 2)
    L = x1 - x0

    y = c.PAD
    if any("segments" in it for it in items):
        x = c.PAD
        for k, name in enumerate(cats):
            w = 20 + c.width(name, NS) + 18
            if x + w > W - c.PAD and x > c.PAD:
                x, y = c.PAD, y + 22
            s.add(sc.Rect(x, y, 14, 14, fill=FILLS[k], stroke="sand", role="legend"))
            c.add_text(s, x + 20, y + 11.5, name, NS)
            x += w
        y += 22 + 10
    y_top = y
    note_w = x1 + 8 + tw - x0 - 6
    ends = {}
    for i, it in enumerate(items):
        pitch = LS * c.LINE_H
        label_h = len(lab[i]) * pitch
        note = c.wrap(it["note"], NS, note_w) if it.get("note") else []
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
                    attrs={"data-value": "pending"},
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
                        stroke="sand",
                        role="value",
                        attrs={"data-value": c.fmt(v), "data-category": cats[k]},
                    )
                )
                if w >= c.width(c.fmt(v), VS, 700) + 6:
                    c.add_text(
                        s, x + w / 2, mid + VS * 0.3, c.fmt(v), VS, weight=700, fill=ON[FILLS[k]], anchor="middle"
                    )
                x += w
            end = x
        else:
            w = total / axis_max * L
            if w > 0:
                s.add(
                    sc.Rect(
                        x0, top, w, BAR_H, fill="umber", stroke="sand", role="value", attrs={"data-value": c.fmt(total)}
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
            attrs={"data-value": c.fmt(total) if total is not None else "pending"},
        )
        trect = (tx - 5, mid - TOT * 0.5 - 3, c.width(texts[i], TOT, 700) + 10, TOT + 6)
        if c.ref(it, point):
            s.add(sc.Rect(*trect, fill=None, stroke="terracotta", width=2, role="point"))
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
                stroke="terracotta" if named else "ink",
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
        c.add_text(s, x, axis_y + 9 + TS * 0.8, c.fmt(v), TS, fill="muted", anchor="middle", role="tick")
    c.add_text(s, x1, axis_y + 9 + TS + 12 + TS * 0.8, unit, TS, fill="muted", anchor="end", role="axis-unit")
    return s, axis_y + 9 + 2 * TS + 12 + c.PAD


def scene(data, frame, point):
    W = max(frame.w, MIN_W)
    s, h = _build(data, W, point, 14)
    n = len(data["items"])
    if h < frame.h * W / frame.w and n:
        s, h = _build(data, W, point, min(14 + (frame.h * W / frame.w - h) / n, 40))
    return c.place(s, frame, W, h)


def text(data, width, markdown):
    items = data["items"]
    cats = data.get("categories") or []
    head = ["Item"] + cats + ["Total", "Note"] if cats else ["Item", "Value", "Note"]
    rows = []
    for it in items:
        t = _total(it)
        total = "pending" if t is None else c.fmt(t)
        if cats:
            seg = [c.fmt(v) for v in it["segments"]] if "segments" in it else [""] * len(cats)
            rows.append([it["label"]] + seg + [total, it.get("note", "")])
        else:
            rows.append([it["label"], total, it.get("note", "")])
    out = [f"Unit: {data['unit']}. Bars start at zero."] + c.table_lines(head, rows, markdown)
    if data.get("change"):
        a, b = _find(items, data["change"]["from"]), _find(items, data["change"]["to"])
        out.append(f"Change from {a['label']} to {b['label']}: {c.signed(_total(b) - _total(a))} {data['unit']}.")
    return out


POOL = [
    "round",
    "review",
    "missing",
    "error",
    "states",
    "labels",
    "keyboard",
    "order",
    "wording",
    "layout",
    "small",
    "late",
    "runs",
    "cases",
    "cost",
    "wave",
]


def sample(rng: random.Random):
    n = rng.randint(1, LIMITS["items"])
    segmented = rng.random() < 0.55
    cats = (
        [f"cat {k + 1}" if rng.random() < 0.3 else c.rng_label(rng, 3, 20, POOL) for k in range(rng.randint(2, 4))]
        if segmented
        else []
    )
    cats = list(dict.fromkeys(cats))
    if segmented and len(cats) < 2:
        cats = ["first part", "second part"]
    scale = rng.choice([5, 12, 40, 300, 1000])
    items = []
    for i in range(n):
        it = {"label": c.rng_label(rng, 3, 36, POOL) + f" {i + 1}"}
        if rng.random() < 0.3:
            it["id"] = f"item{i + 1}"
        if rng.random() < 0.15 and i:
            it["value"] = None
        elif segmented:
            it["segments"] = [0 if rng.random() < 0.15 else rng.randint(max(1, scale // 4), scale) for _ in cats]
        else:
            v = rng.uniform(0, scale)
            it["value"] = round(v, rng.choice([0, 1, 2])) if rng.random() < 0.9 else 0
        if rng.random() < 0.5:
            it["note"] = " ".join(rng.choice(POOL) for _ in range(rng.randint(1, LIMITS["note"])))
        items.append(it)
    data = {"unit": c.rng_label(rng, 3, 30, POOL), "items": items}
    if segmented:
        data["categories"] = cats
    have = [it for it in items if _total(it) is not None]
    if len(have) >= 2 and rng.random() < 0.5:
        a, b = rng.sample(have, 2)
        data["change"] = {"from": a.get("id", a["label"]), "to": b.get("id", b["label"])}
    return data

"""Timeline: dated events on a straight axis, spaced by date, with an optional interval bracket and its length.

Each event is a dot on the axis with a stem to its label, above or below. A label starts just right of its stem and
runs right, so a later event's stem never crosses an earlier label: events are placed from the latest to the earliest,
each on the side where it needs the fewest levels, and one level higher than the later labels it would overlap. The
tick labels (dates) sit under the axis and the length of the interval above it; a stem never runs through either, so an
event whose stem would is put on the other side, and `check` refuses data where no side is free.
"""

from __future__ import annotations

import datetime
import random

from ..problem import Problem
from ..scene import Box, Circle, Line, Path, Scene, Text, text_width
from ._fit import fit_text, too_wide

KIND = "timeline"
NAME = "Timeline"
TASK = "events in time"
SIZE = (600, 320)
LIMITS = {"items": 30, "label": 40, "events": 30}

M = 12
EVENT_MAX = 340  # the widest event label (15) that fits
PITCH = 28  # between two levels of labels
LABEL_SIZE, TICK_SIZE = 15, 13
MARKER_R = 6
STEPS = (1, 2, 3, 5, 7, 10, 14, 15, 20, 30, 45, 60, 90, 120, 180, 365, 730, 1095, 1825, 3650)
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
DATE = "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"


def _schema():
    date = {"type": "string", "pattern": DATE}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["events"],
        "properties": {
            "events": {
                "type": "array",
                "minItems": 1,
                "maxItems": LIMITS["events"],
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["date", "label"],
                    "properties": {
                        "date": date,
                        "label": {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]},
                    },
                },
            },
            "interval": {
                "type": "object",
                "additionalProperties": False,
                "required": ["from", "to"],
                "properties": {"from": date, "to": date},
            },
        },
    }


SCHEMA = _schema()


def _day(value):
    try:
        return datetime.date.fromisoformat(value)
    except ValueError:
        return None


def _length(data) -> str | None:
    iv = data.get("interval")
    if not iv:
        return None
    a, b = _day(iv["from"]), _day(iv["to"])
    n = (b - a).days
    return f"{n} day" if n == 1 else f"{n} days"


def check(data: dict, where: str = "data") -> list[Problem]:
    found: list[Problem | None] = []
    ok = True
    for i, e in enumerate(data["events"]):
        if _day(e["date"]) is None:
            ok = False
            found.append(Problem(f"events[{i}].date", f"{e['date']!r} is not a date", "a real date, YYYY-MM-DD"))
        found.append(too_wide(f"events[{i}].label", e["label"], LABEL_SIZE, 400, EVENT_MAX))
    iv = data.get("interval")
    if iv:
        for end in ("from", "to"):
            if _day(iv[end]) is None:
                ok = False
                found.append(Problem(f"interval.{end}", f"{iv[end]!r} is not a date", "a real date, YYYY-MM-DD"))
        if ok and _day(iv["to"]) <= _day(iv["from"]):
            ok = False
            found.append(Problem("interval", "the end is not after the start", "an end date after the start date"))
    found = [p for p in found if p]
    if ok and not found:
        try:
            _plan(data, SIZE[0], set())
        except ValueError as e:
            found.append(Problem("events", str(e), "other dates, or move the interval's ends, or fewer events"))
    return found


def _tick_label(d, year):
    return f"{d.day} {MONTHS[d.month - 1]}" + (f" {d.year}" if year else "")


def _plan(data, frame_w, named):
    """Where everything goes, in axis coordinates (y up is negative); ValueError when an event has no room."""
    events = [(_day(e["date"]), e["label"], i) for i, e in enumerate(data["events"])]
    iv = data.get("interval")
    ia, ib = (_day(iv["from"]), _day(iv["to"])) if iv else (None, None)
    days = [d for d, *_ in events] + ([ia, ib] if iv else [])
    d0, d1 = min(days), max(days)
    span = (d1 - d0).days
    year = d0.year != d1.year
    half = text_width("28 May 2026" if year else "28 May", TICK_SIZE) / 2
    x0 = half + 14
    w = max(frame_w, 2 * x0 + 160)
    x1 = w - x0

    def X(d):
        return (x0 + x1) / 2 if span == 0 else x0 + (d - d0).days / span * (x1 - x0)

    # ticks: the least step whose labels have room
    ticks = [d0]
    if span:
        per = (x1 - x0) / span
        for step in STEPS:
            lab_w = max(
                text_width(_tick_label(d0 + datetime.timedelta(days=k), year), TICK_SIZE)
                for k in range(0, span + 1, step)
            )
            if step * per >= lab_w + 20 or step == STEPS[-1]:
                ticks = [d0 + datetime.timedelta(days=k) for k in range(0, span + 1, step)]
                break
    tick_spans = []
    for t in ticks:
        tw = text_width(_tick_label(t, year), TICK_SIZE)
        tick_spans.append((X(t) - tw / 2 - 6, X(t) + tw / 2 + 6, len(tick_spans)))
    hidden: set[int] = set()  # tick labels left out, so that a stem can pass: the tick mark stays

    xs = [X(d) for d, *_ in events]
    # the interval's length text: where the fewest stems would cross it
    length_span = None
    length_x = None
    if iv:
        tw = text_width(_length(data), LABEL_SIZE, 700)
        xa, xb = X(ia), X(ib)
        mid = (xa + xb) / 2
        lo, hi = xa + tw / 2 + 2, xb - tw / 2 - 2
        cands = [mid] if hi < lo else [lo + k * 8 for k in range(int((hi - lo) / 8) + 1)] + [mid]

        def blocked(c):
            return sum(1 for x in xs if c - tw / 2 - 6 <= x <= c + tw / 2 + 6)

        length_x = min(cands, key=lambda c: (blocked(c), abs(c - mid)))
        length_span = (length_x - tw / 2 - 6, length_x + tw / 2 + 6)

    def free(side, x):
        if side == "below":
            return not any(a <= x <= b for a, b, n in tick_spans if n not in hidden)
        return not (length_span and length_span[0] <= x <= length_span[1])

    placed = {"above": [], "below": []}  # (x, level)
    result = {}
    order = sorted(range(len(events)), key=lambda k: (xs[k], k))
    for k in reversed(order):
        d, label, i = events[k]
        weight = 700 if label in named else 400
        lw = text_width(label, LABEL_SIZE, weight)
        options = []
        for side in ("above", "below"):
            if not free(side, xs[k]):
                continue
            reach = xs[k] + 4 + lw + 8
            level = 1 + max((lv for x, lv in placed[side] if x <= reach), default=-1)
            options.append((level, len(placed[side]), side))
        if not options:
            # Both sides are crossed: leave out the date under the stem (two stay).
            under = [n for a, b, n in tick_spans if a <= xs[k] <= b and n not in hidden]
            if not under or len(ticks) - len(hidden) - len(under) < min(2, len(ticks)):
                raise ValueError(
                    f"{label!r} ({data['events'][i]['date']}) has no room: its stem would run through a date under "
                    "the axis and through the interval's length above it"
                )
            hidden.update(under)
            reach = xs[k] + 4 + lw + 8
            level = 1 + max((lv for x, lv in placed["below"] if x <= reach), default=-1)
            options.append((level, len(placed["below"]), "below"))
        level, _, side = min(options)
        placed[side].append((xs[k], level))
        result[k] = (side, level, xs[k], lw, weight)
    return {
        "hidden": hidden, "w": w, "x0": x0, "x1": x1, "X": X, "ticks": ticks, "year": year, "events": events, "result": result,
        "length_x": length_x, "interval": (ia, ib) if iv else None,
    }  # fmt: skip


def scene(data: dict, frame: Box, point: list[str]) -> Scene:
    named = set(point)
    p = _plan(data, frame.w, named)
    X, res, events = p["X"], p["result"], p["events"]
    has_iv = p["interval"] is not None
    base_a = 52 if has_iv else 34
    base_b = 52
    above = [lv for side, lv, *_ in res.values() if side == "above"]
    below = [lv for side, lv, *_ in res.values() if side == "below"]
    top = max([base_a + max(above) * PITCH + 12 if above else 0, 40 if has_iv else 0, 12])
    bottom = max([base_b + max(below) * PITCH + 3 if below else 0, 30])
    oy = M + top
    right = max([p["x1"] + p["x0"] - 6] + [x + 4 + lw + 6 for _, _, x, lw, _ in res.values()])
    w = max(p["w"], right + M)
    out = Scene(Box(0, 0, w, oy + bottom + M))
    out.add(Line(p["x0"] - 8, oy, p["x1"] + 8, oy, stroke="ink", width=2, role="axis"))
    for n, t in enumerate(p["ticks"]):
        x = X(t)
        out.add(Line(x, oy - 4, x, oy + 4, stroke="ink", width=1, role="axis"))
        if n not in p["hidden"]:
            out.add(Text(x, oy + 26, _tick_label(t, p["year"]), TICK_SIZE, fill="muted", anchor="middle", role="tick"))
    if has_iv:
        ia, ib = p["interval"]
        hot = "interval" in named or _length(data) in named
        out.add(
            Path(
                [(X(ia), oy - 10), (X(ia), oy - 18), (X(ib), oy - 18), (X(ib), oy - 10)],
                stroke="terracotta" if hot else "ink",
                width=3 if hot else 2,
                role="interval",
            )
        )
        out.add(
            Text(
                p["length_x"],
                oy - 24,
                _length(data),
                LABEL_SIZE,
                700,
                fill="heading",
                anchor="middle",
                role="interval",
                attrs={"data-value": f"{data['interval']['from']} to {data['interval']['to']}: {_length(data)}"},
            )
        )
    for k, (_d, label, i) in enumerate(events):
        side, level, x, lw, weight = res[k]
        hot = label in named
        if side == "above":
            base = oy - base_a - level * PITCH
            end = base + 3
        else:
            base = oy + base_b + level * PITCH
            end = base - 12
        out.add(Line(x, oy, x, end, stroke="sand", width=1, role="stem"))
        out.add(
            Circle(
                x,
                oy,
                MARKER_R,
                fill="umber",
                stroke="terracotta" if hot else None,
                width=3,
                role="point" if hot else "marker",
                attrs={"data-value": f"{label}: {data['events'][i]['date']}"},
            )
        )
        out.add(Text(x + 4, base, label, LABEL_SIZE, weight, fill="heading" if hot else "ink", role="event"))
    return out


def text(data: dict, width: int, markdown: bool) -> list[str]:
    lines = [
        f"{'- ' if markdown else ''}{e['date']}  {e['label']}" for e in sorted(data["events"], key=lambda e: e["date"])
    ]
    iv = data.get("interval")
    if iv:
        lines.append(f"{'- ' if markdown else ''}From {iv['from']} to {iv['to']}: {_length(data)}")
    return lines


def sample(rng: random.Random) -> dict:
    """Small timelines, one with 30 events, and long labels; tries again when the dates leave an event no room."""
    for _ in range(60):
        data = _draw(rng)
        if not check(data):
            return data
    return {"events": [{"date": "2026-11-13", "label": "Kick-off"}, {"date": "2026-11-28", "label": "Done"}]}


def _draw(rng):
    mode = rng.choice(["small", "small", "full", "long", "dense"])
    n = 30 if mode in ("full", "dense") else rng.randint(1, 8)
    span = rng.choice([20, 90, 400]) if mode != "dense" else 25
    start = datetime.date(2026, 1, 1) + datetime.timedelta(days=rng.randint(0, 300))
    size = 40 if mode in ("full", "long") else rng.choice([8, 24])
    events = []
    for _ in range(n):
        d = start + datetime.timedelta(days=rng.randint(0, span))
        events.append({"date": d.isoformat(), "label": fit_text(rng, size, LABEL_SIZE, 400, EVENT_MAX - 1)})
    data = {"events": events}
    if rng.random() < 0.5 and span:
        a = rng.randint(0, span - 1)
        b = rng.randint(a + 1, span)
        data["interval"] = {
            "from": (start + datetime.timedelta(days=a)).isoformat(),
            "to": (start + datetime.timedelta(days=b)).isoformat(),
        }
    return data

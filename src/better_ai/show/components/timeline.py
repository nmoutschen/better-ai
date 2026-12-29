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
from ._common import name_list, too_wide
from ._sample import fit_text

KIND = "timeline"
NAME = "Timeline"
TASK = "events in time"
SIZE = (600, 320)
ORDER = 230  # the kind's place in the library
LIMITS = {"items": 30, "label": 40, "events": 30}
# What each field of the data means, by its path.
MEANINGS = {
    "events": "the events",
    "events.date": "when it happened, as YYYY-MM-DD",
    "events.label": "the event",
    "interval": "a span marked above the axis with its length",
    "interval.from": "where it starts, as YYYY-MM-DD",
    "interval.to": "where it ends, as YYYY-MM-DD",
}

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
            _plan_grow(data, SIZE[0], set())
        except ValueError as e:
            found.append(Problem("events", str(e), "other dates, or move the interval's ends, or fewer events"))
    return found


YEAR_STEPS = (1, 2, 5, 10, 20, 25, 50, 100)
MONTH_STEPS = (1, 2, 3, 6, 12, 24)
YEAR_SPAN = 1095  # days: a longer span has a tick on each 1 January, labelled with the year
MONTH_SPAN = 120  # days: a longer span has a tick on each month start


def _mode(span):
    return "year" if span > YEAR_SPAN else "month" if span >= MONTH_SPAN else "day"


def _tick_label(d, mode, crosses):
    if mode == "year":
        return str(d.year)
    if mode == "month":
        return MONTHS[d.month - 1] + (f" {d.year}" if crosses else "")
    return f"{d.day} {MONTHS[d.month - 1]}" + (f" {d.year}" if crosses else "")


def _ticks(d0, d1, span, mode, crosses, per):
    """The tick dates: the least step whose labels have room along the axis (`per` units a day)."""
    if mode == "day":
        for step in STEPS:
            ticks = [d0 + datetime.timedelta(days=k) for k in range(0, span + 1, step)]
            if step * per >= max(text_width(_tick_label(t, mode, crosses), TICK_SIZE) for t in ticks) + 20:
                return ticks
        return ticks
    ticks = [d0]
    if mode == "year":
        for step in YEAR_STEPS:
            ticks = [
                datetime.date(y, 1, 1)
                for y in range(d0.year, d1.year + 2)
                if y % step == 0 and d0 <= datetime.date(y, 1, 1) <= d1
            ]
            gap = step * 365.25 * per
            if ticks and gap >= max(text_width(_tick_label(t, mode, crosses), TICK_SIZE) for t in ticks) + 20:
                return ticks
        return ticks or [d0]
    first = d0 if d0.day == 1 else (d0.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)
    for step in MONTH_STEPS:
        ticks, y, m = [], first.year, first.month
        while datetime.date(y, m, 1) <= d1:
            ticks.append(datetime.date(y, m, 1))
            m += step
            y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
        if (
            ticks
            and step * 30.44 * per >= max(text_width(_tick_label(t, mode, crosses), TICK_SIZE) for t in ticks) + 20
        ):
            return ticks
    return ticks or [d0]


def _right(p):
    """Where the plan's rightmost label ends."""
    return max([0] + [r[4] for r in p["result"].values()])


def _fitted(data, w, named, ends):
    """`_plan` at width `w`, with the axis's end moved in while a label starting at a late stem runs past the frame, so
    that a frame at least as wide as the drawing needs holds it; the plan as it was when moving in cannot help."""
    first = p = _plan(data, w, named, ends)
    inset = 0.0
    for _ in range(12):  # a stem moves by a share of the inset only (half of it for one event), so a few rounds
        over = _right(p) + M - p["w"]
        if over <= 0.5:
            return p
        inset += over
        if p["x1"] - p["x0"] - over < 160:
            break
        try:
            p = _plan(data, w, named, ends, inset)
        except ValueError:
            break
    return first


def _plan_grow(data, frame_w, named):
    """`_plan` at the frame's width; a frame too narrow for the data grows until the events have room."""
    w = frame_w
    for _ in range(14):
        for ends in (True, False):  # labels ending at their stem can leave no room; starting only always has
            try:
                return _fitted(data, w, named, ends)
            except ValueError as e:
                err = e
        w *= 1.3
    raise err


def _plan(data, frame_w, named, ends=True, inset=0.0):
    """Where everything goes, in axis coordinates (y up is negative); ValueError when an event has no room."""
    events = [(_day(e["date"]), e["label"], i) for i, e in enumerate(data["events"])]
    iv = data.get("interval")
    ia, ib = (_day(iv["from"]), _day(iv["to"])) if iv else (None, None)
    days = [d for d, *_ in events] + ([ia, ib] if iv else [])
    d0, d1 = min(days), max(days)
    span = (d1 - d0).days
    crosses = d0.year != d1.year
    mode = _mode(span)
    sample_label = {"year": "2026", "month": "May 2026" if crosses else "May"}.get(
        mode, "28 May 2026" if crosses else "28 May"
    )
    half = text_width(sample_label, TICK_SIZE) / 2
    if iv:
        # The interval's length text is centred on the bracket, which can sit at the axis's start.
        half = max(half, text_width(_length(data), LABEL_SIZE, 700) / 2)
    x0 = half + 14
    w = max(frame_w, 2 * x0 + 160)
    x1 = w - x0 - inset

    def X(d):
        return (x0 + x1) / 2 if span == 0 else x0 + (d - d0).days / span * (x1 - x0)

    ticks = _ticks(d0, d1, span, mode, crosses, (x1 - x0) / span if span else 0)
    tick_spans = []
    for t in ticks:
        tw = text_width(_tick_label(t, mode, crosses), TICK_SIZE)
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

    placed = {"above": [], "below": []}  # (a, b, stem, level): a label's span, its stem and its level

    def level_for(side, a, b, stem):
        """The least level where a label over [a, b] with its stem at `stem` crosses nothing, or None. A stem runs
        through every lower level, so a label sits above the stems under it and below the labels over its own stem."""
        items = placed[side]
        lo = max((lv + 1 for ga, gb, gs, lv in items if a - 2 <= gs <= b + 2), default=0)
        hi = min((lv - 1 for ga, gb, gs, lv in items if ga - 2 <= stem <= gb + 2), default=10**6)
        level = lo
        while level <= hi:
            if any(lv == level and ga - 4 < b and a - 4 < gb for ga, gb, gs, lv in items):
                level += 1
                continue
            return level
        return None

    result = {}
    order = sorted(range(len(events)), key=lambda k: (xs[k], k))
    for k in reversed(order):
        d, label, i = events[k]
        weight = 700 if label in named else 400
        lw = text_width(label, LABEL_SIZE, weight)
        x = xs[k]
        start, end = (x + 4, x + 4 + lw), (x - 4 - lw, x - 4)
        anchors = [("start", start), ("end", end)]
        if not ends:
            anchors = anchors[:1]
        elif start[1] + 6 > w - M and end[0] >= M:
            anchors.reverse()  # a label that would run past the frame ends at its stem instead
        elif end[0] < M:
            anchors = anchors[:1]
        chosen = None
        for tries in (0, 1):
            for anchor, (a, b) in anchors:
                options = []
                for side in ("above", "below"):
                    if free(side, x):
                        level = level_for(side, a, b, x)
                        if level is not None:
                            options.append((level, len(placed[side]), side))
                if options:
                    chosen = (min(options), anchor, a, b)
                    break
            if chosen or tries:
                break
            # Both sides are crossed: leave out the date under the stem (two stay).
            under = [n for a, b, n in tick_spans if a <= x <= b and n not in hidden]
            if not under or len(ticks) - len(hidden) - len(under) < min(2, len(ticks)):
                break
            hidden.update(under)
        if not chosen:
            raise ValueError(
                f"{label!r} ({data['events'][i]['date']}) has no room: its stem would run through a date under "
                "the axis, through the interval's length above it, or through another label"
            )
        (level, _, side), anchor, a, b = chosen
        placed[side].append((a, b, x, level))
        result[k] = (side, level, x, a, b, anchor, weight)
    return {
        "hidden": hidden, "w": w, "x0": x0, "x1": x1, "X": X, "ticks": ticks, "mode": mode, "crosses": crosses,
        "events": events, "result": result, "length_x": length_x, "interval": (ia, ib) if iv else None,
    }  # fmt: skip


def scene(data: dict, frame: Box, point: list[str]) -> Scene:
    named = set(point)
    p = _plan_grow(data, frame.w, named)
    X, res, events = p["X"], p["result"], p["events"]
    has_iv = p["interval"] is not None
    base_a = 52 if has_iv else 34
    base_b = 52
    above = [r[1] for r in res.values() if r[0] == "above"]
    below = [r[1] for r in res.values() if r[0] == "below"]
    top = max([base_a + max(above) * PITCH + 12 if above else 0, 40 if has_iv else 0, 12])
    bottom = max([base_b + max(below) * PITCH + 3 if below else 0, 30])
    oy = M + top
    right = max([0] + [r[4] for r in res.values()])
    w = max(p["w"], right + M)
    out = Scene(Box(0, 0, w, oy + bottom + M))
    out.add(Line(p["x0"] - 8, oy, p["x1"] + 8, oy, stroke="ink", width=2, role="axis"))
    for n, t in enumerate(p["ticks"]):
        x = X(t)
        out.add(Line(x, oy - 4, x, oy + 4, stroke="ink", width=1, role="axis"))
        if n not in p["hidden"]:
            out.add(
                Text(
                    x,
                    oy + 26,
                    _tick_label(t, p["mode"], p["crosses"]),
                    TICK_SIZE,
                    fill="muted",
                    anchor="middle",
                    role="tick",
                )
            )
    if has_iv:
        ia, ib = p["interval"]
        hot = "interval" in named or _length(data) in named
        out.add(
            Path(
                [(X(ia), oy - 10), (X(ia), oy - 18), (X(ib), oy - 18), (X(ib), oy - 10)],
                stroke="highlight" if hot else "ink",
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
        side, level, x, a, b, anchor, weight = res[k]
        hot = label in named
        if side == "above":
            base = oy - base_a - level * PITCH
            end = base + 3
        else:
            base = oy + base_b + level * PITCH
            end = base - 12
        out.add(Line(x, oy, x, end, stroke="border", width=1, role="stem"))
        out.add(
            Circle(
                x,
                oy,
                MARKER_R,
                fill="series-1",
                stroke="highlight" if hot else None,
                width=3,
                role="point" if hot else "marker",
                attrs={"data-value": f"{label}: {data['events'][i]['date']}"},
            )
        )
        out.add(
            Text(
                a if anchor == "start" else b,
                base,
                label,
                LABEL_SIZE,
                weight,
                fill="heading" if hot else "ink",
                anchor=anchor,
                role="event",
            )
        )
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


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: an event, by its label, or the interval, as `interval` or by its
    length."""
    interval = [("interval", _length(data))] if data.get("interval") else []
    return name_list([*(e["label"] for e in data["events"]), *interval])

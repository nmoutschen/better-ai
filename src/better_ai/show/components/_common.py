"""Helpers the numeric kinds (bars, dotplot, slope, line, multiples) share: problems, number text, axis ticks, text
wrapping, the text equivalent's table, and fitting a drawing to its frame.

A kind lays its drawing out in local units from (0, 0) at the frame's width and the height the data needs, then
`place` moves it into the frame and, only when it is taller than the frame, scales it down as a whole.
"""

from __future__ import annotations

import math
from typing import NamedTuple

from .. import scene as sc

PAD = 16  # the space kept inside the frame: more than the 6-unit margin even at a scale of 0.55
SANS_SIZE = {"label": 15, "note": 13, "tick": 13, "value": 14, "total": 16, "head": 15}
LINE_H = (
    1.6  # a text line's pitch in text sizes: boxes stay over 4 units apart (7.8 at size 13) down to a scale of 0.55
)
NUMBER_LIMIT = 1e12


class Problem(NamedTuple):
    path: str
    reason: str
    allowed: str | None = None


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def is_finite(v):
    return is_num(v) and math.isfinite(v) and abs(v) < NUMBER_LIMIT


def fmt(v):
    """A number as the drawing writes it: whole numbers plain, others to two decimals, a true minus sign."""
    if isinstance(v, str):
        return v
    s = f"{round(float(v), 2):.2f}".rstrip("0").rstrip(".")
    if s in ("-0", ""):
        s = "0"
    return s.replace("-", "−")


def signed(v):
    s = fmt(v)
    return s if s.startswith("−") or s == "0" else "+" + s


def nice_ticks(lo, hi, n=4):
    """About n+1 round tick values covering lo to hi."""
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw - 1e-12)
    start = math.floor(lo / step + 1e-9) * step
    out, t = [], start
    while t < hi - step * 1e-6:
        out.append(round(t, 10))
        t += step
    out.append(round(t, 10))
    return out


def width(text, size, weight=400):
    return sc.text_width(text, size, weight)


def wrap(text, size, max_w, weight=400):
    """The words of `text` in lines no wider than `max_w`; a word wider than that is cut at characters."""
    lines, cur = [], ""
    for word in str(text).split():
        trial = word if not cur else cur + " " + word
        if width(trial, size, weight) <= max_w:
            cur = trial
            continue
        if cur:
            lines.append(cur)
            cur = ""
        while width(word, size, weight) > max_w and len(word) > 1:
            k = len(word)
            while k > 1 and width(word[:k], size, weight) > max_w:
                k -= 1
            lines.append(word[:k])
            word = word[k:]
        cur = word
    if cur:
        lines.append(cur)
    return lines or [""]


def add_text(scene, x, y, text, size, **kw):
    return scene.add(sc.Text(x, y, text, size, **kw))


def lines_block(scene, x, y_top, lines, size, **kw):
    """Several text lines from `y_top`; returns the bottom."""
    for i, line in enumerate(lines):
        add_text(scene, x, y_top + size * 0.8 + i * size * LINE_H, line, size, **kw)
    return y_top + len(lines) * size * LINE_H


def spread(ys, gap, lo, hi):
    """Move label positions apart to at least `gap`, keeping their order, inside [lo, hi]; as little as possible."""
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    pos = [ys[i] for i in order]
    for _ in range(50):
        moved = False
        for j in range(1, len(pos)):
            d = pos[j] - pos[j - 1]
            if d < gap - 1e-9:
                push = (gap - d) / 2
                pos[j - 1] -= push
                pos[j] += push
                moved = True
        pos = [min(max(p, lo + k * gap), hi - (len(pos) - 1 - k) * gap) for k, p in enumerate(pos)]
        if not moved:
            break
    out = [0.0] * len(ys)
    for k, i in enumerate(order):
        out[i] = pos[k]
    return out


def ref(item, point):
    """Is the item named by the point? An item is named by its id, or its label when it has none."""
    return item.get("id", item["label"]) in point or item["label"] in point


def place(scene_local, frame, nat_w, nat_h):
    """Put a drawing laid out from (0, 0) into the frame; scale it down as a whole only if it is too tall or wide."""
    k = min(1.0, frame.w / nat_w if nat_w else 1.0, frame.h / nat_h if nat_h else 1.0)
    out = sc.Scene(frame, direction=scene_local.direction)
    for s in scene_local.shapes:
        out.add(_move(s, k, frame.x + (frame.w - nat_w * k) / 2, frame.y))
    return out


def _move(s, k, dx, dy):
    P = lambda x, y: (x * k + dx, y * k + dy)  # noqa: E731
    if isinstance(s, sc.Text):
        s.x, s.y = P(s.x, s.y)
        s.size *= k
    elif isinstance(s, sc.Line):
        s.x1, s.y1 = P(s.x1, s.y1)
        s.x2, s.y2 = P(s.x2, s.y2)
    elif isinstance(s, sc.Path):
        s.points = [P(x, y) for x, y in s.points]
    elif isinstance(s, sc.Rect):
        s.x, s.y = P(s.x, s.y)
        s.w *= k
        s.h *= k
    else:
        s.cx, s.cy = P(s.cx, s.cy)
        s.r *= k
    return s


def table_lines(headers, rows, markdown):
    """A table as text lines: a markdown table, or columns aligned with spaces."""
    rows = [[str(c) for c in r] for r in rows]
    headers = [str(h) for h in headers]
    if markdown:
        out = ["| " + " | ".join(headers) + " |", "|" + "|".join(" --- " for _ in headers) + "|"]
        return out + ["| " + " | ".join(c.replace("|", "/") for c in r) + " |" for r in rows]
    widths = (
        [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)] if rows else [len(h) for h in headers]
    )
    fmt_row = lambda r: "  ".join(c.ljust(widths[i]) for i, c in enumerate(r)).rstrip()  # noqa: E731
    return [fmt_row(headers)] + [fmt_row(r) for r in rows]


def need_finite(problems, path, value):
    if not is_finite(value):
        problems.append(
            Problem(
                path, f"{value!r} is not a finite number", f"a number between -{NUMBER_LIMIT:g} and {NUMBER_LIMIT:g}"
            )
        )
        return False
    return True


def unique_names(problems, where, key, items):
    seen = {}
    for i, it in enumerate(items):
        name = it.get("id", it.get("label"))
        if name in seen:
            problems.append(
                Problem(
                    f"{where}.{key}[{i}]",
                    f"{name!r} is also item {seen[name]}",
                    "a different id or label for each item",
                )
            )
        seen.setdefault(name, i)


def rng_label(rng, lo, hi, pool):
    """A label of lo..hi characters made of pool words."""
    target = rng.randint(lo, hi)
    out = rng.choice(pool)
    while len(out) < target:
        out += " " + rng.choice(pool)
    return out[:target].rstrip() or pool[0]

"""Icon array, for a count out of a total: one round mark per counted thing, the legend drawn with the same marks."""

from __future__ import annotations

import math
import random

from .. import scene as sc
from ._common import Problem

KIND = "units"
NAME = "Icon array"
TASK = "a count out of a total"
SIZE = (520, 370)
LIMITS = {"total": 100, "label": 16}

_LABEL = {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["unit", "total", "count", "label", "rest_label"],
    "properties": {
        "unit": {"type": "string", "minLength": 1, "maxLength": 20},
        "total": {"type": "integer", "minimum": 1, "maximum": LIMITS["total"]},
        "count": {"type": "integer", "minimum": 0, "maximum": LIMITS["total"]},
        "label": _LABEL,
        "rest_label": _LABEL,
        "mark": {"enum": ["yes", "no"]},
    },
}


def check(data, where):
    out = []
    if not 1 <= data["total"] <= LIMITS["total"]:
        out.append(Problem(f"{where}.total", f"{data['total']} marks", f"1 to {LIMITS['total']}; above, use bars"))
    if data["count"] > data["total"]:
        out.append(
            Problem(
                f"{where}.count", f"{data['count']} is more than the total, {data['total']}", f"0 to {data['total']}"
            )
        )
    if data["label"] == data["rest_label"]:
        out.append(Problem(f"{where}.rest_label", "names both parts the same", "a label that differs from label"))
    return out


def _grid(total, w, h):
    """Columns and cell size that fill a w by h area best."""
    best = (0, 1)
    for cols in range(1, total + 1):
        cell = min(w / cols, h / math.ceil(total / cols))
        if cell > best[0] + 1e-9:
            best = (cell, cols)
    return best[1], best[0]


def scene(data, frame, point):
    s = sc.Scene(frame)
    f = frame
    total, count, unit = data["total"], data["count"], data["unit"]
    counted = data.get("mark", "no")
    rest = "yes" if counted == "no" else "no"
    names = set(point)
    top, bottom = f.y + 14, f.y + f.h - 78
    cols, cell = _grid(total, f.w - 28, bottom - top)
    r = max(3, min(34, 0.42 * cell))
    x0 = f.x + (f.w - cols * cell) / 2
    for i in range(total):
        part, label, mark = ("count", data["label"], counted) if i < count else ("rest", data["rest_label"], rest)
        n = count if part == "count" else total - count
        cx, cy = x0 + (i % cols + 0.5) * cell, top + (i // cols + 0.5) * cell
        s.add(sc.Mark(cx, cy, r, mark, attrs={"data-value": f"{label} ({n} of {total} {unit})"}))
        if label in names:
            s.add(sc.Circle(cx, cy, r + 3, None, "terracotta", 2.5, role="point"))
    s.add(
        sc.Text(f.x + 14, f.y + f.h - 46, f"each mark: one of {total} {unit}", 15, 500, fill="muted", role="axis-unit")
    )
    x = f.x + 14 + 10
    for label, n, mark in ((data["label"], count, counted), (data["rest_label"], total - count, rest)):
        s.add(sc.Mark(x, f.y + f.h - 20, 10, mark))
        text = f"{label} ({n})"
        s.add(sc.Text(x + 18, f.y + f.h - 14, text, 18, 500))
        x += 18 + sc.text_width(text, 18, 500) + 28 + 10
    return s


def text(data, width, markdown):
    total, count, unit = data["total"], data["count"], data["unit"]
    if markdown:
        return [f"{count} of {total} {unit} are **{data['label']}**; {total - count} are {data['rest_label']}."]
    sign = {"yes": "(+)", "no": "(x)"}
    counted = data.get("mark", "no")
    rest = "yes" if counted == "no" else "no"
    lines = [f"{count} of {total} {unit}: {data['label']}; {total - count}: {data['rest_label']}.", ""]
    lines.append(f"{sign[counted]} {data['label']}, {sign[rest]} {data['rest_label']}")
    marks = [sign[counted]] * count + [sign[rest]] * (total - count)
    per = max(1, (width + 1) // 4)
    lines += [" ".join(marks[i : i + per]) for i in range(0, total, per)]
    return [line if len(line) <= width else line[: width - 1] + "…" for line in lines]


def sample(rng: random.Random):
    total = rng.choice([1, 2, 3, 7, 10, 15, 24, 40, 64, 100])
    words = [
        "fail",
        "pass",
        "agree",
        "differ",
        "done",
        "open",
        "late",
        "on time",
        "ok",
        "fail the check",
        "cases that fail",
    ]
    a, b = rng.sample(words, 2)
    return {
        "unit": rng.choice(["cases", "runs", "second-round reviews"]),
        "total": total,
        "count": rng.randint(0, total),
        "label": a[: LIMITS["label"]],
        "rest_label": b[: LIMITS["label"]],
        "mark": rng.choice(["yes", "no"]),
    }

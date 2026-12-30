"""Icon array, for a count out of a total: one round mark per counted thing, the legend drawn with the same marks."""

from __future__ import annotations

import math
import random

from .. import scene as sc
from ._common import Problem, name_list, text_wrap, too_wide
from ._sample import settle, wide

KIND = "units"
NAME = "Icon array"
TASK = "a count out of a total"
SIZE = (520, 370)
ORDER = 110  # the kind's place in the library
LIMITS = {"total": 100, "label": 30}
# What each field of the data means, by its path.
MEANINGS = {
    "unit": "what one mark counts, such as runs",
    "total": "the number of marks: the whole",
    "count": "how many of them are counted",
    "label": "what the counted ones are",
    "rest_label": "what the others are",
    "mark": "the mark of the counted ones: `yes` (✓) or `no` (✕, the default); the others get the other mark",
}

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
        out.append(Problem("total", f"{data['total']} marks", f"1 to {LIMITS['total']}; above, use bars"))
    if data["count"] > data["total"]:
        out.append(
            Problem("count", f"{data['count']} is more than the total, {data['total']}", f"0 to {data['total']}")
        )
    n = data["total"]
    for key, count in (("label", data["count"]), ("rest_label", n - data["count"])):
        problem = too_wide(key, f"{data[key]} ({count})", 18, 500, SIZE[0] - 52, "the legend text")
        if problem:
            out.append(problem)
    problem = too_wide("unit", f"each mark: one of {n} {data['unit']}", 15, 500, SIZE[0] - 20, "the unit text")
    if problem:
        out.append(problem)
    if data["label"] == data["rest_label"]:
        out.append(Problem("rest_label", "names both parts the same", "a label that differs from label"))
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
    f = frame
    total, count, unit = data["total"], data["count"], data["unit"]
    counted = data.get("mark", "no")
    rest = "yes" if counted == "no" else "no"
    names = set(point)
    legend = [(data["label"], count, counted), (data["rest_label"], total - count, rest)]
    # legend rows: both entries in one row when they fit, else one each
    widths = [28 + sc.text_width(f"{label} ({n})", 18, 500) for label, n, _ in legend]
    rows = [[0, 1]] if sum(widths) + 28 <= f.w - 28 else [[0], [1]]
    foot = 48 + 30 * len(rows)
    top = f.y + 14
    cols, cell = _grid(total, f.w - 28, f.h - 14 - foot)
    r = max(3, min(34, 0.42 * cell))
    grid_rows = math.ceil(total / cols)
    bottom = top + grid_rows * cell
    s = sc.Scene(sc.Box(f.x, f.y, f.w, bottom - f.y + foot))
    x0 = f.x + (f.w - cols * cell) / 2
    for i in range(total):
        part, label, mark = ("count", data["label"], counted) if i < count else ("rest", data["rest_label"], rest)
        n = count if part == "count" else total - count
        cx, cy = x0 + (i % cols + 0.5) * cell, top + (i // cols + 0.5) * cell
        s.add(sc.Mark(cx, cy, r, mark, attrs={"data-value": f"{label} ({n} of {total} {unit})"}))
        if label in names:
            s.add(sc.Circle(cx, cy, r + 3, None, "highlight", 2.5, role="point"))
    s.add(sc.Text(f.x + 14, bottom + 32, f"each mark: one of {total} {unit}", 15, 500, fill="muted", role="axis-unit"))
    for k, row in enumerate(rows):
        x, base = f.x + 14 + 10, bottom + 62 + 30 * k
        for j in row:
            label, n, mark = legend[j]
            s.add(sc.Mark(x, base - 6, 10, mark))
            s.add(sc.Text(x + 18, base, f"{label} ({n})", 18, 500))
            x += widths[j] + 28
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
    return [part for line in lines for part in (text_wrap(line, width, "  ") or [""])]


def spoken(data):
    """The text for a screen reader: the sentence, without the rows of marks."""
    total, count = data["total"], data["count"]
    return [f"{count} of {total} {data['unit']}: {data['label']}; {total - count}: {data['rest_label']}."]


def sample(rng: random.Random):
    limit = rng.random() < 0.3  # at every limit: the most marks, the longest labels with runs of the widest characters
    total = LIMITS["total"] if limit else rng.choice([1, 2, 3, 7, 10, 15, 24, 40, 64, 100])
    words = [
        "fail",
        "pass",
        "agree",
        "differ",
        "done",
        "open",
        "late",
        "on time",
        "Completed onboarding",
        "Enterprise customers",
    ]
    count, mark = rng.randint(0, total), rng.choice(["yes", "no"])

    def make(share):
        if limit:
            a, b = wide(rng, LIMITS["label"], share), wide(rng, LIMITS["label"], share)
            unit = wide(rng, 20, share)
        else:
            a, b = rng.sample(words, 2)
            unit = rng.choice(["cases", "runs", "minutes per task", "USD per run"])
        if a == b:
            b = b[:-1] + "!"
        return {"unit": unit, "total": total, "count": count, "label": a, "rest_label": b, "mark": mark}

    return settle(make, lambda d: check(d, ""))


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: the counted part, by `label`, or the rest, by `rest_label`."""
    rest = data["total"] - data["count"]  # a part of no units has no mark to ring
    return name_list([data["label"] if data["count"] else None, data["rest_label"] if rest else None])

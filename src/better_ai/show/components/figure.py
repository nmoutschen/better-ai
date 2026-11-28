"""Figure: one figure in large type with its label and, beside it, the figure it is compared with.

The big figure ("47%") and its label, a rule, then the comparison figure (smaller) with its label and, as text, the
difference ("+8 points"). A point names `value`, `compare` or `difference`; the named part is underlined in terracotta.
Each figure carries `data-value`.
"""

from __future__ import annotations

import random

from ..scene import Box, Line, Scene, Text, text_width
from .matrix import M, block_height, put_lines, words, wrap

KIND = "figure"
NAME = "Figure"
TASK = "one number and what it is compared with"
SIZE = (560, 360)
LIMITS = {"items": 1, "label": 80, "value": 20}

BIG, SMALL = 120, 48


def _schema():
    value = {"type": "string", "minLength": 1, "maxLength": LIMITS["value"]}
    label = {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["value", "label"],
        "properties": {
            "value": value,
            "label": label,
            "compare": {
                "type": "object",
                "additionalProperties": False,
                "required": ["value", "label"],
                "properties": {"value": value, "label": label},
            },
            "difference": {"type": "string", "minLength": 1, "maxLength": LIMITS["value"]},
        },
    }


SCHEMA = _schema()


def check(data: dict, where: str = "data") -> list[tuple[str, str, str | None]]:
    if data.get("difference") and not data.get("compare"):
        return [("difference", "a difference without a figure to compare with", "add compare, or drop difference")]
    return []


def _underline(out, x, y, size, s, anchor="start", weight=700):
    w = text_width(s, size, weight)
    x1 = x if anchor == "start" else x - w
    out.add(Line(x1, y, x1 + w, y, stroke="terracotta", width=3))


def scene(data: dict, frame: Box, point: list[str]) -> Scene:
    named = set(point)
    w = frame.w
    inner = w - 2 * M - 24
    out = Scene(Box(0, 0, w, frame.h))
    big = float(BIG)
    while big > 24 and text_width(data["value"], big, 700) > inner:
        big -= 4
    y = M + 8
    out.add(
        Text(
            M + 12,
            y + 0.8 * big,
            data["value"],
            big,
            700,
            fill="heading",
            role="value",
            attrs={"data-value": data["value"]},
        )
    )
    y += big + 10
    if "value" in named:
        _underline(out, M + 12, y, big, data["value"])
        y += 10
    y = put_lines(out, M + 12, y + 4, wrap(data["label"], 22, inner), 22, fill="ink", role="label")
    cmp = data.get("compare")
    if cmp:
        y += 14
        out.add(Line(M + 12, y, w - M - 12, y, stroke="line", width=1))
        y += 22
        out.add(
            Text(
                M + 12,
                y + 0.8 * SMALL,
                cmp["value"],
                SMALL,
                700,
                fill="muted",
                role="compare",
                attrs={"data-value": cmp["value"]},
            )
        )
        vw = text_width(cmp["value"], SMALL, 700)
        if "compare" in named:
            _underline(out, M + 12, y + SMALL + 6, SMALL, cmp["value"])
        side = M + 12 + vw + 16
        lines = wrap(cmp["label"], 22, max(w - M - 12 - side, 60))
        lab_top = y + (SMALL - block_height(lines, 22)) / 2
        put_lines(out, side, max(lab_top, y), lines, 22, fill="muted", role="label")
        y += max(SMALL, block_height(lines, 22)) + 14
        if data.get("difference"):
            out.add(
                Text(
                    M + 12,
                    y + 0.8 * 22,
                    data["difference"],
                    22,
                    700,
                    fill="ink",
                    role="difference",
                    attrs={"data-value": data["difference"]},
                )
            )
            if "difference" in named:
                _underline(out, M + 12, y + 22 + 6, 22, data["difference"])
            y += 22 + 12
    out.frame = Box(0, 0, w, max(frame.h, y + M + 8))
    return out


def text(data: dict, width: int, markdown: bool) -> list[str]:
    lines = [f"{data['value']} {data['label']}"]
    cmp = data.get("compare")
    if cmp:
        lines.append(
            f"Compared with {cmp['value']} {cmp['label']}"
            + (f": {data['difference']}" if data.get("difference") else "")
        )
    return lines


def sample(rng: random.Random) -> dict:
    def value():
        return rng.choice(["%d%%", "%.1f%%", "%d", "$%d", "%d minutes", "%d,%03d runs"])

    def fill(pattern):
        n = rng.randint(0, 999)
        return pattern % (
            (rng.randint(1, 99), n)
            if pattern.count("%") == 2 and "%%" not in pattern
            else n
            if "%." not in pattern
            else n / 10
        )

    data = {"value": fill(value())[:20], "label": words(rng, 1, 8, rng.choice([8, 30, 80]))}
    if rng.random() < 0.7:
        data["compare"] = {"value": fill(value())[:20], "label": words(rng, 1, 6, rng.choice([8, 30, 80]))}
        if rng.random() < 0.7:
            data["difference"] = rng.choice(["+8 points", "-3 points", "up 20%", "no change"])
    return data

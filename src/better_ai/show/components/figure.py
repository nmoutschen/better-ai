"""Figure: one figure in large type with its label and, beside it, the figure it is compared with.

The big figure ("47%") and its label, a rule, then the comparison figure (smaller) with its label and, as text, the
difference ("+8 points"). A point names `value`, `compare` or `difference`; the named part is underlined in terracotta.
Each figure carries `data-value`.
"""

from __future__ import annotations

import random

from ..problem import Problem
from ..scene import Box, Line, Scene, Text, text_width
from ._common import block_height, name_list, put_lines, wrap
from ._sample import longest, words
from .matrix import M

KIND = "figure"
NAME = "Figure in a sentence"
TASK = "one or two numbers"
SIZE = (560, 360)
ORDER = 40  # the kind's place in the library
LIMITS = {"items": 1, "label": 80, "value": 20, "difference": 20}
# What each field of the data means, by its path.
MEANINGS = {
    "value": "the figure, as it is written, such as 47%",
    "label": "what it counts",
    "compare": "the figure it is compared with",
    "compare.value": "that figure",
    "compare.label": "what that figure counts",
    "difference": "the difference, as written, such as +8 points",
}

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
            "difference": {"type": "string", "minLength": 1, "maxLength": LIMITS["difference"]},
        },
    }


SCHEMA = _schema()


def check(data: dict, where: str = "data") -> list[tuple[str, str, str | None]]:
    if data.get("difference") and not data.get("compare"):
        return [
            Problem("difference", "a difference without a figure to compare with", "add compare, or drop difference")
        ]
    return []


def _underline(out, x, y, size, s, anchor="start", weight=700):
    w = text_width(s, size, weight)
    x1 = x if anchor == "start" else x - w
    out.add(Line(x1, y, x1 + w, y, stroke="highlight", width=3))


def _fit(s, size, width, weight=700, least=16.0):
    """The largest size up to `size` at which `s` fits `width`."""
    while size > least and text_width(s, size, weight) > width:
        size -= 2
    return size


def scene(data: dict, frame: Box, point: list[str]) -> Scene:
    named = set(point)
    w = frame.w
    left = M + 12
    inner = w - 2 * left
    out = Scene(Box(0, 0, w, frame.h))
    big = _fit(data["value"], BIG, inner, least=24)
    y = M + 8
    out.add(
        Text(
            left,
            y + 0.8 * big,
            data["value"],
            big,
            700,
            fill="heading",
            role="value",
            attrs={"data-value": f"{data['label']}: {data['value']}"},
        )
    )
    y += big + 10
    if "value" in named:
        _underline(out, left, y, big, data["value"])
        y += 10
    y = put_lines(out, left, y + 4, wrap(data["label"], 22, inner), 22, fill="ink", role="label")
    cmp = data.get("compare")
    if cmp:
        y += 14
        out.add(Line(left, y, w - left, y, stroke="rule", width=1))
        y += 22
        small = _fit(cmp["value"], SMALL, inner, least=20)
        out.add(
            Text(
                left,
                y + 0.8 * small,
                cmp["value"],
                small,
                700,
                fill="muted",
                role="compare",
                attrs={"data-value": f"{cmp['label']}: {cmp['value']}"},
            )
        )
        vw = text_width(cmp["value"], small, 700)
        if "compare" in named:
            _underline(out, left, y + small + 6, small, cmp["value"])
        side = left + vw + 16
        if w - left - side >= 140:  # the label sits beside the value
            lines = wrap(cmp["label"], 22, w - left - side)
            put_lines(
                out, side, y + max(0, (small - block_height(lines, 22)) / 2), lines, 22, fill="muted", role="label"
            )
            y += max(small, block_height(lines, 22)) + 14
        else:  # too narrow beside: the label goes under the value
            y += small + (16 if "compare" in named else 10)
            lines = wrap(cmp["label"], 22, inner)
            y = put_lines(out, left, y, lines, 22, fill="muted", role="label") + 9
        if data.get("difference"):
            d = _fit(data["difference"], 22, inner, least=14)
            out.add(
                Text(
                    left,
                    y + 0.8 * d,
                    data["difference"],
                    d,
                    700,
                    fill="ink",
                    role="difference",
                    attrs={"data-value": f"difference, {data['label']}: {data['difference']}"},
                )
            )
            if "difference" in named:
                _underline(out, left, y + d + 6, d, data["difference"])
            y += d + 12
    out.frame = Box(0, 0, w, y + M + 8)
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
    """Random data: small cases, and (one in three) every text at its limit, in wide letters."""
    full = rng.random() < 0.34

    def value():
        if full:
            return longest(rng, LIMITS["value"])
        return rng.choice(
            [
                f"{rng.randint(0, 100)}%",
                f"{rng.random() * 100:.1f}%",
                f"${rng.randint(0, 10**6)}",
                f"{rng.randint(1, 999)} minutes",
                f"{rng.randint(1, 99)},{rng.randint(0, 999):03d} runs",
                words(rng, 1, 2, LIMITS["value"]),
            ]
        )[: LIMITS["value"]]

    def label(cap):
        return longest(rng, cap) if full else words(rng, 1, 8, rng.choice([8, 30, cap]))

    data = {"value": value(), "label": label(LIMITS["label"])}
    if full or rng.random() < 0.7:
        data["compare"] = {"value": value(), "label": label(LIMITS["label"])}
        if full or rng.random() < 0.7:
            data["difference"] = (
                longest(rng, LIMITS["difference"])
                if full
                else rng.choice(["+8 points", "-3 points", "up 20%", "no change"])
            )
    return data


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: a part of the figure: `value`, `compare` or `difference`."""
    return name_list(
        ["value", "compare" if data.get("compare") else None, "difference" if data.get("difference") else None]
    )

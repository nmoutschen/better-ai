"""Decision tree: questions in order down a column, each with the outcome a "yes" leads to beside it, and a "no" path
down to the next question; the last "no" leads to the final outcome.

`graph.py` cannot put an outcome beside its question (it ranks an outcome one step below), so the drawing keeps its own
square routes: a right arrow for "yes", a down arrow for "no".
"""

from __future__ import annotations

import random

from ..problem import Problem
from ..scene import Box, Path, Rect, Scene, Text, text_width
from ._common import name_list, too_wide
from ._sample import fit_text

KIND = "decision"
NAME = "Decision tree"
TASK = "which condition leads where"
SIZE = (560, 480)
ORDER = 30  # the kind's place in the library
LIMITS = {"items": 30, "label": 40, "questions": 30, "yes": 40, "otherwise": 40}
# What each field of the data means, by its path.
MEANINGS = {
    "questions": "the questions, in the order they are asked; a no leads to the next one",
    "questions.label": "the question",
    "questions.yes": "the outcome a yes leads to",
    "otherwise": "the outcome when every answer is no",
}

M = 12
QUESTION_MAX, OUTCOME_MAX = 480, 380  # the widest question and outcome (18 bold) that fit
Q_H, O_H = 70, 54
GAP = 56  # between two questions: the "no" arrow's length
ACROSS = 96  # between a question and its outcome: the "yes" arrow's length


def _schema():
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["questions", "otherwise"],
        "properties": {
            "questions": {
                "type": "array",
                "minItems": 1,
                "maxItems": LIMITS["questions"],
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["label", "yes"],
                    "properties": {
                        "label": {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]},
                        "yes": {"type": "string", "minLength": 1, "maxLength": LIMITS["yes"]},
                    },
                },
            },
            "otherwise": {"type": "string", "minLength": 1, "maxLength": LIMITS["otherwise"]},
        },
    }


SCHEMA = _schema()


def check(data: dict, where: str = "data") -> list[Problem]:
    found = []
    for i, q in enumerate(data["questions"]):
        found.append(too_wide(f"questions[{i}].label", q["label"], 18, 700, QUESTION_MAX))
        found.append(too_wide(f"questions[{i}].yes", q["yes"], 18, 700, OUTCOME_MAX))
    found.append(too_wide("otherwise", data["otherwise"], 18, 700, OUTCOME_MAX))
    return [p for p in found if p]


def _box(out, x, y, w, h, label, hot, fill="background", attrs=None, role=None):
    out.add(
        Rect(
            x,
            y,
            w,
            h,
            fill=fill,
            stroke="highlight" if hot else "border",
            width=2 if hot else 1,
            role="point" if hot else "node",
        )
    )
    out.add(
        Text(
            x + w / 2,
            y + h / 2 + 0.3 * 18,
            label,
            18,
            700,
            fill="heading",
            anchor="middle",
            role=role,
            attrs=attrs or {},
        )
    )


def scene(data: dict, frame: Box, point: list[str]) -> Scene:
    named = set(point)
    qs = data["questions"]
    qw = max(200.0, text_width(data["otherwise"], 18, 700) + 40, *(text_width(q["label"], 18, 700) + 40 for q in qs))
    ow = max(140.0, *(text_width(q["yes"], 18, 700) + 32 for q in qs), text_width(data["otherwise"], 18, 700) + 32)
    content = qw + ACROSS + ow
    w = max(frame.w, content + 2 * M)
    x = (w - content) / 2
    ox = x + qw + ACROSS
    cx = x + qw / 2
    bottom = M + len(qs) * (Q_H + GAP) + O_H
    out = Scene(Box(0, 0, w, bottom + M), direction="down")
    for i, q in enumerate(qs):
        y = M + i * (Q_H + GAP)
        mid = y + Q_H / 2
        _box(out, x, y, qw, Q_H, q["label"], q["label"] in named)
        _box(
            out,
            ox,
            mid - O_H / 2,
            ow,
            O_H,
            q["yes"],
            q["yes"] in named,
            attrs={"data-value": f"{q['label']} yes: {q['yes']}"},
            role="value",
        )
        out.add(Path([(x + qw, mid), (ox, mid)], stroke="ink", arrow=True, role="yes"))
        out.add(Text(x + qw + 12, mid - 8, "yes", 15, fill="muted", role="branch"))
        out.add(Path([(cx, y + Q_H), (cx, y + Q_H + GAP)], stroke="ink", arrow=True, role="no"))
        out.add(Text(cx + 12, y + Q_H + GAP / 2 + 5, "no", 15, fill="muted", role="branch"))
    y = M + len(qs) * (Q_H + GAP)
    _box(
        out,
        x,
        y,
        qw,
        O_H,
        data["otherwise"],
        data["otherwise"] in named,
        fill="surface",
        attrs={"data-value": f"otherwise: {data['otherwise']}"},
        role="value",
    )
    return out


def text(data: dict, width: int, markdown: bool) -> list[str]:
    lines = []
    last = len(data["questions"]) - 1
    for i, q in enumerate(data["questions"]):
        no = data["otherwise"] if i == last else "next question"
        lines.append(f"{'- ' if markdown else ''}{q['label']} Yes: {q['yes']}. No: {no}.")
    lines.append(f"{'- ' if markdown else ''}Otherwise: {data['otherwise']}")
    return lines


def sample(rng: random.Random) -> dict:
    """Small trees, one with 30 questions, and the longest labels that fit."""
    mode = rng.choice(["small", "small", "full", "long"])
    n = 30 if mode == "full" else rng.randint(1, 6)
    size = 40 if mode in ("full", "long") else rng.choice([10, 20, 34])
    questions = [
        {
            "label": fit_text(rng, size - 1, 18, 700, QUESTION_MAX - 20) + ("?" if rng.random() < 0.5 else ""),
            "yes": fit_text(rng, rng.choice([5, 12, 40]), 18, 700, OUTCOME_MAX - 1),
        }
        for _ in range(n)
    ]
    return {"questions": questions, "otherwise": fit_text(rng, rng.choice([8, 40]), 18, 700, OUTCOME_MAX - 1)}


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: a question or an outcome, by its label, or the `otherwise` outcome by
    its text."""
    qs = data["questions"]
    outcomes = dict.fromkeys(q["yes"] for q in qs)  # an outcome of several questions is one outcome
    return name_list([*(q["label"] for q in qs), *outcomes, data["otherwise"]])

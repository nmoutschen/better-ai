"""A second throwaway component kind for the canvas tests: its scene returns a frame taller (and narrower) than its
preferred size, growing with its items, so that the canvas must size each cell from the scene's frame."""

from __future__ import annotations

import random

KIND = "tall"
TASK = "a column of values"
NAME = "Tall column"
SIZE = (240, 300)
LIMITS = {"items": 8, "label": 12}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["items"],
    "properties": {"items": {"type": "array", "minItems": 1, "items": {"type": "string", "minLength": 1}}},
}


def check(data: dict, where: str) -> list:
    return []


def scene(data: dict, frame, point: list[str]):
    """One text per item, 90 units apart: 300 units of frame and more for a few items."""
    from better_ai.show import scene as sc

    out = sc.Scene(sc.Box(0, 0, max(frame.w, 240), max(frame.h, 120 + 90 * len(data["items"]))))
    for i, item in enumerate(data["items"]):
        out.add(sc.Text(20, 60 + 90 * i, item, 16))
    return out


def text(data: dict, width: int, markdown: bool) -> list[str]:
    return [f"{'- ' if markdown else ''}{item}" for item in data["items"]]


def sample(rng: random.Random) -> dict:
    return {"items": [f"v{i}" for i in range(rng.randint(1, LIMITS["items"]))]}


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: an item, by its text."""
    return list(data["items"])

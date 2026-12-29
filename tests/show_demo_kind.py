"""A throwaway component kind for the tests of the canvas spec: it has the shape of a kind module (KIND, TASK, NAME, SIZE,
LIMITS, SCHEMA, check, scene, text, sample) and nothing the drawing needs. The tests put it into `registry.KINDS`."""

from __future__ import annotations

import random

KIND = "demo"
TASK = "a short list of marked values"
NAME = "Demo list"
SIZE = (300, 200)
LIMITS = {"items": 5, "label": 12, "note": 4}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["items"],
    "properties": {
        "unit": {"type": "string", "minLength": 1},
        "items": {"type": "array", "minItems": 1, "maxItems": LIMITS["items"], "items": {"$ref": "#/$defs/item"}},
        "points": {"type": "array", "items": {"$ref": "#/$defs/point"}},
        "next": {"$ref": "#"},
    },
    "$defs": {
        "item": {
            "type": "object",
            "additionalProperties": False,
            "required": ["label", "value"],
            "properties": {
                "label": {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]},
                "value": {"type": "number", "minimum": 0},
                "mark": {"enum": ["yes", "partly", "no", "unknown"]},
                "note": {"type": "string"},
            },
        },
        "point": {
            "type": "object",
            "additionalProperties": False,
            "required": ["x", "y"],
            "properties": {"x": {"type": "number"}, "y": {"type": "number"}},
        },
    },
}


def check(data: dict, where: str) -> list[tuple[str, str, str | None]]:
    """Beyond the schema: two items may not share a label."""
    seen: dict[str, int] = {}
    found = []
    for i, item in enumerate(data.get("items", [])):
        label = item.get("label")
        if label in seen:
            found.append(
                (f"items[{i}].label", f"duplicate label {label!r} (items[{seen[label]}])", "labels must differ")
            )
        seen.setdefault(label, i)
    return found


def scene(data: dict, frame, point: list[str]):
    """One line of text per item, stacked: a clean drawing."""
    from better_ai.show import scene as sc

    out = sc.Scene(sc.Box(0, 0, max(frame.w, 300), max(frame.h, 40 + 30 * len(data["items"]))))
    for i, item in enumerate(data["items"]):
        out.add(sc.Text(20, 40 + 30 * i, f"{item['label']}: {item['value']:g}", 16))
    return out


def text(data: dict, width: int, markdown: bool) -> list[str]:
    unit = f" {data['unit']}" if data.get("unit") else ""
    lines = []
    for item in data["items"]:
        mark = f" ({item['mark']})" if item.get("mark") else ""
        lines.append(f"{'- ' if markdown else ''}{item['label']}: {item['value']:g}{unit}{mark}")
    return lines


def sample(rng: random.Random) -> dict:
    return {
        "items": [{"label": f"item {i}", "value": rng.randint(0, 9)} for i in range(rng.randint(1, LIMITS["items"]))]
    }


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: an item, by its label."""
    return [item["label"] for item in data["items"]]

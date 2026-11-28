"""The parts of show-better's text that come from the kinds: the table of kinds in SKILL.md and the section on kinds
that ends formats/spec.md. Both are generated from each registered kind's `NAME`, `TASK`, `SCHEMA`, `LIMITS` and
`sample`, so they never drift from the code; a test fails when a file differs. Rewrite both with

    PYTHONPATH=src python3 -c 'from better_ai.show import docs; docs.write()'
"""

from __future__ import annotations

import json
import random
import re
from pathlib import Path
from typing import Any

from . import registry, spec

KINDS_HEADING = "## Kinds\n"
TABLE_HEAD = "| For | Kind |\n|---|---|\n"
SEEDS = range(100)  # the seeds an example is chosen from, the first that gives one of a readable size
EXAMPLE_SIZE = (150, 450)  # the characters of a readable example, in compact JSON
SKILL_MD = Path("skills/show-better/SKILL.md")
SPEC_MD = Path("skills/show-better/formats/spec.md")


def ordered() -> list[str]:
    """The registered kinds in the order of the library, then any other registered kind by name."""
    known = [k for k in spec.EXPECTED_KINDS if k in registry.KINDS]
    return known + sorted(k for k in registry.KINDS if k not in spec.EXPECTED_KINDS)


def kinds_table() -> str:
    """The table of kinds in SKILL.md: what each kind is for, its name and its label."""
    rows = [f"| {registry.KINDS[k].TASK} | `{k}` ({registry.KINDS[k].NAME}) |\n" for k in ordered()]
    return TABLE_HEAD + "".join(rows)


# ---------------------------------------------------------------- the field list


def _resolve(node: dict, root: dict) -> dict:
    ref = node.get("$ref")
    if ref == "#":
        return root
    if isinstance(ref, str) and ref.startswith("#/$defs/"):
        return root.get("$defs", {}).get(ref[len("#/$defs/") :], {})
    return node


def _words(values: list) -> str:
    shown = [f"`{v}`" for v in values]
    return shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + f" or {shown[-1]}"


def _types(node: dict) -> list[str]:
    kind = node.get("type")
    return [t for t in (kind if isinstance(kind, list) else [kind]) if t not in (None, "null")]


def _count(node: dict, limit: int | None) -> str:
    low, high = node.get("minItems"), node.get("maxItems", limit)
    if low and high:
        return f"{low} to {high}"
    if high:
        return f"at most {high}"
    return f"at least {low}" if low else ""


def _range(node: dict) -> str:
    low, high = node.get("minimum"), node.get("maximum")
    if low is not None and high is not None:
        return f" from {low} to {high}"
    if low is not None:
        return f", {low} or more"
    return f", {high} or less" if high is not None else ""


def _describe(name: str | None, node: dict, root: dict, limits: dict[str, int], seen: tuple) -> tuple[str, dict | None]:
    """A phrase for one value, and the object whose fields come under it (or None)."""
    if node.get("$ref") is not None:
        if node["$ref"] in seen:
            return "the same shape as the object it is in", None
        seen = (*seen, node["$ref"])
    node = _resolve(node, root)
    if "enum" in node:
        return f"one of {_words([v for v in node['enum'] if v is not None])}", None
    if "const" in node:
        return f"`{node['const']}`", None
    for key in ("anyOf", "oneOf"):
        if key in node:
            parts = [_describe(name, n, root, limits, seen)[0] for n in node[key]]
            return " or ".join(parts), None
    types = _types(node)
    if "array" in types:
        cap = limits.get(name, limits["items"]) if name in limits else None
        count = _count(node, cap)
        inner, fields = _describe(None, node.get("items", {}), root, limits, seen)
        return f"a list of {count + ', each ' if count else ''}{inner}", fields
    if "object" in types or "properties" in node:
        return "an object", node if node.get("properties") else None
    if "string" in types:
        if name in registry.WORDS and name in limits:
            return f"text, at most {limits[name]} words", None
        caps = [node.get("maxLength"), limits.get(name) if name and name != "items" else None]
        most = min((c for c in caps if c is not None), default=None)
        return f"text, at most {most} characters" if most else "text", None
    if "integer" in types:
        return f"a whole number{_range(node)}", None
    if "number" in types:
        return f"a number{_range(node)}", None
    if "boolean" in types:
        return "`true` or `false`", None
    return "any value", None


def field_lines(schema: dict, limits: dict[str, int], root: dict | None = None, depth: int = 0, seen=()) -> list[str]:
    """The fields of an object schema as nested list lines: `- `name` (required): what it holds`."""
    root = schema if root is None else root
    required = set(schema.get("required", []))
    lines = []
    for name, node in schema.get("properties", {}).items():
        phrase, inner = _describe(name, node, root, limits, seen)
        mark = " (required)" if name in required else ""
        lines.append(f"{'  ' * depth}- `{name}`{mark}: {phrase}")
        if inner is not None:
            ref = node.get("$ref") or (node.get("items") or {}).get("$ref")
            lines += field_lines(inner, limits, root, depth + 1, (*seen, ref) if ref else seen)
    return lines


# ---------------------------------------------------------------- the examples


def _readable(text: str) -> bool:
    """No run of wide letters, which the samples use to reach the width limits."""
    return not re.search(r"[WM]{3}", text)


def example(module) -> dict:
    """One example of the kind's data: its sample at the first seed that gives one of a readable size with no run of
    wide letters, or else the shortest of all the seeds."""
    found = [module.sample(random.Random(seed)) for seed in SEEDS]
    low, high = EXAMPLE_SIZE
    for data in found:
        text = json.dumps(data, ensure_ascii=False)
        if low <= len(text) <= high and _readable(text):
            return data
    return min(found, key=lambda d: len(json.dumps(d, ensure_ascii=False)))


def kinds_section() -> str:
    """The section that ends formats/spec.md: per kind, its label, its fields and one example of its data."""
    out = [
        KINDS_HEADING,
        "\nThe fields of each kind's `data`, and one example of the data, made by the code from random words. The",
        " limits are checked by `create`, `set` and `check`.\n",
    ]
    for name in ordered():
        module = registry.KINDS[name]
        data = example(module)
        out.append(f"\n### `{name}`: {module.NAME}, for {module.TASK}\n\n")
        out.append("\n".join(field_lines(module.SCHEMA, registry.limits_of(module))) + "\n\n")
        out.append("```json\n" + json.dumps({"kind": name, "data": data}, ensure_ascii=False) + "\n```\n")
    return "".join(out)


# ---------------------------------------------------------------- writing the files


def _with_table(text: str) -> str:
    start = text.index(TABLE_HEAD)
    end = start + len(TABLE_HEAD)
    while text.startswith("|", end):
        end = text.index("\n", end) + 1
    return text[:start] + kinds_table() + text[end:]


def write(root: Path | None = None) -> None:
    """Rewrite the table of kinds in SKILL.md and the section on kinds of formats/spec.md under the repository root."""
    root = Path(__file__).resolve().parents[3] if root is None else root
    skill = root / SKILL_MD
    skill.write_text(_with_table(skill.read_text(encoding="utf-8")), encoding="utf-8")
    path = root / SPEC_MD
    text = path.read_text(encoding="utf-8")
    head = text[: text.index(KINDS_HEADING)] if KINDS_HEADING in text else text.rstrip("\n") + "\n\n"
    path.write_text(head + kinds_section(), encoding="utf-8")

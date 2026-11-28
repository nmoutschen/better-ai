"""The parts of show-better's text that come from the kinds: the table of kinds in SKILL.md and the section on kinds
that ends formats/spec.md. Both are generated from each registered kind's `NAME`, `TASK`, `SCHEMA`, `LIMITS` and
`sample`, so they never drift from the code; a test fails when a file differs. Rewrite both with

    PYTHONPATH=src python3 -c 'from better_ai.show import docs; docs.write()'
"""

from __future__ import annotations

import functools
import json
import random
import re
from pathlib import Path

from . import registry, spec

KINDS_HEADING = "## Kinds\n"
TABLE_HEAD = "| For | Kind |\n|---|---|\n"
SEEDS = range(100)  # the seeds an example is chosen from
EXAMPLE_SIZE = (0, 450)  # the characters of a readable example, in compact JSON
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


def field_lines(
    schema: dict,
    limits: dict[str, int],
    meanings: dict[str, str] | None = None,
    root: dict | None = None,
    depth: int = 0,
    seen=(),
    at: str = "",
) -> list[str]:
    """The fields of an object schema as nested list lines: `- `name` (required): what it means; what it holds`.
    `meanings` gives the meaning of each field by its path, such as `groups.rows.label`."""
    root = schema if root is None else root
    required = set(schema.get("required", []))
    lines = []
    for name, node in schema.get("properties", {}).items():
        path = f"{at}.{name}" if at else name
        phrase, inner = _describe(name, node, root, limits, seen)
        mark = " (required)" if name in required else ""
        meaning = (meanings or {}).get(path)
        lines.append(f"{'  ' * depth}- `{name}`{mark}: {meaning + '; ' if meaning else ''}{phrase}")
        if inner is not None:
            ref = node.get("$ref") or (node.get("items") or {}).get("$ref")
            lines += field_lines(inner, limits, meanings, root, depth + 1, (*seen, ref) if ref else seen, path)
    return lines


# What each field of each kind's data means, by its path. Every field of every registered kind needs one: a test fails
# when a field has none, so a new field gets its meaning here.
MEANINGS: dict[str, dict[str, str]] = {
    "matrix": {
        "options": "the options compared, one column each",
        "uses": "the use cases a reader can filter the rows by",
        "uses.id": "the name the rows' `tags` give it",
        "uses.label": "the use case as the filter shows it",
        "groups": "the requirements, in groups",
        "groups.title": "the group's heading",
        "groups.rows": "one requirement per row",
        "groups.rows.label": "the requirement",
        "groups.rows.tags": "the `id` of each use case the requirement matters for",
        "groups.rows.cells": "one cell per option, in the order of `options`",
        "groups.rows.cells.mark": "how far the option meets the requirement; `unknown` when the source does not say",
        "groups.rows.cells.note": "why, in a few words, shown under the mark",
    },
    "quadrant": {
        "x": "the horizontal scale",
        "x.label": "what the scale judges",
        "x.low": "the left end",
        "x.high": "the right end",
        "y": "the vertical scale",
        "y.label": "what the scale judges",
        "y.low": "the bottom end",
        "y.high": "the top end",
        "items": "the options placed",
        "items.id": "a short name a highlight can use",
        "items.label": "the option",
        "items.x": "its place on the horizontal scale, 0 at the left end",
        "items.y": "its place on the vertical scale, 0 at the bottom end",
        "corners": "names for the four quarters",
        "corners.top_left": "the top-left quarter",
        "corners.top_right": "the top-right quarter",
        "corners.bottom_left": "the bottom-left quarter",
        "corners.bottom_right": "the bottom-right quarter",
    },
    "decision": {
        "questions": "the questions, in the order they are asked; a no leads to the next one",
        "questions.label": "the question",
        "questions.yes": "the outcome a yes leads to",
        "otherwise": "the outcome when every answer is no",
    },
    "figure": {
        "value": "the figure, as it is written, such as 47%",
        "label": "what it counts",
        "compare": "the figure it is compared with",
        "compare.value": "that figure",
        "compare.label": "what that figure counts",
        "difference": "the difference, as written, such as +8 points",
    },
    "table": {
        "columns": "the columns, in order",
        "columns.label": "the column heading",
        "columns.numeric": "`true` when the column holds numbers: it is aligned right",
        "rows": "one list of cells per row, one cell per column; the first cell names the row",
    },
    "dotplot": {
        "unit": "the unit of the values",
        "keep_order": "`true` to keep the items in the order given instead of sorting them by value",
        "items": "one dot per item",
        "items.id": "a short name a highlight can use",
        "items.label": "the item",
        "items.value": "its value",
    },
    "bars": {
        "unit": "the unit of the values",
        "categories": "the parts each bar is split into, in order, when the bars have `segments`",
        "items": "one bar per item",
        "items.id": "a short name a highlight or `change` can use",
        "items.label": "the item",
        "items.value": "the bar's total when it is not split; `null` for a value still pending, drawn dashed",
        "items.segments": "the value of each part, in the order of `categories`, instead of `value`",
        "items.note": "a note under the bar",
        "change": "a bracket between two bars that shows the change from one total to the other",
        "change.from": "the `id` or `label` of the first bar",
        "change.to": "the `id` or `label` of the second bar",
    },
    "slope": {
        "metric": "what is measured",
        "unit": "its unit",
        "from": "the first state, such as a year",
        "to": "the second state",
        "items": "one line per item",
        "items.id": "a short name a highlight can use",
        "items.label": "the item",
        "items.before": "its value in the first state",
        "items.after": "its value in the second state",
    },
    "line": {
        "unit": "the unit of the values",
        "x_name": "what the steps of the horizontal axis are, such as months",
        "x": "the steps, in order, evenly spaced",
        "series": "one line per series",
        "series.id": "a short name a highlight or a note can use",
        "series.label": "the series, named at its end",
        "series.values": "one value per step of `x`",
        "notes": "notes at chosen points",
        "notes.line": "the `id` or `label` of the series",
        "notes.at": "the step, one of the values of `x`",
        "notes.text": "the note",
    },
    "scatter": {
        "x": "the horizontal measure",
        "x.label": "what it measures",
        "x.unit": "its unit",
        "x.min": "where the axis starts, when not at the lowest value",
        "x.max": "where the axis ends, when not at the highest value",
        "y": "the vertical measure",
        "y.label": "what it measures",
        "y.unit": "its unit",
        "y.min": "where the axis starts, when not at the lowest value",
        "y.max": "where the axis ends, when not at the highest value",
        "points": "one point per item",
        "points.id": "a short name a highlight can use",
        "points.label": "the item",
        "points.x": "its horizontal value",
        "points.y": "its vertical value",
    },
    "units": {
        "unit": "what one mark counts, such as runs",
        "total": "the number of marks: the whole",
        "count": "how many of them are counted",
        "label": "what the counted ones are",
        "rest_label": "what the others are",
        "mark": "the mark of the counted ones: `yes` (✓) or `no` (✕, the default); the others get the other mark",
    },
    "distribution": {
        "unit": "the unit of the values",
        "groups": "one strip and box per group, on one scale",
        "groups.label": "the group",
        "groups.values": "every value observed in the group",
    },
    "quantile": {
        "unit": "the unit of the outcome",
        "values": "the outcomes, each one equal share of the chances",
        "threshold": "the line the reader judges the outcomes against",
        "threshold.value": "where it lies",
        "threshold.label": "what it is, such as a target",
    },
    "multiples": {
        "metric": "what is measured, named once above the panels",
        "unit": "its unit",
        "x": "the steps, in order, the same in every panel",
        "series": "one panel per series, on the same scales",
        "series.id": "a short name a highlight can use",
        "series.label": "the series",
        "series.values": "one value per step of `x`",
    },
    "concept": {
        "concepts": "the ideas",
        "concepts.id": "the name links give it",
        "concepts.label": "the idea",
        "concepts.note": "a few words under it",
        "links": "the relations; each reads as `<from> <label> <to>`",
        "links.from": "the `id` of a concept",
        "links.to": "the `id` of a concept",
        "links.label": "the relation, such as causes",
        "direction": "the way the map runs, `down` (the default) or `right`",
    },
    "route": {
        "nodes": "the nodes",
        "nodes.id": "the name links and the path give it",
        "nodes.label": "the node",
        "nodes.note": "a few words under it",
        "links": "the links between nodes",
        "links.from": "the `id` of a node",
        "links.to": "the `id` of a node",
        "links.label": "what the link is",
        "path": "the route the reader traces, drawn in terracotta",
        "path.label": "what the route is",
        "path.nodes": "the `id` of each node on the route, in order, each linked to the next",
        "direction": "the way the drawing runs, `right` (the default) or `down`",
    },
    "adjacency": {
        "verb": "what a filled cell means, as the row's entity <verb> the column's, such as uses",
        "entities": "the entities, the same in the rows and the columns",
        "links": "one filled cell per link",
        "links.from": "the row's entity, one of `entities`",
        "links.to": "the column's entity, one of `entities`",
    },
    "tree": {
        "root": "the whole",
        "unit": "what the counts count",
        "branches": "its parts",
        "branches.label": "the part",
        "branches.leaves": "what it holds, listed under it",
        "branches.more": "how many more it holds than the leaves listed",
    },
    "sets": {
        "sets": "the categories",
        "items": "the items",
        "items.label": "the item",
        "items.in": "each category it is in, one of `sets`; empty when it is in none",
    },
    "structure": {
        "sections": "the sections of the document, in reading order",
        "sections.label": "the section heading",
        "sections.share": "its share of the text, in percent",
        "relations": "how sections relate, drawn to the side",
        "relations.from": "the `label` of a section",
        "relations.to": "the `label` of a section",
        "relations.label": "the relation, such as gives the evidence for",
    },
    "flow": {
        "steps": "the steps, in order",
        "steps.id": "the name the loop and the stop give it",
        "steps.label": "the step",
        "steps.note": "a few words under it",
        "loop": "a return to an earlier step",
        "loop.from": "the `id` of the step it leaves",
        "loop.to": "the `id` of the earlier step it returns to",
        "loop.label": "why the process repeats",
        "stop": "where the process ends",
        "stop.from": "the `id` of the step it is reached from",
        "stop.exit": "the condition that ends the process, written on the arrow to the stop",
        "stop.label": "what the stop is",
        "stop.note": "a few words under it",
    },
    "lanes": {
        "actors": "who acts, one lane each",
        "actors.id": "the name the steps give it",
        "actors.label": "the actor",
        "steps": "the steps, in order; each leads to the next",
        "steps.id": "a short name a highlight can use",
        "steps.label": "the step",
        "steps.note": "a few words under it",
        "steps.actor": "the `id` of the actor who does it",
        "direction": "the way the steps run, `right` (the default, lanes as rows) or `down` (lanes as columns)",
    },
    "timeline": {
        "events": "the events",
        "events.date": "when it happened, as YYYY-MM-DD",
        "events.label": "the event",
        "interval": "a span marked above the axis with its length",
        "interval.from": "where it starts, as YYYY-MM-DD",
        "interval.to": "where it ends, as YYYY-MM-DD",
    },
}


def field_paths(module) -> list[str]:
    """The path of every field of a kind's data, as `MEANINGS` names them."""
    lines = field_lines(module.SCHEMA, registry.limits_of(module))
    paths, stack = [], []
    for line in lines:
        depth = (len(line) - len(line.lstrip(" "))) // 2
        name = line.split("`")[1]
        stack[depth:] = [name]
        paths.append(".".join(stack))
    return paths


# ---------------------------------------------------------------- the examples


# What each kind's `highlight` names: the code draws those in terracotta. Every registered kind needs an entry.
HIGHLIGHT = {
    "matrix": "an option, by its name, or a row, by its label",
    "quadrant": "an item, by its id or label",
    "decision": "a question or an outcome, by its label, or the `otherwise` outcome by its text",
    "figure": "a part of the figure: `value`, `compare` or `difference`",
    "table": "a row, by its first cell, or one cell, as `<first cell> / <column label>`",
    "dotplot": "an item, by its id or label",
    "bars": "a bar, by its id or label; a change is drawn in terracotta when both its bars are named",
    "slope": "an item, by its id or label",
    "line": "a series, by its id or label",
    "scatter": "a point, by its id or label",
    "units": "the counted part, by `label`, or the rest, by `rest_label`",
    "distribution": "a group, by its label",
    "quantile": "the threshold, as `threshold`, by its label, or by its value as drawn, such as 1 or 0.25",
    "multiples": "a series, by its id or label",
    "concept": "a node, by its id or label",
    "route": "a node, by its id or label; the path is always drawn in terracotta",
    "adjacency": "an entity, by its name: its row and its column",
    "tree": "the root, a branch or a leaf, by its label",
    "sets": "an item, by its label",
    "structure": "a section, by its label",
    "flow": "a step, by its id or label, or the stop, as `stop` or by its label",
    "lanes": "a step, by its id or label, or an actor, by its id or label, which names all of its steps",
    "timeline": "an event, by its label, or the interval, as `interval` or by its length",
}

NUMBER = re.compile(r"^[$€£]?[+-]?\d[\d.,:/ -]*%?$")  # a number or a date written as text: 96%, $8.17, 2026-05-21


def allowed_words(schema) -> set:
    """Every value an `enum` or a `const` of the schema allows: an example keeps these as they are."""
    found: set = set()
    if isinstance(schema, dict):
        found |= {v for v in schema.get("enum", []) if isinstance(v, str)}
        if isinstance(schema.get("const"), str):
            found.add(schema["const"])
        for value in schema.values():
            found |= allowed_words(value)
    elif isinstance(schema, list):
        for value in schema:
            found |= allowed_words(value)
    return found


def _one(name: str) -> str:
    """The word for one item of a list field: `entities` gives `entity`, `options` gives `option`."""
    if name.endswith("ves"):
        return name[:-3] + "f"
    if name.endswith("ies"):
        return name[:-3] + "y"
    return name[:-1] if name.endswith("s") and not name.endswith("ss") else name


def placeholders(data, keep: set):
    """The data with every text value written as a placeholder named by its field, numbered when the field holds more
    than one: `<label 1>`, `<label 2>`. The same text is the same placeholder wherever it is, so the names one part
    gives another still match. Allowed words (`keep`) and numbers written as text stay."""
    first: dict[str, str] = {}

    def walk(value, field, inside_list, visit):
        if isinstance(value, dict):
            return {k: walk(v, k, False, visit) for k, v in value.items()}
        if isinstance(value, list):
            name = "cell" if inside_list else _one(field)
            return [walk(v, name if not isinstance(v, (dict, list)) else field, True, visit) for v in value]
        if isinstance(value, str) and value not in keep and not NUMBER.match(value):
            return visit(value, field)
        return value

    def note(text, field):
        first.setdefault(text, field)
        return text

    walk(data, "value", False, note)
    count: dict[str, int] = {}
    for field in first.values():
        count[field] = count.get(field, 0) + 1
    number: dict[str, int] = {}
    name: dict[str, str] = {}
    for text, field in first.items():
        number[field] = number.get(field, 0) + 1
        name[text] = f"<{field}>" if count[field] == 1 else f"<{field} {number[field]}>"
    return walk(data, "value", False, lambda text, field: name[text])


def _drawable(name: str, data) -> bool:
    record = {
        "type": "canvas",
        "at": "2026-01-01T00:00:00Z",
        "by": "docs",
        "format": spec.FORMAT,
        "title": "t",
        "groups": [{"id": "g", "title": "g"}],
        "components": [{"id": "c", "group": "g", "kind": name, "point": "p", "source": "s", "data": data}],
        "links": [],
    }
    return not spec.problems(record)


def _keys(value) -> set[str]:
    if isinstance(value, dict):
        return set(value).union(*(_keys(v) for v in value.values()))
    if isinstance(value, list):
        return set().union(*(_keys(v) for v in value))
    return set()


def _tame(value) -> bool:
    """No number of more than four digits, written as a number or as text."""
    if isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return abs(value) < 10000
    if isinstance(value, str):
        return not re.search(r"\d{5}", value)
    children = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return all(_tame(v) for v in children)


def _texts(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list)):
        for child in value.values() if isinstance(value, dict) else value:
            yield from _texts(child)


@functools.cache
def _example(module) -> str:
    return json.dumps(_choose(module), ensure_ascii=False)


def example(module) -> dict:
    """One example of the kind's data (see `_choose`), worked out once per kind."""
    return json.loads(_example(module))


def _choose(module) -> dict:
    """One example of the kind's data: its sample with placeholders for its text, from the seeds whose sample passes
    the spec checks and is short enough to read, the one with no number of more than four digits, then the one that
    shows the most fields, then the most distinct texts, then the shortest, then the first seed."""
    high = EXAMPLE_SIZE[1]
    keep = allowed_words(module.SCHEMA)
    best = None
    for seed in SEEDS:
        data = placeholders(module.sample(random.Random(seed)), keep)
        size = len(json.dumps(data, ensure_ascii=False))
        if size > high:
            continue
        rank = (not _tame(data), -len(_keys(data)), -len(set(_texts(data))), size, seed)
        if (best is None or rank < best[0]) and _drawable(module.KIND, data):
            best = (rank, data)
    if best is None:
        raise ValueError(f"{module.KIND}: no sample short enough passes the spec checks with placeholders")
    return best[1]


def kinds_section() -> str:
    """The section that ends formats/spec.md: per kind, its label, its fields, what its highlight names and one example
    of its data."""
    out = [
        KINDS_HEADING,
        "\nThe fields of each kind's `data`, what its `highlight` names, and one example of the data with placeholders",
        " for its text. The limits are checked by `create`, `set` and `check`.\n",
    ]
    for name in ordered():
        module = registry.KINDS[name]
        data = example(module)
        out.append(f"\n### `{name}`: {module.NAME}, for {module.TASK}\n\n")
        out.append("\n".join(field_lines(module.SCHEMA, registry.limits_of(module), MEANINGS.get(name))) + "\n\n")
        out.append(f"`highlight` names {HIGHLIGHT[name]}.\n\n")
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

"""The canvas spec: its schema (generated from the registry), what the hook checks across it, and its digest.

`schemas/spec.schema.json` is written by `schema_text()`; a test fails when the file differs. Regenerate it with

    PYTHONPATH=src python3 -c 'from better_ai.show import spec; spec.write_schema()'

A spec is checked in two steps, as every record is: the schema (types, required fields, each component's `data` by its
kind, with `if`/`then`), then, when the shape is right, `problems`, which says what the schema cannot: the references
between ids, the retired names, the limits, markup where only text may be, and what the log says about boxes. Each
problem is `<field path>: <reason>; <what is allowed>`.
"""

from __future__ import annotations

import functools
import json
import math
import re
from pathlib import Path
from typing import Any

from . import registry

FORMAT = 1
# The kinds the library holds when every task has landed (decision D9), in the order of the requirement.
EXPECTED_KINDS = (
    "matrix",
    "quadrant",
    "decision",
    "figure",
    "table",
    "dotplot",
    "bars",
    "slope",
    "line",
    "scatter",
    "units",
    "distribution",
    "quantile",
    "multiples",
    "concept",
    "route",
    "adjacency",
    "tree",
    "sets",
    "structure",
    "flow",
    "lanes",
    "timeline",
)
GEOMETRY = ("x", "y", "w", "h", "width", "height", "top", "left")  # a component holds none, unless its data defines it
MARKUP = ("<svg", "<path")
SCHEMA_FILE = Path(__file__).resolve().parent / "schemas" / "spec.schema.json"
ID = "^[A-Za-z0-9][A-Za-z0-9_-]*$"
# A field that left the spec for a file of its own, with where it went.
MOVED = {
    "style": "the canvas takes the brand theme of the project or the user: put its colours and fonts in .better/theme.json"
}


# ---------------------------------------------------------------- the schema


def _rename(node: Any, name: str) -> Any:
    """A kind's schema with its own references pointing where its parts are in the spec schema: `#` is
    `#/$defs/data_<kind>` and `#/$defs/x` is `#/$defs/data_<kind>__x`."""
    if isinstance(node, dict):
        out = {}
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                if value == "#":
                    value = f"#/$defs/data_{name}"
                elif value.startswith("#/$defs/"):
                    value = f"#/$defs/data_{name}__{value[len('#/$defs/') :]}"
            out[key] = _rename(value, name)
        return out
    if isinstance(node, list):
        return [_rename(v, name) for v in node]
    return node


def _kind_defs(name: str, module) -> dict[str, dict]:
    """The parts of one kind's schema as `$defs` of the spec schema."""
    root = {k: v for k, v in module.SCHEMA.items() if k not in ("$defs", "$schema", "$id")}
    defs = {f"data_{name}": _rename(root, name)}
    for key, value in module.SCHEMA.get("$defs", {}).items():
        defs[f"data_{name}__{key}"] = _rename(value, name)
    return defs


def build_schema(kinds: dict | None = None) -> dict:
    """The spec schema for these kinds (the registry's by default): each component's `data` is the schema of its kind,
    chosen with `if`/`then`, so a refusal names one kind's field and never lists the others."""
    kinds = registry.KINDS if kinds is None else kinds
    retired = {name: {"description": f"retired: {registry.RETIRED[name]}"} for name in registry.RETIRED_FIELDS}
    defs: dict[str, Any] = {
        "id": {"description": "a name other parts point to", "type": "string", "pattern": ID},
        "text": {"type": "string", "minLength": 1},
        "source": {
            "description": "what the component rests on: a sentence, or the sentence with the section and the passage",
            "anyOf": [
                {"type": "string", "minLength": 1},
                {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["text"],
                    "properties": {
                        "text": {"$ref": "#/$defs/text"},
                        "section": {"type": ["string", "number", "null"]},
                        "quote": {"type": ["string", "null"]},
                        "url": {"type": ["string", "null"], "pattern": "^https?://\\S+$"},
                    },
                },
            ],
        },
        "detail": {
            "description": "what opens under a component when it is clicked",
            "type": ["object", "null"],
            "required": ["text"],
            "additionalProperties": False,
            "properties": {
                "text": {"$ref": "#/$defs/text"},
                "source": {"type": ["string", "null"]},
                "evidence": {"enum": ["strong", "moderate", "weak", "stated", None]},
            },
        },
        "document": {
            "description": "the document the canvas is about, for the sections a source names",
            "type": ["object", "null"],
            "required": ["title"],
            "additionalProperties": False,
            "properties": {
                "title": {"$ref": "#/$defs/text"},
                "address": {"type": ["string", "null"], "pattern": "^https?://\\S+$"},
                "sections": {
                    "type": ["array", "null"],
                    "items": {
                        "type": "object",
                        "required": ["id", "label"],
                        "additionalProperties": False,
                        "properties": {
                            "id": {"type": ["string", "number"], "minLength": 1},
                            "label": {"$ref": "#/$defs/text"},
                            "gist": {"type": ["string", "null"]},
                        },
                    },
                },
            },
        },
        "group": {
            "type": "object",
            "additionalProperties": False,
            "required": ["id", "title"],
            "properties": {"id": {"$ref": "#/$defs/id"}, "title": {"$ref": "#/$defs/text"}},
        },
        "link": {
            "description": "an arrow from one component to another, with what it means",
            "type": "object",
            "additionalProperties": False,
            "required": ["from", "to", "label"],
            "properties": {
                "from": {"$ref": "#/$defs/id"},
                "to": {"$ref": "#/$defs/id"},
                "label": {"type": "string", "minLength": 1, "maxLength": registry.LIMITS["link_label"]},
            },
        },
    }
    component: dict[str, Any] = {
        "description": "one drawing: its kind, the point it makes, what it rests on, and its data. No markup, no position, no size.",
        "type": "object",
        "required": ["id", "group", "kind", "point", "source", "data"],
        "properties": {
            "id": {"$ref": "#/$defs/id"},
            "group": {"$ref": "#/$defs/id"},
            "kind": {"type": "string", "minLength": 1, "description": "one of the kinds of the library"},
            "point": {"$ref": "#/$defs/text"},
            "source": {"$ref": "#/$defs/source"},
            "highlight": {"type": ["array", "null"], "items": {"$ref": "#/$defs/text"}},
            "fills": {"type": ["string", "null"], "description": "the id of a box the user drew, which it fills"},
            "detail": {"$ref": "#/$defs/detail"},
            "data": {"description": "an object of the fields the kind gives; the kind's own schema checks it"},
            **{k: v for k, v in retired.items() if k not in registry.TOP_FIELDS},
        },
    }
    branches = []
    for name in sorted(kinds):
        defs.update(_kind_defs(name, kinds[name]))
        branches.append(
            {
                "if": {"required": ["kind"], "properties": {"kind": {"const": name}}},
                "then": {"properties": {"data": {"$ref": f"#/$defs/data_{name}"}}},
            }
        )
    if branches:
        component["allOf"] = branches
    defs["component"] = component
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "spec.schema.json",
        "title": "a show-better canvas spec: .show/<slug>/spec.json",
        "$comment": "Generated from the registry by better_ai.show.spec (PYTHONPATH=src python3 -c 'from better_ai.show import spec; spec.write_schema()'): do "
        "not edit it by hand. The shape of the spec; the show_spec hook (show/checks.py, show/spec.py) checks what the "
        "schema cannot say: the ids a group, a link or a box names, the retired kinds and fields, the limits, markup where "
        "only text may be, and what the log holds, and it names the field nearest to a misspelled one (the schema lists "
        "no extra fields at the top level or in a component, so that the hook can say which). `format` is stamped by `create`.",
        "x-files": ["spec.json"],
        "x-check": "show_spec",
        "type": "object",
        "required": ["type", "at", "by", "title", "subtitle"],
        "properties": {
            "type": {"const": "canvas"},
            "at": {"$ref": "base.schema.json#/$defs/at"},
            "by": {"$ref": "base.schema.json#/$defs/by"},
            "format": {"const": FORMAT},
            "title": {"$ref": "#/$defs/text"},
            "subtitle": {"$ref": "#/$defs/text"},
            "source": {"type": ["string", "null"]},
            "lang": {"type": ["string", "null"]},
            "document": {"$ref": "#/$defs/document"},
            "groups": {"type": "array", "items": {"$ref": "#/$defs/group"}},
            "components": {"type": "array", "items": {"$ref": "#/$defs/component"}},
            "links": {"type": "array", "items": {"$ref": "#/$defs/link"}},
            **{k: retired[k] for k in registry.TOP_FIELDS},
            **{k: {"description": f"retired: {v}"} for k, v in MOVED.items()},
        },
        "$defs": dict(sorted(defs.items())),
    }


def schema_text(kinds: dict | None = None) -> str:
    return json.dumps(build_schema(kinds), indent=2, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------- what the log holds


def _place(event: dict) -> bool:
    """Whether a box_change names a box by a string and gives its place and size as finite numbers: a line that does
    not is ignored, as a line the log cannot read is."""

    def number(v: Any) -> bool:
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

    return isinstance(event.get("to"), str) and all(number(event.get(k)) for k in ("x", "y", "w", "h"))


def live_boxes(events: list | None) -> dict[str, dict]:
    """The boxes the user drew and did not delete, by id: the latest `box` line of each id, unless a later `delete`
    names it, at the place and size of the latest `box_change` after it (D24: the user moved or resized it)."""
    boxes: dict[str, dict] = {}
    for event in events or []:
        if not isinstance(event, dict):
            continue
        if event.get("type") == "box" and isinstance(event.get("id"), str):
            boxes[event["id"]] = event
        elif event.get("type") == "box_change" and _place(event) and boxes.get(event["to"]) is not None:
            boxes[event["to"]] = {**boxes[event["to"]], **{k: event[k] for k in ("x", "y", "w", "h")}}
        elif event.get("type") == "delete" and isinstance(event.get("to"), str):
            boxes.pop(event["to"], None)
    return boxes


def deleted_boxes(events: list | None) -> set[str]:
    """The ids of the boxes the user drew and then deleted, and did not draw again."""
    drawn: set[str] = set()
    gone: set[str] = set()
    for event in events or []:
        if not isinstance(event, dict):
            continue
        if event.get("type") == "box" and isinstance(event.get("id"), str):
            drawn.add(event["id"])
            gone.discard(event["id"])
        elif event.get("type") == "delete" and event.get("to") in drawn:
            gone.add(event["to"])
    return gone


def latest_moves(events: list | None) -> dict[str, tuple[Any, Any]]:
    """Where the user last dropped each component: its id to `(x, y)`."""
    moves: dict[str, tuple[Any, Any]] = {}
    for event in events or []:
        if isinstance(event, dict) and event.get("type") == "move" and isinstance(event.get("component"), str):
            moves[event["component"]] = (event.get("x"), event.get("y"))
    return moves


def events_of(text: str) -> list[dict]:
    """The lines of a conversation.jsonl that are objects; a line that is not is left out, as a reader of the log does."""
    found = []
    for line in text.split("\n"):
        try:
            value = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(value, dict):
            found.append(value)
    return found


# ---------------------------------------------------------------- what the hook checks


def _distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        previous, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (ca != cb))
    return row[-1]


def closest(word: str, names: list[str]) -> str | None:
    """The name within two edits of `word` (and fewer edits than it has letters), the nearest first."""
    best: tuple[int, str] | None = None
    for name in names:
        d = _distance(word, name)
        if d <= 2 and d < len(word) and (best is None or d < best[0]):
            best = (d, name)
    return best[1] if best else None


@functools.cache
def _fields() -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The fields a spec and a component may hold, from the schema."""
    built = build_schema({})
    return tuple(built["properties"]), tuple(built["$defs"]["component"]["properties"])


def _unknown(at: str, held: dict, known: tuple[str, ...], add) -> None:
    """A field the schema does not list: refused with the closest listed field, or the fields there are."""
    for name in held:
        if name not in known and name != "svg":  # a field named svg is refused as markup
            near = closest(name, list(known)) if isinstance(name, str) else None
            hint = f"did you mean {near!r}? " if near else ""
            add(
                f"{at}.{name}" if at else name,
                "not allowed (the schema does not list it)",
                f"{hint}the fields are {_listed(list(known))}",
            )


def _listed(names: list[str]) -> str:
    return ", ".join(names) if names else "none"


def _no(label: str, value: Any, names: list[str], plural: str) -> tuple[str, str]:
    """`(reason, allowed)` for a name that points nowhere: the closest name, and the names there are."""
    near = closest(value, names) if isinstance(value, str) else None
    hint = f"did you mean {near!r}? " if near else ""
    return f"no {label} {value!r}", f"{hint}{plural}: {_listed(names)}"


def limit_problems(path: str, data: Any, limits: dict[str, int]) -> list[tuple[str, str, str]]:
    """`(path, reason, allowed)` for each list with more items, and each text with more characters (words for a
    `note`), than its limit. A field named in `limits` has that limit; any other list has `items`."""
    found: list[tuple[str, str, str]] = []

    def walk(value: Any, where: str, key: str | None) -> None:
        if isinstance(value, dict):
            for name, child in value.items():
                walk(child, f"{where}.{name}", name)
        elif isinstance(value, list):
            cap = limits[key] if key in limits and key != "items" else limits["items"]
            if len(value) > cap:
                found.append((where, f"{len(value)} items", f"at most {cap}"))
            for i, child in enumerate(value):
                walk(child, f"{where}[{i}]", None)
        elif isinstance(value, str) and key in limits and key != "items":
            n = len(value.split()) if key in registry.WORDS else len(value)
            if n > limits[key]:
                found.append(
                    (where, f"{n} {'words' if key in registry.WORDS else 'characters'}", f"at most {limits[key]}")
                )

    walk(data, path, None)
    return found


def _defined(schema: Any) -> set[str]:
    """Every field name a kind's schema defines anywhere."""
    names: set[str] = set()
    if isinstance(schema, dict):
        names |= set(schema.get("properties", {}))
        for value in schema.values():
            names |= _defined(value)
    elif isinstance(schema, list):
        for value in schema:
            names |= _defined(value)
    return names


def _drawing(path: str, value: Any, defined: set[str] | None) -> list[tuple[str, str, str | None]]:
    """What a component holds that only the code draws: a field named svg, a string with markup in it, and, where
    `defined` is not None, a position or size the kind's schema does not define as data."""
    found: list[tuple[str, str, str | None]] = []
    says = "markup, not text"
    allowed = "the code draws every component: give data, not SVG or paths"

    def walk(item: Any, where: str) -> None:
        if isinstance(item, dict):
            for name, child in item.items():
                here = f"{where}.{name}" if where else name
                if name == "svg":
                    found.append((here, says, allowed))
                elif defined is not None and name in GEOMETRY and name not in defined:
                    found.append((here, "a component holds no position or size", "the code places and sizes it"))
                else:
                    walk(child, here)
        elif isinstance(item, list):
            for i, child in enumerate(item):
                walk(child, f"{where}[{i}]")
        elif isinstance(item, str) and any(m in item for m in MARKUP):
            found.append((where, says, allowed))

    walk(value, path)
    return found


def _not_finite(path: str, value: Any) -> list[tuple[str, str, str | None]]:
    found: list[tuple[str, str, str | None]] = []

    def walk(item: Any, where: str) -> None:
        if isinstance(item, float) and not math.isfinite(item):
            found.append((where, f"{item} is not a finite number", "use a number"))
        elif isinstance(item, dict):
            for name, child in item.items():
                walk(child, f"{where}.{name}")
        elif isinstance(item, list):
            for i, child in enumerate(item):
                walk(child, f"{where}[{i}]")

    walk(value, path)
    return found


def _kind_problems(module, data: Any, where: str) -> list[tuple[str, str, str | None]]:
    """What the kind's own `check` finds, as `(path, reason, allowed)` below `where`."""
    found = []
    for problem in module.check(data, where) or []:
        path, reason, *rest = problem
        found.append((f"{where}.{path}" if path else where, reason, rest[0] if rest else None))
    return found


def _highlight_problems(module, component: dict, at: str) -> list[tuple[str, str, str | None]]:
    """A `highlight` name the kind does not accept for this data draws nothing: refused with the closest name and the
    names there are (D18)."""
    names = component.get("highlight")
    if not isinstance(names, list) or not names:
        return []
    allowed = module.highlights(component.get("data"))
    twice = getattr(allowed, "twice", ())
    found = []
    for j, name in enumerate(point_of(module, component)):
        if isinstance(name, str) and name not in allowed:
            found.append((f"{at}.highlight[{j}]", *_no("highlight", names[j], allowed, "highlights")))
        elif name in twice:
            reason = f"{names[j]!r} names two items"
            found.append((f"{at}.highlight[{j}]", reason, "a label or id that only one item has"))
    return found


def point_of(module, component: dict) -> list:
    """A component's `highlight` as its kind spells each name: a number matches with either minus sign."""
    names = list(component.get("highlight") or [])
    if not names:
        return names

    def plain(name):
        return name.replace("\u2212", "-") if isinstance(name, str) else name

    allowed = module.highlights(component.get("data"))
    spelled = {plain(a): a for a in reversed(allowed)}
    return [name if name in allowed else spelled.get(plain(name), name) for name in names]


def _collisions(module, component: dict, where: str, boxes: dict) -> list[tuple[str, str, str | None]]:
    """A component whose data passes every check but whose drawing has a geometry problem is refused (D11): the
    first problem names what collides, so the agent can change the data. It is drawn once, at the frame the canvas
    gives it (D17): the box it fills, or the kind's preferred size. A drawing that needs more room than the box it fills
    is refused too, so the page never draws it below scale 1 (D8)."""
    from . import canvas
    from . import scene as sc

    fills = component.get("fills")
    in_box = fills is not None and fills in boxes
    wide = canvas.narrow(module, boxes[fills]) if in_box else None
    if wide is not None:
        return [(where, f"needs at least {wide} units wide; box {fills!r} is narrower", "a larger box, or less data")]
    frame = canvas.frame_for(component, module, boxes)
    point = point_of(module, component)
    drawn = module.scene(component.get("data"), frame, point)
    if in_box and (drawn.frame.w > frame.w + 0.5 or drawn.frame.h > frame.h + 0.5):
        size = f"{math.ceil(drawn.frame.w)}×{math.ceil(drawn.frame.h)}"
        return [(where, f"needs {size} units to draw, more than box {fills!r} holds", "a larger box, or less data")]
    unnamed = getattr(module, "unnamed", None)
    left = unnamed(component.get("data"), drawn, point) if unnamed else []
    if left:
        names = ", ".join(map(repr, left))
        return [
            (where, f"no clean place for the name of {names}", "fewer points, shorter labels, or points further apart")
        ]
    found = sc.problems(drawn)
    if not found:
        return []
    if in_box:
        return [
            (where, f"cannot be drawn in box {fills!r} without a collision: {found[0]}", "a larger box, or less data")
        ]
    return [(where, f"cannot be drawn without a collision: {found[0]}", "fewer items, or shorter labels and notes")]


def problems(record: dict, events: list | None = None) -> list[tuple[str, str]]:
    """`(field, message)` for each problem of a spec whose shape is right; `events` are the lines of the log."""
    found: list[tuple[str, str]] = []

    def add(field: str, reason: str, allowed: str | None = None) -> None:
        found.append((field, f"{reason}; {allowed}" if allowed else reason))

    top, inside = _fields()
    _unknown("", record, top, add)
    for name in registry.RETIRED_FIELDS:
        if record.get(name) is not None:
            add(name, f"{name!r} is retired", registry.RETIRED[name])
    for name, where in MOVED.items():
        if record.get(name) is not None:
            add(name, f"{name!r} is retired", where)
    listed = record.get("components") if isinstance(record.get("components"), list) else []
    groups = record.get("groups") if isinstance(record.get("groups"), list) else []
    ids = [c.get("id") for c in listed if isinstance(c, dict)]
    group_ids = [g.get("id") for g in groups if isinstance(g, dict)]
    declared = list(dict.fromkeys(group_ids))
    boxes = live_boxes(events)
    deleted = deleted_boxes(events)
    filled: dict[str, str] = {}
    for i, c in enumerate(listed):
        if not isinstance(c, dict):
            continue
        at = f"components[{i}]"
        _unknown(at, c, inside, add)
        if c.get("id") in ids[:i]:
            add(f"{at}.id", f"duplicate {c['id']!r}", f"components: {_listed(list(dict.fromkeys(ids)))}")
        if c.get("group") not in group_ids:
            add(f"{at}.group", *_no("group", c.get("group"), declared, "groups"))
        for name in registry.RETIRED_FIELDS:
            if name not in registry.TOP_FIELDS and c.get(name) is not None:
                add(f"{at}.{name}", f"{name!r} is retired", registry.RETIRED[name])
        kind = c.get("kind")
        module = registry.KINDS.get(kind) if isinstance(kind, str) else None
        if module is None:
            if kind in registry.RETIRED and kind not in registry.RETIRED_FIELDS:
                add(f"{at}.kind", f"kind {kind!r} is retired", registry.RETIRED[kind])
            else:
                names = sorted(registry.KINDS)
                near = closest(kind, names) if isinstance(kind, str) else None
                hint = f"did you mean {near!r}? " if near else ""
                add(f"{at}.kind", f"unknown kind {kind!r}", f"{hint}the kinds are {_listed(names)}")
        else:
            data = c.get("data")
            where = f"{at}.data"
            lines = _drawing(where, data, _defined(module.SCHEMA))
            lines += _not_finite(where, data)
            lines += [(p, r, a) for p, r, a in limit_problems(where, data, registry.limits_of(module))]
            lines += _kind_problems(module, data, where)
            lines += [] if lines else _highlight_problems(module, c, at)
            lines += [] if lines else _collisions(module, c, where, boxes)
            for path, reason, allowed in lines:
                add(path, reason, allowed)
        rest = {k: v for k, v in c.items() if k != "data"}
        for path, reason, allowed in _drawing(at, rest, None):
            add(path, reason, allowed)
        point = c.get("point")
        cap = registry.LIMITS["point"]
        if isinstance(point, str) and len(point) > cap:
            add(f"{at}.point", f"{len(point)} characters", f"at most {cap}")
        fills = c.get("fills")
        if fills is not None:
            live = f"live boxes: {_listed(list(boxes))}"
            if fills not in boxes:
                if fills not in deleted:  # a box the user deleted: the component takes its computed place (S31)
                    add(f"{at}.fills", f"no box {fills!r}", live)
            elif fills in filled:
                add(f"{at}.fills", f"box {fills!r} is filled by {filled[fills]!r} already", live)
            else:
                filled[fills] = c.get("id")
    used = list(dict.fromkeys(c.get("group") for c in listed if isinstance(c, dict)))
    for i, g in enumerate(groups):
        if not isinstance(g, dict):
            continue
        if g.get("id") in group_ids[:i]:
            add(f"groups[{i}].id", f"duplicate {g['id']!r}", f"groups: {_listed(declared)}")
        if g.get("id") not in used:
            add(f"groups[{i}]", f"no component uses group {g.get('id')!r}", f"groups: {_listed(declared)}")
    for i, link in enumerate(record.get("links") if isinstance(record.get("links"), list) else []):
        label, cap = link.get("label") if isinstance(link, dict) else None, registry.LIMITS["link_label"]
        if isinstance(label, str) and len(label) > cap:
            add(f"links[{i}].label", f"{len(label)} characters", f"at most {cap}")
        for end in ("from", "to"):
            if isinstance(link, dict) and link.get(end) not in ids:
                add(f"links[{i}].{end}", *_no("component", link.get(end), list(dict.fromkeys(ids)), "components"))
    return found


# ---------------------------------------------------------------- sources, text and the digest


def _slug(text: Any) -> str:
    """The anchor GitHub gives a heading: lower case, punctuation dropped, spaces as hyphens."""
    return re.sub(r"[^\w\- ]", "", str(text).strip().lower()).replace(" ", "-")


def source_text(source: Any, document: dict | None = None) -> str:
    """A source as one line: its text, the section, the passage in quotes, and where to read it."""
    if not isinstance(source, dict):
        return str(source or "")
    out = str(source.get("text") or "")
    section, quote, url = source.get("section"), source.get("quote"), source.get("url")
    if section not in (None, ""):
        out += f", section {section}"
    if quote:
        out += f': "{quote}"'
    address = (document or {}).get("address")
    if not url and address and section not in (None, ""):
        url = f"{str(address).split('#')[0]}#{_slug(section)}"
    return f"{out} <{url}>" if url else out


def text_of(component: dict, width: int = 72, markdown: bool = False) -> list[str]:
    """The text equivalent of a component, from its kind; nothing for a kind the registry does not hold."""
    module = registry.KINDS.get(component.get("kind"))
    return list(module.text(component.get("data"), width, markdown)) if module else []


def points(record: dict) -> dict[str, str]:
    return {c["id"]: c["point"] for c in record.get("components") or [] if isinstance(c, dict) and "id" in c}


def digest(record: dict, events: list | None = None) -> list[str]:
    """What `check` prints for a spec without errors: the title and sub-title, then per group each component with its
    point, every value it draws and its source, then the links, then what only the log knows: moves that match no
    component and boxes no component fills."""
    blocks: list[list[str]] = []
    head = [f"TITLE: {record['title']}"]
    for key in ("subtitle", "source"):
        if record.get(key):
            head.append(f"{key.upper()}: {record[key]}")
    document = record.get("document")
    if document:
        address = document.get("address")
        head.append(f"DOCUMENT: {document['title']}{(' <' + address + '>') if address else ''}")
    blocks.append(head)
    listed = [c for c in record.get("components") or [] if isinstance(c, dict)]
    for g in record.get("groups") or []:
        block = [f"GROUP {g['id']}: {g['title']}"]
        for c in listed:
            if c.get("group") != g["id"]:
                continue
            block.append(f"  {c['id']} [{c['kind']}] {c['point']}")
            block += [f"    {line}" for line in text_of(c)]
            block.append(f"    source: {source_text(c.get('source'), document)}")
        blocks.append(block)
    names = points(record)
    links = [
        f"LINK: {names.get(k['from'], k['from'])} → {names.get(k['to'], k['to'])}: {k['label']}"
        for k in record.get("links") or []
    ]
    if links:
        blocks.append(links)
    log = [f"move for {c!r} matches no component; ignored" for c in latest_moves(events) if c not in names]
    taken = {c.get("fills") for c in listed}
    log += [f'box {i} "{b.get("note", "")}": empty' for i, b in live_boxes(events).items() if i not in taken]
    gone = deleted_boxes(events)
    log += [
        f"box {c['fills']} was deleted; {c['id']!r} takes its computed place"
        for c in listed
        if c.get("fills") in gone and c.get("fills") not in live_boxes(events)
    ]
    from . import canvas  # the placement reads this module: imported here, when the digest needs it

    log += canvas.overlaps(record, events)
    if log:
        blocks.append(log)
    return [line for n, block in enumerate(blocks) for line in ([""] if n else []) + block]


def without_nulls(value: Any) -> Any:
    """The value with each object field that holds null left out: an optional field set to null means the same as one
    that is not there. A null inside a list stays."""
    if isinstance(value, dict):
        return {k: without_nulls(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [without_nulls(v) for v in value]
    return value


def write_schema() -> Path:
    """Write the spec schema file from the registry."""
    SCHEMA_FILE.write_text(schema_text(), encoding="utf-8")
    return SCHEMA_FILE

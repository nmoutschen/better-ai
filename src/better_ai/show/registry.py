"""The component kinds, what is retired, and the limits.

`KINDS` maps each kind name to its module in `components/` (a module there whose name does not start with `_`). A kind
module holds everything the library needs of it:

    KIND = "bars"                       the name; the file is components/bars.py
    TASK = "a total and its make-up"    "<NAME>, for <TASK>" labels the kind
    NAME = "Segmented bars"
    SIZE = (600, 600)                   the preferred frame (w, h) in canvas units
    ORDER = 70                          its place in the library's lists
    LIMITS = {"items": 30}              the limits that differ from `LIMITS` here
    MEANINGS = {"items.id": "..."}      what each field of `data` means, by its path: one for every field
    SCHEMA = {...}                      JSON Schema of `data`, additionalProperties false, with every list and text
                                        bounded by its limit; it may use `#/$defs/...` of its own and `#` for itself:
                                        `spec.build_schema` renames them when it joins the schemas
    check(data, where) -> list[Problem]
    scene(data, frame, point) -> Scene
    text(data, width, markdown) -> list[str]
    sample(rng) -> dict
    highlights(data) -> list[str]       the names `highlight` accepts; its docstring begins with
                                        `docs.HIGHLIGHT_LEAD` and says what they are

and, only where the kind needs them:

    spoken(data) -> list[str]           the text for a screen reader, when `text` reads badly aloud
    unnamed(data, scene, point) -> list[str]   the names the scene found no place for, which `check` refuses

A new kind also needs: the count of kinds in tests/test_show_spec.py, the list of components in docs/show-better.md,
and the generated files rewritten (`docs.write()`, `spec.write_schema()`).

`RETIRED` names each kind and field of the slides, with what replaces it; `REPLACED_BY` holds the same replacements as
names, so that a test checks them without reading the advice.
"""

from __future__ import annotations

import importlib
from types import ModuleType

from .. import resources
from .problem import Problem

__all__ = [
    "KINDS",
    "LIMITS",
    "REPLACED_BY",
    "RETIRED",
    "RETIRED_FIELDS",
    "SENTENCE",
    "TOP_FIELDS",
    "Problem",
    "limits_of",
]

SENTENCE = "write it as a sentence in the conversation, or use the kind that shows the relation"

# What replaces each retired kind or field: kinds and fields that are live now. An empty tuple: the sentence advice.
REPLACED_BY: dict[str, tuple[str, ...]] = {
    "svg": (),
    "text": (),
    "numbers": ("figure",),
    "dots": ("distribution",),
    "map": ("structure",),
    "fork": ("decision",),
    "groups": ("tree", "sets"),
    "pairs": ("matrix", "dotplot"),
    "effects": ("matrix", "dotplot"),
    "template": ("kind",),
    "overview": ("groups",),
    "focus": ("highlight",),
    "panels": ("components",),
    "question": ("subtitle",),
}
# These are fields of the old spec; the other names are kinds. `groups` is a retired kind and a live field.
RETIRED_FIELDS = ("template", "overview", "focus", "panels", "question")
# The retired fields of the spec's top level, never of a component.
TOP_FIELDS = ("panels", "question")

_FIELD_ADVICE = {
    "template": "a component has no template; use kind to choose how it is drawn",
    "overview": "the canvas shows the whole at once; use groups to name the parts",
    "focus": "there is no overview to focus; use highlight on a component to name the items its point is about",
    "panels": "the spec holds components, not panels; use components, each with a group and a kind",
    "question": "the line under the title is the sub-title; use subtitle",
}


def _advice(name: str) -> str:
    if name in _FIELD_ADVICE:
        return _FIELD_ADVICE[name]
    names = REPLACED_BY[name]
    return f"use {' or '.join(names)}" if names else SENTENCE


RETIRED: dict[str, str] = {name: _advice(name) for name in REPLACED_BY}

# The limits every kind has, unless its module says otherwise. A number is a count of items for a list, a count of words
# for a `note`, and a count of characters for any other text. A name that is a field of a kind's data (`rows`, `options`)
# sets the limit of the list or text of that name. `link_label` is the limit of a link's label, in characters.
LIMITS: dict[str, int] = {"items": 30, "label": 40, "point": 120, "note": 12, "link_label": 60}
WORDS = ("note",)  # the fields whose limit counts words


def limits_of(module) -> dict[str, int]:
    """The limits of one kind: the table above with the module's own over it."""
    return {**LIMITS, **getattr(module, "LIMITS", {})}


def _load() -> dict[str, ModuleType]:
    """The modules of `components/`, by kind. A folder of a `.pyz` and one of a checkout are read the same way."""
    found = {}
    for entry in sorted(resources.path("show/components").iterdir(), key=lambda e: e.name):
        name = entry.name
        if not name.endswith(".py") or name.startswith("_"):
            continue
        module = importlib.import_module(f"{resources.PACKAGE}.show.components.{name[:-3]}")
        found[getattr(module, "KIND", name[:-3])] = module
    return found


KINDS: dict[str, ModuleType] = _load()


def ordered() -> list[str]:
    """The registered kinds in the order of the library; a kind with no `ORDER` comes last, by name."""
    return sorted(KINDS, key=lambda name: (getattr(KINDS[name], "ORDER", float("inf")), name))

"""The canvas as text: for a terminal (`render --format text`), as Markdown (`--format md`) and as sentences for a screen
reader (`--screen-reader`). Each component's values come from its kind's `text()`; the order is the spec's: the title and
sub-title, each group as a heading with its components, then the links."""

from __future__ import annotations

import re
import sys
import textwrap
import unicodedata

from . import registry
from .components._common import Fixed
from .spec import points, source_text, text_of

ASCII = {
    "\u2212": "-",  # the minus sign of every number
    "±": "+/-",
    "≈": "~",
    "÷": "/",
    "°": " deg",
    "\u00b5": "u",  # the micro sign, and the Greek letter
    "\u03bc": "u",
    "∞": "infinity",
    "√": "sqrt ",
    "Δ": "delta",
    "σ": "sigma",
    "€": "EUR",
    "£": "GBP",
    "¥": "JPY",
    "₹": "INR",
    "₩": "KRW",
    "¢": "c",
    "→": "->",
    "←": "<-",
    "↔": "<->",
    "—": "-",
    "–": "-",
    "…": "...",
    "×": "x",
    "·": "*",
    "•": "*",
    "≥": ">=",
    "≤": "<=",
    "≠": "!=",
    "“": '"',
    "”": '"',
    "‘": "'",
    "’": "'",
}
RULE = set("─│┌┐└┘├┤┬┴┼═║╔╗╚╝╠╣╦╩╬━┃-=_ ")


def plain_ascii(text: str) -> str:
    """The text with each character that is not ASCII replaced by an ASCII one, or by a question mark."""
    for char, ascii_ in ASCII.items():
        text = text.replace(char, ascii_)
    text = re.sub("[⁰¹²³⁴⁵⁶⁷⁸⁹⁻]+", lambda m: "^" + unicodedata.normalize("NFKD", m[0]).replace("\u2212", "-"), text)
    text = re.sub("[¼-¾⅐-⅞]", lambda m: " " + unicodedata.normalize("NFKD", m[0]).replace("\u2044", "/"), text)
    return unicodedata.normalize("NFKD", text).encode("ascii", "replace").decode("ascii")


def _links(spec: dict) -> list[str]:
    names = points(spec)
    return [
        f"{names.get(k['from'], k['from'])} → {names.get(k['to'], k['to'])}: {k['label']}"
        for k in spec.get("links") or []
    ]


def _fit(line: str, width: int, ascii: bool, indent: str = "", hang: str = "", markdown: bool = False) -> list[str]:
    """One line of the output, broken at spaces to keep to the width, its later lines indented by `hang` more. A line
    laid out in columns is left whole, as is a word wider than the line."""
    fixed = isinstance(line, Fixed)
    if ascii:
        line = plain_ascii(line)
    if fixed or len(indent + line) <= width:
        return [indent + line]
    if markdown:  # a later line that began with a list or heading mark would become one: it stays with the word before
        hang = " " * len(item[0]) if (item := re.match(r"(- |\d+\. )", line)) else ""
        line = re.sub(r" (?=([-+*>]|#+|\d+[.)])( |$))", "\ue000", line)
    lines = textwrap.wrap(
        line,
        width,
        initial_indent=indent,
        subsequent_indent=indent + hang,
        break_long_words=False,
        break_on_hyphens=False,
    )
    return [x.replace("\ue000", " ") for x in lines]


def _escaped(value):
    """The spec with each `<` that could open a tag written as an entity, so Markdown shows it and renders nothing.
    The `<` of a source's own `<https://...>` link stays."""
    if isinstance(value, dict):
        return {k: _escaped(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_escaped(v) for v in value]
    return re.sub(r"<(?=[A-Za-z/!?])(?!https?://)", "&lt;", value) if isinstance(value, str) else value


def render_text(spec: dict, width: int | None = None, ascii: bool = False, markdown: bool = False) -> str:
    """The canvas as plain text, or as Markdown with `markdown`. With no `width`, plain text keeps to 72 and Markdown
    is not wrapped: what reads it wraps it."""
    if width is None:
        width = sys.maxsize if markdown else 72
    document = spec.get("document")
    sources = {c["id"]: source_text(c.get("source"), document) for c in spec.get("components") or [] if "id" in c}
    if markdown:  # after the sources, so that a link to a section is made from the section's own name
        spec, sources = _escaped(spec), _escaped(sources)
    lines: list[str] = []

    def add(line: str, indent: str = "", hang: str = "") -> None:
        lines.extend(_fit(line, width, ascii, indent, hang, markdown))

    def head(line: str) -> None:  # a Markdown heading is one line
        add(Fixed(line))

    head(f"# {spec['title']}") if markdown else add(spec["title"])
    if spec.get("subtitle"):
        if markdown:
            add("")
        add(spec["subtitle"])
    add("")
    components = [c for c in spec.get("components") or [] if isinstance(c, dict)]
    for group in spec.get("groups") or []:
        head(f"## {group['title']}") if markdown else add(f"== {group['title']} ==")
        add("")
        for c in components:
            if c.get("group") != group["id"]:
                continue
            values = text_of(c, width if markdown else width - 2, markdown)
            source = f"Source: {sources[c['id']]}"
            if markdown:
                head(f"### {c['point']}")
                add("")
                for v in values:
                    add(v)
                add("")
                add(source)
            else:
                add(c["point"])
                for v in values:
                    add(v, "  ", "  ")
                add(source, "  ", "  ")
            add("")
    links = _links(spec)
    if links:
        if markdown:
            head("## Links")
            add("")
        else:
            add("Links:")
        for link in links:
            add(f"- {link}") if markdown else add(link, "", "  ")
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines) + "\n"


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else f"{text}."


def render_screen_reader(spec: dict, width: int = 72, ascii: bool = False) -> str:
    """The same order as sentences and value lists, with no box lines, bars or rules for a screen reader to read aloud."""
    document = spec.get("document")
    lines = [spec["title"]]
    if spec.get("subtitle"):
        lines.append(spec["subtitle"])
    components = [c for c in spec.get("components") or [] if isinstance(c, dict)]
    for group in spec.get("groups") or []:
        lines += ["", f"Group: {_sentence(group['title'])}"]
        for c in components:
            if c.get("group") != group["id"]:
                continue
            module = registry.KINDS.get(c.get("kind"))
            label = f"{module.NAME}, for {module.TASK}: " if module else ""
            lines += ["", f"{label}{c['point']}"]
            spoken = getattr(module, "spoken", None)
            values = spoken(c.get("data")) if spoken else text_of(c, width, False)
            lines += [type(v)(v.strip()) for v in values if v.strip() and not set(v) <= RULE]
            lines.append(f"Source: {_sentence(source_text(c.get('source'), document))}")
    names = points(spec)
    links = [
        f"Link from {names.get(k['from'], k['from'])} to {names.get(k['to'], k['to'])}: {_sentence(k['label'])}"
        for k in spec.get("links") or []
    ]
    every = [*lines, *([""] if links else []), *links]
    return "\n".join(x for line in every for x in _fit(line, width, ascii)) + "\n"

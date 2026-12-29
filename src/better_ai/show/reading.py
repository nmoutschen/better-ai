"""The canvas as text: for a terminal (`render --format text`), as Markdown (`--format md`) and as sentences for a screen
reader (`--screen-reader`). Each component's values come from its kind's `text()`; the order is the spec's: the title and
sub-title, each group as a heading with its components, then the links."""

from __future__ import annotations

import re
import unicodedata

from . import registry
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


def render_text(spec: dict, width: int = 72, ascii: bool = False, markdown: bool = False) -> str:
    """The canvas as plain text, or as Markdown with `markdown`."""
    document = spec.get("document")
    lines = [f"# {spec['title']}" if markdown else spec["title"]]
    if spec.get("subtitle"):
        lines += ["", spec["subtitle"]] if markdown else [spec["subtitle"]]
    lines.append("")
    components = [c for c in spec.get("components") or [] if isinstance(c, dict)]
    for group in spec.get("groups") or []:
        lines += [f"## {group['title']}" if markdown else f"== {group['title']} ==", ""]
        for c in components:
            if c.get("group") != group["id"]:
                continue
            values = text_of(c, width, markdown)
            source = f"Source: {source_text(c.get('source'), document)}"
            if markdown:
                lines += [f"### {c['point']}", "", *values, "", source, ""]
            else:
                lines += [c["point"], *[f"  {v}" for v in values], f"  {source}", ""]
    links = _links(spec)
    if links:
        lines += ["## Links", "", *[f"- {k}" for k in links]] if markdown else ["Links:", *links]
    while lines and lines[-1] == "":
        lines.pop()
    out = "\n".join(lines) + "\n"
    return plain_ascii(out) if ascii else out


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else f"{text}."


def render_screen_reader(spec: dict, width: int = 72) -> str:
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
            lines += [v.strip() for v in values if v.strip() and not set(v) <= RULE]
            lines.append(f"Source: {_sentence(source_text(c.get('source'), document))}")
    names = points(spec)
    links = [
        f"Link from {names.get(k['from'], k['from'])} to {names.get(k['to'], k['to'])}: {_sentence(k['label'])}"
        for k in spec.get("links") or []
    ]
    return "\n".join([*lines, *([""] if links else []), *links]) + "\n"

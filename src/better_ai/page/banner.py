"""The banner every skill page shares: the skill's mark, the skill's name, the title, the sub-title and the figures.

Every page draws the same banner: `html(skill, title, subtitle)` writes it, the shell and show-better's rendered deck put it
at the top, and `page.js`'s `pageHeading` sets its title and sub-title from the `heading` the server adds to the page's
data. A skill gives only its `heading(data)`: the title and the sub-title, from its own data.

A mark is a 7 x 7 grid of square cells (Key Frets): every stroke and every gap between strokes is one cell wide. The same
mark is the page's tab icon.
"""

from __future__ import annotations

import html as _html
import re
import urllib.parse

from . import theme

GRID = 7

# One row per line, `x` a filled cell. Every stroke and every gap is one cell wide.
MARKS = {
    "architect-better": ("xxxxxxx", "x     x", "x xxx x", "x x x x", "x x x x", "x x x x", "x x x x"),
    "code-better": ("xxxxxxx", "      x", "xxxxxxx", "x      ", "xxxxxxx", "    x x", "    xxx"),
    "design-better": ("xxx    ", "x x x x", "xxx xxx", "x x x x", "x x xxx", "x x x x", "    xxx"),
    "discover-better": ("xxx xxx", "x x x x", "xxx xxx", "x x x x", "  xxx  ", "  x x  ", "  xxx  "),
    "research-better": ("  xxx  ", "  x x  ", "xxxxxxx", "x x x x", "xxxxxxx", "x x x  ", "xxxxx  "),
    "show-better": ("xxxxx  ", "x x x  ", "xxxxxxx", "  x x x", "  xxxxx", "    x x", "    xxx"),
}


def _cells(skill: str) -> str:
    """The mark's filled cells as SVG rectangles, one per run of filled cells in a row."""
    out = []
    for y, row in enumerate(MARKS.get(skill, ())):
        for run in re.finditer(r"x+", row):
            out.append(f'<rect x="{run.start()}" y="{y}" width="{len(run.group())}" height="1"/>')
    return "".join(out)


def mark(skill: str) -> str:
    """The skill's mark as inline SVG in the colour of its text; empty for a page that is not a skill's."""
    if skill not in MARKS:
        return ""
    return (
        f'<svg class="logo" viewBox="0 0 {GRID} {GRID}" fill="currentColor" shape-rendering="crispEdges" '
        f'aria-hidden="true">{_cells(skill)}</svg>'
    )


def icon_link(skill: str) -> str:
    """The `<link rel="icon">` of the skill's page: its mark in the theme's on-primary on its primary, as on the banner,
    as a data address."""
    if skill not in MARKS:
        return ""
    colours = theme.active().colours
    back, fore = colours["primary"], colours["on-primary"]
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-0.5 -0.5 {GRID + 1} {GRID + 1}" shape-rendering="crispEdges">'
        f'<rect x="-0.5" y="-0.5" width="{GRID + 1}" height="{GRID + 1}" fill="{back}"/>'
        f'<g fill="{fore}">{_cells(skill)}</g></svg>'
    )
    return f'<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,{urllib.parse.quote(svg)}">'


def html(skill: str, title: str = "", subtitle: str = "", status: str = "") -> str:
    """The banner: mark, skill name, title and sub-title on the left; `status`, the figures and buttons, on the right.
    `title` and `subtitle` are escaped here; `status` is markup the caller wrote."""
    t, s = _html.escape(title), _html.escape(subtitle)
    name = f'<p class="skill">{_html.escape(skill)}</p>' if skill else ""
    return (
        f'<header class="bar">{mark(skill)}<div class="ttl">{name}'
        f'<h1 id="title" dir="auto" title="{t}">{t}</h1>'
        f'<p class="subtitle" id="subtitle" dir="auto" title="{s}">{s}</p></div>'
        f'<div class="stats" id="status">{status}</div></header>'
    )


def text(value) -> str:
    """A field's text, or the empty string for a missing or non-text value."""
    return value.strip() if isinstance(value, str) else ""


def first_sentence(value) -> tuple[str, str]:
    """The text's first sentence, without a full stop at its end, and the rest on one line. A sentence ends at the first
    `.`, `!` or `?` followed by white space or the end, as discover-better's page reads it; text with none ends at its
    first line."""
    words = text(value)
    found = re.search(r"[.!?](?=\s|$)", words)
    end = found.end() if found else len(words.split("\n", 1)[0])
    first, rest = words[:end], words[end:]
    return " ".join(first.split()).removesuffix("."), " ".join(rest.split())


def heading(heading_of, data) -> dict:
    """The `heading` a page's data carries: the skill's title and sub-title for this data, as text."""
    title, subtitle = heading_of(data) if heading_of else ("", "")
    return {"title": text(title), "subtitle": text(subtitle)}

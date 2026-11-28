"""Comparison matrix: options as columns, criteria as rows under group headings, a round mark per cell.

A mark is yes, partly, no or unknown (a dashed ring), with an optional note of a few words. Rows carry use-case tags: the
page filters rows by them and recounts, per option, the yes and partly over the rows in view. The scene draws every
row and the count for all rows under each option header (`role="filter-count"`, `data-option`); each row is a
transparent `Rect` (`role="filter-row"`, `data-row`, `data-tags`), each chip is `role="filter-use"` with `data-use`, and
each mark carries `data-mark`, `data-option` and `data-row` (the filter's roles are its own, so no other kind's role
can be taken for them).

The scene may be wider and taller than the frame it is given (60 rows and 12 options need room): its own `frame` says
how much. This module also holds the small drawing helpers the other table-like kinds use (`wrap`, `put`, `words`).
"""

from __future__ import annotations

import random
import textwrap

from ..problem import Problem
from ..scene import MARKS, Box, Line, Mark, Rect, Scene, Text, text_width
from ._common import name_list

KIND = "matrix"
NAME = "Comparison matrix"
TASK = "choosing between options"
SIZE = (760, 600)
LIMITS = {
    "items": 60,
    "groups": 60,
    "rows": 60,
    "options": 12,
    "cells": 12,
    "tags": 6,
    "label": 40,
    "note": 8,
    "uses": 6,
}

M = 8  # the margin kept inside the frame (the geometry check needs 6)
CW = 112  # an option column
PITCH = 5  # the gap added to a text size for the next line


def _schema():
    label = {"type": "string", "minLength": 1, "maxLength": LIMITS["label"]}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["options", "groups"],
        "properties": {
            "options": {"type": "array", "minItems": 1, "maxItems": LIMITS["options"], "items": label},
            "uses": {
                "type": "array",
                "maxItems": LIMITS["uses"],
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["id", "label"],
                    "properties": {"id": {"type": "string", "minLength": 1, "maxLength": 20}, "label": label},
                },
            },
            "groups": {
                "type": "array",
                "minItems": 1,
                "maxItems": LIMITS["groups"],
                "items": {"$ref": "#/$defs/group"},
            },
        },
        "$defs": {
            "group": {
                "type": "object",
                "additionalProperties": False,
                "required": ["title", "rows"],
                "properties": {
                    "title": label,
                    "rows": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": LIMITS["rows"],
                        "items": {"$ref": "#/$defs/row"},
                    },
                },
            },
            "row": {
                "type": "object",
                "additionalProperties": False,
                "required": ["label", "cells"],
                "properties": {
                    "label": label,
                    "tags": {
                        "type": "array",
                        "maxItems": LIMITS["tags"],
                        "items": {"type": "string", "minLength": 1, "maxLength": 20},
                    },
                    "cells": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": LIMITS["cells"],
                        "items": {"$ref": "#/$defs/cell"},
                    },
                },
            },
            "cell": {
                "type": "object",
                "additionalProperties": False,
                "required": ["mark"],
                "properties": {"mark": {"enum": list(MARKS)}, "note": {"type": "string", "maxLength": 80}},
            },
        },
    }


SCHEMA = _schema()


# ---------- drawing helpers, shared with sets, adjacency, table and figure ----------


def wrap(text: str, size: float, width: float, weight: int = 400) -> list[str]:
    """`text` in lines no wider than `width`, broken at spaces; a word wider than a line is broken inside, with a hyphen."""
    lines, line = [], ""
    for word in str(text).split():
        while text_width(word, size, weight) > width and len(word) > 1:
            fit = len(word) - 1
            while fit > 1 and text_width(word[:fit] + "-", size, weight) > width:
                fit -= 1
            if line:
                lines.append(line)
                line = ""
            lines.append(word[:fit] + "-")
            word = word[fit:]
        trial = f"{line} {word}".strip()
        if line and text_width(trial, size, weight) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    return lines or [""]


def put(scene, x, top, s, size, **kw):
    """A text whose box starts at `top`; returns the next free `top` below it."""
    scene.add(Text(x, top + 0.8 * size, s, size, **kw))
    return top + size + PITCH


def put_lines(scene, x, top, lines, size, **kw):
    for line in lines:
        top = put(scene, x, top, line, size, **kw)
    return top


def block_height(lines, size):
    return len(lines) * (size + PITCH) - PITCH


WIDE = ["WWWWWWWWWW", "MMMMMMMM", "WMWMWMWM", "WWW", "MWWWMW"]


def words(rng: random.Random, low: int, high: int, cap: int, wide: bool | None = None) -> str:
    """Random words, `low` to `high` of them, at most `cap` characters, never empty. About one text in four is made of
    wide letters (W and M), the widest the font draws; `wide` forces it or forbids it."""
    bank = (
        "run model case judge page record source check cost time budget review trial option flow agent "
        "unreadable internationalisation configuration reproducibility dependency"
    ).split()
    if wide is None:
        wide = rng.random() < 0.25
    out = " ".join(rng.choice(WIDE if wide else bank) for _ in range(rng.randint(low, high)))
    return (out[:cap].rstrip() or "a")[:cap]


def longest(rng: random.Random, cap: int) -> str:
    """A text of exactly `cap` characters, in wide letters: one word, or words of different lengths."""
    if rng.random() < 0.5:
        return ("WM" * cap)[:cap]
    out = ""
    while len(out) < cap:
        out += rng.choice(WIDE) + " "
    out = out[:cap]
    return out[:-1] + "W" if out.endswith(" ") else out


def unique(rng: random.Random, n: int, cap: int, full: bool = False) -> list[str]:
    """`n` different labels of varied length, each at most `cap` characters; `full` makes each as long as allowed."""
    out: list[str] = []
    while len(out) < n:
        suffix = f" {len(out) + 1}"
        if full:
            w = longest(rng, cap - len(suffix)) + suffix
        else:
            w = words(rng, 1, 5 if rng.random() < 0.7 else 8, rng.choice([8, 14, 24, cap]))
            w = w[: cap - len(suffix)].rstrip() + suffix
        if w not in out:
            out.append(w)
    return out


def outline(scene, box, width=2):
    """The terracotta outline of the item a point names: the only terracotta a kind draws."""
    scene.add(Rect(box.x, box.y, box.w, box.h, fill=None, stroke="terracotta", width=width))


# ---------- check ----------


def check(data: dict, where: str = "data") -> list[tuple[str, str, str | None]]:
    found: list[tuple[str, str, str | None]] = []
    options = data.get("options", [])
    uses = [u.get("id") for u in data.get("uses", [])]
    for i, o in enumerate(options):
        if options.index(o) != i:
            found.append((f"options[{i}]", f"duplicate option {o!r}", "each option once, so a highlight names one"))
    for i, u in enumerate(uses):
        if u == "all" or uses.index(u) != i:
            found.append((f"uses[{i}].id", f"use id {u!r} is taken or reserved", "ids differ and are not 'all'"))
    seen: list[str] = []
    count = 0
    for g, group in enumerate(data.get("groups", [])):
        for r, row in enumerate(group.get("rows", [])):
            count += 1
            at = f"groups[{g}].rows[{r}]"
            if row.get("label") in seen:
                found.append(
                    (f"{at}.label", f"duplicate row {row['label']!r}", "each row once, so a highlight names one")
                )
            seen.append(row.get("label"))
            if len(row.get("cells", [])) != len(options):
                found.append(
                    (
                        f"{at}.cells",
                        f"{len(row.get('cells', []))} cells for {len(options)} options",
                        "one cell per option",
                    )
                )
            for t, tag in enumerate(row.get("tags", [])):
                if tag not in uses:
                    found.append((f"{at}.tags[{t}]", f"unknown use {tag!r}", ", ".join(uses) or "no uses are defined"))
            for c, cell in enumerate(row.get("cells", [])):
                n = len(str(cell.get("note", "")).split())
                if n > LIMITS["note"]:
                    found.append((f"{at}.cells[{c}].note", f"a note of {n} words", f"at most {LIMITS['note']} words"))
    if count > LIMITS["rows"]:
        found.append(("groups", f"{count} rows", f"at most {LIMITS['rows']} rows"))
    return [Problem(*p) for p in found]


# ---------- scene ----------

KEY = (("yes", "yes"), ("partly", "partly"), ("no", "no"), ("unknown", "unknown"))


def _counts(rows, n):
    out = []
    for j in range(n):
        yes = sum(1 for r in rows if r["cells"][j]["mark"] == "yes")
        partly = sum(1 for r in rows if r["cells"][j]["mark"] == "partly")
        out.append((yes, partly))
    return out


def scene(data: dict, frame: Box, point: list[str]) -> Scene:
    options = data["options"]
    n = len(options)
    named = set(point)
    uses = [("all", "All")] + [(u["id"], u["label"]) for u in data.get("uses", [])]
    chips = [text_width(label, 13, 700) + 22 for _, label in uses] if len(uses) > 1 else []
    rows = [r for g in data["groups"] for r in g["rows"]]
    label_w = min(230, max([120] + [text_width(r["label"], 14) + 12 for r in rows]))
    counts = _counts(rows, n)
    count_text = [f"{yes} yes, {partly} partly of {len(rows)}" for yes, partly in counts]
    base = max([CW] + [text_width(t, 12) + 12 for t in count_text])  # an option column fits its count line
    key_w = sum(2 * 9 + 6 + text_width(word, 12) + 18 for _, word in KEY) - 18
    w = max(frame.w, M + label_w + n * base + M, key_w + 2 * M, (max(chips) + 2 * M) if chips else 0)
    free = w - (M + label_w + n * base + M)
    cw = base + min(free / n, 40)
    label_w += free - min(free / n, 40) * n
    x0 = M + label_w  # where the option columns start
    out = Scene(Box(0, 0, w, frame.h))

    y = M + 4
    if chips:
        x = M
        for k, (use, label) in enumerate(uses):
            cwid = chips[k]
            if x + cwid > w - M and x > M:
                x, y = M, y + 36
            on = k == 0
            attrs = {"data-use": use}
            out.add(
                Rect(
                    x,
                    y,
                    cwid,
                    28,
                    fill="cream",
                    stroke="ink" if on else "sand",
                    width=2 if on else 1,
                    role="filter-use",
                    attrs=attrs,
                )
            )
            out.add(
                Text(
                    x + cwid / 2,
                    y + 19,
                    label,
                    13,
                    700,
                    anchor="middle",
                    fill="ink",
                    role="filter-use",
                    attrs=dict(attrs),
                )
            )
            x += cwid + 8
        y += 28 + 14

    head_lines = [wrap(o, 14, cw - 12, 700) for o in options]
    head_top, head_h = y, max(block_height(h, 14) for h in head_lines)
    for j, lines in enumerate(head_lines):
        put_lines(
            out, x0 + j * cw + cw / 2, head_top, lines, 14, weight=700, anchor="middle", fill="heading", role="option"
        )
    count_top = head_top + head_h + 6
    for j, line in enumerate(count_text):
        put(
            out,
            x0 + j * cw + cw / 2,
            count_top,
            line,
            12,
            anchor="middle",
            fill="muted",
            role="filter-count",
            attrs={"data-option": str(j)},
        )
    y = count_top + 12 + 8
    out.add(Line(M, y, w - M, y, stroke="ink", width=1.5))
    for j, o in enumerate(options):
        if o in named:
            outline(out, Box(x0 + j * cw + 2, head_top - 4, cw - 4, y - 3 - (head_top - 4)))

    index = 0
    for group in data["groups"]:
        y += 12
        y = put(out, M, y, group["title"], 12, weight=700, fill="muted", role="group") - PITCH + 6
        out.add(Line(M, y, w - M, y, stroke="sand", width=1))
        for row in group["rows"]:
            lab = wrap(row["label"], 14, label_w - 12)
            notes = [wrap(c.get("note", ""), 11, cw - 10) if c.get("note") else [] for c in row["cells"]]
            note_h = max(block_height(nl, 11) if nl else 0 for nl in notes)
            h = max(8 + 22 + (4 + note_h if note_h else 0) + 8, 12 + block_height(lab, 14) + 8)
            attrs = {"data-row": str(index), "data-tags": " ".join(row.get("tags", []))}
            out.add(Rect(M, y, w - 2 * M, h, fill=None, stroke=None, role="filter-row", attrs=attrs))
            put_lines(out, M + 4, y + 12, lab, 14, fill="ink", role="row-label", attrs={"data-row": str(index)})
            for j, cell in enumerate(row["cells"]):
                cx = x0 + j * cw + cw / 2
                out.add(
                    Mark(
                        cx,
                        y + 8 + 11,
                        11,
                        cell["mark"],
                        attrs={
                            "data-mark": cell["mark"],
                            "data-value": f"{row['label']}, {options[j]}: {cell['mark']}",
                            "data-option": str(j),
                            "data-row": str(index),
                        },
                    )
                )
                put_lines(
                    out, cx, y + 8 + 22 + 4, notes[j], 11, anchor="middle", fill="muted", attrs={"data-row": str(index)}
                )
            y += h
            out.add(Line(M, y, w - M, y, stroke="line", width=1))
            if row["label"] in named:
                outline(out, Box(M, y - h, w - 2 * M, h))
            index += 1

    y += 14
    x = M
    for mark, word in KEY:
        out.add(Mark(x + 9, y + 9, 9, mark))
        put(out, x + 2 * 9 + 6, y + 3, word, 12, fill="muted", role="key")
        x += 2 * 9 + 6 + text_width(word, 12) + 18
    out.frame = Box(0, 0, w, y + 18 + M)
    return out


# ---------- text ----------


def text(data: dict, width: int, markdown: bool) -> list[str]:
    options = data["options"]
    uses = {u["id"]: u["label"] for u in data.get("uses", [])}
    rows = [r for g in data["groups"] for r in g["rows"]]
    lines = [f"Options: {', '.join(options)}. Marks: yes, partly, no, unknown."]
    lines.append(
        "Yes or partly over all rows: "
        + ", ".join(
            f"{o} {yes + partly} of {len(rows)}"
            for o, (yes, partly) in zip(options, _counts(rows, len(options)), strict=True)
        )
        + "."
    )
    for group in data["groups"]:
        lines.append("")
        lines.append(f"**{group['title']}**" if markdown else group["title"])
        for row in group["rows"]:
            tags = f" [{', '.join(uses[t] for t in row['tags'])}]" if row.get("tags") else ""
            cells = "; ".join(
                f"{o} {c['mark']}" + (f" ({c['note']})" if c.get("note") else "")
                for o, c in zip(options, row["cells"], strict=True)
            )
            first = f"- {row['label']}{tags}: " if markdown else f"{row['label']}{tags}: "
            lines += textwrap.wrap(first + cells, max(width, 20), subsequent_indent="  ")
    return lines


# ---------- sample ----------


def sample(rng: random.Random) -> dict:
    """Random data: small cases, and (one in seven) data at every limit: 12 options, 60 rows, 6 uses and tags, the
    longest labels and notes, in wide letters."""
    full = rng.random() < 0.15
    n = LIMITS["options"] if full else rng.choice([1, 2, 3, 4, 6, 8, 12, rng.randint(1, 12)])
    options = unique(rng, n, LIMITS["label"] if full else 24, full)
    count = LIMITS["uses"] if full else rng.choice([0, 0, 1, 2, 3, 6])
    uses = [
        {"id": f"u{i}", "label": longest(rng, LIMITS["label"]) if full else words(rng, 1, 4, 40)} for i in range(count)
    ]
    budget = LIMITS["rows"] if full else rng.choice([1, 3, 8, 20, rng.randint(1, 60)])
    labels = iter(unique(rng, 60, LIMITS["label"], full))
    groups = []
    for _ in range(5 if full else rng.randint(1, min(5, budget))):
        take = max(1, min(budget, rng.randint(1, 15) if not full else 12))
        budget -= take
        rows = []
        for _ in range(take):
            cells = []
            for _ in options:
                cell = {"mark": rng.choice(MARKS)}
                if rng.random() < (0.12 if full else 0.3):  # at the limit, notes are the longest but not in every cell
                    cell["note"] = (
                        " ".join(rng.choice(WIDE) for _ in range(LIMITS["note"])) if full else words(rng, 1, 8, 80)
                    )
                    cell["note"] = cell["note"][:80].rstrip()
                cells.append(cell)
            row = {"label": next(labels), "cells": cells}
            if uses and (full or rng.random() < 0.5):
                k = LIMITS["tags"] if full else rng.randint(1, 2)
                row["tags"] = sorted({rng.choice(uses)["id"] for _ in range(k)})
            rows.append(row)
        groups.append({"title": longest(rng, LIMITS["label"]) if full else words(rng, 1, 3, 40), "rows": rows})
        if budget <= 0:
            break
    data = {"options": options, "groups": groups}
    if uses:
        data["uses"] = uses
    return data


def highlights(data: dict) -> list[str]:
    """The names `highlight` accepts for this data: an option, by its name, or a row, by its label."""
    return name_list([*data["options"], *(r["label"] for g in data["groups"] for r in g["rows"])])

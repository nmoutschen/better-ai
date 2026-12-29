"""show-better's commands and page: `render` (a page, text or Markdown), the `check` digest, and the live page."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

from .. import cli, page, paths, records, resources, schema
from ..paths import Refused, Unit, refusal
from . import canvas, reading, spec

HEAD = "spec.json"
PAGE = "page.html"
SKILL_NAME = "show-better"


class Examined(NamedTuple):
    """A unit's spec, checked: the problems as `<file>:<line>: <field>: <reason>` lines, and (when there are none) the
    spec without its nulls and the digest."""

    errors: list[str]
    spec: dict | None
    digest: list[str]


def _shown(unit: Unit) -> Path:
    shown = os.path.relpath(unit.path)
    return Path(shown if not shown.startswith("..") else unit.path) / HEAD


def read_events(unit: Unit) -> list[dict]:
    """The lines of the unit's conversation.jsonl that are objects; none when there is no log."""
    try:
        return spec.events_of(paths.read_bytes(unit, "conversation.jsonl").decode("utf-8"))
    except (OSError, UnicodeDecodeError, Refused):
        return []


# ---------------------------------------------------------------- the format of the unit, checked first


def _found(head: dict) -> str:
    kind, number = head.get("type"), head.get("format")
    format_ = f"format {number}" if number is not None else "no format"
    if kind == "canvas":
        return format_
    return f"{f'type {kind!r}' if kind is not None else 'no type'}, {format_}"


@paths.unit_guard(SKILL_NAME)
def format_guard(unit: Unit) -> None:
    """Every verb on a unit begins here: a spec that is not a canvas of format 1 is refused, before any schema or log
    check, with how to make a canvas. A spec that cannot be read is the schema check's to report."""
    try:
        head = json.loads(paths.read_bytes(unit, HEAD))
    except (OSError, ValueError, RecursionError, Refused):
        return
    if not isinstance(head, dict) or (head.get("type") == "canvas" and head.get("format") == spec.FORMAT):
        return
    if head.get("type") == "canvas":
        number = head.get("format")
        what = f"a canvas of format {number}" if number is not None else "a canvas with no format"
    else:
        what = "slides from an earlier show-better"
    raise Refused(
        f"{unit.label}: this unit holds {what}, which this version cannot open. "
        f"Make a canvas: create {unit.kind.folder}/<new slug> --by <name>. "
        f"Found {_found(head)}; this version reads format {spec.FORMAT}."
    )


@records.create_step(SKILL_NAME)
def stamp_format(ctx: records.CreateContext) -> None:
    """`create` writes the format after `type`, `at` and `by`: the agent does not type it. One it did type is kept, for
    the schema to refuse if it is not this version's."""
    record = ctx.record
    if record is None:
        return
    rest = {k: v for k, v in record.items() if k not in ("type", "at", "by", "format")}
    head = {k: record[k] for k in ("type", "at", "by")} | {"format": record.get("format", spec.FORMAT)}
    record.clear()
    record.update({**head, **rest})


@records.set_step(SKILL_NAME)
def keep_format(ctx: records.SetContext) -> None:
    """`format` is the command's: `set` may not remove or change it, which would lock the unit out of every verb."""
    if "format" in ctx.unsets or ("format" in ctx.patch and ctx.patch["format"] != spec.FORMAT):
        raise refusal(ctx.unit.label, "format is stamped by create and cannot be unset or changed", "leave format out")


# ---------------------------------------------------------------- check


def examine(unit: Unit, now: datetime, cutoff: str) -> Examined:
    """Read `spec.json` and check it: its schema and what the spec says about itself and the log. Whatever the file
    holds, the answer is lines; an exception of our own code is a bug, not a line."""
    where = _shown(unit)
    try:
        text = paths.read_bytes(unit, HEAD).decode("utf-8")
    except FileNotFoundError:
        raise refusal(unit.label, f"it has no {HEAD}", f"create it: create {unit.label} --by <name>") from None
    except UnicodeDecodeError:
        return Examined([f"{where}:1: (record): is not UTF-8 text"], None, [])
    found = schema.check_text(where, text, schema.docs_for("show"), {}, now=now, cutoff=cutoff)
    if found:
        return Examined([str(e) for e in found], None, [])
    record = spec.without_nulls(json.loads(text))
    try:
        return Examined([], record, spec.digest(record, read_events(unit)))
    except RecursionError:
        return Examined([f"{where}:1: (record): is nested too deeply to check"], None, [])


def _report(run: cli.Run, seen: Examined) -> None:
    for line in seen.errors:
        run.out(line)


@cli.check_step(SKILL_NAME)
def check_step(unit: Unit, run: cli.Run) -> int:
    """The digest of every value the canvas shows, its source, and what only the log knows."""
    seen = examine(unit, run.now(), run.info.cutoff)
    _report(run, seen)
    if seen.digest:
        run.out("\n".join(seen.digest))
    return 1 if seen.errors else 0


# ---------------------------------------------------------------- render


NARROWEST = 20  # the least --width: less leaves no room for a word beside its indent


def _render_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("unit", help="the canvas, such as .show/my-canvas")
    parser.add_argument(
        "--format",
        choices=("html", "text", "md"),
        default="html",
        help="html: write the page into the unit; text: plain text for a terminal; md: Markdown",
    )
    parser.add_argument(
        "--width", type=int, help=f"text width in characters, {NARROWEST} or more (text: 72; md: unwrapped)"
    )
    parser.add_argument("--ascii", action="store_true", help="use only ASCII characters (text and md)")
    parser.add_argument(
        "--screen-reader",
        action="store_true",
        help="text only: sentences and value lists, without box drawing, bars or rules that a screen reader reads aloud",
    )


@cli.verb(
    "render",
    help="check the spec, then write the page into the unit (html) or print the canvas as text (text, md)",
    arguments=_render_arguments,
    skills=(SKILL_NAME,),
)
def render(args: argparse.Namespace, run: cli.Run) -> int:
    unit = paths.resolve_unit(args.unit, run.skill)
    if args.screen_reader and args.format != "text":
        raise refusal(unit.label, "--screen-reader works with --format text", "add --format text")
    given = {"--width": args.width is not None, "--ascii": args.ascii}
    for option, used in given.items():
        if used and args.format == "html":
            raise refusal(unit.label, f"{option} works with --format text or md", "add one, or leave the option out")
    if args.width is not None and args.width < NARROWEST:
        raise refusal(unit.label, f"--width {args.width} is too narrow", f"use {NARROWEST} or more")
    seen = examine(unit, run.now(), run.info.cutoff)
    _report(run, seen)
    if seen.errors:
        return cli.EXIT_REFUSED
    record = seen.spec
    if args.format == "html":
        page.use_theme(run)
        paths.write_atomic(unit, PAGE, canvas.standalone(record, read_events(unit)).encode("utf-8"))
        run.out(f"wrote {unit.path.resolve() / PAGE}")
        return cli.EXIT_DONE
    if args.screen_reader:
        text = reading.render_screen_reader(record, args.width or 72, args.ascii)
    else:
        text = reading.render_text(record, args.width, args.ascii, args.format == "md")
    (run.stdout or sys.stdout).write(text)
    return cli.EXIT_DONE


# ---------------------------------------------------------------- the live page


def load(unit: Unit) -> dict:
    """What `/data` serves: the canvas placed and drawn from the unit's spec and log, or the spec's errors."""
    info = resources.build_info()
    seen = examine(unit, datetime.now(timezone.utc), info.cutoff)
    if seen.errors:
        return {"errors": seen.errors}
    return canvas.page_data(seen.spec, read_events(unit))


def export(unit: Unit) -> tuple[str, bytes]:
    """What `/export` answers: the file `render` writes, named after the unit; a spec that fails its checks is refused
    with its errors."""
    info = resources.build_info()
    seen = examine(unit, datetime.now(timezone.utc), info.cutoff)
    if seen.errors:
        raise Refused(f"{unit.label}: the canvas has errors, so it cannot be exported: " + "; ".join(seen.errors))
    name = re.sub(r"[^A-Za-z0-9._-]", "-", unit.path.name) or "canvas"
    return f"{name}.html", canvas.standalone(seen.spec, read_events(unit)).encode("utf-8")


def revision(unit: Unit) -> str:
    """The page reloads when the spec changes."""
    try:
        return page.revision_of(hashlib.sha256(paths.read_bytes(unit, HEAD)).hexdigest())
    except FileNotFoundError:
        return page.revision_of("missing")


def heading(data) -> tuple[object, object]:
    """The banner: the canvas's title and its sub-title."""
    return data.get("title"), data.get("subtitle")


PAGE_SPEC = page.PageSpec(
    skill="show-better",
    heading=heading,
    title="Canvas",
    agent="agent",
    main="show/main.html",
    load=load,
    revision=revision,
    events="show-events.schema.json",
    assets={"/show.css": "show/show.css", "/show.js": "show/show.js"},
    css=("/show.css",),
    js=("/viewport.js", "/show.js"),
    capabilities=("pins", "accept"),
    downloads={"/export": export},
    methods=("move", "box", "box_change"),
    items=("note", "comment", "box"),
    empty="Nothing yet. Switch to Comment and click any part of a component to comment on it, or write to the agent "
    "below.",
)

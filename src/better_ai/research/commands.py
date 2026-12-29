"""research-better's own verbs, for boards where many agents work at once:

better.pyz take <board> <id> --by <agent>     a free question or claim becomes the agent's; exit 6 if it is not free
better.pyz list <board> [<type>] [filters]    the ids, or with --json or --fields the records, that match
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from .. import cli, paths, records, schema
from ..cli import Busy, Run, Taken, verb
from ..paths import Unit, refusal

TRIES = 5  # times `take` reads a record again after another writer changed it


@dataclass(frozen=True)
class Taking:
    """How a record type is taken: the field that names the agent, and the status before and after."""

    field: str
    free: str
    taken: str


TAKING = {
    "question": Taking("owner", "open", "in progress"),
    "claim": Taking("checker", "unchecked", "checking"),
}


def _take_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("unit", help="the board, such as .research/my-topic")
    parser.add_argument("id", help="the question or claim to take")
    parser.add_argument("--by", required=True, help="who takes it: your agent name")


@verb(
    "take",
    help="take a free question or claim: set who works on it and its status; exit 6 if it is not free",
    arguments=_take_arguments,
    skills=("research-better",),
)
def take(args: argparse.Namespace, run: Run) -> int:
    """Read the record and write it only if its file is unchanged, under the unit's lock (`records.change`): of two
    agents that read it free, the second finds the file changed, reads it again and finds it taken."""
    unit = paths.resolve_unit(args.unit, run.skill)
    by = paths.check_by(args.by)
    lay = records.layout(unit, schema.docs_for(run.info.package))
    for _ in range(TRIES):
        found = records.locate(unit, lay, args.id)
        record = found.record
        how = TAKING.get(str(record.get("type")))
        if how is None:
            raise refusal(unit.label, f"{args.id} is not a question or a claim", "take a question or a claim")
        holder, status = record.get(how.field), record.get("status")
        if (holder, status) == (by, how.taken):
            run.out(args.id)
            return cli.EXIT_DONE
        if status != how.free:
            held = f", with {how.field} {holder}" if holder else ""
            raise Taken(f"{unit.label}: {args.id} is not free: it is {status}{held}. Take another one")
        fields = {how.field: by, "status": how.taken}
        try:
            outcome = records.change(run, unit, lay, args.id, found, fields, records.Change(by))
        except Busy:
            continue
        return records.finish(run, outcome, new=False)
    raise Busy(records.BUSY)


# ---------------------------------------------------------------- list


def _list_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("unit", help="the board, such as .research/my-topic")
    parser.add_argument("type", nargs="?", help="a record type, such as claim (every type if left out)")
    parser.add_argument("--status", action="append", help="only records with this status (repeatable: any of them)")
    parser.add_argument("--priority", action="append", help="only records with this priority (repeatable: any of them)")
    parser.add_argument("--agent", help="only records this agent added, owns or checks")
    parser.add_argument(
        "--question",
        metavar="ID",
        help="only records that name this question: as question, raised_in, merged_into, origin or after",
    )
    parser.add_argument("--source", metavar="ID", help="only records whose source is this one")
    parser.add_argument("--group-by", choices=("source",), help="one line per source, with its records")
    parser.add_argument("--json", action="store_true", help="print each record as one line of JSON, not its id")
    parser.add_argument("--fields", metavar="NAMES", help="print only these fields as JSON, such as id,title,status")


@dataclass(frozen=True)
class Listed:
    record: dict
    place: str  # its file, with the line for a JSONL file: what names a record that has no id

    @property
    def name(self) -> str:
        ident = self.record.get("id")
        return ident if isinstance(ident, str) else self.place


@verb(
    "list",
    help="print the ids of the records that match, or the records with --json or --fields",
    arguments=_list_arguments,
    skills=("research-better",),
)
def list_(args: argparse.Namespace, run: Run) -> int:
    unit = paths.resolve_unit(args.unit, run.skill)
    lay = records.layout(unit, schema.docs_for(run.info.package))
    if args.type is not None and args.type not in lay.forms:
        raise refusal(unit.label, f"unknown record type {args.type!r}", f"use one of {', '.join(lay.types())}")
    forms = [lay.forms[args.type]] if args.type else list(lay.forms.values())
    fields = _field_names(args.fields, unit, forms)
    found = [one for one in _records(run, unit, forms) if _matches(one.record, args)]
    if args.group_by:
        groups: dict[str, list[Listed]] = {}
        for one in found:
            source = one.record.get("source")
            if isinstance(source, str):
                groups.setdefault(source, []).append(one)
        for source in sorted(groups, key=_natural):
            if args.json or fields:
                members = [_shown(one.record, fields) for one in groups[source]]
                run.out(json.dumps({"source": source, "records": members}, ensure_ascii=False))
            else:
                run.out(f"{source}: {' '.join(one.name for one in groups[source])}")
        return cli.EXIT_DONE
    for one in found:
        run.out(json.dumps(_shown(one.record, fields), ensure_ascii=False) if args.json or fields else one.name)
    return cli.EXIT_DONE


def _field_names(given: str | None, unit: Unit, forms: list[records.Form]) -> list[str]:
    if given is None:
        return []
    names = given.split(",")
    known = {name for form in forms for name in form.fields}
    unknown = [name for name in names if name not in known]
    if unknown:
        raise refusal(
            unit.label, f"--fields names {', '.join(map(repr, unknown))}", f"use some of {', '.join(sorted(known))}"
        )
    return names


def _shown(record: dict, fields: list[str]) -> dict:
    return {name: record[name] for name in fields if name in record} if fields else record


def _natural(name: str) -> list[tuple[int, int, str]]:
    """A sort key that puts C-w1-2 before C-w1-10."""
    return [(0, int(part), "") if part.isdecimal() else (1, 0, part) for part in re.split(r"(\d+)", name)]


def _records(run: Run, unit: Unit, forms: list[records.Form]) -> Iterator[Listed]:
    """Every record of the types of `forms`, in the order of their ids or lines. A file or line that cannot be read is
    named on stderr and left out."""
    types = {form.type for form in forms}
    for pattern in dict.fromkeys(form.pattern for form in forms):
        folder, _, name = pattern.rpartition("/")
        if folder:
            files = paths.read_folder(unit, folder, name.removeprefix("*"))
        else:
            try:
                files = iter([(pattern, paths.read_bytes(unit, pattern))])
            except FileNotFoundError:
                continue
        for relative, data in sorted(files, key=lambda f: _natural(f[0])):
            for place, value in _values(relative, data):
                label = value.get("type") if value is not None else None
                if not isinstance(label, str):
                    run.err(f"warning: {unit.label}/{place} cannot be read as a record with a type")
                elif value is not None and label in types:
                    yield Listed(value, place)


def _values(relative: str, data: bytes | None) -> Iterator[tuple[str, dict | None]]:
    """Each record of a file with its place, or None for one that is not a JSON object."""
    if data is None:
        yield relative, None
        return
    text = data.decode("utf-8", "replace")
    lines = relative.endswith(".jsonl")
    for number, piece in enumerate(schema._lines(text) if lines else [text], 1):
        if lines and not piece.strip():
            continue
        value = schema._loads(piece)
        yield f"{relative}:{number}" if lines else relative, value if isinstance(value, dict) else None


def _questions_named(record: dict) -> list:
    """The values of the fields that point to a question. A question's own `question` is its wording, not a pointer."""
    origin = record.get("origin")
    named = [record.get(name) for name in ("raised_in", "merged_into", "after")]
    named.append(origin.get("question") if isinstance(origin, dict) else None)
    if record.get("type") != "question":
        named.append(record.get("question"))
    return named


def _matches(record: dict, args: argparse.Namespace) -> bool:
    def one_of(name: str, wanted: list[Any] | None) -> bool:
        return wanted is None or record.get(name) in wanted

    return (
        one_of("status", args.status)
        and one_of("priority", args.priority)
        and (args.agent is None or args.agent in (record.get("by"), record.get("owner"), record.get("checker")))
        and (args.question is None or args.question in _questions_named(record))
        and (args.source is None or record.get("source") == args.source)
    )

"""The research board: what its page reads from a board, the page itself, and `render`.

The board is a unit, `.research/<slug>/`. `serve`, `wait`, `reply`, `status`, `pending` and `check` are the shared verbs; this
module holds what only the board has:

- `scan` and `load`: every record of the board, each file read with `schema.read_records` and checked on its own, and again
  only when it, or a file its check looks at, changed. One bad record never hides the rest. The page lists each problem with its file, line and field, and keeps a question,
  claim, source or the brief that is not valid on the page, marked. A record in the format before this change is counted,
  not listed as an error. A bug in this code is not a record error: it reaches the page's bug path.
- the `PageSpec` of the board's page: its main section, its own CSS and JS, the decisions the user answers, the comments
  on a question or an agent, and the one-line message each time a worker closes a question (`announce_closes`);
- `render <board>`: the page as one file, `board.html` in the board, with the data embedded and no actions.
"""

from __future__ import annotations

import contextlib
import os
import sys
import threading
import time
from calendar import timegm
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .. import page, resources, schema
from ..paths import Unit
from . import SKILL, checks  # noqa: F401  (checks registers the hooks the schemas name)

FOLDERS = ("questions", "claims", "sources")  # one <id>.json per entry
LINES_SHOWN = 60  # the log lines of each agent the page gets; it gets every search line, to count them per question
RENDERED = "board.html"
CLOSED = ("answered", "contested", "not found", "unclear")  # the statuses a worker sets when it finishes a question


def at_time(record: dict) -> float:
    """When the record was first written, as seconds; 0 for a record whose `at` is missing or not a time."""
    try:
        return float(timegm(time.strptime(record["at"], schema.TIME)))
    except (KeyError, ValueError, TypeError, OverflowError):
        return 0.0


def board_files(unit: Unit) -> dict[str, tuple]:
    """The files that hold the board's records, as names inside the board, in name order: brief.json, decisions.jsonl,
    conversation.jsonl and the files of the questions, claims, sources and logs folders, each with what changes when it
    is written: its time, size and inode. A file of another shape, such as an old Markdown one, is listed so that it is
    reported, not skipped."""
    top = _files(unit.path)
    names = [n for start in ("brief.", "decisions.") for n in top if n.startswith(start)]
    names += [n for n in top if n == "conversation.jsonl"]
    files = {n: top[n] for n in names}
    for folder in (*FOLDERS, "logs", "decisions"):
        if (unit.path / folder).is_dir():
            files |= {
                f"{folder}/{n}": stamp for n, stamp in _files(unit.path / folder).items() if not n.startswith(".")
            }
    return files


def _files(folder: Path) -> dict[str, tuple]:
    found = {}
    with os.scandir(folder) as entries:
        for entry in entries:
            with contextlib.suppress(FileNotFoundError):  # it went away since it was listed
                if entry.is_file():
                    stat = entry.stat()
                    found[entry.name] = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
    return dict(sorted(found.items()))


@dataclass(frozen=True)
class Checked:
    """What one file of the board holds, and what is wrong with it. A record that is not valid stays, without the fields
    that failed, in the files whose records the page shows marked; the decisions and the logs keep only the valid
    ones."""

    records: list[dict]
    errors: list[dict]
    old: int  # how many of its lines are in the format before this change
    plain: bool  # an entry of a folder named for its id and of the folder's type, as a pointer to it expects
    merged: bool  # a question merged into another


def check_board_file(unit: Unit, name: str, cache: dict, now: datetime, cutoff: str) -> Checked:
    folder, _, _ = name.partition("/")
    shown = name in ("brief.json", "conversation.jsonl") or folder in FOLDERS
    read = schema.read_records(unit, name, schema.docs_for("research"), cache, now, cutoff, keep_invalid=shown)
    records = read.records
    plain = merged = False
    if name == "decisions.jsonl":
        records = [{**r, "_old": True} if n in read.old else r for n, r in zip(read.lines, records, strict=True)]
    elif name == "conversation.jsonl":
        # An invalid event still shows, without the fields that failed. Without a valid `type` no branch of the
        # schema checked its other fields, so it is only listed.
        # Each keeps its line, which `read` counts in.
        records = [r for r in page.log_records(read) if "_errors" not in r or isinstance(r.get("type"), str)]
    elif folder in FOLDERS:
        stem = Path(name).stem
        plain = [(r.get("id"), r.get("type")) for r in records] == [(stem, folder.removesuffix("s"))]
        merged = any(r.get("status") == "merged" for r in records)
        for number, record in zip(read.lines, records, strict=True):
            record["_born"] = at_time(record)
            if record["id"] == f"(line {number})":
                record["id"] = stem  # the file is named for its id
    return Checked(records, read.errors, len(read.old), plain, merged)


@dataclass(frozen=True)
class Scan:
    """One scan of a board, and what the next one keeps of it."""

    files: dict[str, tuple]  # as `board_files` gave them before the files were read
    checked: dict[str, Checked]
    cache: dict  # the JSON files that checks of pointers read, by path
    data: dict


def scan(unit: Unit, last: Scan | None = None) -> Scan:
    """Every record of the board, each file read once and checked on its own. In `data`, `decisions` and `logs` (agent ->
    records) hold the valid records. `brief`, `questions`, `claims`, `sources` and `conversation` hold every record that
    parsed as an object, each invalid one without the fields that failed and with its messages in `_errors`
    (schema.strip_invalid), so the page shows it marked and meets only well-typed fields. `errors` lists every problem as
    {file, line, field, message, by}, `by` only where the record could be read; `old` counts the old-format lines.

    With `last`, only the files that `_to_check` names are checked again."""
    files = board_files(unit)
    again = set(files) if last is None else _to_check(files, last)
    checked = {} if last is None else {n: c for n, c in last.checked.items() if n in files and n not in again}
    cache = {} if last is None else _kept_cache(unit, files, last)
    now, cutoff = datetime.now(timezone.utc), resources.cutoff()
    for name in files:
        if name in again:
            checked[name] = check_board_file(unit, name, cache, now, cutoff)
    if last is not None and _others_depend(files, last, checked):
        return scan(unit)
    return Scan(files, checked, cache, _data(files, checked))


def _changed(files: dict[str, tuple], last: Scan) -> set[str]:
    return {n for n in {*files, *last.files} if files.get(n) != last.files.get(n)}


def _to_check(files: dict[str, tuple], last: Scan) -> set[str]:
    """The files whose result may differ from the last scan's: those that changed, and those whose check looks at one
    that changed. A record that failed may have pointed to one that is there now, or be from a clock that was ahead. A
    merged question is checked against the questions its chain names, and an answered decision against the
    conversation. Any other pointer looks only at the id and type of its target, which `_others_depend` covers."""
    changed = _changed(files, last)
    again = changed | {n for n, c in last.checked.items() if c.errors}
    if any(n.startswith("questions/") for n in changed):
        again |= {n for n, c in last.checked.items() if c.merged}
    if "conversation.jsonl" in changed:
        again.add("decisions.jsonl")
    return again & set(files)


def _others_depend(files: dict[str, tuple], last: Scan, checked: dict[str, Checked]) -> bool:
    """Whether records that did not change must be checked again too: an entry that a pointer may name went away, or it
    is, or was, one whose file is not named for its id or whose type is not the folder's. Agents never do this, so a
    whole scan then is rare."""
    entries = [n for n in _changed(files, last) if n.partition("/")[0] in FOLDERS]
    return any(n not in files or not checked[n].plain or not last.checked.get(n, checked[n]).plain for n in entries)


def _kept_cache(unit: Unit, files: dict[str, tuple], last: Scan) -> dict:
    """The JSON files read by the last scan that did not change since. What was worked out from several files goes."""
    root = unit.path.resolve()
    changed = {f"json:{root / n}" for n in _changed(files, last)}
    return {k: v for k, v in last.cache.items() if k.startswith("json:") and k not in changed}


def _data(files: dict[str, tuple], checked: dict[str, Checked]) -> dict:
    data: dict = {
        "brief": {},
        "decisions": [],
        "conversation": [],
        "questions": [],
        "claims": [],
        "sources": [],
        "logs": {},
        "errors": [],
        "old": 0,
    }
    for name in files:
        one = checked[name]
        folder, _, _ = name.partition("/")
        data["errors"] += one.errors
        data["old"] += one.old
        if name == "brief.json":
            data["brief"] = one.records[0] if one.records else {}  # an invalid brief is kept, marked like a question
        elif name in ("decisions.jsonl", "conversation.jsonl"):
            data[Path(name).stem] = one.records
        elif folder in FOLDERS:
            data[folder] += one.records
        elif folder == "logs":
            data["logs"][Path(name).stem] = one.records
    return data


SCANS: dict[Path, Scan] = {}  # board path -> its last scan
SCANNING = threading.Lock()  # the tick and each request run in threads of their own: one scans, the others use it


def scan_cached(unit: Unit) -> dict:
    """The data of the board's scan. Only the files that changed since the last one are read, so a page polling every
    two seconds, on a board that many agents write to, does not read the whole board each time. Treat the result as
    read-only."""
    with SCANNING:
        last = SCANS.get(unit.path)
        if last is None or last.files != board_files(unit):
            last = SCANS[unit.path] = scan(unit, last)
        return last.data


def load(unit: Unit) -> dict:
    """The page's payload: the scan, each agent's log cut to its last lines and every search line, and each agent's last
    word (page.last_word), from which the page says an agent has gone quiet."""
    data = scan_cached(unit)
    written = [*data["questions"], *data["claims"], *data["sources"], *data["decisions"], *data["conversation"]]
    written += [r for records in data["logs"].values() for r in records]
    agents = {r.get("by") for r in written} | set(data["logs"])
    logs = {}
    for agent, records in data["logs"].items():
        logs[agent] = {
            "records": records[-LINES_SHOWN:],
            # The page counts searches per question from these, so it gets every search line, not only the last 60.
            "searches": [r for r in records if r["type"] == "search"],
        }
    last_word = page.last_words(written, sorted(a for a in agents if isinstance(a, str) and a))
    shown = {k: v for k, v in data.items() if k != "old"}  # the page asks for the count on its own
    # The page counts as closed the statuses the server does.
    return {**shown, "logs": logs, "last_word": last_word, "closed": list(CLOSED), "now": time.time()}


def board_stopped(unit: Unit) -> bool:
    """Whether the brief says so. It is asked every second, so it reads the brief alone."""
    brief = check_board_file(unit, "brief.json", {}, datetime.now(timezone.utc), resources.cutoff())
    return any(record.get("status") == "stopped" for record in brief.records)


def old_count(unit: Unit) -> int:
    return scan_cached(unit)["old"]


def problems(unit: Unit) -> list[schema.Error]:
    return [
        schema.Error(str(unit.path / e["file"]), e["line"], e["field"], e["message"])
        for e in scan_cached(unit)["errors"]
    ]


# ---------- Closed questions: a message from the worker, once its one-line answer (gist) is written ----------

# (board, question) -> (worker, status) of the close already posted, or present when the viewer started; None once the
# question was seen reopened, so that its next close is posted again.
ANNOUNCED: dict[tuple, tuple | None] = {}
STARTED: set = set()  # the boards whose first announcement has been made
TICKED: dict[Path, dict] = {}  # board path -> the scan's data the last tick announced from


def announce_closes(conv: page.Conversation, initial: bool, data: dict | None = None) -> None:
    """Post a message from the worker each time it closes a question, once its one-line answer (gist) is written. On a
    board's first viewer, questions already closed get no message, so an old board does not flood the conversation; a
    resumed viewer posts the closes it missed while it was away. It knows a second close by a state it saw in between, so
    a question reopened and closed again by the same worker while no viewer runs gets no second message."""
    unit = conv.unit
    events = conv.events()
    posted = {e.get("question"): (e.get("by"), e.get("status")) for e in events if e.get("type") == "closed"}
    for question, close in posted.items():  # what an earlier server posted
        if isinstance(question, str):
            ANNOUNCED.setdefault((unit.path, question), close)
    first = initial and not posted
    for q in (scan_cached(unit) if data is None else data)["questions"]:
        if "_errors" in q:  # an invalid question is listed in the band; it is not announced
            continue
        status, gist = q["status"], q.get("gist", "")
        key, close = (unit.path, q["id"]), (q.get("owner"), status)
        if status not in CLOSED:
            ANNOUNCED[key] = None
            continue
        if not gist or ANNOUNCED.get(key) == close:
            continue
        ANNOUNCED[key] = close
        if not first:
            try:
                conv.append(
                    {
                        "type": "closed",
                        "by": close[0],
                        "id": "c-" + str(time.time_ns()),
                        "question": q["id"],
                        "status": status,
                    },
                )
            except page.EventError as error:  # the line is not written; the viewer goes on
                print(f"error: closing message for {q['id']} not written: {error}", file=sys.stderr, flush=True)


def tick(unit: Unit, conv: page.Conversation) -> None:
    """Once a second while serving: one scan, and the closes since the last. A board whose files did not change since
    the last tick has none, so its conversation is not read again."""
    initial = unit.path not in STARTED
    STARTED.add(unit.path)
    data = scan_cached(unit)
    if TICKED.get(unit.path) is data:
        return
    with conv.lock:  # the page's actions append to the same log
        announce_closes(conv, initial=initial, data=data)
    TICKED[unit.path] = data


def conversation(unit: Unit) -> page.Conversation:
    return page.Conversation(unit, page.spec_of(SKILL), page.load_docs(SKILL))


# ---------- The page ----------


def heading(data) -> tuple[object, object]:
    """The banner: the board's title (else its topic), and its goal."""
    brief = data.get("brief") if isinstance(data.get("brief"), dict) else {}
    return page.banner.text(brief.get("title")) or page.banner.text(brief.get("topic")) or "Research board", brief.get(
        "goal"
    )


SPEC = page.register(
    SKILL,
    page.PageSpec(
        skill=SKILL.name,
        heading=heading,
        title="Research board",
        agent="coordinator",
        main="research/board.html",
        aside="page/agents.html",
        load=load,
        events="board-events.schema.json",
        assets={"/board.css": "research/board.css", "/board.js": "research/board.js"},
        css=("/board.css",),
        js=("/viewport.js", "/board.js"),
        capabilities=("decisions", "accept"),  # every thread can be closed and reopened
        methods=("comment",),
        items=("comment", "note", "answer"),
        empty="Nothing yet. Click a question or an agent to ask about it, or write to the coordinator below.",
        stopped=board_stopped,
        old_count=old_count,
        problems=problems,
        tick=tick,
        rendered=RENDERED,
        keep_data=True,  # the data is the board's files; `now` is each request's own
    ),
)

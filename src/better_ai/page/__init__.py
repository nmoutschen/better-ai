"""The live page: one server, one conversation log and one set of verbs for every skill.

A page talks to the agent through `conversation.jsonl` in its unit. `serve` shows the page and takes what the user sends;
the agent reads it with `wait`, answers with `reply` and `status`, and lists what is still open with `pending`. The five
verbs are registered here for every skill; what differs between skills is a `PageSpec`, which the skill's package
registers with `register(SKILL, PageSpec(...))` when it is imported:

- `skill`, `heading(data)`: the skill's name, which picks the banner's mark and name (page/banner.py), and the function
  that gives the banner's title and sub-title from the page's data; the server adds them to the data as `heading`;
- `title`, `agent`: the page's title before its data arrives, and the agent's role name (such as "coordinator"), which the shared "not watching" and
  "closed" strips and the thread say;
- `main`: the bundled HTML of the page's main section (a name under `better_ai/`, such as "research/board.html");
- `aside`: optional bundled HTML put at the top of the side column, above the conversation;
- `assets`, `css`, `js`: the fixed table of files the page serves, by URL path (`{"/board.js": "research/board.js"}`),
  and which of them the shell links; no other path is served. `js` may also list a shared script of SHARED_SCRIPTS,
  such as "/viewport.js", the shared pan and zoom;
- `capabilities`: the shared parts of the page it uses, from CAPABILITIES; the server accepts the events of those and
  refuses any other (so `approve` only on a page that declares it);
- `methods`, `items`: events a page may send that no capability names, and the events the agent tracks with a status
  (by default: notes, and the events of the declared capabilities that ask for an answer);
- `events`: the file name of the page's own events schema, in its package's `schemas/` folder;
- `load(unit)`: the page's data, a JSON object, served at `/data` (with `listening`, `now` and `quiet_after` added);
- `rendered`, `static_data(unit, run)`: the `render` verb writes the page as one static file, `rendered` (a path
  in the unit; it prints the file's path), with `static_data` (default: `load`) embedded; the hook may refuse, warn on `run.err` or write other
  files first (the architect's SVGs);
- `downloads`: optional, URL path to a function of the unit that returns `(file name, bytes)`: served behind the token
  as an attachment with that name (show-better's `/export`); the function raises `Refused` to answer 409 with its words;
- `revision(unit)`, `stopped(unit)`, `tick(unit, conversation)`: optional. A page reloads itself when `/rev` changes;
  `serve` ends `--linger` seconds after `stopped` becomes true; `tick` runs every TICK seconds (one) while serving;
- `keep_data`: `load` reads nothing but the unit's files, or what may be shown KEEP seconds late: a page that polls /data
  is then given the same data until a file of the unit changes, for at most KEEP seconds;
- `old_count(unit)`: optional, the number of old-format lines (default: `old_format_count`, which checks every record of
  the unit), for a page that knows it from what it has read;
- `problems(unit)`: optional, with `old_count`: the errors of the unit's records, for a page that keeps what it read, so
  that `serve` does not check every record once for its warnings and once more for the page.

`serve` ends by itself when its unit's folder is gone, and after IDLE seconds in which neither a page nor a `wait` was
connected, in every skill.

`serve` makes a random token, keeps it in the unit's `.server-token` (private to the user) and gives it to the browser
only in the fragment of the address it opens (`#t=...`, which a browser does not send). `/rpc`, `/data`, `/events` and
`/wait` need it in the `X-Page-Token` header; `wait` reads it from the file. The shell, its files and `/listening` do not.

The shell (`shell.html`) is filled only with bundled files and `html.escape`d constants, never with record data.
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import hashlib
import hmac
import html
import http.client
import http.server
import json
import math
import os
import secrets
import select
import signal
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from .. import cli, paths, resources, schema
from ..paths import Refused, Unit
from ..skill import Skill
from . import banner, theme

COMMON = "conversation.schema.json"
LOG, SEEN, ADDRESS, TOKEN = "conversation.jsonl", ".conversation-seen", ".server", ".server-token"
KEEP = 15  # seconds what was worked out from a unit's files is used again, while none of them changes
# The line position (from 0) of an event: in the data a page reads threads from, and on each event `wait` and `serve`
# print, so the agent can pass the last one it read as `--read` (which counts in the same lines).
LINE = "_i"
TOKEN_HEADER = "X-Page-Token"
OUT_OF_DATE = "page out of date: open the address the agent gave"  # what a page without the token is told; page.js shows it and keeps the typing
MAX_BODY = 200_000  # bytes one message holds, from the page or on an agent's stdin: longer is refused, never cut
LISTEN_GAP = 10  # seconds without a `wait` connected before the page says the agent is not watching
WAIT_DEFAULT = 600  # seconds `wait` waits, in every skill
START_GRACE = 30  # seconds `wait` gives a `serve` started with it to check the records and open the page
NO_TOKEN, UNKNOWN_METHOD = -32001, -32601  # the errors of /rpc that `served` tells a page's server by
IDLE = 24 * 60 * 60  # seconds with no page and no `wait` connected after which a page's server ends by itself
TICK = 1  # seconds between the ticks of a served page; tests set it shorter
POLL = 0.05  # seconds serve_forever waits for a request before it looks whether it was told to stop
STATES = ("seen", "asked", "working", "done", "accepted")  # `accepted` is written as its own event, `accepted`
REPLY_STATES = ("done", "asked", "working")
FINISHED = ("done",)  # the state of a thread that needs no more work, until the user writes in it or reopens it
BUG_TEXT = "The page hit a bug: ask the agent to restart it and report it"
QUIET_AFTER = timedelta(minutes=30)  # how long an agent at work may go without a record before its page says so
# What each shared capability lets the page send, and which of those events the agent tracks with a status.
CAPABILITIES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "pins": (("comment", "delete"), ("comment",)),  # numbered pins on the page, and taking a comment back
    "accept": (("accept", "reopen"), ()),  # the user accepts what the agent finished, or puts it back
    "decisions": (("answer",), ("answer",)),  # the user answers a decision question
    "confirm": (("confirm",), ()),  # the user confirms a requirement in the wording shown: no reply needed (D8)
    "approve": (("approve",), ("approve",)),  # the user approves, or asks for a review again
}
CONTENT_TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
}
SHARED_ASSETS = {"/page.js": "page/page.js", "/page.css": "page/page.css"}
# Shared files a page links only if it lists them in its `js`, before its own script: viewport.js is the shared pan and
# zoom.
SHARED_SCRIPTS = {"/viewport.js": "page/viewport.js"}


class EventError(ValueError):
    """An event that fails its schema: the message is the validator's, `field: message` for each problem."""


@dataclass(frozen=True)
class PageSpec:
    """What a skill fills in the shared page; see the module's docstring."""

    title: str
    agent: str
    main: str
    load: Callable[[Unit], dict]
    skill: str = ""
    heading: Callable[[Mapping[str, Any]], tuple[object, object]] | None = None
    events: str | None = None
    assets: Mapping[str, str] = field(default_factory=dict)
    css: tuple[str, ...] = ()
    js: tuple[str, ...] = ()
    capabilities: tuple[str, ...] = ()
    methods: tuple[str, ...] = ()
    items: tuple[str, ...] | None = None
    empty: str | None = None
    rendered: str = "index.html"
    static_data: Callable[[Unit, cli.Run], Mapping[str, Any]] | None = None
    aside: str | None = None
    revision: Callable[[Unit], str] | None = None
    stopped: Callable[[Unit], bool] | None = None
    tick: Callable[[Unit, Conversation], None] | None = None
    old_count: Callable[[Unit], int] | None = None
    problems: Callable[[Unit], list[schema.Error]] | None = None
    keep_data: bool = False
    downloads: Mapping[str, Callable[[Unit], tuple[str, bytes]]] = field(default_factory=dict)

    def sendable(self) -> tuple[str, ...]:
        """The events the page may send: notes, and those of each capability and of `methods`."""
        return tuple(
            dict.fromkeys(["note", *(m for c in self.capabilities for m in CAPABILITIES[c][0]), *self.methods])
        )

    def tracked(self) -> tuple[str, ...]:
        """The events the agent tracks with a status."""
        if self.items is not None:
            return self.items
        return tuple(dict.fromkeys(["note", *(m for c in self.capabilities for m in CAPABILITIES[c][1])]))

    def table(self) -> dict[str, str]:
        """URL path to bundled file, for every file the page serves besides the shell."""
        return {**SHARED_ASSETS, **SHARED_SCRIPTS, **self.assets}


PAGES: dict[str, PageSpec] = {}
SERVE_GUARDS: dict[str, list[Callable[[Unit], None]]] = {}


def serve_guard(skill: str):
    """Register a check a skill makes before `serve` starts its page (discover-better: no page while a redact is half
    done). The function takes the `Unit` and raises `Refused` to refuse."""

    def register(function):
        SERVE_GUARDS.setdefault(skill, []).append(function)
        return function

    return register


def register(skill: Skill, spec: PageSpec) -> PageSpec:
    """Register a skill's page. A spec that names an unknown capability, an asset that is not in its table or has no known
    content type, or a bundled file that is not there is a bug in the source, found here and not by a user."""
    if spec.skill != skill.name or spec.heading is None:
        raise ValueError(f"{skill.name}: a page names its skill and gives its heading")
    for name in spec.capabilities:
        if name not in CAPABILITIES:
            raise ValueError(f"{skill.name}: unknown page capability {name!r}")
    for url, name in spec.assets.items():
        if not url.startswith("/") or ".." in url or os.path.splitext(url)[1] not in CONTENT_TYPES:
            raise ValueError(f"{skill.name}: asset {url!r} is not a path with a known file type")
        if url in SHARED_ASSETS or url in SHARED_SCRIPTS:
            raise ValueError(f"{skill.name}: asset {url!r} is the shared page's own")
        if not resources.exists(name):
            raise ValueError(f"{skill.name}: asset {url!r} names {name!r}, which is not bundled")
    for url in (*spec.css, *spec.js):
        if url not in spec.assets and url not in SHARED_SCRIPTS:
            raise ValueError(f"{skill.name}: {url!r} is linked but not in the asset table")
    if not resources.exists(spec.main):
        raise ValueError(f"{skill.name}: the main section {spec.main!r} is not bundled")
    if spec.aside and not resources.exists(spec.aside):
        raise ValueError(f"{skill.name}: the side section {spec.aside!r} is not bundled")
    PAGES[skill.name] = spec
    return spec


def spec_of(skill: Skill) -> PageSpec:
    spec = PAGES.get(skill.name)
    if spec is None:
        raise Refused(f"{skill.name} has no page")
    return spec


# ---------------------------------------------------------------- small helpers


def terminal_json(value) -> str:
    """JSON for a terminal: readable, and escaped where UTF-8 cannot hold a character (a lone surrogate), so printing
    it never fails."""
    text = json.dumps(value, ensure_ascii=False)
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return json.dumps(value)
    return text


def terminal_text(text: str) -> str:
    """Text a person gave (an id on the command line) as it can be printed: bytes UTF-8 cannot hold are escaped."""
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


def now() -> str:
    """The time as an event records it: UTC, with Z."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _named_in(ident: Any, prefixes: tuple[str, ...]) -> str | None:
    """The agent an id carries after one of the prefixes: `analyst-2` in `E-analyst-2-3` for the prefix `E-`."""
    if isinstance(ident, str):
        for prefix in prefixes:
            rest = ident[len(prefix) :]
            if ident.startswith(prefix) and "-" in rest:
                return rest.rsplit("-", 1)[0]
    return None


def _written_at(record: Mapping[str, Any]) -> datetime | None:
    try:
        return datetime.strptime(record["at"], schema.TIME).replace(tzinfo=timezone.utc)
    except (KeyError, TypeError, ValueError):
        return None


def last_word(records: Iterable[Any], agent: str, id_prefixes: tuple[str, ...] = ()) -> datetime | None:
    """An agent's last word: the latest `at` among the records whose `by` is the agent, or None. Every page that says
    an agent has gone quiet reads it from here, and compares it with QUIET_AFTER. A board whose records another agent
    rewrites names the agent in the id too: with `id_prefixes` (`("E-", "S-")`), a record whose id is a prefix, the
    agent's name and a number counts as the agent's."""
    latest = None
    for record in records:
        if not isinstance(record, Mapping):
            continue
        if record.get("by") != agent and (not id_prefixes or _named_in(record.get("id"), id_prefixes) != agent):
            continue
        at = _written_at(record)
        if at is not None and (latest is None or at > latest):
            latest = at
    return latest


def last_words(records: Iterable[Any], agents: Iterable[str]) -> dict[str, str | None]:
    """Each agent's last word as a page's data gives it: the time in the form of `at`, or None. The records are read
    once, however many agents there are."""
    found: dict[str, datetime | None] = dict.fromkeys(agents)
    for record in records:
        by = record.get("by") if isinstance(record, Mapping) else None
        if not isinstance(by, str) or by not in found:
            continue
        at, latest = _written_at(record), found[by]
        if at is not None and (latest is None or at > latest):
            found[by] = at
    return {agent: at.strftime(schema.TIME) if at else None for agent, at in found.items()}


def page_data(data: Mapping[str, Any], spec: PageSpec | None = None) -> dict:
    """What every page's data holds besides its own: `quiet_after`, the seconds of QUIET_AFTER, and `heading`, the
    banner's title and sub-title, from the skill's `heading`."""
    out = {**data, "quiet_after": int(QUIET_AFTER.total_seconds())}
    if spec is not None:
        out["heading"] = banner.heading(spec.heading, data)
    return out


def too_long(size: int) -> str | None:
    """Why a message of SIZE bytes is refused, or None when it fits."""
    if size <= MAX_BODY:
        return None
    return f"too long: {size:,} bytes, and one message holds at most {MAX_BODY:,}"


def from_user(event: dict) -> bool:
    """An event the user made in the page, as opposed to the agent's replies, statuses and recorded acceptances."""
    return bool(event) and event.get("by") == "user"


def stop_like_ctrl_c() -> None:
    """Stop the server on SIGTERM or SIGHUP as on Ctrl+C, so `serve` still removes its address file when the harness
    ends the command or the terminal closes. A SIGKILL cannot be caught: `reply` checks the server instead."""

    def stop(signum, frame):
        raise KeyboardInterrupt

    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):  # Windows has no SIGHUP
            with contextlib.suppress(ValueError):  # a signal can only be set from the main thread
                signal.signal(getattr(signal, name), stop)


def rpc_error(rid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def load_docs(skill: Skill) -> dict[str, dict]:
    """The schemas a run of this skill loads, shared and its own, loaded once per package."""
    return schema.docs_for(skill.package)


def old_format_count(unit: Unit, docs: dict[str, dict], cutoff: str | None) -> int:
    """How many lines of the unit are in the format before this change (kept as is): the one count a served page and a
    rendered page show. A unit that cannot be read counts none."""
    notices: list[schema.Error] = []
    with contextlib.suppress(OSError, Refused):
        schema.check_paths([unit.path], docs=docs, now=None, cutoff=cutoff, notices=notices)
    return len(notices)


def unit_files(folder: str | os.PathLike) -> dict[str, tuple]:
    """Every file under a unit's folder with what tells that it changed: its time, size and inode. The files the server
    and `wait` write for themselves are left out, and so is what cannot be read: `load` reports that itself."""
    found: dict[str, tuple] = {}
    with contextlib.suppress(OSError), os.scandir(folder) as entries:
        for entry in entries:
            if entry.name in (SEEN, ADDRESS, TOKEN):
                continue
            with contextlib.suppress(OSError):  # it went away since it was listed, or is a link that leads nowhere
                if entry.is_dir(follow_symlinks=False):
                    found.update(unit_files(entry.path))
                else:
                    stat = entry.stat()
                    found[entry.path] = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
    return found


class Kept:
    """What `work` made of a unit's files, used again until one of them changes, for at most KEEP seconds: a page polls
    every two seconds, and most of the time nothing has changed. The limit is for what else the work looks at, such as
    the clock; work that looks at the files alone is kept without one (`files_only`). `known` is what the work gave
    before, with the files as they were then. Requests run in threads of their own: one works, the others use its
    result, and none may change it."""

    def __init__(
        self,
        unit: Unit,
        work: Callable[[], Any],
        files_only: bool = False,
        known: tuple[dict[str, tuple] | None, Any] = (None, None),
    ):
        self.unit, self.work, self.lock = unit, work, threading.Lock()
        self.keep = math.inf if files_only else KEEP
        self.files, self.value = known
        self.until = time.monotonic() + self.keep

    def get(self) -> Any:
        with self.lock:
            files = unit_files(self.unit.path)  # before the work: a file written meanwhile is seen next time
            if files != self.files or time.monotonic() >= self.until:
                self.value = self.work()
                self.files, self.until = files, time.monotonic() + self.keep
            return self.value


OLD_NOTE = '<p class="oldnote" id="oldnote" role="status" hidden></p>'


def old_note_text(count: int) -> str:
    """The words of the count, the same as page.js writes on a served page."""
    noun = "record" if count == 1 else "records"
    return f"{count} {noun} in the format before this change: kept as is, not converted."


def with_old_note(unit: Unit, page_html: str) -> str:
    """A page written by `render`, with the unit's old-format count filled into it, so it shows without a script."""
    count = old_count_of(unit)
    if not count or OLD_NOTE not in page_html:
        return page_html
    return page_html.replace(OLD_NOTE, f'<p class="oldnote" id="oldnote" role="status">{old_note_text(count)}</p>', 1)


def old_count_of(unit: Unit) -> int:
    """The old-format count for a page written by `render`: the skill's own `old_count`, which knows it from what `load`
    read, else `old_format_count` for the unit's skill and this build's cutoff."""
    known = spec_of(unit.skill).old_count
    if known:
        return known(unit)
    return old_format_count(unit, load_docs(unit.skill), resources.build_info().cutoff)


# ---------------------------------------------------------------- where a unit is served


def address_of(unit: Unit) -> str | None:
    """The address `.server` holds, or None when the file is not there. The file stays when the server is killed."""
    try:
        text = paths.read_bytes(unit, ADDRESS).decode("utf-8", errors="replace").strip()
    except FileNotFoundError:
        return None
    if not text.startswith("http://127.0.0.1:"):
        raise paths.refusal(f"{unit.label}/{ADDRESS}", "does not hold an address", "delete it and run serve again")
    return text


def token_of(unit: Unit) -> str:
    """The token of the unit's server, or "" when there is none (a server from before the token wrote no file)."""
    try:
        return paths.read_bytes(unit, TOKEN).decode("ascii", errors="replace").strip()
    except FileNotFoundError:
        return ""


def served(unit: Unit) -> str | None:
    """The address of the server that serves this unit now, or None: another program can have taken the port of a server
    that was killed. The proof is the token, asked for with a method that no page has: the unit's server knows no such
    method, and refuses the same request with another token, in every version since the token. A server from before the
    token wrote none: there, page data at its address counts."""
    try:
        address, token = address_of(unit), token_of(unit)
        if address is None:
            return None
        if not token:
            # Longer than an answer takes on a busy machine; the port of a killed server refuses at once.
            with urllib.request.urlopen(f"{address}data", timeout=10) as answer:
                return address if isinstance(json.load(answer), dict) else None
        if _rpc_refusal(address, token) == UNKNOWN_METHOD and _rpc_refusal(address, f"not-{token}") == NO_TOKEN:
            return address
    except (OSError, ValueError, http.client.HTTPException, Refused):  # no server, not a page's, or no address
        pass
    return None


def _rpc_refusal(address: str, token: str) -> Any:
    """The code of the error a page's server answers to a method it does not have, or None for any other answer."""
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "served", "params": {}}).encode()
    headers = {"Content-Type": "application/json", "Origin": address.rstrip("/"), TOKEN_HEADER: token}
    with urllib.request.urlopen(urllib.request.Request(f"{address}rpc", body, headers), timeout=10) as response:
        answer = json.load(response)
    error = answer.get("error") if isinstance(answer, dict) else None
    return error.get("code") if isinstance(error, dict) else None


def server_pid(address: str) -> int | None:
    """The process that listens at a served address, as `lsof` says; None where it cannot be found out."""
    port = urllib.parse.urlsplit(address).port
    try:
        done = subprocess.run(
            ["lsof", "-nP", f"-iTCP@127.0.0.1:{port}", "-sTCP:LISTEN", "-t"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    first = done.stdout.split()
    return int(first[0]) if first and first[0].isdigit() else None


def folder_gone(unit: Unit) -> bool:
    """Whether the unit's folder was deleted or moved. Any other failure to read it may pass, and says nothing."""
    try:
        os.stat(unit.path)
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError:
        return False
    return False


# ---------------------------------------------------------------- the conversation


class Conversation:
    """One unit's log, `conversation.jsonl`, one ASCII JSON event per line, and the files that say where the unit is
    served (`.server`) and how far `wait` has read (`.conversation-seen`). Everything is read and written through
    `paths`, so no file is opened with a symlink on the way."""

    def __init__(self, unit: Unit, spec: PageSpec, docs: dict[str, dict]):
        self.unit, self.spec, self.docs = unit, spec, docs
        self.items, self.agent = spec.tracked(), spec.agent
        self.lock = threading.RLock()
        # Whether a `wait` is listening: None until one first connects (the agent may stream the server's output
        # instead), then True while one is connected or reconnected within LISTEN_GAP seconds. The page warns the user
        # when it is False.
        self.waiters: dict[str, Any] = {"open": 0, "last": None}
        # When a page or a `wait` was last connected, for IDLE. The clock stands still while the machine sleeps, so an
        # open page has its time to ask again once the machine wakes.
        self.contact = time.monotonic()

    # ---------- The log ----------

    def lines(self) -> list:
        """The log's lines. Only "\\n" ends a line: events are ASCII JSON, so no other character can split one."""
        try:
            text = paths.read_bytes(self.unit, LOG).decode("utf-8", errors="replace")
        except FileNotFoundError:
            return []
        except OSError as error:
            raise self.file_error(error) from None
        return text.split("\n")[:-1]

    def file_error(self, error: OSError) -> Refused:
        """What a log that cannot be read or written (a folder, no permission) is: a refusal that names the file."""
        reason = error.strerror or type(error).__name__
        return paths.refusal(f"{self.unit.label}/{LOG}", f"cannot be used ({reason.lower()})", f"fix or remove {LOG}")

    def events(self) -> list:
        events = []
        for line in self.lines():
            try:
                event = schema.page_value(line)
            except ValueError:
                event = None
            events.append(
                event if isinstance(event, dict) else {}
            )  # keep the position, so indexes into the log stay right
        return events

    def logged(self) -> list[dict]:
        """The events that could be read, each with its line position in LINE, for data a page reads threads from
        (see `log_records`)."""
        return [{**e, LINE: n} for n, e in enumerate(self.events()) if e]

    def check(self, event: dict) -> None:
        """Raise EventError, with the validator's message, unless the event meets the shared conversation schema and
        the page's own."""
        problems: list[tuple[str, str]] = []
        for name in [COMMON, *([self.spec.events] if self.spec.events else [])]:
            if name not in self.docs:
                raise schema.SchemaError(f"no schema named {name!r} among the loaded schemas")
            problems += [(p.field, p.message) for p in schema.validate_instance(event, self.docs[name], self.docs)]
        problems = list(dict.fromkeys(problems))
        if problems:
            raise EventError("; ".join(f"{field}: {message}" for field, message in problems))

    def append(self, *events: dict) -> list:
        """Check events, then write them to the log as ASCII JSON, so a character such as U+2028 in a message cannot
        split a line, in one `O_APPEND` write. None is written if one fails."""
        records = [{"type": e.get("type"), "at": now(), **e} for e in events]
        with self.lock:
            for record in records:
                self.check(record)
            lines = [json.dumps(record) for record in records]
            try:
                paths.append_line(self.unit, LOG, "".join(line + "\n" for line in lines).encode("ascii"))
            except OSError as error:
                raise self.file_error(error) from None
        return lines

    # ---------- The server's side ----------

    def position(self, line: str) -> int:
        """The line of the log that holds LINE, just appended: the last line equal to it (each holds its own time, and a
        reply the CLI appends in the meantime can come after it)."""
        lines = self.lines()
        return next((n for n in range(len(lines) - 1, -1, -1) if lines[n] == line), len(lines) - 1)

    def listening(self):
        if self.waiters["last"] is None:
            return None
        return self.waiters["open"] > 0 or time.time() - self.waiters["last"] < LISTEN_GAP

    def wait_for_more(self, after: int, seconds: float, gone: Callable[[], bool] = lambda: False) -> int:
        """The number of events, as soon as it is not `after`: more events, or fewer when the log was replaced by a
        shorter one, which tells the reader that its place is no longer in the log. Also once `seconds` are over, or the
        reader is `gone`."""
        deadline = time.time() + seconds
        while (total := len(self.lines())) == after and time.time() < deadline and not gone():
            self.contact = time.monotonic()
            time.sleep(0.25)
        return total

    def waited(self, after: int, seconds: float = 25, gone: Callable[[], bool] = lambda: False) -> int:
        """Long poll for `wait`, as `wait_for_more`."""
        with self.lock:
            self.waiters["open"] += 1
            self.waiters["last"] = time.time()
        try:
            return self.wait_for_more(after, min(seconds, 25), gone)
        finally:
            with self.lock:
                self.waiters["open"] -= 1
                self.waiters["last"] = time.time()

    # ---------- The agent's side ----------

    def answering(self) -> bool:
        """Whether the unit is served now (`served`)."""
        return served(self.unit) is not None

    def seen(self) -> int:
        try:
            return int(paths.read_bytes(self.unit, SEEN).decode("utf-8").strip() or 0)
        except FileNotFoundError:
            return 0
        except ValueError:
            raise paths.refusal(
                f"{self.unit.label}/{SEEN}", "does not hold a number", "delete it and run wait again"
            ) from None

    def unread(self, events: list, ids: list, read: int | None, verb: str) -> int:
        """Refuse a status or a reply under a thread unless the agent says what it read (`--read`, a line of the log)
        and the user wrote in none of the threads of IDS after that line (D12); return READ. The fold's own guard
        (`threads`) still covers a user event that lands between this check and the write."""
        label = self.unit.label
        if read is None:
            raise paths.refusal(
                label,
                f"{verb} needs --read <n>, the line of the last event you read",
                f"pass the `_i` of the last line wait or serve printed, or run pending {label} and pass its number",
            )
        if read >= len(events):
            raise paths.refusal(label, f"--read {read}: the log has no line {read}", f"run pending {label} again")
        later = [e for e in events[read + 1 :] if e.get("by") == "user"]  # only the user's own events count
        newer = []
        for t in threads(events, self.items):
            named = ({t["id"]} | {m.get("id") for m in t["messages"]}) - {None}
            if not named & set(ids):
                continue
            if any(named & {e.get("id"), e.get("to"), e.get("decision")} for e in later):
                newer.append(t["id"])
        if newer:
            raise paths.refusal(
                label,
                f"the user wrote in {terminal_text(', '.join(dict.fromkeys(newer)))} after line {read}",
                f"run pending {label} to read them, then send this again with the --read it prints",
            )
        return read

    def write(self, *events: dict) -> list:
        """Append the agent's own events; one that fails its schema is refused with the validator's message."""
        try:
            return self.append(*events)
        except EventError as error:
            raise Refused(f"{self.unit.label}: the event is not valid: {error}") from None

    def known(self, ids: list, what: str = "no comment or message with id", started: bool = False) -> None:
        """Refuse ids that name no item of the user's; with `started`, a message the agent or a worker sent on its own
        is known too."""
        have = {
            e.get("id")
            for e in self.events()
            if e.get("type") in self.items
            or (started and e.get("type") in ("reply", "closed") and e.get("by") != "user" and not e.get("to"))
        }
        unknown = [i for i in ids if i not in have]
        if unknown:
            raise paths.refusal(
                self.unit.label,
                f"{what} {terminal_text(', '.join(unknown))}",
                f"run pending {self.unit.label} to see the ids",
            )

    def target_of(self, to: str) -> str:
        """The item whose status a reply under `to` sets: an answer under one of the user's items is part of it."""
        events = self.events()
        items = {e.get("id"): e for e in events if e.get("type") in self.items}
        owned = {i for i, e in items.items() if not (e.get("type") == "note" and e.get("to"))}
        return items[to].get("to") if to in items and to not in owned and items[to].get("to") in owned else to


# ---------------------------------------------------------------- the verbs


def _unit(args: argparse.Namespace, run: cli.Run) -> Unit:
    return paths.resolve_unit(args.unit, run.skill)


def _conversation(run: cli.Run, unit: Unit) -> Conversation:
    return Conversation(unit, spec_of(run.skill), load_docs(run.skill))


def _unit_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("unit", help="the unit whose page it is, such as .code/my-change")


def _text(run: cli.Run, what: str) -> str:
    text = run.stdin_text().strip()
    if not text:
        raise Refused(f"{what}: no text on stdin. Pipe the text in, such as `printf '%s' \"...\" | <command>`")
    return text


def _check_length(what: str, text: str) -> str:
    problem = too_long(len(text.encode("utf-8", "surrogatepass")))
    if problem:
        raise paths.refusal(what, problem, "send it in parts, or save it as a file and name the file")
    return text


def _wait_arguments(parser: argparse.ArgumentParser) -> None:
    _unit_argument(parser)
    parser.add_argument("--timeout", type=float, default=WAIT_DEFAULT, help=f"seconds to wait (default {WAIT_DEFAULT})")


@cli.verb(
    "wait", help="wait for the user's next actions on the served page, print them and exit", arguments=_wait_arguments
)
def wait(args: argparse.Namespace, run: cli.Run) -> int:
    """Print the user's events the agent has not seen yet, one JSON line each with its line in the log as `_i` (what the
    agent passes as `--read`), waiting for the page to receive one. Exit 3 when none came in time.

    An agent starts `serve` and `wait` together, so until a server first answers, `wait` tries again for START_GRACE
    seconds: the address file may not be there yet, or be the one a killed server left. A server that ends because the
    unit stopped is the normal end of the page, not a refusal.

    A log shorter than the saved place is not the log that place was in: `wait` starts from the beginning of it, since a
    message shown twice costs less than one never shown."""
    unit = _unit(args, run)
    conv = _conversation(run, unit)
    seen = conv.seen()
    started = time.time()
    deadline = started + args.timeout
    tried, connected, refused = False, False, None
    while not tried or time.time() < deadline:
        tried = True
        # The first request is short, so a server that ends soon after is known to have been there.
        seconds = max(1, int(deadline - time.time())) if connected else 1
        try:
            total = _long_poll(conv, seen, seconds)
        except Refused as error:
            _refuse_gone(unit)
            if conv.spec.stopped and conv.spec.stopped(unit):
                run.out(
                    f"{unit.label} stopped, so its page is no longer served. Do not start wait again. "
                    f"Run pending {unit.label} to see what is still open."
                )
                return 0
            if connected or time.time() - started > START_GRACE:
                raise
            refused = error
            time.sleep(0.2)
            continue
        connected = True
        if total < seen:
            _refuse_gone(unit)
            seen = 0
            paths.write_state(unit, SEEN, b"0")
        if total <= seen:
            continue
        events = conv.events()[seen:total]
        new = [json.dumps({**e, LINE: n}) for n, e in enumerate(events, start=seen) if from_user(e)]
        paths.write_state(unit, SEEN, str(total).encode())
        seen = total
        if new:
            run.out("\n".join(new))
            return 0
    if refused and not connected:
        raise refused
    raise cli.TimedOut("no new action before the timeout (not a failure)")


def _refuse_gone(unit: Unit) -> None:
    if folder_gone(unit):
        raise paths.refusal(unit.label, "its folder is gone, so its page is no longer served")


def _long_poll(conv: Conversation, seen: int, seconds: int) -> int:
    """Ask the served page for the number of events once it is not `seen`, or a refusal that says why no
    server answers. The address and the token are read each time: a server that starts writes new ones."""
    label = conv.unit.label
    address = address_of(conv.unit)
    if address is None:
        raise paths.refusal(label, "no page is served", f"run serve {label} first")
    token = token_of(conv.unit)
    headers = {TOKEN_HEADER: token} if token else {}
    request = urllib.request.Request(f"{address}wait?after={seen}&seconds={seconds}", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return int(response.read())
    except (OSError, ValueError) as error:
        denied = isinstance(error, urllib.error.HTTPError) and error.code == 401
        reason = "does not accept this token" if denied else "is not answering"
        raise paths.refusal(label, f"the page's server {reason}", f"run serve {label} again") from None


def _line(value: str) -> int:
    if not value.isdigit():
        raise argparse.ArgumentTypeError(f"not a line of the log: {value!r}")
    return int(value)


def _read_argument(parser: argparse.ArgumentParser, needed: str) -> None:
    parser.add_argument(
        "--read",
        type=_line,
        metavar="N",
        help=f"the line of the last event you read: the `_i` of the last line wait or serve printed, or the number"
        f" pending printed last; {needed}. Refused when the user wrote in the thread after it",
    )


def _reply_arguments(parser: argparse.ArgumentParser) -> None:
    _unit_argument(parser)
    parser.add_argument("--to", help="the id of the item it answers; the item's status is set in the same write")
    parser.add_argument(
        "--state",
        choices=REPLY_STATES,
        default="done",
        help="the status of the thread it answers: done (default), asked when the reply asks the user back, or working;"
        " without --to, asked posts it as a question and the rest as a report",
    )
    _read_argument(parser, "needed with --to")
    parser.add_argument("--by", help="the agent's name, if not the page's role name")


@cli.verb(
    "reply",
    help="show a reply from the agent in the page; the text is on stdin",
    arguments=_reply_arguments,
)
def reply(args: argparse.Namespace, run: cli.Run) -> int:
    """Show the agent's reply in the page's conversation, in the thread it answers, with the thread's status. Without
    `--to` it starts a thread: a question with `--state asked` (the user's turn), else a report, written with its own done
    status (its own line as `read`), so it stays in Open until the user's ✓ (D13). Under a thread it
    needs `--read`, and is refused when the user wrote in the thread after it (D12). It works without a server, so a
    resumed run can answer what the user wrote while no agent was running."""
    unit = _unit(args, run)
    conv = _conversation(run, unit)
    by = paths.check_by(args.by) if args.by else conv.agent
    text = _check_length(f"{unit.label}: reply", _text(run, f"{unit.label}: reply"))
    ident = "r-" + str(time.time_ns())
    events = [{"type": "reply", "by": by, "id": ident, "text": text, "to": args.to}]
    read = {} if args.read is None else {"read": args.read}
    if args.to is not None:
        target = conv.target_of(args.to)
        conv.known([target], started=True)
        read = {"read": conv.unread(conv.events(), [target], args.read, "reply --to")}
        events.append({"type": "status", "by": by, "to": target, "status": args.state, **read})
    elif args.state == "asked":  # a question of its own: the user's turn; any other message of its own is a report
        events.append({"type": "status", "by": by, "to": ident, "status": "asked", **read})
    else:  # a report: done by the agent, with its own line as read, so the user's check closes it (an old one is closed)
        events.append({"type": "status", "by": by, "to": ident, "status": "done", "read": len(conv.lines())})
    conv.write(*events)
    run.out("Reply shown in the page." if conv.answering() else "Reply saved; the page shows it when served.")
    return 0


def _status_arguments(parser: argparse.ArgumentParser) -> None:
    _unit_argument(parser)
    parser.add_argument("state", choices=STATES)
    parser.add_argument("ids", nargs="+", help="the ids of the user's items, or of a message the agent sent on its own")
    parser.add_argument("--text", action="store_true", help="read the user's words from stdin; needed for accepted")
    _read_argument(parser, "needed for every state but accepted")
    parser.add_argument("--by", help="the agent's name, if not the page's role name")


@cli.verb(
    "status",
    help="set threads seen, asked, working or done, or record the user's acceptance in words",
    arguments=_status_arguments,
)
def status(args: argparse.Namespace, run: cli.Run) -> int:
    """Mark threads as seen, asked, working or done, by the id of the user's item or of a message the agent sent on its
    own (`reply` without `--to`). Each status carries `read`, the line of the last event the agent read, which it passes
    as `--read`: the status is refused when the user wrote in one of the threads after that line (D12). Accepted
    records an acceptance the user gave in words, the same as the page's Accept button, as an `accepted` event with
    those words (on stdin, with `--text`)."""
    unit = _unit(args, run)
    conv = _conversation(run, unit)
    by = paths.check_by(args.by) if args.by else conv.agent
    words = None
    if args.text:
        words = _check_length(f"{unit.label}: status", run.stdin_text().strip())
    if args.state == "accepted" and not words:
        raise paths.refusal(
            unit.label, "accepted needs the user's words that accept it", "pass them on stdin with --text"
        )
    events = conv.events()
    owned = {
        e.get("id") for e in events if e.get("type") in conv.items and not (e.get("type") == "note" and e.get("to"))
    }
    # An answer under one of the user's items is part of it; an answer to the agent's own message is an item.
    answers = {e.get("id"): e.get("to") for e in events if e.get("type") == "note" and e.get("to") in owned}
    misplaced = [i for i in args.ids if i in answers]
    if misplaced:  # an answer is part of the item it answers, which carries the state
        raise paths.refusal(
            unit.label,
            ", ".join(f"{terminal_text(i)} answers {terminal_text(answers[i])}" for i in misplaced),
            "mark the item it answers instead",
        )
    conv.known(args.ids, started=True)
    if args.state == "accepted":  # the user's own act, in their words: no reading of the agent's to check
        conv.write(*({"type": "accepted", "by": by, "to": i, "text": words} for i in args.ids))
    else:
        read = conv.unread(events, args.ids, args.read, "status")
        conv.write(*({"type": "status", "by": by, "to": i, "status": args.state, "read": read} for i in args.ids))
    run.out(f"Marked {args.state}: {terminal_text(', '.join(args.ids))}")
    return 0


CONTROL = ("status", "accept", "accepted", "reopen", "delete")  # events that change a thread and start none


def log_records(read: schema.Read) -> list[dict]:
    """The records `schema.read_records` read from a conversation.jsonl, each with its line position in LINE. A status's
    `read` is a line index, and the reader leaves out lines it cannot read: every reader whose records `threads` or
    page.js `pageThreads` turn into threads goes through this, so a left-out line shifts no index."""
    return [{**record, LINE: line - 1} for record, line in zip(read.records, read.lines, strict=True)]


def threads(events: list, item_types: tuple[str, ...]) -> list[dict]:
    """The threads of a log, each in one state of the one machine every thread follows
    (docs/threads.md): page.js `pageThreads` gives the same threads for the same log, and
    tests/fixtures/threads.json holds the logs both are run on. Each thread, in the order it started, holds `id`, `root`
    (the latest form of the event that started it), `messages`, `state` (`you`, `agent` or `done`), `step` (`new`,
    `seen` or `working`), `closed_by_user` (also from the start, for the user's action that is no message to the agent,
    such as a verdict or a confirmation), `deleted`, `edited` (the user's comment was sent again), `since` (when the
    state or step was set), `user_at` (the log index of the user's latest event) and `last` (the time of its last
    message). An agent status counts only if its
    `read` covers the user's latest event in the thread; one without `read` counts (logs before `read`), and a done
    without `read` closes the thread as the user's ✓ does (D13). An event's
    index is its place in EVENTS, or its LINE when it has one (`log_records`)."""
    found: list[dict] = []
    by_id: dict[str, dict] = {}
    home: dict[str, str] = {}
    marked: set[int] = set()  # the threads an agent status names
    agent_read = -1

    def thread_of(ident: Any) -> dict | None:
        return by_id.get(home.get(ident, ident)) if isinstance(ident, str) else None

    for index, e in enumerate(events):
        if not isinstance(e, dict) or not e.get("type"):
            continue  # a line the log could not read keeps its place, and is no event
        line = e.get(LINE)
        i = line if isinstance(line, int) and not isinstance(line, bool) else index  # see log_records
        kind, ident, at, read = e.get("type"), e.get("id"), e.get("at"), agent_read
        user = e.get("by") == "user"
        item = user and kind in item_types
        number = e.get("read")
        number = number if isinstance(number, int) and not isinstance(number, bool) else None
        target = e.get("decision") if kind == "answer" else e.get("to")
        t = thread_of(target)
        # A status on a thread that holds nothing of the user's, such as the agent's own report, is no sign of reading.
        if not user and number is not None and not (kind == "status" and t is not None and t["user_at"] < 0):
            agent_read = max(agent_read, number)
        if t is None and item and ident in by_id and by_id[ident]["root"].get("type") == kind:
            t = by_id[ident]  # the user's item sent again, such as an edited comment: the same thread, in its state
            if kind == "comment":
                t["root"], t["messages"][0], t["deleted"], t["edited"] = e, e, False, True
        elif t is None:
            if kind not in CONTROL:
                t = {
                    "id": ident,
                    "root": e,
                    "messages": [e],
                    "state": "agent" if item else "done",
                    "step": "new",
                    "closed_by_user": False,
                    "deleted": False,
                    "edited": False,
                    "since": at,
                    "user_at": i if user else -1,
                    "last": at,
                }
                if isinstance(ident, str):
                    by_id[ident] = t
                # the user's action that is no message to the agent, such as a verdict or a confirmation, needs no
                # reply: its thread starts closed by the user, until they write in it (D8)
                if user and not item and kind not in ("note", "answer"):
                    t["closed_by_user"] = True
                # a worker's report that it closed a question starts closed too, the user's choice (D10)
                if kind == "closed":
                    t["closed_by_user"] = True
                found.append(t)
                if kind == "answer" and isinstance(target, str) and target not in by_id:
                    home[target] = ident  # later answers to the same decision join this thread
        else:
            if isinstance(ident, str):
                home[ident] = t["id"]
            if kind == "status":
                marked.add(id(t))
            fresh = number is None or number >= t["user_at"]
            if user and (item or kind in ("note", "answer", "reopen")):
                t["messages"].append(e)
                t.update(last=at, user_at=i, state="agent", step="new", closed_by_user=False, since=at)
            elif kind == "reply":
                t["messages"].append(e)  # the CLI writes the reply's status with it (done by default)
                t["last"] = at
            elif kind == "delete" and user:
                t["deleted"] = True
            elif (kind == "accept" and user) or kind == "accepted":
                # ✓, or the user's words that accept it: closes an open thread, or confirms one the agent finished.
                if t["state"] != "done":
                    t["since"] = at
                t.update(state="done", closed_by_user=True, user_at=i)
            elif kind == "status" and fresh and not t["closed_by_user"]:
                was = (t["state"], t["step"])  # a thread you closed changes only when you act on it again
                if e.get("status") == "asked":
                    t["state"] = "you"
                elif e.get("status") == "done":
                    t["state"] = "done"
                    if number is None:  # a done from before `read` (an old log): closed by the user, not in Open (D13)
                        t["closed_by_user"] = True
                elif t["state"] == "agent" and e.get("status") in ("seen", "working"):
                    t["step"] = e.get("status")
                if (t["state"], t["step"]) != was:
                    t["since"] = at
        if agent_read > read:  # seen follows the agent's reading, in every thread its read now covers
            for x in found:
                if x["state"] == "agent" and x["step"] == "new" and agent_read >= x["user_at"]:
                    x["step"], x["since"] = "seen", at
    for t in found:
        # A report the agent posted before reports carried their own done status (an old log), with no status and no
        # message from the user: closed by the user, in All and not in Open (D13).
        root = t["root"]
        if root.get("type") == "reply" and root.get("by") != "user" and t["user_at"] < 0 and id(t) not in marked:
            t["closed_by_user"] = True
    return found


def open_items(events: list, item_types: tuple[str, ...], agent: str) -> list[tuple[dict, str, dict]]:
    """The threads that are the agent's turn, as `all_items` gives them: what `pending` lists."""
    return [found for found in all_items(events, item_types, agent) if found[1] == "agent"]


def all_items(events: list, item_types: tuple[str, ...], agent: str) -> list[tuple[dict, str, dict]]:
    """Every thread that holds an item of the user's, as (event, state, extra), without the deleted ones: the event
    that started it in its latest form, its state (`you`, `agent` or `done`, from `threads`), and in `extra` its
    `step`, `since`, `closed_by_user`, the `thread` of messages after the first, `reopened_because` (the user's last
    reopen) and, under a worker's `closed`, what the worker closed (`about`). `pending` and a skill's own summary both
    call these."""
    found = []
    for t in threads(events, item_types):
        held = [m for m in t["messages"] if m.get("by") == "user" and m.get("type") in (*item_types, "reopen")]
        if t["deleted"] or not held:
            continue
        root = {k: v for k, v in t["root"].items() if k != LINE}
        extra: dict[str, Any] = {"step": t["step"], "since": t["since"], "closed_by_user": t["closed_by_user"]}
        if root.get("type") == "closed":  # the worker cannot read the page: say which question the user replied about
            extra["about"] = f"{root.get('by')} closed {root.get('question')} as {root.get('status')}"
        reasons = [m.get("text") for m in t["messages"] if m.get("type") == "reopen" and m.get("text")]
        if reasons:
            extra["reopened_because"] = reasons[-1]
        thread = [
            {"from": "user" if m.get("by") == "user" else agent, "at": m.get("at"), "text": m.get("text")}
            | ({"id": m["id"]} if m.get("id") else {})
            for m in t["messages"][1:]
            if m.get("type") != "reopen"
        ]
        if thread:
            extra["thread"] = thread
        found.append((root, t["state"], extra))
    return found


@cli.verb("pending", help="list the threads that are the agent's turn", arguments=_unit_argument)
def pending(args: argparse.Namespace, run: cli.Run) -> int:
    """Print each thread that is the agent's turn, the event that started it in its latest form, with its step as
    `status` (`new`, `seen` or `working`) and the messages under it, so work can resume after an interruption. A thread
    waiting on the user (`asked`) or done is not listed. `open_items` holds the rules. The last line gives the line of
    the last event it read, which the agent passes to `status` and `reply --to` as `--read`."""
    conv = _conversation(run, _unit(args, run))
    events = conv.events()
    found = open_items(events, conv.items, conv.agent)
    for e, _, extra in found:
        rest = {k: v for k, v in extra.items() if k not in ("step", "closed_by_user")}
        run.out(terminal_json({**e, "status": extra["step"], **rest}))
    last = len(events) - 1
    run.out(f"{len(found)} not done." + (f" Pass --read {last} to status and reply." if last >= 0 else ""))
    return 0


# ---------------------------------------------------------------- the shell


def _json_for_html(value: Any) -> str:
    """JSON that sits in a <script> element: `<`, `>` and `&` escaped, so nothing in it can end the element."""
    return json.dumps(value).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


THEME_URL = "/theme.css"


def shell(spec: PageSpec, served: bool = True) -> str:
    """The page: shell.html with the page's main section and bundled files, and constants escaped. Never record data."""
    title, agent = html.escape(spec.title), html.escape(spec.agent)
    empty = spec.empty or f"Nothing yet. Write to the {spec.agent} below."
    active = theme.active()
    config = {"title": spec.title, "agent": spec.agent, "capabilities": list(spec.capabilities)}
    fills = {
        "%%TITLE%%": title,
        "%%AGENT%%": agent,
        "%%EMPTY%%": html.escape(empty),
        "%%STYLES%%": "\n".join(f'<link href="{html.escape(url)}" rel="stylesheet">' for url in spec.css),
        "%%SCRIPTS%%": "\n".join(f'<script src="{html.escape(url)}"></script>' for url in spec.js),
        "%%CONFIG%%": _json_for_html(config),
        "%%MAIN%%": resources.read_text(spec.main),
        "%%BANNER%%": banner.html(spec.skill, spec.title, "", "Loading…"),
        "%%ICON%%": banner.icon_link(spec.skill),
        "%%ASIDE%%": resources.read_text(spec.aside) if spec.aside else "",
        # The brand theme, after page.css; nothing at all for n14n, so the page is as it was.
        "%%THEME%%": f'\n<link href="{THEME_URL}" rel="stylesheet">' if active.path else "",
        "%%FONTS%%": theme.link_tags(active, served),
    }
    text = resources.read_text("page/shell.html")
    # One pass over the shell, so a value that holds a marker is not filled in again.
    parts = text.split("%%")
    out = [parts[0]]
    for index in range(1, len(parts), 2):
        marker = f"%%{parts[index]}%%"
        out.append(fills.get(marker, marker))
        out.append(parts[index + 1] if index + 1 < len(parts) else "")
    return "".join(out)


def static_page(spec: PageSpec, data: Mapping[str, Any]) -> str:
    """The page as one file that opens without a server: the shell with each style sheet and script it links written
    into it, and `data`, what the page would fetch from /data, in a JSON element with the id `page-data`. What the user
    writes in it stays in the page; nothing reaches the agent."""
    text = shell(spec, served=False)
    styles = theme.css(theme.active(), served=False)
    if styles:  # the theme's colours and font names; its font files stay on the agent's machine
        text = text.replace(f'<link href="{THEME_URL}" rel="stylesheet">', f"<style>\n{styles}</style>", 1)
    for url in ("/page.css", *spec.css, "/page.js", *spec.js):
        body = resources.read_text(spec.table()[url])
        if url.endswith(".css"):
            if "</style" in body.lower():
                raise ValueError(f"{url} holds a closing tag that would end its element")
            tag, inline = f'<link href="{html.escape(url)}" rel="stylesheet">', f"<style>\n{body}\n</style>"
        else:
            script = body.replace("</", "<\\/")  # a script cannot end its own element
            tag, inline = f'<script src="{html.escape(url)}"></script>', f"<script>\n{script}\n</script>"
        if tag not in text:
            raise ValueError(f"the shell does not link {url}")
        text = text.replace(tag, inline, 1)
    config = '<script type="application/json" id="page-config">'
    return text.replace(
        config,
        f'<script type="application/json" id="page-data">{_json_for_html(page_data(data, spec))}</script>\n{config}',
        1,
    )


def use_theme(run: cli.Run) -> theme.Theme:
    """The theme of this command, read now so that a theme that is not valid refuses before anything is written; its
    pairs of colours under 4.5:1 are warnings on stderr. Read again by each command, even one run in the same process."""
    theme.set_active(None)
    active = theme.active()
    theme.report(active, run.err)
    return active


@cli.verb("theme", help="name the brand theme that applies here, or n14n, and report its colour pairs under 4.5:1")
def show_theme(args: argparse.Namespace, run: cli.Run) -> int:
    active = use_theme(run)
    run.out(f"theme: {active.path}" if active.path else "theme: n14n (no .better/theme.json here, and no user theme)")
    for role, font in active.fonts.items():
        run.out(f"{role}: {font.family}" + (f", linked from {font.url} in exports" if font.url else ""))
    return cli.EXIT_DONE


# show-better has its own `render`: it checks a canvas spec and prints text as well as a page.
@cli.verb(
    "render",
    help="write the unit's page as one static file, with its data in it, so it opens without a server",
    arguments=_unit_argument,
    # discover-better is live only: a static copy would keep words a redact removes.
    skills=("architect-better", "code-better", "design-better", "research-better"),
)
def render(args: argparse.Namespace, run: cli.Run) -> int:
    unit = _unit(args, run)
    use_theme(run)
    spec = spec_of(run.skill)
    data = spec.static_data(unit, run) if spec.static_data else spec.load(unit)
    paths.write_atomic(unit, spec.rendered, with_old_note(unit, static_page(spec, data)).encode("utf-8"))
    run.out(str(unit.target(spec.rendered)))
    return cli.EXIT_DONE


# ---------------------------------------------------------------- the server


def answers_any_failure(handle):
    """A request handler that never raises: whatever the request makes it raise, the traceback with the skill and the
    source hash goes to the server's stderr, and the answer is one line with the status 500 (for a JSON-RPC request,
    the error object -32603 with the text the page shows), never a dropped request."""

    @functools.wraps(handle)
    def run(self):
        self.answer_started = False
        try:
            return handle(self)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True  # the client went away mid-request (a closed tab): nothing to answer, no trace
            return None
        except Refused as error:  # a file the page cannot use (a log that is a folder): the refusal's own words
            self.answer_failure(str(error), "500 Internal Server Error")
        except Exception as error:
            with contextlib.suppress(Exception):
                print(f"page server: {self.bug_prefix}: {self.command} {self.path} failed", file=sys.stderr)
                traceback.print_exception(error, file=sys.stderr)
                sys.stderr.flush()
            self.answer_failure(BUG_TEXT, "500 Internal Server Error")
        return None

    return run


class Handler(http.server.BaseHTTPRequestHandler):
    """The requests a page makes. `make_server` subclasses it with the unit, the spec and the conversation."""

    unit: Unit
    spec: PageSpec
    conversation: Conversation
    methods: tuple = ()
    assets: dict
    bug_prefix = "bug"
    token = ""
    answer_started = False
    data: Callable[[], Mapping[str, Any]]
    old_format_count: Callable[[], int]

    def answer_failure(self, text: str, status: str) -> None:
        """Answer a failed request with one line, `text`: for a JSON-RPC request the error object -32603, else plain
        text with `status`. Written whole, without send_response or self.send, which may be what failed; if the
        connection is gone there is nothing more to answer."""
        if self.answer_started:  # the status line and headers are out: a second answer would corrupt the stream
            self.close_connection = True
            return
        self._headers_buffer = []
        if self.path == "/rpc":
            body = json.dumps(rpc_error(None, -32603, text)).encode()
            kind, status = "application/json", "200 OK"
        else:
            body, kind = f"{text}\n".encode(), "text/plain; charset=utf-8"
        head = f"HTTP/1.0 {status}\r\nContent-Type: {kind}\r\nContent-Length: {len(body)}\r\n\r\n"
        with contextlib.suppress(Exception):
            self.wfile.write(head.encode("ascii") + body)

    def flush_headers(self) -> None:
        super().flush_headers()
        self.answer_started = True

    def guarded(self, step) -> None:
        """Run a step of the request's life that is outside do_GET and do_POST (setup, handle, finish). A client that
        has gone, a reset or a closed socket, is not worth a word; anything else is one line, never a traceback."""
        try:
            step()
        except OSError:
            pass
        except Exception as error:
            with contextlib.suppress(Exception):
                print(f"page server: {self.bug_prefix}: a request failed: {type(error).__name__}", file=sys.stderr)

    def setup(self) -> None:
        self.guarded(super().setup)

    def handle(self) -> None:
        self.guarded(super().handle)

    def finish(self) -> None:
        self.guarded(super().finish)

    def gone(self) -> bool:
        """Whether the client closed its connection, such as a `wait` that was ended: a client that is there has sent
        its request and sends nothing more."""
        try:
            readable = select.select([self.connection], [], [], 0)[0]
            return bool(readable) and not self.connection.recv(1, socket.MSG_PEEK)
        except OSError:
            return True

    def local(self) -> bool:
        # Only answer requests addressed to this machine, so a web page cannot reach it via DNS rebinding.
        return (self.headers.get("Host") or "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")

    def send(self, code: int, body: bytes, kind: str, headers: Mapping[str, str] | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def has_token(self) -> bool:
        """Whether the request carries this server's token: what keeps another process on this machine from reading
        or writing the conversation as the user. Compared in constant time."""
        if not self.token:
            return False  # a server made without a token answers nobody
        given = self.headers.get(TOKEN_HEADER) or ""
        if not hmac.compare_digest(given.encode("utf-8", "replace"), self.token.encode()):
            return False
        self.conversation.contact = time.monotonic()  # only the unit's own page and agent have the token
        return True

    def send_json(self, value) -> None:
        self.send(200, json.dumps(value).encode(), "application/json")

    def after(self, query: str) -> int:
        value = urllib.parse.parse_qs(query).get("after", ["0"])[0]
        return int(value) if value.isdigit() and len(value) <= 12 else 0  # a count, not a number past any log

    @answers_any_failure
    def do_GET(self):
        if not self.local():
            return self.send_error(403)
        parts = urllib.parse.urlsplit(self.path)
        path, c = parts.path, self.conversation
        if path in ("/", "/index.html"):
            return self.send(200, shell(self.spec).encode(), CONTENT_TYPES[".html"])
        if path in self.assets:
            kind = CONTENT_TYPES[os.path.splitext(path)[1]]
            return self.send(200, resources.read_bytes(self.assets[path]), kind)
        active = theme.active()
        if path == THEME_URL and active.path:
            return self.send(200, theme.css(active, served=True).encode(), CONTENT_TYPES[".css"])
        fonts = theme.font_routes(active)
        if path in fonts:
            file, kind = fonts[path]
            return self.send(200, file.read_bytes(), kind)
        if (path in ("/data", "/events", "/wait") or path in self.spec.downloads) and not self.has_token():
            return self.send(401, f"{OUT_OF_DATE}\n".encode(), "text/plain; charset=utf-8")
        if path in self.spec.downloads:
            try:
                name, body = self.spec.downloads[path](self.unit)
            except Refused as error:
                return self.send(409, f"{error}\n".encode(), "text/plain; charset=utf-8")
            kind = CONTENT_TYPES.get(os.path.splitext(name)[1], "application/octet-stream")
            return self.send(200, body, kind, {"Content-Disposition": f'attachment; filename="{name}"'})
        if path == "/data":
            return self.send_json(
                page_data({**type(self).data(), "listening": c.listening(), "now": time.time()}, self.spec)
            )
        if path == "/old":
            return self.send_json(type(self).old_format_count())
        if path == "/rev":
            rev = self.spec.revision(self.unit) if self.spec.revision else "0"
            return self.send(200, str(rev).encode(), "text/plain")
        if path == "/listening":
            return self.send_json(c.listening())
        if path == "/events":
            # Long poll for the page: every event after the first `after`, the agent's included. A `total` under
            # `after` says that the log got shorter, so what the page holds is no longer the log.
            after = self.after(parts.query)
            total = c.wait_for_more(after, 20, self.gone)
            return self.send_json({"total": total, "events": c.events()[after:total]})
        if path == "/wait":
            seconds = urllib.parse.parse_qs(parts.query).get("seconds", ["25"])[0]
            seconds = int(seconds) if seconds.isdigit() and len(seconds) <= 4 else 25
            return self.send(200, str(c.waited(self.after(parts.query), seconds, self.gone)).encode(), "text/plain")
        return self.send_error(404)

    @answers_any_failure
    def do_POST(self):
        # Only this page may send: the same host and origin, and a JSON body that a cross-site form cannot send.
        origin = self.headers.get("Origin", "")
        if not self.local() or self.path != "/rpc" or origin != "http://" + (self.headers.get("Host") or ""):
            return self.send_error(403)
        if not self.has_token():
            return self.send_json(rpc_error(None, NO_TOKEN, OUT_OF_DATE))
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self.send_error(415)
        size = int(self.headers.get("Content-Length") or 0)
        if size <= 0:
            return self.send_error(413)
        problem = too_long(size)
        if problem:
            while size > 0:  # a browser reads no answer before it has sent all of its message
                piece = self.rfile.read(min(size, 65536))
                if not piece:
                    break
                size -= len(piece)
            return self.send_json(rpc_error(None, -32602, problem))
        try:  # as `Conversation.events` reads it back: what it could not read is refused, not saved and lost
            msg = schema.page_value(self.rfile.read(size).decode("utf-8"))
        except ValueError as error:
            return self.send_json(rpc_error(None, -32700, f"Parse error: {error}"))
        rid = msg.get("id") if isinstance(msg, dict) else None
        if (
            not isinstance(msg, dict)
            or msg.get("jsonrpc") != "2.0"
            or msg.get("method") not in self.methods
            or not isinstance(msg.get("params"), dict)
        ):
            return self.send_json(rpc_error(rid, UNKNOWN_METHOD, "Unknown method"))
        # The page sets only its own fields: the type is the method, the time is the server's, and "by" is the user's,
        # so a page cannot write an event as the agent's or hide one from `wait`.
        params = msg["params"]
        if "by" in params:
            return self.send_json(rpc_error(rid, -32602, "by: not allowed in what a page sends; the server sets it"))
        params = {k: v for k, v in params.items() if k not in ("type", "at")}
        try:
            (line,) = self.conversation.append({"type": msg["method"], "by": "user", **params})
        except EventError as error:
            return self.send_json(rpc_error(rid, -32602, str(error)))
        streamed = json.dumps({**json.loads(line), LINE: self.conversation.position(line)})
        with contextlib.suppress(OSError):  # a closed stdout is not a failed save
            print(streamed, flush=True)
        return self.send_json({"jsonrpc": "2.0", "id": rid, "result": "saved"})

    def log_message(self, *args):
        pass


def make_server(
    unit: Unit,
    spec: PageSpec,
    conv: Conversation,
    info: resources.BuildInfo,
    port: int = 0,
    old: tuple[dict[str, tuple] | None, int | None] = (None, None),
):
    """The HTTP server for a unit's page, on 127.0.0.1; not started. Its `token` is made here, new for each server.
    `old` is the old-format count when the caller has it, with the files (`unit_files`) it was counted in."""

    class PageHandler(Handler):
        pass

    PageHandler.unit, PageHandler.spec, PageHandler.conversation = unit, spec, conv
    PageHandler.methods, PageHandler.assets = spec.sendable(), spec.table()
    PageHandler.bug_prefix = f"{unit.skill.name} {info.hash}"
    PageHandler.data = (lambda: spec.load(unit)) if not spec.keep_data else Kept(unit, lambda: spec.load(unit)).get
    known = spec.old_count
    PageHandler.old_format_count = (
        (lambda: known(unit))
        if known
        else Kept(unit, lambda: old_format_count(unit, conv.docs, info.cutoff), files_only=True, known=old).get
    )
    PageHandler.token = secrets.token_urlsafe(32)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), PageHandler)
    server.token = PageHandler.token  # type: ignore[attr-defined]
    return server


def page_url(server: http.server.HTTPServer) -> str:
    """The address a browser opens, with the token in its fragment, which a browser does not send to any server."""
    return f"http://127.0.0.1:{server.server_address[1]}/#t={server.token}"  # type: ignore[attr-defined]


def publish(unit: Unit, server: http.server.HTTPServer) -> str:
    """Write the server's token (private to the user) and then its address to the unit, as an agent finds them; returns
    the address a browser opens (`page_url`)."""
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    paths.write_state(unit, TOKEN, server.token.encode(), 0o600)  # type: ignore[attr-defined]
    paths.write_state(unit, ADDRESS, url.encode())
    return page_url(server)


def unpublish(unit: Unit, server: http.server.HTTPServer) -> None:
    """Remove the address and the token `publish` wrote, unless another server has written its own since."""
    try:
        ours = token_of(unit) == server.token  # type: ignore[attr-defined]
    except (OSError, Refused):
        ours = False
    if not ours:
        return
    for name in (ADDRESS, TOKEN):
        with contextlib.suppress(OSError, Refused):
            os.unlink(unit.target(name))


def _open_page(url: str, run: cli.Run) -> None:
    if not webbrowser.open(url):
        run.out(
            "Could not open a browser on this machine. If the user's browser runs on another machine, "
            "this address does not reach it."
        )


def _check_unit(unit: Unit, spec: PageSpec, docs: dict[str, dict], run: cli.Run) -> int:
    """Check every record once, with a warning on stderr for each problem; the number of old-format lines."""
    if spec.problems and spec.old_count:  # the page's own reading, which it keeps
        errors, old = spec.problems(unit), spec.old_count(unit)
        notices = [old_note_text(old)] if old else []
    else:
        notices = []
        errors = schema.check_paths([unit.path], docs=docs, now=run.now(), cutoff=run.info.cutoff, notices=notices)
        old = len(notices)
    for error in errors:
        run.err(f"warning: {error}")
    for notice in notices:  # a line in the format before this change is reported, not a warning of a bad record
        run.err(f"notice: {notice}")
    return old


@contextlib.contextmanager
def _one_at_a_time(unit: Unit):
    """The unit's lock, or a refusal when others kept it for too long."""
    lock = paths.lock_unit(unit)
    try:
        lock.__enter__()
    except BlockingIOError:
        raise cli.Busy(f"{unit.label}: another command is writing to it. Run serve again") from None
    try:
        yield
    finally:
        lock.__exit__(None, None, None)


def _server(unit: Unit, spec: PageSpec, conv: Conversation, run: cli.Run, port: int, old: tuple):
    try:
        return make_server(unit, spec, conv, run.info, port, old)
    except OSError as error:  # a port that is taken or not allowed is a refusal with a way out, not a bug
        reason = (error.strerror or type(error).__name__).lower()
        raise paths.refusal(
            unit.label, f"cannot be served on port {port} ({reason})", f"serve {unit.label} on a free port"
        ) from None


def _already_served(unit: Unit, address: str, opening: bool, run: cli.Run) -> int:
    pid, token = server_pid(address), token_of(unit)
    url = f"{address}#t={token}" if token else address
    run.out(
        f"{unit.label} is already served, so this serve ends. The one that runs prints each action the user takes, and"
        f" wait {unit.label} reads them. Only to replace it, such as after an update of the skill:"
        f" {f'stop process {pid}' if pid else 'stop that serve'}, then run serve again. Serving {unit.label} at {url}"
    )
    if opening:
        _open_page(url, run)
    return 0


def _serve_arguments(parser: argparse.ArgumentParser) -> None:
    _unit_argument(parser)
    parser.add_argument("--port", type=int, default=0, help="port to serve on (default: any free port)")
    opening = parser.add_mutually_exclusive_group()
    opening.add_argument("--open", action="store_true", help="open the page in a browser")
    opening.add_argument("--no-browser", action="store_true", help="do not open a browser (the default)")
    parser.add_argument("--linger", type=float, default=10, help="seconds to keep serving after the unit stops")
    parser.add_argument("--once", action="store_true", help="serve one request, then exit")


@cli.verb(
    "serve",
    help="serve the unit's live page; prints each action the user takes as one JSON line",
    arguments=_serve_arguments,
)
def serve(args: argparse.Namespace, run: cli.Run) -> int:
    """Check every record, then serve the page until the unit stops, its folder is gone, or neither a page nor a `wait`
    was connected for IDLE seconds (or Ctrl+C). A record that is not valid is a warning on stderr: the page still opens
    and shows it. One server serves a unit: when one does, this gives its address and ends."""
    unit = _unit(args, run)
    use_theme(run)
    for guard in SERVE_GUARDS.get(run.skill.name, []):
        guard(unit)
    spec = spec_of(run.skill)
    docs = load_docs(run.skill)
    files = unit_files(unit.path)  # before the check: a file written meanwhile is counted again
    old = _check_unit(unit, spec, docs, run)
    conv = Conversation(unit, spec, docs)
    length = len(conv.lines())  # a log that cannot be read is refused here, not found by the first request
    server = serving = None
    try:
        # Looked for after the check, which can take a while, and under the unit's lock: of two that start at the same
        # moment, the second finds the address of the first.
        with _one_at_a_time(unit):
            running = served(unit)
            if running is None:
                server = _server(unit, spec, conv, run, args.port, (files, old))
                url = page_url(server)
                # Printed before the address file is written: a reader that waits for the file and then stops the server
                # has the address already. The address last: no full stop after it.
                run.out(
                    f"Each action the user takes is printed here as one JSON line, with its line in the log as {LINE}."
                    f" Serving {unit.label} at {url}"
                )
                # Set before the address file is written: a stop that comes as soon as the file exists still removes it.
                stop_like_ctrl_c()
                publish(unit, server)
        if server is None:
            return _already_served(unit, running, args.open, run)
        # A resumed run keeps its place, so it sees what came in while it was away; a place past the end of the log is
        # not in it, and the log could grow over it before `wait` looks. `wait` names a place file it cannot read.
        with contextlib.suppress(Refused):
            if not unit.target(SEEN).exists() or conv.seen() > length:
                paths.write_state(unit, SEEN, b"0")
        if args.open:
            _open_page(url, run)
        if args.once:
            server.daemon_threads = False  # server_close then waits for the thread that answers, so the answer is sent
            server.handle_request()
            return 0
        serving = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": POLL}, daemon=True)
        serving.start()
        stopped_at = failure = None
        while True:
            time.sleep(TICK)
            if folder_gone(unit):
                run.out(f"{unit.label}: its folder is gone; the page server is exiting.")
                return 0
            if time.monotonic() - conv.contact > IDLE:
                run.out(
                    f"No page and no wait was connected for {IDLE // 3600} hours; the page server is exiting. "
                    f"To open the page again, run serve {unit.label}"
                )
                return 0
            try:  # a tick that fails is reported, once for the same failure, and the next one tries again
                if spec.tick:
                    spec.tick(unit, conv)
                stopped = bool(spec.stopped and spec.stopped(unit))
            except Exception as error:
                said = f"page server: tick failed: {type(error).__name__}: {error}"
                if said != failure:
                    run.err(said)
                failure = said
                continue
            if stopped_at is None and stopped:
                stopped_at = time.time()
            if stopped_at is not None and not stopped:
                stopped_at = None  # reopened
            if stopped_at is not None and time.time() - stopped_at > args.linger:
                run.out("The unit stopped; the page server is exiting. The open page keeps the last state.")
                return 0
    except KeyboardInterrupt:
        return 0
    finally:
        if server:
            unpublish(unit, server)  # first, so that a `serve` started now does not take this for a running server
            if serving and serving.is_alive():
                server.shutdown()
            server.server_close()


def revision_of(*parts: Any) -> str:
    """A short hash of what a page reloads on, for a spec's `revision`."""
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


__all__ = [
    "BUG_TEXT",
    "CAPABILITIES",
    "Conversation",
    "EventError",
    "PageSpec",
    "make_server",
    "publish",
    "served",
    "old_count_of",
    "with_old_note",
    "old_format_count",
    "register",
    "revision_of",
    "shell",
    "spec_of",
    "static_page",
]

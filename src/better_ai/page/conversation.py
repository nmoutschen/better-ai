"""The conversation: a unit's log and its threads, and where the unit is served."""

from __future__ import annotations

import http.client
import json
import os
import threading
import time
import urllib.request
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from .. import paths, schema
from ..paths import Refused, Unit
from ..skill import Skill

if TYPE_CHECKING:  # shell.py imports this module
    from .shell import PageSpec


COMMON = "conversation.schema.json"
LOG, SEEN, ADDRESS, TOKEN = "conversation.jsonl", ".conversation-seen", ".server", ".server-token"
# The line position (from 0) of an event: in the data a page reads threads from, and on each event `wait` and `serve`
# print, so the agent can pass the last one it read as `--read` (which counts in the same lines).
LINE = "_i"
TOKEN_HEADER = "X-Page-Token"
MAX_BODY = 200_000  # bytes one message holds, from the page or on an agent's stdin: longer is refused, never cut
LISTEN_GAP = 10  # seconds without a `wait` connected before the page says the agent is not watching
NO_TOKEN, UNKNOWN_METHOD = -32001, -32601  # the errors of /rpc that `served` tells a page's server by
FINISHED = ("done",)  # the state of a thread that needs no more work, until the user writes in it or reopens it


class EventError(ValueError):
    """An event that fails its schema: the message is the validator's, `field: message` for each problem."""


def terminal_text(text: str) -> str:
    """Text a person gave (an id on the command line) as it can be printed: bytes UTF-8 cannot hold are escaped."""
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


def now() -> str:
    """The time as an event records it: UTC, with Z."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def too_long(size: int) -> str | None:
    """Why a message of SIZE bytes is refused, or None when it fits."""
    if size <= MAX_BODY:
        return None
    return f"too long: {size:,} bytes, and one message holds at most {MAX_BODY:,}"


def from_user(event: dict) -> bool:
    """An event the user made in the page, as opposed to the agent's replies, statuses and recorded acceptances."""
    return bool(event) and event.get("by") == "user"


def load_docs(skill: Skill) -> dict[str, dict]:
    """The schemas a run of this skill loads, shared and its own, loaded once per package."""
    return schema.docs_for(skill.package)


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

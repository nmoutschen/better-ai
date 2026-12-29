"""The page's server, and the `serve` verb."""

from __future__ import annotations

import argparse
import contextlib
import functools
import hashlib
import hmac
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
import urllib.parse
import webbrowser
from collections.abc import Callable, Mapping
from typing import Any

from .. import cli, paths, resources, schema
from ..paths import Refused, Unit
from . import theme
from .conversation import (
    ADDRESS,
    LINE,
    NO_TOKEN,
    SEEN,
    TOKEN,
    TOKEN_HEADER,
    UNKNOWN_METHOD,
    Conversation,
    EventError,
    folder_gone,
    load_docs,
    served,
    token_of,
    too_long,
)
from .shell import (
    CONTENT_TYPES,
    THEME_URL,
    PageSpec,
    old_format_count,
    old_note_text,
    page_data,
    shell,
    spec_of,
    use_theme,
)
from .verbs import _unit, _unit_argument

KEEP = 15  # seconds what was worked out from a unit's files is used again, while none of them changes
OUT_OF_DATE = "page out of date: open the address the agent gave"  # what a page without the token is told; page.js shows it and keeps the typing
IDLE = 24 * 60 * 60  # seconds with no page and no `wait` connected after which a page's server ends by itself
TICK = 1  # seconds between the ticks of a served page; tests set it shorter
POLL = 0.05  # seconds serve_forever waits for a request before it looks whether it was told to stop
BUG_TEXT = "The page hit a bug: ask the agent to restart it and report it"
SERVE_GUARDS: dict[str, list[Callable[[Unit], None]]] = {}


def serve_guard(skill: str):
    """Register a check a skill makes before `serve` starts its page (discover-better: no page while a redact is half
    done). The function takes the `Unit` and raises `Refused` to refuse."""

    def register(function):
        SERVE_GUARDS.setdefault(skill, []).append(function)
        return function

    return register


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

"""The talk flow's processes and properties, run against the real commands (see tests/formal/README.md).

Model process ids: users are 1-9 and send one note from the page; agents are 10 and up and run `reply`.

A user is the page server, `serve --once`, which answers one request and exits, and the user's browser, a thread
started here that sends the note once the server has written its address. One server serves a unit, so a trace can
replay one user only: the harness starts one command per model process, and two users would need one server that
answers two requests and then exits.
"""

import json
import threading
import time
import urllib.request

CODE_HEAD = {"goal": "g", "design": {"type": "request", "text": "t"}, "mode": "coordinate"}
LOG = "conversation.jsonl"


# The invariants `check` reads from the real files: every property of the model.
CHECKS = ("WholeLines", "NoLostLine")


def role(pid):
    return "agent" if pid >= 10 else "user"


def _send(unit, pid, results):
    """The user's browser: wait for the served address, then send one note as the page does."""
    deadline = time.time() + 20
    address = unit / ".server"
    while time.time() < deadline and not (address.exists() and address.read_text().strip()):
        time.sleep(0.05)
    url = address.read_text().strip()
    token = (unit / ".server-token").read_text().strip()
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": "note", "params": {"id": f"m-{pid}", "text": f"note-{pid}", "to": None}}
    )
    headers = {"Content-Type": "application/json", "Origin": url.rstrip("/"), "X-Page-Token": token}
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url + "rpc", body.encode(), headers), timeout=60
        ) as response:
            results[pid] = json.loads(response.read()).get("result")
    except OSError as error:
        results[pid] = f"failed: {error}"


def setup(repo, pids, run):
    users = [p for p in pids if role(p) == "user"]
    if len(users) > 1:
        raise NotImplementedError(
            "one page server serves a unit: a replay can run one user (see the module's docstring)"
        )
    unit = repo / ".code" / "x"
    run("code-better", "create", unit, "--by", "coordinator", stdin=CODE_HEAD)
    ctx = {"unit": unit, "saved": {}, "browsers": []}
    for pid in users:
        browser = threading.Thread(target=_send, args=(unit, pid, ctx["saved"]), daemon=True)
        browser.start()
        ctx["browsers"].append(browser)
    return ctx


def command(ctx, pid):
    if role(pid) == "user":
        return "code-better", ["serve", ctx["unit"], "--once", "--no-browser"], ""
    return "code-better", ["reply", ctx["unit"]], f"reply-{pid}"


def check(ctx, results):
    """The invariants the real file breaks once every process exited, given each one's (exit code, stdout, stderr)."""
    path = ctx["unit"] / LOG
    text = path.read_text() if path.exists() else ""
    broken = set()
    events = []
    for line in text.split("\n")[:-1]:
        try:
            events.append(json.loads(line))
        except ValueError:
            broken.add("WholeLines")
    texts = [e.get("text") for e in events if isinstance(e, dict)]
    for browser in ctx["browsers"]:
        browser.join(timeout=10)
    for pid, (code, _, _) in results.items():
        if role(pid) == "agent" and code == 0 and f"reply-{pid}" not in texts:
            broken.add("NoLostLine")
        if role(pid) == "user" and ctx["saved"].get(pid) == "saved" and f"note-{pid}" not in texts:
            broken.add("NoLostLine")
    return broken

"""Fuzz test of the conversation panel's thread state machine (#177): random conversation logs from fixed seeds, with
several threads at once, longer than the thread model's bound, and with events a log should not hold.

The thread model (tests/formal/conversation/thread.tla, linked by test_formal_code_threads) covers one thread, up to 4
actions after it starts. Here each log holds up to LENGTH events across up to 6 threads: the user's comments, notes,
answers, ✓, reopens and deletes; the agent's replies, statuses (with a `read` that covers, misses or is left out) and
its own words that accept; a worker's report that it closed a question; and broken lines: no type, an unknown type, a
`to` that names nothing or is no string, a line that is not an object.

For every log, Python `page.threads` and page.js `pageThreads` must give the same threads, each in a defined state
(`you`, `agent` or `done`) and step (`new`, `seen` or `working`), and neither may raise. After each event the Python
fold also keeps the rules of the model that hold on any log: a thread the user closed stays closed until the user acts
in it again, and an agent status that does not cover the user's latest event changes nothing.

A pull request runs a sample of the logs (`tests/sweep.py`), `BETTER_AI_SWEEP=full` runs every one. A failing log prints
its seed; `random_log(seed)` makes it again.

Run with `python3 tests/run.py test_page_fuzz`.
"""

import json
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
import sweep  # noqa: E402

from better_ai import architect, page, schema  # noqa: E402, F401 (architect registers its hooks)

SEED = 20261129
LOGS = 3000
LENGTH = 40
KINDS = ("comment",)
STATES = {"you", "agent", "done"}
STEPS = {"new", "seen", "working"}
STATUSES = ("asked", "done", "seen", "working")
# Logs that fold differently in Python and page.js today, found by a full sweep (#192: an event of a type neither fold
# knows, with a list in `to`). Each must keep differing, so that the entry is removed with the fix.
KNOWN = (
    76,
    231,
    303,
    339,
    658,
    770,
    857,
    1113,
    1160,
    1205,
    1389,
    1414,
    1441,
    1577,
    2139,
    2151,
    2176,
    2296,
    2315,
    2369,
    2428,
    2520,
    2791,
    2931,
)
DOCS = schema.docs_for("architect")
CONVERSATION = DOCS["conversation.schema.json"]


def read_log(lines: list) -> list[dict]:
    """The records the folds get from `lines`, as `page.log_records` gives them: a line that is no object, or that
    fails conversation.schema.json, is left out, and each record keeps its line in LINE."""
    kept = []
    for line, value in enumerate(lines):
        if isinstance(value, dict) and not schema.validate_instance(value, CONVERSATION, DOCS):
            kept.append({**value, page.LINE: line})
    return kept


def random_log(seed: int) -> list[dict]:
    """A random conversation log as the folds read it (`read_log`): events of the user, the agent and a worker on
    several threads, among broken lines that the reader leaves out."""
    rng = random.Random(SEED * 100_000 + seed)
    log: list = []
    ids: list[str] = []  # the ids of events so far, which later events point to
    decisions = [f"d{n}" for n in range(rng.randint(1, 3))]

    def stamp(n):
        return f"2026-11-29T10:{n // 60:02d}:{n % 60:02d}Z"

    def target():
        pick = rng.random()
        if ids and pick < 0.85:
            return rng.choice(ids)
        return rng.choice(("nowhere", None, 5, ["c0"]))

    for n in range(rng.randint(1, LENGTH)):
        at = stamp(n)
        pick = rng.random()
        user = {"by": "user", "at": at}
        agent = {"by": rng.choice(("agent", "coordinator")), "at": at}
        if pick < 0.14 or not ids:
            # a new comment, or one sent again (an edit)
            ident = rng.choice(ids) if ids and rng.random() < 0.15 else f"c{n}"
            event = {"type": "comment", "id": ident, "text": "Make it smaller.", "on": {}, **user}
        elif pick < 0.26:
            event = {"type": "note", "id": f"m{n}", "text": "And blue.", "to": target() if rng.random() < 0.8 else None}
            event |= user
        elif pick < 0.36:
            to = target() if rng.random() < 0.7 else None
            event = {"type": "reply", "id": f"r{n}", "text": "Done.", "to": to, **agent}
        elif pick < 0.6:
            event = {"type": "status", "to": target(), "status": rng.choice(STATUSES), **agent}
            read = rng.random()
            if read < 0.75:
                event["read"] = rng.randint(-1, len(log))
            elif read < 0.85:
                event["read"] = rng.choice((True, "3", None, 2.5))
        elif pick < 0.68:
            event = {"type": "accept", "to": target(), **user}
        elif pick < 0.72:
            event = {"type": "accepted", "to": target(), "text": "yes, ship it", **agent}
        elif pick < 0.79:
            event = {"type": "reopen", "to": target(), "text": "Not yet.", **user}
        elif pick < 0.83:
            event = {"type": "delete", "to": target(), **user}
        elif pick < 0.89:
            event = {"type": "answer", "id": f"a{n}", "decision": rng.choice(decisions), "text": "B", "default": False}
            event |= user
        elif pick < 0.92:
            event = {
                "type": "closed",
                "id": f"k{n}",
                "by": "worker-1",
                "at": at,
                "question": "Q1",
                "status": "answered",
            }
        else:
            event = rng.choice(
                (
                    {"type": "", "id": f"z{n}", **user},
                    {"id": f"z{n}", "text": "no type", **user},
                    {"type": "unknown", "id": f"z{n}", "to": target(), **user},
                    {"type": "note", "id": f"z{n}", "to": target(), "text": "no time", "by": "user"},
                    "not an object",
                    None,
                    [1],
                )
            )
        log.append(event)
        if isinstance(event, dict) and isinstance(event.get("id"), str):
            ids.append(event["id"])
    return read_log(log)


def view(threads, camel=False):
    """What both folds must agree on, for each thread in the order it started."""
    closed = "closedByUser" if camel else "closed_by_user"
    return [[t["id"], t["state"], t["step"], t[closed], t["deleted"], t["edited"]] for t in threads]


def closed_by_the_user(thread: dict) -> bool:
    """Whether the user closed a thread, leaving out the agent's report from an old log, which the fold counts as closed
    by the user only while no status names it (D13)."""
    root = thread["root"]
    old_report = root.get("type") == "reply" and root.get("by") != "user" and thread["user_at"] < 0
    return thread["closed_by_user"] and not old_report


def thread_rule_problems(log: list) -> list[str]:
    """The model's rules that hold on any log, checked after each event: a thread the user closed stays closed until
    the user acts in it again, and an agent status whose `read` misses the user's latest event in its thread changes
    nothing."""
    found = []
    before = {}
    for n in range(1, len(log) + 1):
        now = {t["id"]: t for t in page.threads(log[:n], KINDS) if isinstance(t["id"], str)}
        event = log[n - 1]
        if isinstance(event, dict) and event.get("by") != "user":
            for ident, t in now.items():
                was = before.get(ident)
                if was and closed_by_the_user(was) and was["state"] == "done" and t["state"] != "done":
                    found.append(f"event {n - 1}: the agent reopened {ident!r}, which the user closed")
            if event.get("type") == "status":
                read = event.get("read")
                target = event.get("to")
                was = before.get(target) if isinstance(target, str) else None
                if (
                    was
                    and isinstance(read, int)
                    and not isinstance(read, bool)
                    and read < was["user_at"]
                    and target in now
                    and (now[target]["state"], now[target]["step"]) != (was["state"], was["step"])
                ):
                    found.append(f"event {n - 1}: a status that missed the user's latest event changed {target!r}")
        before = {i: dict(t) for i, t in now.items()}
    return found


def js_threads(logs: list[list]) -> list:
    """page.js `pageThreads` of each log, as `view` gives them, or the error it raised."""
    script = """
    const fs = require('node:fs');
    const { loadPage } = require(process.argv[1]);
    const page = loadPage();
    const logs = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
    const out = logs.map(log => {
      try {
        return Array.from(page.pageThreads(log, ['comment'])).map(t =>
          [t.id, t.state, t.step, t.closedByUser, t.deleted, t.edited]);
      } catch (error) { return 'raised: ' + error; }
    });
    process.stdout.write(JSON.stringify(out));
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "logs.json"
        path.write_text(json.dumps(logs))
        done = subprocess.run(
            ["node", "-e", script, str(HERE / "harness.js"), str(path)],
            capture_output=True,
            text=True,
            check=True,
            timeout=600,
        )
    return json.loads(done.stdout)


SEEDS = sweep.cases(range(LOGS))


class Generator(unittest.TestCase):
    def test_logs_hold_every_kind_of_event_and_lines_left_out(self):
        kinds, gaps = set(), 0
        for seed in range(200):
            log = random_log(seed)
            kinds |= {e["type"] for e in log}
            gaps += sum(b[page.LINE] - a[page.LINE] > 1 for a, b in zip(log, log[1:], strict=False))
        expected = {"comment", "note", "reply", "status", "accept", "accepted", "reopen", "delete", "answer", "closed"}
        self.assertLessEqual(expected | {"unknown"}, kinds)
        self.assertGreater(gaps, 100)

    def test_a_seed_gives_the_same_log(self):
        self.assertEqual(random_log(7), random_log(7))


class Threads(unittest.TestCase):
    def test_every_thread_is_in_a_defined_state(self):
        for seed in SEEDS:
            log = random_log(seed)
            with self.subTest(seed=seed):
                for t in page.threads(log, KINDS):
                    self.assertIn(t["state"], STATES)
                    self.assertIn(t["step"], STEPS)
                    self.assertIsInstance(t["closed_by_user"], bool)

    def test_a_close_sticks_and_a_stale_status_changes_nothing(self):
        for seed in SEEDS:
            with self.subTest(seed=seed):
                self.assertEqual(thread_rule_problems(random_log(seed)), [])

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_page_js_gives_the_same_threads(self):
        logs = [random_log(seed) for seed in SEEDS]
        for seed, log, got in zip(SEEDS, logs, js_threads(logs), strict=True):
            with self.subTest(seed=seed):
                if seed in KNOWN:
                    self.assertNotEqual(got, view(page.threads(log, KINDS)), "fixed: remove it from KNOWN (#192)")
                else:
                    self.assertEqual(got, view(page.threads(log, KINDS)))


if __name__ == "__main__":
    unittest.main()

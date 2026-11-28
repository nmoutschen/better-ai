"""The code's thread fold gives the model's view of the thread on every log the model can reach.

tests/formal/conversation/thread-states.json.gz holds every distinct log the thread model (thread.tla, through
thread_states.tla) reaches within its bound, for each root, with the model's state, step and "closed by the user"
after it. Each model log is turned into a real conversation.jsonl by EVENT below, one model event to one log event,
and Python `page.threads` and page.js `pageThreads` must give the model's view on every one. This runs without TLC;
`test_fixture_is_what_tlc_gives` regenerates the fixture with TLC (when TLA2TOOLS is set) and checks it is current,
so a change to the model that the fixture does not follow fails there.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "formal"))
sys.path.insert(0, str(HERE.parent / "src"))

import thread_states  # noqa: E402
import tlc  # noqa: E402

from better_ai import page  # noqa: E402

KINDS = ("comment",)
AT = "2026-11-28T10:00:00Z"
# The id of the event that starts the thread, for each root: the user's comment, or the agent's own reply.
ROOT_ID = {"user": "c1", "question": "r1", "report": "r1"}


def event(root: str, n: int, t: str, s: str, read: int) -> dict:
    """The log event that model event `[t, s, read]`, the n-th of the log (from 1), stands for. The model counts
    events from 1 and `read` is the index of the last event the agent read; the log counts lines from 0, so a model
    `read` r is line r - 1."""
    to = ROOT_ID[root]
    by_user = {"by": "user", "at": AT}
    if t == "new":
        return {"type": "comment", "id": to, "text": "Make it smaller.", **by_user}
    if t == "msg":
        return {"type": "reply", "by": "agent", "at": AT, "id": to, "text": "A message of the agent's own.", "to": None}
    if t == "note":
        return {"type": "note", "id": f"m{n}", "text": "And blue.", "to": to, **by_user}
    if t == "accept":
        return {"type": "accept", "to": to, **by_user}
    if t == "reopen":
        return {"type": "reopen", "to": to, "text": "Not yet.", **by_user}
    if t == "status":
        return {"type": "status", "by": "agent", "at": AT, "to": to, "status": s, "read": read - 1}
    raise ValueError(f"a model event with no log event: {t!r}")


def logs_of(root: str, cases: list) -> list[list[dict]]:
    return [[event(root, n, *e) for n, e in enumerate(log, 1)] for log, _ in cases]


def expected(cases: list) -> list[list]:
    return [view for _, view in cases]


class CodeFollowsModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = thread_states.load()

    def test_every_root_has_logs(self):
        self.assertEqual(set(self.fixture["roots"]), set(thread_states.ROOTS))
        for root, cases in self.fixture["roots"].items():
            self.assertGreater(len(cases), 1000, root)

    def check(self, root: str, got: list) -> None:
        cases = self.fixture["roots"][root]
        wrong = [(log, view, g) for (log, view), g in zip(cases, got, strict=True) if g != view]
        self.assertEqual(wrong[:3], [], f"{len(wrong)} of {len(cases)} {root} logs differ (log, model, code)")

    def test_python_threads(self):
        for root, cases in self.fixture["roots"].items():
            with self.subTest(root=root):
                got = []
                for log in logs_of(root, cases):
                    t = next((x for x in page.threads(log, KINDS) if x["id"] == ROOT_ID[root]), None)
                    got.append(t and [t["state"], t["step"], t["closed_by_user"]])
                self.check(root, got)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_page_js_threads(self):
        for root, cases in self.fixture["roots"].items():
            with self.subTest(root=root), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "logs.json"
                path.write_text(json.dumps({"kinds": list(KINDS), "root": ROOT_ID[root], "logs": logs_of(root, cases)}))
                done = subprocess.run(
                    ["node", str(HERE / "formal" / "thread-states.js"), str(path)],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                self.check(root, json.loads(done.stdout))


class FixtureFollowsModel(unittest.TestCase):
    def test_fixture_is_what_tlc_gives(self):
        reason = tlc.missing()
        if reason:
            self.skipTest(reason)
        self.assertEqual(thread_states.generate(), thread_states.load(), "run python3 tests/formal/thread_states.py")


if __name__ == "__main__":
    unittest.main()

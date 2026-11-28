"""The states of the thread model (conversation/thread.tla), as the fixture the code's fold is checked against.

TLC explores `thread_states.tla` with each `states-<root>.cfg` and dumps every reachable state; each distinct log,
with the model's view of the thread after it (state, step, closed by the user), goes into
conversation/thread-states.json.gz. tests/test_formal_code_threads.py turns each model log into a real
conversation.jsonl and checks that Python `threads` and page.js `pageThreads` give that view.

    python3 tests/formal/thread_states.py          write the fixture (needs TLA2TOOLS)
    python3 tests/formal/thread_states.py --check  exit 1 if the fixture is not what TLC gives now
"""

from __future__ import annotations

import gzip
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import tla_values  # noqa: E402
import tlc  # noqa: E402

MODELS = HERE / "conversation"
FIXTURE = MODELS / "thread-states.json.gz"
ROOTS = ("user", "question", "report")


def generate() -> dict:
    """{"roots": {root: [[log, view], ...]}}, sorted. A log is a list of [t, s, read] (the model's events); a view is
    [state, step, by_user]."""
    roots = {}
    for root in ROOTS:
        with tempfile.TemporaryDirectory() as tmp:
            dump = Path(tmp) / "states"
            result = tlc.run(MODELS, f"states-{root}.cfg", "thread_states", dump=dump)
            if not result.holds:
                raise AssertionError(f"thread_states with states-{root}.cfg did not pass:\n{result.output[-3000:]}")
            states = tla_values.dump(dump.with_suffix(".dump").read_text())
        found = {}
        for s in states:
            log = tuple((e["t"], e["s"], e["read"]) for e in s["log"])
            view = [s["view"]["state"], s["view"]["step"], s["view"]["byUser"]]
            if found.setdefault(log, view) != view:
                raise AssertionError(f"two views for one log: {log}")
        roots[root] = [[[list(e) for e in log], view] for log, view in sorted(found.items())]
    return {"model": "conversation/thread_states.tla", "roots": roots}


def encode(data: dict) -> bytes:
    text = json.dumps(data, separators=(",", ":"), sort_keys=True).encode()
    return gzip.compress(text, mtime=0)


def load() -> dict:
    return json.loads(gzip.decompress(FIXTURE.read_bytes()))


def main(argv: list[str]) -> int:
    reason = tlc.missing()
    if reason:
        print(reason, file=sys.stderr)
        return 2
    data = generate()
    if "--check" in argv:
        if not FIXTURE.is_file() or load() != data:
            print(f"{FIXTURE.name} is not what TLC gives now: run python3 tests/formal/thread_states.py")
            return 1
        print(f"{FIXTURE.name} is current")
        return 0
    FIXTURE.write_bytes(encode(data))
    print(f"wrote {FIXTURE.name}: " + ", ".join(f"{len(v)} {k} logs" for k, v in data["roots"].items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

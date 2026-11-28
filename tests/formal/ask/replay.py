"""The ask flow's processes and properties, run against the real files (see tests/formal/README.md).

Model process 1 is the coordinator; the others are page tabs. Partial: the harness runs one `better.pyz` command per
model process, but the coordinator runs three (`add`, `wait`, `set`) and the user's answer reaches the code as an HTTP
POST to a running `serve`. `command` says so; `setup` and `check` are complete. So no config of this flow is marked
for replay: the model is not linked to the code (docs/testing.md).
"""

import json

CODE_HEAD = {"goal": "g", "design": {"type": "request", "text": "t"}, "mode": "coordinate"}


# The invariants `check` reads from the real files; the flow has no commands to replay (see above).
CHECKS = ("StatusShape", "AnswerPointsToUserAnswer")


def role(pid):
    return "agent" if pid == 1 else "user"


def setup(repo, pids, run):
    unit = repo / ".code" / "x"
    run("code-better", "create", unit, "--by", "coordinator", stdin=CODE_HEAD)
    return {"unit": unit}


def command(ctx, pid):
    raise NotImplementedError(
        "the ask flow needs a process that runs several commands in turn (add, wait, set) and a page process that "
        "sends JSON-RPC to a running serve; the harness runs one command per process"
    )


def _jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def _shape(r):
    """S48: the fields a decision's status requires and rejects."""
    has = r.__contains__
    status = r.get("status")
    if status == "waiting":
        return has("default") and has("deadline") and not has("answer") and not has("decision")
    if status == "defaulted":
        return (
            r.get("default") is not None and r.get("deadline") is not None and not has("answer") and not has("decision")
        )
    if status == "answered":
        return has("default") and has("deadline") and has("answer") and not has("decision")
    if status == "decided":
        return has("decision") and not has("default") and not has("deadline") and not has("answer")
    return False


def check(ctx, results):
    """The invariants the real files break."""
    decisions = _jsonl(ctx["unit"] / "decisions.jsonl")
    events = {e.get("id"): e for e in _jsonl(ctx["unit"] / "conversation.jsonl")}
    broken = set()
    for r in decisions:
        if not _shape(r):
            broken.add("StatusShape")
        answer = r.get("answer")
        if r.get("status") == "answered" and isinstance(answer, dict) and answer.get("type") == "page":
            event = events.get(answer.get("event")) or {}
            if not (event.get("type") == "answer" and event.get("by") == "user" and event.get("decision") == r["id"]):
                broken.add("AnswerPointsToUserAnswer")
    return broken

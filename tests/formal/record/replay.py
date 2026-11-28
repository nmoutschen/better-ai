"""The record flow's processes and properties, run against the real command (see tests/formal/README.md).

Model process ids: adders are 10 and up and add a decision; setter `n` sets the decision Dn, which `setup` adds first.
"""

import json

CODE_HEAD = {"goal": "g", "design": {"type": "request", "text": "t"}, "mode": "coordinate"}
DECISION = {"raised_by": "coordinator", "about": {"type": "change"}, "asked": "which?", "status": "decided"}


# The invariants `check` reads from the real files: every property of the model.
CHECKS = ("UniqueIds", "NoLostRecord", "NoLostEdit")


def role(pid):
    return "adder" if pid >= 10 else "setter"


def setup(repo, pids, run):
    unit = repo / ".code" / "x"
    run("code-better", "create", unit, "--by", "coordinator", stdin=CODE_HEAD)
    for _ in range(1, max([p for p in pids if role(p) == "setter"], default=0) + 1):
        run("code-better", "add", unit, "decision", "--by", "coordinator", stdin={**DECISION, "decision": "start"})
    return {"unit": unit}


def command(ctx, pid):
    if role(pid) == "adder":
        return "code-better", ["add", ctx["unit"], "decision", "--by", f"a{pid}"], {**DECISION, "decision": f"by-{pid}"}
    return "code-better", ["set", ctx["unit"], f"D{pid}"], {"decision": f"set-{pid}"}


def check(ctx, results):
    """The invariants the real files break once every process exited, given each one's (exit code, stdout, stderr)."""
    path = ctx["unit"] / "decisions.jsonl"
    lines = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []
    broken = set()
    ids = [r["id"] for r in lines]
    if len(ids) != len(set(ids)):
        broken.add("UniqueIds")
    decisions = [r.get("decision") for r in lines]
    by_id = {r["id"]: r.get("decision") for r in lines}
    for pid, (code, _, _) in results.items():
        if code != 0:
            continue
        if role(pid) == "adder" and f"by-{pid}" not in decisions:
            broken.add("NoLostRecord")
        if role(pid) == "setter" and by_id.get(f"D{pid}") != f"set-{pid}":
            broken.add("NoLostEdit")
    return broken

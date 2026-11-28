"""The start flow's processes and properties, run against the real command (see tests/formal/README.md).

Every model process runs `code-better create` on a change whose `code.json` names the architect design `.architect/a`.
Model process ids pick the unit, as `Target` in start.tla does: 1-19 share the new unit `.code/x`; 20-29 share the started unit `.code/s`, which `setup` makes with a head and no
`spec.jsonl` (a change started before the copy existed).
"""

import json

ARCHITECT_HEAD = {
    "request": {"text": "Add a dashboard.", "from": {"type": "chat"}},
    "title": "Dashboard",
    "summary": "A local page.",
    "scope": "code-better",
    "accepted": ["requirements"],
}
SPEC = {"statement": "s", "source": {"type": "request", "sentence": "x"}, "checked_by": "c"}
CODE_HEAD = {"goal": "g", "design": {"type": "architect", "folder": ".architect/a"}, "mode": "coordinate"}


# The invariants `check` reads from the real files and the commands' output: every property of the model.
CHECKS = ("OneCreate", "NoBugExit")


def role(pid):
    return "creator"


def unit_of(repo, pid):
    if pid < 20:
        return repo / ".code" / "x"
    return repo / ".code" / "s"


def setup(repo, pids, run):
    design = repo / ".architect" / "a"
    run("architect-better", "create", design, "--by", "architect", stdin=ARCHITECT_HEAD)
    run("architect-better", "add", design, "spec", "--by", "architect", stdin=SPEC)
    if any(p >= 20 for p in pids):
        started = unit_of(repo, 20)
        run("code-better", "create", started, "--by", "coordinator", stdin=CODE_HEAD)
        (started / "spec.jsonl").unlink()
    return {"repo": repo}


def command(ctx, pid):
    return "code-better", ["create", unit_of(ctx["repo"], pid), "--by", f"a{pid}"], CODE_HEAD


def check(ctx, results):
    """The invariants the real files break once every process exited, given each one's (exit code, stdout, stderr).
    A create that made the unit prints "created <unit>"; one that only copied the spec into a started change prints
    something else and exits 0 too."""
    broken = set()
    if any(code == 5 for code, _, _ in results.values()):
        broken.add("NoBugExit")
    created = {pid for pid, (code, out, _) in results.items() if code == 0 and out.startswith("created ")}
    for pid in created:
        head = json.loads((unit_of(ctx["repo"], pid) / "code.json").read_text())
        if (
            head.get("by") != f"a{pid}"
            or len([p for p in created if unit_of(ctx["repo"], p) == unit_of(ctx["repo"], pid)]) > 1
        ):
            broken.add("OneCreate")
    return broken

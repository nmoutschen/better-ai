"""Link a flow's TLA+ model to the real command.

`orderings(folder, formal, config)` runs TLC on one configuration and reads every ordering of the model's mapped steps
that a replay can make, each with the invariants the model breaks at its end. `replay(...)` starts one real command
per model process, pauses each one at the function calls `formal.json` maps to model steps, and lets them go one step
at a time in an ordering's order. See tests/formal/README.md for the layout of a flow folder.
"""

from __future__ import annotations

import json
import os
import re
import select
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import tla_values
import tlc as checker

SRC = Path(__file__).resolve().parents[2] / "src"
STEP_TIMEOUT = 30


# ---------------------------------------------------------------- every ordering

WRAPPER = """---- MODULE orderings ----
EXTENDS {model}
VARIABLE broken
Broken == {broken}
OInit == Init /\\ broken = Broken
ONext == Next /\\ broken' = Broken'
====
"""


def _unquote(text: str) -> str:
    return text.replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")


def _graph(out: str) -> tuple[dict[str, dict], dict[str, list[tuple[str, str]]], str]:
    """The states, the edges (action label, target) out of each, and the initial state of a `-dump dot,actionlabels`."""
    nodes, edges, first = {}, {}, None
    for line in out.splitlines():
        edge = re.match(r'(-?\d+) -> (-?\d+) \[label="(\w+)"', line)
        if edge:
            edges.setdefault(edge.group(1), []).append((edge.group(3), edge.group(2)))
            continue
        node = re.match(r'(-?\d+) \[label="(.*)"(,style = filled)?\]', line)
        if node:
            nodes[node.group(1)] = tla_values.state(_unquote(node.group(2)))
            if node.group(3):
                if first is not None:
                    raise ValueError("a model with more than one initial state")
                first = node.group(1)
    if first is None:
        raise ValueError("no initial state in the dump")
    return nodes, edges, first


def orderings(folder: Path, formal: dict, config: str) -> list[dict]:
    """Every ordering of the mapped steps that a replay can make, with the invariants the model breaks at its end.

    A replayed command runs on from one gated call to the next without pausing, so a step that maps to no code is
    taken as soon as its process reaches it: of the model's paths, only those where a process at an unmapped step
    takes it next (the lowest such process first) are orderings a replay can make. Each is given as its mapped steps,
    [process, label], and `broken`, the invariants false in the path's last state (every process done)."""
    names = [p["invariant"] for p in formal["properties"]]
    mapped = {(s["role"], s["label"]) for s in formal["steps"] if s["code"]}
    roles = {s["label"]: s["role"] for s in formal["steps"]}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        model = formal["model"].removesuffix(".tla")
        shutil.copy(folder / formal["model"], work / formal["model"])
        broken = " \\cup ".join(f'(IF {n} THEN {{}} ELSE {{"{n}"}})' for n in names) or "{}"
        (work / "orderings.tla").write_text(WRAPPER.format(model=model, broken=broken))
        lines = [ln for ln in (folder / config).read_text().splitlines()]
        kept = [ln for ln in lines if not ln.startswith(("SPECIFICATION", "INVARIANT", "PROPERTY"))]
        (work / "orderings.cfg").write_text("INIT OInit\nNEXT ONext\n" + "\n".join(kept) + "\n")
        result = checker.run(work, "orderings.cfg", "orderings", dump=work / "graph", dot=True)
        if not result.holds:
            raise RuntimeError(f"TLC did not explore {folder.name}/{config}:\n{result.output[-3000:]}")
        nodes, edges, first = _graph((work / "graph.dot").read_text())

    def pc_of(at: str) -> dict:
        pc = nodes[at]["pc"]  # TLC prints a function on 1..n as a sequence
        return dict(enumerate(pc, 1)) if isinstance(pc, list) else pc

    def moves(at: str) -> list[tuple[object, str, str]]:
        pc = pc_of(at)
        found = []
        for _, target in edges.get(at, []):
            if target == at:  # the stutter once every process is done
                continue
            after = pc_of(target)
            moved = [p for p in pc if after[p] != pc[p]]
            if len(moved) != 1:
                raise RuntimeError(f"not one process moved from a state of {folder.name}/{config}: {moved}")
            label = pc[moved[0]]
            found.append((moved[0], label, target))
        unmapped = sorted({p for p, label, _ in found if (roles.get(label), label) not in mapped}, key=str)
        if unmapped:  # the lowest process at an unmapped step goes on at once
            return [m for m in found if m[0] == unmapped[0]]
        return found

    found: dict[tuple, frozenset] = {}
    stack = [(first, ())]
    while stack:
        at, steps = stack.pop()
        nexts = moves(at)
        if not nexts:
            verdict = frozenset(nodes[at]["broken"]["set"])
            if found.setdefault(steps, verdict) != verdict:
                raise RuntimeError(f"one ordering, two outcomes, in {folder.name}/{config}: {steps}")
            continue
        for pid, label, target in nexts:
            step = ((pid, label),) if (roles.get(label), label) in mapped else ()
            stack.append((target, steps + step))
    return [{"steps": [list(s) for s in steps], "broken": sorted(v)} for steps, v in sorted(found.items(), key=str)]


# ---------------------------------------------------------------- replay

BOOT = r"""
import importlib, json, os, sys
src, gates, report, go = sys.argv[1], json.loads(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
del sys.argv[1:5]
sys.path.insert(0, src)

def gated(label, real, match):
    def wrapped(*args, **kwargs):
        if all(i < len(args) and str(args[i]) == v for i, v in match.items()):
            os.write(report, (label + "\n").encode())
            if not os.read(go, 1):
                os._exit(99)
        return real(*args, **kwargs)
    return wrapped

for gate in gates:
    name, function = gate["code"].split(":")
    module = importlib.import_module(name)
    match = {int(i): v for i, v in gate.get("args", {}).items()}
    setattr(module, function, gated(gate["label"], getattr(module, function), match))
from better_ai._entry import main
sys.exit(main())
"""


class Mismatch(AssertionError):
    """The code did not reach the step the trace takes next: the model and the code disagree."""


class Process:
    def __init__(self, pid, skill, args, stdin, gates, cwd):
        report_r, report_w = os.pipe()
        go_r, go_w = os.pipe()
        env = {**os.environ, "BETTER_AI_SKILL": skill}
        self.pid = pid
        self.popen = subprocess.Popen(
            [sys.executable, "-I", "-c", BOOT, str(SRC), json.dumps(gates), str(report_w), str(go_r), *map(str, args)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            pass_fds=(report_w, go_r),
            cwd=cwd,
            env=env,
            text=True,
        )
        os.close(report_w)
        os.close(go_r)
        self.report, self.go, self.buffer = report_r, go_w, b""
        self.popen.stdin.write(stdin if isinstance(stdin, str) else json.dumps(stdin))
        self.popen.stdin.close()
        self.at = self._next()

    def _next(self) -> str | None:
        """The label of the gate the process waits at, or None once it has exited."""
        while b"\n" not in self.buffer:
            ready, _, _ = select.select([self.report], [], [], STEP_TIMEOUT)
            if not ready:
                raise Mismatch(f"process {self.pid} reached no gate and did not exit within {STEP_TIMEOUT}s")
            chunk = os.read(self.report, 4096)
            if not chunk:
                self.popen.wait(timeout=STEP_TIMEOUT)
                return None
            self.buffer += chunk
        line, self.buffer = self.buffer.split(b"\n", 1)
        return line.decode()

    def step(self) -> None:
        self.release()
        self.arrive()

    def release(self) -> None:
        """Let the process through its gate without waiting for where it gets to."""
        os.write(self.go, b"g")

    def moved(self, seconds: float) -> bool:
        """Whether a released process reaches a gate, or exits, within `seconds`."""
        return b"\n" in self.buffer or bool(select.select([self.report], [], [], seconds)[0])

    def arrive(self) -> None:
        """Wait for a released process to reach its next gate, or to exit."""
        self.at = self._next()

    @property
    def exit(self) -> int | None:
        return self.popen.returncode if self.at is None else None

    def finish(self) -> tuple[int, str, str]:
        while self.at is not None:
            self.step()
        out, err = self.popen.stdout.read(), self.popen.stderr.read()
        self.popen.stdout.close()
        self.popen.stderr.close()
        os.close(self.report)
        os.close(self.go)
        return self.popen.returncode, out, err


def gates_for(formal: dict, role: str) -> list[dict]:
    labels = [s for s in formal["steps"] if s["role"] == role and s["code"]]
    codes = [(s["code"], json.dumps(s.get("args", {}), sort_keys=True)) for s in labels]
    if len(codes) != len(set(codes)):
        raise ValueError(f"two steps of {role} gate the same call: give each its own call or argument")
    return labels


def replay(formal: dict, flow, steps: list[list], repo: Path, run) -> tuple[set[str], dict]:
    """Run one ordering against the code: start one real command per process, let each pass its gated calls in the
    ordering's order, wait for every command to exit, and return the invariants `flow.check` finds broken in the real
    files and each process's (exit code, stdout, stderr). A process that is not at the call the ordering takes next,
    or is still at a gated call when the ordering has none left for it, is a Mismatch: the code and the model differ."""
    pids = sorted({pid for pid, _ in steps}, key=str)
    ctx = flow.setup(repo, pids, run)
    processes = {}
    try:
        for pid in pids:
            skill, args, stdin = flow.command(ctx, pid)
            processes[pid] = Process(pid, skill, args, stdin, gates_for(formal, flow.role(pid)), repo)
        for pid, label in steps:
            process = processes[pid]
            if process.at != label:
                raise Mismatch(f"process {pid} is at {process.at!r}, the ordering takes {label!r} next")
            process.step()
        extra = {pid: p.at for pid, p in processes.items() if p.at is not None}
        if extra:
            raise Mismatch(f"processes still at a gated call the model does not take: {extra}")
    finally:
        results = {pid: p.finish() for pid, p in processes.items()}
    return flow.check(ctx, results), results

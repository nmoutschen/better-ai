"""Check a skill's cases by replaying scripted runs through the deterministic graders, with no model.

Each case's `replays/good-*.yaml` must pass every deterministic grader and each `bad-*.yaml` must fail
at least one. A run that does nothing must fail one too, unless `case.yaml` sets
`validation.do_nothing_fails_only_by_judge`, and each hidden `command_passes` check must fail on the
untouched repository unless listed under `validation.hidden_checks_pass_untouched`. Top-level judges
are skipped; a judge inside `any_of` is assumed to pass, or to fail when the replay sets `judge: false`.
Replays run in a local temporary directory with this Python on PATH as `python`.

    uv run python -m tools.validate_cases code-better [-v] [CASE_ID ...]
"""

import argparse
import asyncio
import math
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from inspect_ai.model import ChatMessageAssistant
from inspect_ai.tool import ToolCall
from inspect_ai.util._sandbox.local import LocalSandboxEnvironment

from skill_evals.agent import IGNORED_PATHS, START_SCRIPT, action_call, play_action
from skill_evals.cases import case_dirs, load_case, replays
from skill_evals.grading.files import Checkout
from skill_evals.grading.judge import NO_JUDGE
from skill_evals.grading.scorer import NOT_APPLICABLE, Grading, grader_keys


class ReplayGrading(Grading):
    """Grading that skips top-level judges and assumes a verdict for judges inside any_of."""

    def __init__(self, repo: Checkout, assumed: bool, actions: list[dict[str, Any]]) -> None:
        """Grade the replayed checkout and its actions as a transcript, assuming `assumed` for nested judges."""
        super().__init__(SimpleNamespace(messages=replay_messages(actions)), repo, NO_JUDGE)  # type: ignore[arg-type]
        self.assumed = assumed

    async def run(self, key: str, spec: dict[str, Any]) -> float:
        """Return the grader's value, with judges skipped or assumed."""
        if spec["type"] == "judge":
            return int(self.assumed) if "." in key else NOT_APPLICABLE
        return await super().run(key, spec)


def replay_messages(actions: list[dict[str, Any]]) -> list[ChatMessageAssistant]:
    """Turn a replay's writes, reads and commands into tool calls, as the agent's transcript would hold them."""
    messages = []
    for number, action in enumerate(actions):
        name, arguments = action_call(action)
        call = ToolCall(id=f"replay-{number}", function=name, arguments=arguments)
        messages.append(ChatMessageAssistant(content="", tool_calls=[call]))
    return messages


def put_python_on_path() -> None:
    """Make `python` and `python3` in replayed commands run this interpreter."""
    directory = Path(tempfile.mkdtemp())
    for name in ("python", "python3"):
        (directory / name).symlink_to(sys.executable)
    os.environ["PATH"] = f"{directory}{os.pathsep}{os.environ['PATH']}"


def nested_commands(specs: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    """Return each command_passes grader inside an any_of, with the key the scorer gives it, such as any_of.1."""
    found = []
    for key, spec in zip(grader_keys(specs), specs, strict=True):
        if spec["type"] == "any_of":
            found += _nested_in(key, spec)
    return found


def _nested_in(key: str, spec: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Return the command_passes graders inside the any_of that has the given key, numbered as the scorer numbers them."""
    found = []
    for number, inner in enumerate(spec["graders"], 1):
        if inner["type"] == "command_passes":
            found.append((f"{key}.{number}", inner))
        elif inner["type"] == "any_of":
            found += _nested_in(f"{key}.{number}", inner)
    return found


async def replay(
    case: dict[str, Any], run: dict[str, Any]
) -> tuple[dict[str, float], list[str], dict[str, float], list[str]]:
    """Plant the case, play the run, and return each grader's value, the notes, the nested values and bad commands.

    The nested values are those of the command_passes graders inside any_of, by their scorer keys; the bad commands
    are the Bash commands that exited nonzero without `fails: true`.
    """
    sandbox_env = LocalSandboxEnvironment()
    try:
        for path, source in case["files"].items():
            await sandbox_env.write_file(path, source.read_bytes())
        started = await sandbox_env.exec(["bash", "-ec", START_SCRIPT, "bash", *IGNORED_PATHS])
        repo = Checkout(sandbox_env, started.stdout.split()[-1], sandbox_env.directory.name)
        unexpected = []
        for action in run.get("actions") or []:
            _, error = await play_action(sandbox_env, action)
            if error and "bash" in action and not action.get("fails"):
                unexpected.append(action["bash"])
        grading = ReplayGrading(repo, run.get("judge", True), run.get("actions") or [])
        values = {}
        for key, spec in zip(grader_keys(case["graders"]), case["graders"], strict=True):
            value = await grading.run(key, spec)
            if not math.isnan(value):
                values[key] = value
        nested = {key: await grading.run(key, spec) for key, spec in nested_commands(case["graders"])}
        return values, repo.notes, nested, unexpected
    finally:
        sandbox_env.directory.cleanup()


async def validate(directory: Path, verbose: bool) -> list[str]:
    """Return the problems found in one case."""
    case = load_case(directory)
    checks = case.get("validation") or {}
    problems = []
    for name, run in replays(directory).items():
        values, notes, _, unexpected = await replay(case, run)
        failed = [key for key, value in values.items() if not value]
        if name.startswith("good") and unexpected:
            problems.append(f"{name} runs a command that exits nonzero without `fails: true`: {unexpected}")
        if name.startswith("good") and failed:
            problems.append(f"{name} fails {failed} {notes or ''}")
        elif name.startswith("bad") and not failed:
            problems.append(f"{name} passes every deterministic grader")
        elif name.startswith("bad") and verbose:
            print(f"    {directory.name}: {name} fails {failed}")
    values, _, nested, _ = await replay(case, {"actions": [], "reply": ""})
    if all(values.values()) and not checks.get("do_nothing_fails_only_by_judge"):
        problems.append("a do-nothing run passes every deterministic grader")
    allowed = set(checks.get("hidden_checks_pass_untouched") or [])
    for key, value in {**values, **nested}.items():
        if (key.startswith("command_passes") or key in nested) and value and key not in allowed:
            problems.append(f"{key} passes on the untouched repo")
    return problems


async def validate_all(directories: list[Path], verbose: bool) -> bool:
    """Validate the cases, as many at once as there are CPUs, and print each in order; return whether all pass."""
    slots = asyncio.Semaphore(os.cpu_count() or 1)

    async def one(directory: Path) -> list[str]:
        async with slots:
            try:
                return await validate(directory, verbose)
            except Exception as error:  # an error that left here would cancel the other cases in the middle of a replay
                return [f"cannot be replayed: {type(error).__name__}: {error}"]

    tasks = [asyncio.create_task(one(directory)) for directory in directories]
    ok = True
    for directory, task in zip(directories, tasks, strict=True):
        problems = await task
        print(f"{directory.name:26} {'ok' if not problems else 'PROBLEMS'}")
        for problem in problems:
            print("    ", problem)
        ok &= not problems
    return ok


def main(argv: list[str] | None = None) -> int:
    """Validate the selected cases and print one line per case; exit 1 on any problem."""
    parser = argparse.ArgumentParser(description="Replay each case's scripted runs through its graders.")
    parser.add_argument("skill")
    parser.add_argument("cases", nargs="*")
    parser.add_argument("-v", "--verbose", action="store_true", help="show which grader fails each bad run")
    args = parser.parse_args(argv)
    try:
        directories = case_dirs(args.skill)
    except ValueError as error:
        print(error)
        return 1
    if unknown := sorted(set(args.cases) - {directory.name for directory in directories}):
        print(f"No case {', '.join(unknown)} in {args.skill!r}")
        return 1
    put_python_on_path()
    selected = [directory for directory in directories if not args.cases or directory.name in args.cases]
    ok = asyncio.run(validate_all(selected, args.verbose))
    print("ALL OK" if ok else "PROBLEMS")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

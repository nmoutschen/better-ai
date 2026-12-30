"""Run every tests/test_*.py module as its own process, in parallel.

    python3 tests/run.py [--jobs N] [--timeout SECONDS] [--strict-skips] [module ...]
    a module is a name (test_core) or a path (tests/test_core.py)

Each module runs as `python -I tests/run.py --child <module>`, which loads it the way the full discover run does
and writes its counts as JSON for this process to read.
Failing modules print their whole output; then one summary line, each skip reason with its count and the slowest
modules. Exits 1 on any failure, and on CI (the CI variable is set) or with --strict-skips on a skip for a reason CI
does not expect. The modules start
in the order of the time each took last (tests/.times.json), longest first.
"""

import argparse
import atexit
import collections
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIMES = ROOT / "tests" / ".times.json"  # each module's seconds in the last run that ran it
# The reasons a test may skip for on CI's Linux runners, which have Node: a strict run fails on any other.
EXPECTED_SKIPS = {
    "tools/build.py needs Python 3.12 or later and none is on PATH",
    "imports tools/build.py, which needs Python 3.12 or later",
    "no Python 3.10; set BETTER_AI_PYTHON310",
    "no Python older than 3.10 at /usr/bin/python3",
    "the file system tells letter cases apart",
    "needs file permissions that bind",
    "not proven: TLA2TOOLS is not set, so TLC did not check this model",
    "not proven: slow model; set BETTER_AI_SLOW_TLA=1 to run it",
    "not proven: runs on demand; set BETTER_AI_SLOW_TLA=thread to run it",
    "not proven: runs on demand; set BETTER_AI_SLOW_TLA=conversation to run it",
}


def run_module(name, timeout):
    start = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        result_file = Path(tmp) / "result.json"
        output = Path(tmp) / "output"
        # A file, not a pipe: a process the module left running cannot keep this one waiting after a timeout.
        with output.open("wb") as out:
            proc = subprocess.Popen(
                [sys.executable, "-I", "-u", __file__, "--child", name, "--result", str(result_file)],
                cwd=ROOT,
                stdout=out,
                stderr=subprocess.STDOUT,
            )
            try:
                ended = f"exit {proc.wait(timeout=timeout)}"
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                ended = f"timed out after {timeout:g}s"
        try:
            result = json.loads(result_file.read_text())
        except (OSError, ValueError):
            result = None  # the child died before it wrote its numbers
        text = output.read_text(errors="replace")
    return name, proc.returncode, ended, text, time.monotonic() - start, result


def child(name, result_file):
    """Run one module the way discover imports it and write its counts as JSON."""
    suite = unittest.TestLoader().discover("tests", pattern=f"{name}.py")
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=1).run(suite)
    counts = {
        "run": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "skipped": len(result.skipped),
        "skip_reasons": [reason for _, reason in result.skipped],
        "expected_failures": len(result.expectedFailures),
        "unexpected_successes": len(result.unexpectedSuccesses),
    }
    Path(result_file).write_text(json.dumps(counts))
    if suite.countTestCases() == 0:
        print(f"no tests found for {name}")
        return 1
    return 0 if result.wasSuccessful() else 1


def main():
    # A user's own brand theme (~/.better/theme.json, ~/.config/better-ai/theme.json) must not reach the tests: they
    # draw with n14n unless a test writes a theme of its own. The modules run as children, which inherit this. The tests
    # give git its identity themselves, so an empty home does not stop them.
    if not os.environ.get("BETTER_AI_TEST_CONFIG"):
        made = Path(tempfile.mkdtemp(prefix="better-ai-tests-"))
        atexit.register(shutil.rmtree, made, ignore_errors=True)
        for name in ("config", "home"):
            (made / name).mkdir()
        os.environ["BETTER_AI_TEST_CONFIG"] = os.environ["XDG_CONFIG_HOME"] = str(made / "config")
        os.environ["HOME"] = str(made / "home")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="modules run at once (default: CPUs)")
    parser.add_argument(
        "--timeout",
        type=float,
        default=4 * 3600 if os.environ.get("BETTER_AI_SLOW_TLA") else 1800,
        help="seconds a module may run (default: 1800, and 4 hours with the slow TLA+ models)",
    )
    parser.add_argument("--strict-skips", action="store_true", help="fail on a skip CI does not expect, as on CI")
    parser.add_argument("--child", help=argparse.SUPPRESS)
    parser.add_argument("--result", help=argparse.SUPPRESS)
    parser.add_argument(
        "modules", nargs="*", help="module names or paths such as test_core or tests/test_core.py (default: all)"
    )
    args = parser.parse_args()
    if args.child:
        return child(args.child, args.result)
    names = [Path(m).stem for m in args.modules] or sorted(p.stem for p in (ROOT / "tests").glob("test_*.py"))
    try:
        times = {k: v for k, v in json.loads(TIMES.read_text()).items() if isinstance(v, (int, float))}
    except (OSError, ValueError, TypeError):
        times = {}
    names.sort(key=lambda name: -times.get(name, float("inf")))  # a module with no time yet starts first
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        results = list(pool.map(run_module, names, [args.timeout] * len(names)))
    TIMES.write_text(json.dumps(times | {r[0]: round(r[4], 1) for r in results}, indent=1, sort_keys=True) + "\n")
    totals = dict.fromkeys(("run", "failures", "errors", "skipped"), 0)
    reasons = collections.Counter()
    failed = []
    for name, code, ended, output, _, counts in results:
        for key in totals:
            totals[key] += (counts or {}).get(key, 0)
        reasons.update((counts or {}).get("skip_reasons", []))
        if code != 0 or counts is None:
            failed.append(name)
            print(f"===== {name} ({ended}) =====\n{output}")
    ran, failures, errors, skips = totals.values()
    print(
        f"{ran} tests, {failures} failures, {errors} errors, {skips} skipped, {len(names)} modules "
        f"({len(failed)} failed) in {time.monotonic() - start:.1f}s"
    )
    for reason, count in sorted(reasons.items()):
        print(f"skipped {count}: {reason}")
    strict = args.strict_skips or os.environ.get("CI")
    unexpected = sorted(set(reasons) - EXPECTED_SKIPS) if strict else []
    for reason in unexpected:
        print(f"unexpected skip: {reason}")
    print("slowest:", ", ".join(f"{r[0]} {r[4]:.1f}s" for r in sorted(results, key=lambda r: -r[4])[:5]))
    return 1 if failed or unexpected else 0


if __name__ == "__main__":
    sys.exit(main())

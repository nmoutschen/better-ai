# Tests

Run them from the repository root with the standard library only. The tests of the pages' code also need Node (CI uses
22) as `node` on PATH: without it some of them fail and the others skip.

```
python3 tests/run.py
```

It runs each `tests/test_*.py` module as its own process, in parallel (`--jobs N`, default the number of CPUs), prints
the whole output of each failing module, then one summary line, each skip reason with its count and the five slowest
modules, and exits 1 on any failure. Name modules to run only those (`python3 tests/run.py test_core`). It starts the
modules that took longest last time first (it keeps their times in `tests/.times.json`, which git ignores), and stops
and names a module that runs past `--timeout` (default 30 minutes, 4 hours with `BETTER_AI_SLOW_TLA`). On CI (the `CI`
variable is set), or with `--strict-skips`, it also fails on a skip for a reason that `EXPECTED_SKIPS` in `tests/run.py`
does not list, such as a missing Node. `python3 -I -m unittest discover tests` still runs everything in one process, one
module after the other.

The exhaustive tests (every wrong value in every field, every exception in every function a command calls, and so on)
run a sample of their cases by default, about one in ten, the same on every run, with at least one case of every class
the test tells apart. Pull requests run that sample. To run every case, as the scheduled CI run does on Mondays and
Thursdays:

```
BETTER_AI_SWEEP=full python3 tests/run.py
```

A test picks its cases with `sweep.cases(items, key=...)` from `tests/sweep.py`; `key` gives an item's class.

The fuzz tests (`test_*_fuzz.py`) generate their inputs from fixed seeds and take their samples the same way. A failing
case prints its seed, and the cases a full sweep finds failing are listed in the module's `KNOWN` with their issue:
[docs/testing.md](../docs/testing.md#fuzz-tests).

The shared command in `src/better_ai/` is run from source by `tests/better.py`: `run(skill, *args, stdin=None, cwd=None,
env=None)` starts it with `python -I`, `src/` on `sys.path` and `BETTER_AI_SKILL` set. `call` takes the same
arguments and runs the command in the test's own process, which is faster; it finds the repository without git, so use
`run` for what git decides. `Server(skill, unit, cwd)` runs `serve`: start a server only through it, so a failed start
shows what the server printed and no server outlives the tests. Run single modules without `-I`
(`python3 -m unittest tests.test_core`), since `-I` keeps the working directory off `sys.path`.

`tests/test_build.py` and `tests/test_smoke.py` check `tools/build.py` and `tools/smoke.py` on fixture repositories in
temporary folders. The build needs Python 3.12 or later, so on Python 3.10 the tests that build skip themselves (set
`BETTER_AI_PYTHON310` to a Python 3.10 to run the refusal test from a newer one). `tests/pyz.py` has
`build_into(tmp)`, for a test that needs the real `.pyz` files.

The formal models and the tests that link them to the code: [docs/testing.md](../docs/testing.md#formal-verification).

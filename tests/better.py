"""Run the `better.pyz` command from the source in `src/`, as the tests do before any `.pyz` exists.

    from better import run
    done = run("code-better", "check", ".code/my-change", cwd=repo)

`run` starts `python -I` with `src/` on `sys.path` and BETTER_AI_SKILL set, so it behaves as the built command of that
skill (the hash is "source"). Tests that need a real `.pyz` build one with `tools/build.py` into a temporary folder.
`call` runs the command in this process, and `Server` runs `serve` in one of its own.
"""

from __future__ import annotations

import contextlib
import io
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

SRC = Path(__file__).resolve().parents[1] / "src"


# The release's format_cutoff may lie ahead of the clock; tests pin a past one, so "after the cutoff" is never a future
# time. Commands run from source, in this process or in a subprocess, read it from BETTER_AI_CUTOFF.
TEST_CUTOFF = "2026-11-22T00:00:00Z"
os.environ["BETTER_AI_CUTOFF"] = TEST_CUTOFF
AFTER_CUTOFF = "2026-11-22T00:01:00Z"
# Seconds a test waits for a command or a server: it only ends a hang, so a loaded machine never reaches it.
WAIT = 120
_BOOT = "import sys; sys.path.insert(0, sys.argv.pop(1)); from better_ai._entry import main; sys.exit(main())"
# `_BOOT` for `Server`: the test holds the other end of stdin, which closes however the test process ends, also when it
# is killed, and the server then stops itself.
_SERVE_BOOT = (
    "import os, signal, threading; "
    "threading.Thread(target=lambda: (os.read(0, 1), os.kill(os.getpid(), signal.SIGTERM)), daemon=True).start(); "
    + _BOOT
)


def command(*args: str) -> list[str]:
    return [sys.executable, "-I", "-c", _BOOT, str(SRC), *args]


def run(
    skill: str,
    *args: str,
    stdin: str | None = None,
    cwd: str | Path | None = None,
    env: dict[str, str] | None = None,
    python: str | None = None,
) -> subprocess.CompletedProcess:
    """The command's CompletedProcess (text mode, captured). `env` adds to the inherited environment; `python` picks
    another interpreter."""
    full = {**os.environ, "BETTER_AI_SKILL": skill, **(env or {})}
    argv = command(*args)
    if python:
        argv[0] = python
    return subprocess.run(
        argv, input=stdin, capture_output=True, text=True, cwd=cwd, env=full, check=False, timeout=WAIT
    )


def toplevel(folder: Path) -> Path | None:
    """What `paths.git_toplevel` answers, without a git process: the first folder from `folder` up that holds a `.git`
    git would take, a file (a linked worktree) or a folder with a HEAD."""
    real = Path(os.path.realpath(folder))
    for parent in (real, *real.parents):
        if (parent / ".git").is_file() or (parent / ".git" / "HEAD").is_file():
            return parent
    return None


def call(
    skill: str,
    *args: str | Path,
    stdin: str | None = None,
    cwd: str | Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess:
    """The same command as `run`, in this process: `cli.main` with the same environment and the result fields of `run`
    (`returncode`, `stdout`, `stderr`). Several times faster, for the many cases a test loops over; keep one `run` for
    what only a process shows, such as the exit code of a crash. The repository is found by `toplevel`, not by git."""
    if str(SRC) not in sys.path:
        sys.path.insert(0, str(SRC))
    from better_ai import cli, paths

    argv = [str(a) for a in args]
    out, err = io.StringIO(), io.StringIO()
    here = os.getcwd()
    try:
        with (
            mock.patch.dict(os.environ, {"BETTER_AI_SKILL": skill, **(env or {})}),
            mock.patch.object(paths, "git_toplevel", toplevel),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            if cwd is not None:
                os.chdir(cwd)
            code = cli.main(argv, stdin=io.StringIO(stdin or ""))
    finally:
        os.chdir(here)
    return subprocess.CompletedProcess(argv, code, out.getvalue(), err.getvalue())


class Server:
    """`serve` on the unit folder `unit` (relative to `cwd`, or absolute), as an agent runs it, once it has printed and
    written its address: `url`, `token`, and `process`. A server that does not start fails the test with what it
    printed. Stop it with `stop`, `with` or `addCleanup(server.stop)`; it also stops when the test process ends."""

    def __init__(
        self, skill: str, unit: str | Path, cwd: str | Path, *flags: str, env: dict[str, str] | None = None
    ) -> None:
        folder = Path(cwd) / unit
        self._files = [tempfile.NamedTemporaryFile(prefix="serve-") for _ in range(2)]  # noqa: SIM115 (closed by stop)
        self._printed: list[str] = []
        argv = command("serve", str(unit), "--no-browser", *flags)
        argv[3] = _SERVE_BOOT
        self.process = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=self._files[0],
            stderr=self._files[1],
            cwd=cwd,
            env={**os.environ, "BETTER_AI_SKILL": skill, "PYTHONUNBUFFERED": "1", **(env or {})},
        )
        deadline = time.monotonic() + WAIT
        while True:
            exited = self.process.poll() is not None
            try:
                url = (folder / ".server").read_text().strip()
                token = (folder / ".server-token").read_text().strip()
            except FileNotFoundError:
                url = token = ""
            if url and token and f"{url}#t={token}" in self.stdout():
                break
            if exited or time.monotonic() > deadline:
                out, err = self.stop()
                raise AssertionError(f"serve did not start (exit {self.process.returncode}):\n{out}{err}")
            time.sleep(0.02)
        self.url, self.token = url, token

    def _read(self, n: int) -> str:
        return self._printed[n] if self._printed else Path(self._files[n].name).read_text(errors="replace")

    def stdout(self) -> str:
        return self._read(0)

    def stderr(self) -> str:
        return self._read(1)

    def stop(self, sig: int = signal.SIGTERM) -> tuple[str, str]:
        """Send `sig` to the server if it still runs, wait for it to end, and return what it printed."""
        if not self._printed:
            if self.process.poll() is None:
                self.process.send_signal(sig)
            try:
                self.process.wait(timeout=WAIT)
            finally:
                self.process.kill()
                self.process.wait()
                self.process.stdin.close()
                self._printed = [self.stdout(), self.stderr()]
                for file in self._files:
                    file.close()
        return self.stdout(), self.stderr()

    def __enter__(self) -> Server:
        return self

    def __exit__(self, *error: object) -> None:
        self.stop()

"""Run TLC, the TLA+ model checker, for the tests in tests/test_formal_*.py.

TLA2TOOLS names tla2tools.jar and TLA_JAVA the java to run it (default `java`). Without TLA2TOOLS, `missing()` gives
the reason a test skips with: "not proven", since nothing was checked.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

JAR = os.environ.get("TLA2TOOLS")
JAVA = os.environ.get("TLA_JAVA") or "java"
# The slowest config takes about 15 minutes; a run past an hour has hung, and fails the test with TimeoutExpired.
TIMEOUT = 3600


def missing() -> str | None:
    """Why TLC cannot run here, or None when it can. A TLA2TOOLS that names no file is an error, not a skip."""
    if not JAR:
        return "not proven: TLA2TOOLS is not set, so TLC did not check this model"
    if not Path(JAR).is_file() or not (Path(JAVA).is_file() or shutil.which(JAVA)):
        raise AssertionError(f"TLA2TOOLS or TLA_JAVA does not name a file: {JAR!r}, {JAVA!r}")
    return None


class Result:
    def __init__(self, output: str):
        self.output = output
        self.holds = "Model checking completed. No error has been found." in output
        self.violated = re.findall(r"^Error: Invariant (\w+) is violated\.?$", output, re.M)[:1]
        self.violated = self.violated[0] if self.violated else None
        if not self.holds and self.violated is None and "Deadlock reached" in output:
            self.violated = "<deadlock>"
        if not self.holds and self.violated is None and "Temporal properties were violated" in output:
            self.violated = "<temporal>"


def run(
    folder: Path, config: str, module: str, *, dump: Path | None = None, dot: bool = False, deadlock: bool = True
) -> Result:
    """TLC on `module`.tla with `config` in FOLDER; with DUMP, every reachable state is written there."""
    with tempfile.TemporaryDirectory() as meta:
        # TLC writes the standard modules (Naturals.tla, ...) to java.io.tmpdir before it parses them; runs at once that
        # share /tmp can read one another's half-written file, so each run has its own.
        command = [JAVA, "-XX:+UseParallelGC", f"-Djava.io.tmpdir={meta}", "-cp", JAR, "tlc2.TLC"]
        command += ["-workers", "auto", "-metadir", meta]
        command += ["-deadlock"] if deadlock else []
        command += ["-dump", *(["dot,actionlabels"] if dot else []), str(dump)] if dump else []
        command += ["-config", config, f"{module}.tla"]
        done = subprocess.run(command, cwd=folder, capture_output=True, text=True, timeout=TIMEOUT)
    return Result(done.stdout + done.stderr)

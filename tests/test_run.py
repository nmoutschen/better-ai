"""tests/run.py, run on a copy of it in a folder of its own with made-up test modules: the skips it prints and refuses,
the folders it removes, the module it stops and names, and the order it starts modules in."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import better  # noqa: E402

MODULE = """import os, sys, time, unittest
class T(unittest.TestCase):
    def test_it(self):
        {body}
"""


class Runner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(os.path.realpath(tmp.name))
        (self.root / "tests").mkdir()
        (self.root / "tmp").mkdir()
        shutil.copy(HERE / "run.py", self.root / "tests" / "run.py")

    def module(self, name, body="pass"):
        (self.root / "tests" / f"{name}.py").write_text(MODULE.format(body=body))

    def run_py(self, *args, ci=None):
        env = {k: v for k, v in os.environ.items() if k not in ("BETTER_AI_TEST_CONFIG", "BETTER_AI_SLOW_TLA", "CI")}
        env |= {"CI": ci} if ci else {}
        env["TMPDIR"] = str(self.root / "tmp")
        argv = [sys.executable, "-I", str(self.root / "tests" / "run.py"), *args]
        return subprocess.run(argv, capture_output=True, text=True, env=env, check=False, timeout=better.WAIT)

    def test_each_skip_reason_is_printed_with_its_count(self):
        self.module("test_a", "self.skipTest('node is not installed')")
        self.module("test_b", "self.skipTest('node is not installed')")
        self.module("test_c", "self.skipTest('needs file permissions that bind')")
        done = self.run_py()
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("skipped 2: node is not installed\n", done.stdout)
        self.assertIn("skipped 1: needs file permissions that bind\n", done.stdout)

    def test_strict_skips_fails_on_a_reason_ci_does_not_expect_and_on_no_other(self):
        self.module("test_a", "self.skipTest('needs file permissions that bind')")
        done = self.run_py("--strict-skips")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.module("test_b", "self.skipTest('node is not installed')")
        done = self.run_py("--strict-skips")
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("unexpected skip: node is not installed\n", done.stdout)
        self.assertNotIn("unexpected skip: needs file", done.stdout)

    def test_on_ci_it_is_strict_about_skips_without_a_flag(self):
        self.module("test_a", "self.skipTest('node is not installed')")
        self.assertEqual(self.run_py().returncode, 0)
        done = self.run_py(ci="true")
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("unexpected skip: node is not installed\n", done.stdout)

    def test_the_folders_it_makes_are_gone_when_it_ends_also_after_a_failure(self):
        self.module("test_a", "open(os.path.join(os.environ['HOME'], 'left'), 'w').close(); self.fail()")
        done = self.run_py()
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertEqual(list((self.root / "tmp").iterdir()), [])

    def test_a_module_past_the_timeout_is_stopped_and_named(self):
        self.module("test_hangs", "print('got this far'); time.sleep(600)")
        self.module("test_ok")
        done = self.run_py("--timeout", "3")
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("===== test_hangs (timed out after 3s) =====\ngot this far\n", done.stdout)
        self.assertIn("(1 failed)", done.stdout)

    def test_the_module_that_took_longest_last_time_starts_first(self):
        log = self.root / "started"
        for name in ("test_a", "test_b", "test_c"):
            self.module(name, f"open({str(log)!r}, 'a').write('{name} ')")
        times = self.root / "tests" / ".times.json"
        times.write_text(json.dumps({"test_a": 1.0, "test_b": 9.0}))
        self.assertEqual(self.run_py("--jobs", "1").returncode, 0)
        self.assertEqual(log.read_text().split(), ["test_c", "test_b", "test_a"])  # a new module first
        kept = json.loads(times.read_text())
        self.assertEqual(sorted(kept), ["test_a", "test_b", "test_c"])
        self.assertLess(kept["test_b"], 9.0)

    def test_a_times_file_that_does_not_read_is_ignored(self):
        self.module("test_a")
        (self.root / "tests" / ".times.json").write_text("{")
        done = self.run_py()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()

"""The TLA+ models of the flows in tests/formal/<flow>/ and their link to the code (see tests/formal/README.md).

Without TLC:
- `Mapping`: every step of each model is mapped once in formal.json, every mapped step is a label of the model, and
  every function a step maps to exists in the code under that name.
- `Orderings`: every ordering in each <flow>/orderings.json (a sample, all with BETTER_AI_SWEEP=full) is replayed
  against the real commands: one subprocess per model process, each paused at the calls formal.json maps to model
  steps and let through in the ordering's order. Each must reach the calls in the model's order, and the real files
  must break exactly the invariants the model breaks at that ordering's end.
With TLC (TLA2TOOLS names tla2tools.jar, TLA_JAVA a java when `java` is not on PATH):
- `Models`: every config gives the result formal.json expects, and every orderings.json is what TLC gives now.
"""

import importlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "formal"))
sys.path.insert(0, str(HERE.parent / "src"))

import harness  # noqa: E402
import orderings  # noqa: E402
import sweep  # noqa: E402
import tlc  # noqa: E402
from better import call  # noqa: E402

FLOWS = orderings.FLOWS


def load(folder):
    formal = json.loads((folder / "formal.json").read_text())
    spec = importlib.util.spec_from_file_location(f"formal_{folder.name}", folder / "replay.py")
    flow = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(flow)
    return formal, flow


def labels_of(model_text):
    """The step labels of the translated PlusCal model."""
    import re

    return set(re.findall(r'pc\[self\] = "(\w+)"', model_text)) - {"Done"}


def run_in(repo):
    def run(skill, *args, stdin=""):
        done = call(skill, *args, stdin=stdin if isinstance(stdin, str) else json.dumps(stdin), cwd=repo)
        if done.returncode != 0:
            raise AssertionError(f"setup command failed: {args} {done.stderr}")
        return done

    return run


class Mapping(unittest.TestCase):
    def test_every_model_step_is_mapped_once_and_every_mapped_step_is_in_the_model(self):
        self.assertTrue(FLOWS)
        for folder in FLOWS:
            with self.subTest(flow=folder.name):
                formal, flow = load(folder)
                model = labels_of((folder / formal["model"]).read_text())
                mapped = [s["label"] for s in formal["steps"]]
                self.assertEqual(sorted(mapped), sorted(set(mapped)), "a label is mapped twice")
                self.assertEqual(set(mapped), model)
                invariants = {p["invariant"] for p in formal["properties"]}
                self.assertLessEqual(set(flow.CHECKS), invariants)
                for config in formal["configs"]:
                    self.assertTrue((folder / config["file"]).is_file(), config["file"])
                    if config["property"] is not None:
                        self.assertIn(config["property"], invariants | {"<deadlock>"})
                files = {p.name for p in folder.glob("*.cfg")}
                self.assertEqual(files, {c["file"] for c in formal["configs"]}, "a config file formal.json omits")

    def test_every_mapped_call_is_a_function_of_the_code(self):
        for folder in FLOWS:
            formal, _ = load(folder)
            for step in formal["steps"] + formal["assumptions"]:
                if not step.get("code"):
                    continue
                with self.subTest(flow=folder.name, step=step.get("label", step.get("id"))):
                    module, _, name = step["code"].partition(":")
                    found = importlib.import_module(module)
                    for part in name.split("."):
                        found = getattr(found, part)
                    self.assertTrue(callable(found), step["code"])

    def test_a_flow_without_orderings_says_why(self):
        for folder in FLOWS:
            formal, _ = load(folder)
            with self.subTest(flow=folder.name):
                if orderings.load(folder) is None:
                    self.assertIn("no commands", (folder / "replay.py").read_text())

    def test_each_as_built_violation_is_among_the_replayed_orderings(self):
        for folder in FLOWS:
            formal, _ = load(folder)
            found = orderings.load(folder) or {}
            for config in formal["configs"]:
                if config["kind"] != "as-built" or config["expect"] != "violates":
                    continue
                with self.subTest(flow=folder.name, config=config["file"]):
                    self.assertIn(config["file"], found, "an as-built violation with no replay")
                    broken = {p for o in found[config["file"]] for p in o["broken"]}
                    self.assertIn(config["property"], broken)


class Orderings(unittest.TestCase):
    def test_the_code_breaks_what_the_model_breaks_on_every_ordering(self):
        for folder in FLOWS:
            found = orderings.load(folder)
            if found is None:
                continue
            formal, flow = load(folder)
            for config, cases in found.items():
                for ordering in sweep.cases(cases, key=lambda o: tuple(o["broken"])):
                    with self.subTest(flow=folder.name, config=config, steps=ordering["steps"]):
                        with tempfile.TemporaryDirectory() as tmp:
                            repo = Path(os.path.realpath(tmp)) / "repo"
                            repo.mkdir()
                            subprocess.run(["git", "init", "-q", str(repo)], check=True)
                            broken, results = harness.replay(formal, flow, ordering["steps"], repo, run_in(repo))
                        checked = set(flow.CHECKS)
                        self.assertEqual(broken & checked, set(ordering["broken"]) & checked, results)


class Models(unittest.TestCase):
    def setUp(self):
        reason = tlc.missing()
        if reason:
            self.skipTest(reason)

    def test_each_configuration_gives_the_expected_result(self):
        for folder in FLOWS:
            formal, _ = load(folder)
            for config in formal["configs"]:
                with self.subTest(flow=folder.name, config=config["file"]):
                    result = tlc.run(folder, config["file"], formal["model"].removesuffix(".tla"))
                    if config["expect"] == "holds":
                        self.assertTrue(result.holds, result.output[-3000:])
                    else:
                        self.assertEqual(result.violated, config["property"], result.output[-3000:])

    def test_each_orderings_file_is_what_tlc_gives(self):
        for folder in FLOWS:
            with self.subTest(flow=folder.name):
                self.assertEqual(
                    orderings.load(folder), orderings.generate(folder), "run python3 tests/formal/orderings.py"
                )


if __name__ == "__main__":
    unittest.main()

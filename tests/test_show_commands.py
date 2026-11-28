"""Behaviour of show-better's commands that holds whatever the spec says: the commands answer with lines and an exit
code, never a traceback; an exception of our own code is a bug (exit 5), not a line about the spec; a null means an
absent field; `load` answers a spec that fails its checks with its errors before the canvas is placed. Ported from the
slides tests."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
import better  # noqa: E402
import sweep  # noqa: E402
from better import call  # noqa: E402
from test_show_spec import SKILL, UNIT, demo_kind, fields, repository, shape, stamped  # noqa: E402

from better_ai import cli, resources, schema  # noqa: E402
from better_ai.show import canvas, commands, reading, spec  # noqa: E402


def unit_at(root: str, spec_text: str, log: str | None = None) -> Path:
    unit = Path(root, UNIT)
    unit.mkdir(parents=True, exist_ok=True)
    (unit / "spec.json").write_text(spec_text, encoding="utf-8")
    if log is not None:
        (unit / "conversation.jsonl").write_text(log, encoding="utf-8")
    return unit


def resolved(unit: Path):
    return commands.paths.resolve_unit(str(unit), cli.load(resources.build_info({"BETTER_AI_SKILL": SKILL})))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = repository(self.tmp.name)
        patcher = demo_kind()
        patcher.__enter__()
        self.addCleanup(patcher.__exit__, None, None, None)

    def better(self, *args, stdin=None):
        return call(SKILL, *args, stdin=stdin, cwd=self.cwd)


class NeverRaises(Base):
    """Whatever a unit holds, the commands answer with lines and an exit code, never a traceback or a bug line."""

    def test_a_lone_surrogate_anywhere_in_a_spec_is_a_spec_error(self):
        base = stamped()
        places = []
        pending = [(base, ())]
        while pending:
            item, path = pending.pop()
            pairs = item.items() if isinstance(item, dict) else enumerate(item) if isinstance(item, list) else ()
            for key, child in pairs:
                places.append((path, key, isinstance(child, str)))
                pending.append((child, (*path, key)))
        self.assertGreater(len(places), 30)
        for path, key, is_text in sweep.cases(places, key=lambda p: (p[1] if isinstance(p[1], str) else "n", p[2])):
            changed = json.loads(json.dumps(base))
            holder = changed
            for step in path:
                holder = holder[step]
            if is_text:
                holder[key] = holder[key] + "\ud800"
            elif isinstance(holder, dict):
                holder["\ud800"] = 1
            else:
                continue
            with self.subTest(place=(*path, key)):
                unit_at(self.cwd, json.dumps(changed))
                done = self.better("check", UNIT)
                self.assertEqual(done.returncode, 1, done.stderr[-300:])
                self.assertNotIn("bug in better.pyz", done.stderr)

    def test_a_deeply_nested_spec_or_log_is_an_answer_not_a_traceback(self):
        for depth in (300, 950, 5000):
            for nested in ("[" * depth + "]" * depth, '{"a":' * depth + "1" + "}" * depth):
                head = {"type": "canvas", "at": better.AFTER_CUTOFF, "by": "a", "format": 1, "title": "T", "x": "@@"}
                text = json.dumps(head).replace('"@@"', nested)
                log = '{"type":"note","id":"m-1","text":' + nested + "}\n"
                with self.subTest(depth=depth, shape=nested[:2]):
                    unit_at(self.cwd, text, log)
                    for args in (
                        ("check", UNIT),
                        ("render", UNIT),
                        ("render", UNIT, "--format", "text"),
                        ("pending", UNIT),
                    ):
                        done = self.better(*args)
                        self.assertNotIn("Traceback", done.stderr)
                        self.assertNotIn("bug in better.pyz", done.stderr, args)

    def test_a_deep_log_beside_a_valid_spec_is_read_not_raised(self):
        nested = "[" * 200000 + "]" * 200000  # past the depth any Python reads
        unit_at(self.cwd, json.dumps(stamped()), '{"type":"box","id":"b1","note":' + nested + "}\n")
        done = self.better("render", UNIT, "--format", "text")
        self.assertEqual(done.returncode, 0, done.stderr[-300:])

    def test_the_files_of_a_unit_that_are_not_what_they_should_be(self):
        for name, content in (("not json", "{"), ("binary", "\x00\xff"), ("empty", ""), ("a list", "[]")):
            with self.subTest(name):
                unit_at(self.cwd, content)
                for args in (("check", UNIT), ("render", UNIT), ("render", UNIT, "--format", "md")):
                    done = self.better(*args)
                    self.assertEqual(done.returncode, 1, (args, done.stdout, done.stderr))
                    self.assertNotIn("bug in better.pyz", done.stderr)

    def test_an_exception_of_our_own_code_is_a_bug_not_a_line_about_the_spec(self):
        unit_at(self.cwd, json.dumps(stamped()))
        with mock.patch.object(spec, "digest", side_effect=KeyError("boom")):
            for args in (("check", UNIT), ("render", UNIT, "--format", "text")):
                done = self.better(*args)
                self.assertEqual(done.returncode, cli.EXIT_BUG, (args, done.stdout, done.stderr))
                self.assertIn("bug in better.pyz show-better", done.stderr)
                self.assertNotIn("boom", done.stdout)


FILES = {
    "an array": "[]",
    "a number": "5",
    "null": "null",
    "components that is text": '{"type":"canvas","at":"2026-11-21T10:00:00Z","by":"a","format":1,"title":"t","components":"x"}',
    "a data value NaN": json.dumps(stamped(components=[], groups=[{"id": "g1", "title": "G"}], links=[])).replace(
        '"components": []',
        '"components": [{"id":"c1","group":"g1","kind":"demo","point":"p","source":"s","data":{"items":[{"label":"a","value":NaN}]}}]',
    ),
    "a data value Infinity": "",
}
FILES["a data value Infinity"] = FILES["a data value NaN"].replace("NaN", "Infinity")


class FilesThatAreNotSpecs(Base):
    """The command line answers 1 and never a traceback for a file that holds something other than a spec."""

    def test_check_never_prints_a_traceback_and_a_spec_that_is_not_one_exits_1(self):
        for name, content in FILES.items():
            with self.subTest(name):
                unit_at(self.cwd, content)
                done = self.better("check", UNIT)
                self.assertNotIn("Traceback", done.stderr, done.stderr[-300:])
                self.assertNotIn("bug in better.pyz", done.stderr)
                self.assertEqual(done.returncode, 1, (done.stdout, done.stderr))

    def test_the_file_check_and_the_unit_check_agree_on_a_spec_as_a_folder_entry(self):
        folder = unit_at(self.cwd, json.dumps(stamped()))
        docs = schema.docs_for("show")
        self.assertEqual(schema.check_paths([folder / "spec.json"], docs=docs), [])
        bad = stamped()
        del bad["components"][0]["data"]["items"][0]["value"]
        (folder / "spec.json").write_text(json.dumps(bad))
        errors = schema.check_paths([folder / "spec.json"], docs=docs)
        self.assertEqual([e.field for e in errors], ["components[0].data.items[0].value"])
        done = self.better("check", UNIT)
        self.assertIn("components[0].data.items[0].value: required", done.stdout)


class Nulls(Base):
    """An optional field set to null means the same as leaving it out; a null in a list stays."""

    NULLABLE = [
        ((), "question"),
        ((), "source"),
        ((), "lang"),
        ((), "document"),
        ((), "style"),
        (("components", 0), "highlight"),
        (("components", 0), "fills"),
        (("components", 0), "detail"),
    ]
    NOT_NULLABLE = [((), "title"), ((), "groups"), (("components", 0), "point"), (("components", 0), "kind")]

    def with_value(self, where, name, value):
        record = stamped()
        holder = record
        for step in where:
            holder = holder[step]
        holder[name] = value
        return record

    def test_an_optional_field_set_to_null_is_accepted_and_means_the_same_as_leaving_it_out(self):
        for where, name in self.NULLABLE:
            with self.subTest(f"{where} {name}"):
                nulled = self.with_value(where, name, None)
                self.assertEqual(shape(nulled), [], "the schema")
                bare = stamped()
                holder = bare
                for step in where:
                    holder = holder[step]
                holder.pop(name, None)
                self.assertEqual(spec.digest(spec.without_nulls(nulled)), spec.digest(bare))

    def test_a_null_means_the_same_to_the_text(self):
        for where, name in self.NULLABLE:
            with self.subTest(f"{where} {name}"):
                nulled = spec.without_nulls(self.with_value(where, name, None))
                bare = stamped()
                holder = bare
                for step in where:
                    holder = holder[step]
                holder.pop(name, None)
                self.assertEqual(reading.render_text(nulled), reading.render_text(bare))

    def test_a_required_field_set_to_null_is_refused(self):
        for where, name in self.NOT_NULLABLE:
            with self.subTest(f"{where} {name}"):
                self.assertTrue(shape(self.with_value(where, name, None)), "the schema accepted it")

    def test_a_null_in_a_list_is_kept_and_one_in_an_object_is_dropped(self):
        self.assertEqual(spec.without_nulls({"a": [None, {"b": None, "c": 1}], "d": None}), {"a": [None, {"c": 1}]})

    def test_a_spec_with_nulls_checks_and_renders_through_the_command(self):
        nulled = {**fields(), "document": None, "style": None, "question": None}
        done = self.better("create", UNIT, "--by", "t", stdin=json.dumps(nulled))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.better("check", UNIT).returncode, 0)
        self.assertEqual(self.better("render", UNIT, "--format", "text").returncode, 0)


class LiveData(Base):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict("os.environ", {"BETTER_AI_SKILL": SKILL})
        patcher.start()
        self.addCleanup(patcher.stop)

    def made(self):
        done = self.better("create", UNIT, "--by", "t", stdin=json.dumps(fields()))
        self.assertEqual(done.returncode, 0, done.stderr)
        return resolved(Path(self.cwd, UNIT))

    def test_a_spec_that_fails_its_checks_is_shown_as_its_errors_before_the_canvas(self):
        unit = self.made()
        path = Path(self.cwd, UNIT, "spec.json")
        head = json.loads(path.read_text())
        head["components"][0]["kind"] = "svg"
        path.write_text(json.dumps(head))
        with mock.patch.object(canvas, "page_data", side_effect=AssertionError("placed a bad spec")):
            data = commands.load(unit)
        self.assertEqual(list(data), ["errors"])
        self.assertIn("components[0].kind: kind 'svg' is retired", data["errors"][0])

    def test_a_valid_spec_is_placed_from_its_checked_spec_and_the_log(self):
        unit = self.made()
        Path(self.cwd, UNIT, "conversation.jsonl").write_text('{"type":"move","component":"c1","x":1,"y":2}\n')
        with mock.patch.object(canvas, "page_data", return_value={"title": "x", "errors": None}) as placed:
            data = commands.load(unit)
        self.assertEqual(data, {"title": "x", "errors": None})
        record, events = placed.call_args.args
        self.assertEqual(record["title"], "Costs rose.")
        self.assertEqual(events, [{"type": "move", "component": "c1", "x": 1, "y": 2}])


if __name__ == "__main__":
    unittest.main()

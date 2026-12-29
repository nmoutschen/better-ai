"""Tests for the canvas spec of show-better: the unit format (S1), the schema and its refusals (S2, S3), the retired
kinds (S4), the registry and the limits (S6, S26), the checks across a canvas (S5, S28, S19), the digest and the moves
and boxes in the log (S17, S20, S29), the text renderings (S22) and `create` and `set` (S37, S42).

Every test that needs a kind uses the throwaway kind in `tests/show_demo_kind.py`, put into the registry for the test:
the library's kinds are other tests'."""

import contextlib
import inspect
import json
import random
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import better  # noqa: E402
import show_demo_kind  # noqa: E402
from better import call  # noqa: E402

from better_ai import resources, schema  # noqa: E402
from better_ai.show import canvas, commands, docs, reading, registry, scene, spec  # noqa: E402
from better_ai.show.components import _common, _series  # noqa: E402

SKILL = "show-better"
UNIT = ".show/deck"
NOW = datetime.now(timezone.utc)
MATRIX = {"options": ["a"], "groups": [{"title": "g", "rows": [{"label": "r", "cells": [{"mark": "yes"}]}]}]}


def fields(**over):
    """A valid canvas: what `create` is given."""
    base = {
        "title": "Costs rose.",
        "subtitle": "What changed?",
        "lang": "en",
        "groups": [{"id": "g1", "title": "Cost"}, {"id": "g2", "title": "Time"}],
        "components": [
            {
                "id": "c1",
                "group": "g1",
                "kind": "demo",
                "point": "Cost doubled.",
                "source": "report p. 3",
                "data": {"items": [{"label": "2023", "value": 4}, {"label": "2024", "value": 8, "mark": "yes"}]},
            },
            {
                "id": "c2",
                "group": "g2",
                "kind": "demo",
                "point": "Time held.",
                "source": {"text": "the log", "section": "2"},
                "data": {"items": [{"label": "Q1", "value": 3, "note": "flat"}], "unit": "weeks"},
            },
        ],
        "links": [{"from": "c1", "to": "c2", "label": "drives"}],
    }
    base.update(over)
    return base


def stamped(**over):
    return {"type": "canvas", "at": "2026-11-28T10:00:00Z", "by": "tester", "format": 1, **fields(**over)}


def component(**over):
    return {**fields()["components"][0], **over}


@contextlib.contextmanager
def demo_kind():
    """The throwaway kind in the registry, and the spec schema the shared validator loads built with it."""
    real = schema.docs_for

    def docs_for(package=None):
        docs = dict(real(package))
        if (package or "show") == "show":
            docs["spec.schema.json"] = spec.build_schema(registry.KINDS)
        return docs

    with (
        mock.patch.dict(registry.KINDS, {"demo": show_demo_kind}, clear=True),
        mock.patch.object(schema, "docs_for", docs_for),
    ):
        yield


def refused(record, events=None):
    """The problems the hook finds in a stamped spec, as `field: message` lines."""
    with demo_kind():
        return [f"{f}: {m}" for f, m in spec.problems(record, events or [])]


def shape(record):
    """The problems of the schema and the hook together, as the shared validator reports them."""
    with demo_kind():
        docs = schema.docs_for("show")
        context = schema.Context(Path.cwd(), "spec.json", {})
        return [
            f"{p.field}: {p.message}" for p in schema.validate_instance(record, docs["spec.schema.json"], docs, context)
        ]


def over_a_limit(module, data):
    """What breaks a limit of a kind's data: the schema holds the lists and the characters, `limit_problems` the words."""
    return [
        *schema.validate_instance(data, module.SCHEMA, {}),
        *spec.limit_problems("data", data, registry.limits_of(module)),
    ]


def repository(root):
    subprocess.run(["git", "init", "-q", root], check=True)
    return root


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = repository(self.tmp.name)

    def better(self, *args, stdin=None):
        return call(SKILL, *args, stdin=stdin, cwd=self.cwd)

    def create(self, unit=UNIT, **over):
        done = self.better("create", unit, "--by", "tester", stdin=json.dumps(fields(**over)))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return Path(self.cwd, unit)

    def head(self, unit=UNIT):
        return json.loads(Path(self.cwd, unit, "spec.json").read_text())


class UnitFormat(Cli):
    """S1: a unit that is not a canvas of format 1 is refused first, by every verb."""

    LINE = (
        "show-better: .show/old: this unit holds slides from an earlier show-better, which this version cannot open. "
        "Make a canvas: create .show/<new slug> --by <name>"
    )
    VERBS = {
        "check": (["check", ".show/old"], None),
        "set": (["set", ".show/old", "canvas"], "{}"),
        "render": (["render", ".show/old"], None),
        "serve": (["serve", ".show/old", "--no-browser", "--once"], None),
        "wait": (["wait", ".show/old", "--timeout", "1"], None),
        "reply": (["reply", ".show/old", "--to", "m-1"], "words"),
        "status": (["status", ".show/old", "seen", "m-1"], None),
        "pending": (["pending", ".show/old"], None),
    }

    def old_unit(self, head):
        folder = Path(self.cwd, ".show", "old")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "spec.json").write_text(json.dumps(head))
        (folder / "conversation.jsonl").write_text("this is not a record\n")  # no log check comes first
        return folder

    def test_each_verb_refuses_a_slides_unit_and_a_unit_from_before_type_S1(self):
        heads = {
            "slides": {"type": "slides", "at": "2026-11-01T00:00:00Z", "by": "x", "title": "T", "panels": [{}]},
            "before type": {"title": "T", "panels": [{}]},
        }
        for label, head in heads.items():
            self.old_unit(head)
            for verb, (args, stdin) in self.VERBS.items():
                with self.subTest(unit=label, verb=verb):
                    done = self.better(*args, stdin=stdin)
                    self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                    self.assertIn(self.LINE, done.stderr)
                    self.assertIn("no format", done.stderr.split(self.LINE)[1])  # the format it found
                    self.assertNotIn("None", done.stderr)
                    self.assertIn("format 1", done.stderr)  # the format it reads

    def test_a_canvas_of_another_format_is_refused_naming_both_S1(self):
        self.old_unit({"type": "canvas", "format": 2, "at": "2026-11-01T00:00:00Z", "by": "x", "title": "T"})
        done = self.better("check", ".show/old")
        self.assertEqual(done.returncode, 1)
        self.assertIn(".show/old: this unit holds a canvas of format 2, which this version cannot open", done.stderr)
        self.assertIn("this version reads format 1", done.stderr)

    def test_a_canvas_with_no_format_says_so_and_never_none_S1(self):
        self.old_unit({"type": "canvas", "at": "2026-11-01T00:00:00Z", "by": "x", "title": "T"})
        done = self.better("check", ".show/old")
        self.assertIn("this unit holds a canvas with no format, which this version cannot open", done.stderr)
        self.assertIn("Found no format; this version reads format 1", done.stderr)
        self.old_unit({"title": "T"})
        done = self.better("check", ".show/old")
        self.assertIn("Found no type, no format;", done.stderr)
        self.assertNotIn("None", done.stderr)

    def test_a_canvas_of_format_1_is_not_refused_S1(self):
        with demo_kind():
            self.create()
            done = self.better("check", UNIT)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class Schema(unittest.TestCase):
    def test_the_file_is_the_one_the_registry_generates_S3(self):
        shipped = (ROOT / "src" / "better_ai" / "show" / "schemas" / "spec.schema.json").read_text()
        self.assertEqual(shipped, spec.schema_text(registry.KINDS))

    def test_with_no_kind_the_generator_still_works_S3(self):
        built = spec.build_schema({})
        self.assertEqual(built["$id"], "spec.schema.json")
        self.assertEqual(spec.schema_text({}), spec.schema_text({}))

    def test_the_generated_schema_is_a_schema_the_validator_loads(self):
        with demo_kind():
            docs = schema.docs_for("show")
        schema._audit(docs["spec.schema.json"], "spec.schema.json")

    def test_a_kind_is_selected_by_if_then_never_oneOf_S3(self):
        text = spec.schema_text({"demo": show_demo_kind})
        self.assertNotIn("oneOf", text)
        branches = json.loads(text)["$defs"]["component"]["allOf"]
        self.assertEqual([b["if"]["properties"]["kind"]["const"] for b in branches], ["demo"])

    def test_a_valid_canvas_has_no_problem(self):
        self.assertEqual(shape(stamped()), [])

    def test_the_refusal_of_a_value_names_its_field_and_the_allowed_words_S3(self):
        record = stamped()
        record["components"][0]["data"]["items"][1]["mark"] = "maybe"
        found = shape(record)
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].startswith('components[0].data.items[1].mark: must be one of "yes", "partly"'), found)
        self.assertIn('"unknown"', found[0])

    def test_a_kind_chosen_by_name_checks_only_its_own_data_S3(self):
        record = stamped()
        record["components"][1]["data"] = {"items": [{"label": "Q1", "value": -1}]}
        found = shape(record)
        self.assertEqual(len(found), 1, found)
        self.assertIn("components[1].data.items[0].value: must be at least 0", found[0])

    def test_a_kind_schema_may_refer_to_its_own_defs_and_to_itself(self):
        record = stamped()
        record["components"][0]["data"]["next"] = {"items": [{"label": "z", "value": "many"}]}
        found = shape(record)
        self.assertEqual(len(found), 1, found)
        self.assertIn("components[0].data.next.items[0].value: expected number, got string", found[0])

    def test_a_misspelled_kind_names_the_closest_one_S3(self):
        record = stamped()
        record["components"][0]["kind"] = "demos"
        self.assertEqual(
            refused(record), ["components[0].kind: unknown kind 'demos'; did you mean 'demo'? the kinds are demo"]
        )

    def test_a_kind_that_is_far_from_all_lists_them_S3(self):
        record = stamped()
        record["components"][0]["kind"] = "rocket"
        self.assertEqual(refused(record), ["components[0].kind: unknown kind 'rocket'; the kinds are demo"])

    def test_a_link_to_a_missing_component_lists_the_ids_S3_S28(self):
        record = stamped(links=[{"from": "c1", "to": "x", "label": "l"}, {"from": "c9", "to": "c2", "label": "l"}])
        self.assertEqual(
            refused(record),
            [
                "links[0].to: no component 'x'; components: c1, c2",
                "links[1].from: no component 'c9'; did you mean 'c1'? components: c1, c2",
            ],
        )

    def test_a_link_has_a_label_S27(self):
        record = stamped(links=[{"from": "c1", "to": "c2"}])
        self.assertEqual(shape(record), ["links[0].label: required"])


class NoDrawingInTheSpec(unittest.TestCase):
    """S2: a component holds data, no markup, no position and no size."""

    def test_a_field_named_svg_is_refused_naming_it_S2(self):
        record = stamped()
        record["components"][0]["svg"] = "<svg></svg>"
        found = shape(record)
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].startswith("components[0].svg: markup"), found)

    def test_svg_markup_inside_a_string_is_refused_naming_the_field_S2(self):
        for markup in ("<svg></svg>", "<path d=1>"):
            record = stamped()
            record["components"][0]["data"]["items"][0]["label"] = markup
            with self.subTest(markup):
                found = refused(record)
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith("components[0].data.items[0].label: markup"), found)
                self.assertIn("the code draws", found[0])

    def test_markup_in_the_point_is_refused_too_S2(self):
        record = stamped()
        record["components"][1]["point"] = "A <svg></svg> point."
        self.assertTrue(refused(record)[0].startswith("components[1].point: markup"))

    def test_a_width_on_a_component_and_on_its_data_is_refused_naming_the_field_S2(self):
        record = stamped()
        record["components"][0]["data"]["items"][0]["width"] = 40
        found = shape(record)
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].startswith("components[0].data.items[0].width: not allowed"), found)
        record = stamped()
        record["components"][1]["w"] = 300
        found = shape(record)
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].startswith("components[1].w: not allowed"), found)

    def test_x_and_y_that_the_schema_defines_as_data_are_allowed_S2(self):
        record = stamped()
        record["components"][0]["data"]["points"] = [{"x": 1, "y": 2.5}, {"x": 3, "y": 4}]
        self.assertEqual(shape(record), [])


class RetiredKinds(unittest.TestCase):
    """S4: what is gone is refused with what replaces it."""

    def test_every_retired_kind_and_field_has_an_entry_S4(self):
        wanted = {"svg", "text", "numbers", "dots", "map", "fork", "groups", "pairs", "effects"}
        wanted |= {"template", "overview", "focus", "panels", "question"}
        self.assertEqual(set(registry.RETIRED), wanted)

    def test_every_entry_names_a_live_kind_a_live_field_or_the_sentence_advice_S4(self):
        live_fields = {"kind", "groups", "components", "highlight", "subtitle"}
        for name, advice in registry.RETIRED.items():
            replaced = registry.REPLACED_BY[name]
            with self.subTest(name):
                if not replaced:
                    self.assertEqual(advice, registry.SENTENCE)
                for word in replaced:
                    self.assertTrue(word in spec.EXPECTED_KINDS or word in live_fields, word)
                    self.assertIn(word, advice)

    def test_the_two_kinds_without_a_replacement_say_to_write_a_sentence_S4(self):
        self.assertEqual(
            registry.SENTENCE, "write it as a sentence in the conversation, or use the kind that shows the relation"
        )
        for name in ("svg", "text"):
            self.assertEqual(registry.REPLACED_BY[name], ())

    def test_the_replacements_the_design_names_S4(self):
        by = registry.REPLACED_BY
        self.assertEqual(by["numbers"], ("figure",))
        self.assertEqual(by["dots"], ("distribution",))
        self.assertEqual(by["map"], ("structure",))
        self.assertEqual(by["fork"], ("decision",))
        self.assertEqual(by["groups"], ("tree", "sets"))
        self.assertEqual(by["pairs"], ("matrix", "dotplot"))
        self.assertEqual(by["effects"], ("matrix", "dotplot"))

    def test_a_spec_with_a_retired_kind_is_refused_with_its_replacement_S4(self):
        for name, advice in registry.RETIRED.items():
            if name in registry.RETIRED_FIELDS:
                continue
            record = stamped()
            record["components"][0]["kind"] = name
            with self.subTest(name):
                self.assertEqual(refused(record), [f"components[0].kind: kind {name!r} is retired; {advice}"])

    def test_a_question_is_refused_its_line_is_the_subtitle_now_S4(self):
        record = stamped()
        record["question"] = "What changed?"
        self.assertEqual(refused(record), [f"question: 'question' is retired; {registry.RETIRED['question']}"])
        self.assertIn("subtitle", registry.RETIRED["question"])

    def test_a_spec_with_a_retired_field_is_refused_with_its_replacement_S4(self):
        for name in ("template", "overview", "focus"):
            record = stamped()
            record["components"][1][name] = True
            with self.subTest(name):
                self.assertEqual(
                    refused(record), [f"components[1].{name}: {name!r} is retired; {registry.RETIRED[name]}"]
                )
        record = stamped()
        record["panels"] = [{}]
        self.assertEqual(refused(record), [f"panels: 'panels' is retired; {registry.RETIRED['panels']}"])


class Components(unittest.TestCase):
    def test_a_component_without_a_source_is_refused_naming_it_S5(self):
        record = stamped()
        del record["components"][1]["source"]
        self.assertEqual(shape(record), ["components[1].source: required"])

    def test_duplicate_ids_a_group_nobody_uses_and_a_missing_group_are_refused_S28(self):
        record = stamped()
        record["components"][1]["id"] = "c1"
        record["components"][1]["group"] = "g9"
        record["groups"].append({"id": "g3", "title": "Unused"})
        record["links"] = []
        self.assertEqual(
            refused(record),
            [
                "components[1].id: duplicate 'c1'; components: c1",
                "components[1].group: no group 'g9'; did you mean 'g1'? groups: g1, g2, g3",
                "groups[1]: no component uses group 'g2'; groups: g1, g2, g3",
                "groups[2]: no component uses group 'g3'; groups: g1, g2, g3",
            ],
        )

    def test_a_group_nobody_uses_is_refused_even_with_no_component_S28(self):
        record = stamped(components=[], links=[])
        self.assertEqual(
            refused(record),
            [
                "groups[0]: no component uses group 'g1'; groups: g1, g2",
                "groups[1]: no component uses group 'g2'; groups: g1, g2",
            ],
        )

    def test_a_misspelled_field_names_the_closest_one_S3(self):
        record = stamped()
        record["components"][0]["pont"] = record["components"][0].pop("point")
        record["titel"] = "x"
        found = refused(record)
        self.assertEqual(len(found), 2, found)
        self.assertTrue(found[0].startswith("titel: not allowed (the schema does not list it); did you mean 'title'?"))
        self.assertTrue(
            found[1].startswith("components[0].pont: not allowed (the schema does not list it); did you mean 'point'?")
        )
        record = stamped()
        record["zzzzzz"] = 1
        self.assertIn("; the fields are type, at, by, format, title", refused(record)[0])

    def test_a_group_listed_twice_is_refused_S28(self):
        record = stamped()
        record["groups"].append({"id": "g1", "title": "Again"})
        self.assertEqual(refused(record), ["groups[2].id: duplicate 'g1'; groups: g1, g2"])

    def test_the_kind_s_own_check_refuses_what_the_schema_cannot_say_S3(self):
        record = stamped()
        record["components"][0]["data"]["items"][1]["label"] = "2023"
        self.assertEqual(
            refused(record),
            ["components[0].data.items[1].label: duplicate label '2023' (items[0]); labels must differ"],
        )

    def test_a_component_whose_drawing_collides_is_refused_D11(self):
        def crowded(data, frame, point):
            from better_ai.show import scene as sc

            out = sc.Scene(sc.Box(0, 0, 400, 300))
            out.add(sc.Text(20, 40, "Pinch zoom", 16))
            out.add(sc.Text(24, 42, "Minimap", 16))
            return out

        kind = SimpleNamespace(
            KIND="demo",
            check=lambda data, where: [],
            SCHEMA={"type": "object"},
            LIMITS={},
            SIZE=(400, 300),
            scene=crowded,
        )
        with mock.patch.dict(registry.KINDS, {"demo": kind}):
            lines = [f"{f}: {m}" for f, m in spec.problems(stamped(), [])]
        self.assertEqual(len(lines), 2)
        self.assertTrue(
            lines[0].startswith("components[0].data: cannot be drawn without a collision: text 'Pinch zoom'")
        )
        self.assertIn("fewer items, or shorter labels and notes", lines[0])

    def test_a_clean_drawing_adds_nothing_D11(self):
        self.assertEqual(refused(stamped()), [])

    def test_a_kind_check_that_gives_two_values_and_one_that_gives_none_both_work(self):
        short = SimpleNamespace(
            KIND="demo", check=lambda data, where: [("items[0]", "bad")], SCHEMA={"type": "object"}, LIMITS={}
        )
        with mock.patch.dict(registry.KINDS, {"demo": short}):
            self.assertEqual(
                [f"{f}: {m}" for f, m in spec.problems(stamped(), [])],
                ["components[0].data.items[0]: bad", "components[1].data.items[0]: bad"],
            )


class Terms(unittest.TestCase):
    """A62: a canvas about commands or SVG shows its own terms; only real markup is refused."""

    def problems_of(self, text):
        record = stamped()
        record["components"][0]["data"]["items"][0]["label"] = text
        with mock.patch.dict(show_demo_kind.SCHEMA["$defs"]["item"]["properties"]["label"], {"maxLength": 80}):
            return [line for line in refused(record) if "markup" in line]

    def test_a_tag_name_or_a_placeholder_is_text_A62(self):
        for text in ("<svg>", "<path>", "render <path>", "<path to file>", "a < b and c > d", "the <svg> element"):
            with self.subTest(text):
                self.assertEqual(self.problems_of(text), [])

    def test_an_element_is_still_refused_A62(self):
        for text in (
            '<svg viewBox="0 0 1 1"><rect/></svg>',
            '<path d="M0 0"/>',
            "<svg/>",
            "<path d=1>",
            "x </svg>",
            "<SVG></SVG>",
        ):
            with self.subTest(text):
                self.assertEqual(len(self.problems_of(text)), 1)

    def test_a_bare_tag_name_is_escaped_in_every_output_A62(self):
        record = stamped()
        record["components"][0]["point"] = record["links"][0]["label"] = "About <svg>"
        record["components"][0]["data"]["items"][0]["label"] = "<svg>"
        record["groups"][0]["title"] = "<svg>"
        with demo_kind():
            data = canvas.page_data(record, [])
            exported = canvas.standalone(record, [])
            markdown = reading.render_text(record, 72, False, True)
            spoken = reading.render_screen_reader(record, 72)
        drawn = data["components"][0]["svg"]
        self.assertIn("&lt;svg&gt;", drawn)
        self.assertNotIn("<svg>", drawn)
        self.assertNotIn("<svg>", exported)
        self.assertNotIn("<svg>", markdown)
        self.assertIn("About &lt;svg>", markdown)
        self.assertIn("- &lt;svg>: 4", markdown)
        self.assertIn("About <svg>", spoken)  # plain text: nothing reads it as markup


class Fields(unittest.TestCase):
    def test_detail_and_document_sections_are_refused_by_name_A50(self):
        record = stamped(document={"title": "d", "sections": [{"id": 1, "label": "l"}]})
        record["components"][0]["detail"] = {"text": "lost"}
        found = "\n".join(shape(record))
        self.assertIn("document.sections", found)
        record.pop("document")
        self.assertIn("components[0].detail: not allowed", "\n".join(shape(record)))

    def test_an_optional_field_outside_data_may_be_null_as_the_format_says_A51(self):
        record = stamped(links=None, document=None, source=None, lang=None)
        self.assertEqual(shape(record), [])
        text = (ROOT / "skills/show-better/formats/spec.md").read_text(encoding="utf-8")
        self.assertIn(
            "A field outside `data` that is optional may be `null`, which means the same as leaving it out. "
            "INSIDE `data`, LEAVE an optional field out: `null` is refused there, except as the `value` of a `bars` item",
            text,
        )


class Limits(unittest.TestCase):
    """S26: the limits of the table, enforced for every kind."""

    def test_the_defaults_are_the_ones_the_requirement_names_S26(self):
        self.assertEqual(registry.LIMITS, {"items": 30, "label": 40, "point": 120, "note": 12, "link_label": 60})
        self.assertEqual(registry.limits_of(SimpleNamespace(LIMITS={"rows": 60, "options": 12}))["rows"], 60)
        self.assertEqual(registry.limits_of(SimpleNamespace(LIMITS={}))["items"], 30)

    def test_every_kind_has_an_entry_in_the_limits_table_S26(self):
        for name, module in registry.KINDS.items():
            with self.subTest(name):
                self.assertIsInstance(module.LIMITS, dict)
        self.assertIsInstance(show_demo_kind.LIMITS, dict)

    def test_a_sample_stays_within_the_limits_S26(self):
        for module in [show_demo_kind, *registry.KINDS.values()]:
            for seed in range(30):
                data = module.sample(random.Random(seed))
                self.assertEqual(over_a_limit(module, data), [], (module.KIND, seed))

    def test_a_sample_over_a_list_or_a_character_limit_is_caught_S26(self):
        for name, key in (("concept", "concepts"), ("sets", "items")):
            module = registry.KINDS[name]
            data = module.sample(random.Random(0))
            self.assertEqual(over_a_limit(module, data), [])
            more = {**data, key: data[key] * (module.LIMITS[key] + 1)}
            self.assertEqual([p.field for p in over_a_limit(module, more)], [key])
            long = {**data, key: [{**data[key][0], "label": "x" * (module.LIMITS["label"] + 1)}, *data[key][1:]]}
            self.assertEqual([p.field for p in over_a_limit(module, long)], [f"{key}[0].label"])

    def test_too_many_items_a_long_label_and_a_long_point_are_refused_by_the_schema_S26(self):
        record = stamped()
        record["components"][0]["data"]["items"] = [{"label": f"i{n}", "value": n} for n in range(6)]
        record["components"][1]["data"]["items"][0]["label"] = "x" * 13
        record["components"][1]["point"] = "p" * 121
        fields = [line.split(":")[0] for line in shape(record)]
        self.assertEqual(
            sorted(fields),
            ["components[0].data.items", "components[1].data.items[0].label", "components[1].point"],
            shape(record),
        )

    def test_a_long_note_is_refused_once_with_its_words_S26(self):
        record = stamped()
        record["components"][1]["data"]["items"][0]["note"] = "one two three four five"
        self.assertEqual(shape(record), ["components[1].data.items[0].note: 5 words; at most 4"])

    def test_the_limit_itself_is_allowed_S26(self):
        record = stamped()
        record["components"][0]["data"]["items"] = [{"label": f"{n}".rjust(12, "x"), "value": n} for n in range(5)]
        record["components"][0]["data"]["items"][0]["note"] = "one two three four"
        record["components"][1]["point"] = "p" * 120
        self.assertEqual(shape(record), [])

    def test_limits_come_from_the_schema_and_only_words_are_counted_elsewhere_A107(self):
        data = {"items": [{"label": "x" * 13, "note": "one two three four five"}] * 6}
        self.assertEqual(
            spec.limit_problems("data", data, registry.limits_of(show_demo_kind))[0],
            ("data.items[0].note", "5 words", "at most 4"),
        )
        self.assertEqual(len(spec.limit_problems("data", data, registry.limits_of(show_demo_kind))), 6)
        for name, module in registry.KINDS.items():
            stack = [module.SCHEMA]
            while stack:
                node = stack.pop()
                if isinstance(node, dict):
                    if node.get("type") == "array":
                        self.assertIn("maxItems", node, name)
                    stack += node.values()
                elif isinstance(node, list):
                    stack += node
        matrix = registry.KINDS["matrix"]
        note = {"mark": "yes", "note": "one two three four five six seven eight nine"}
        long = {**MATRIX, "groups": [{"title": "g", "rows": [{"label": "r", "cells": [note]}]}]}
        self.assertEqual(matrix.check(long), [], "the words are counted in limit_problems alone")
        self.assertIn(
            "note`: why, in a few words, shown under the mark; text, at most 8 words and 80 characters",
            "\n".join(docs.field_lines(matrix.SCHEMA, registry.limits_of(matrix), matrix.MEANINGS)),
        )

    def test_one_function_gives_the_source_to_every_output_A108(self):
        source = {"text": "report", "section": 0, "quote": "so it goes"}
        document = {"title": "d", "address": "https://example.org/doc#top"}
        parts = spec.source_parts(source, document)
        self.assertEqual(
            parts,
            {"text": "report", "section": "0", "quote": "so it goes", "url": "https://example.org/doc#0"},
        )
        self.assertEqual(
            spec.source_text(source, document), 'report, section 0: "so it goes" <https://example.org/doc#0>'
        )
        record = stamped(document=document)
        record["components"][0]["source"] = source
        with demo_kind():
            self.assertEqual(canvas.page_data(record, [])["components"][0]["source"], parts)

    def test_the_unused_names_and_limits_are_gone_A111(self):
        self.assertFalse(hasattr(canvas, "SIDES"))
        self.assertFalse(hasattr(_series, "SANS_SIZE"))
        self.assertEqual(list(inspect.signature(_series._move).parameters), ["s", "dx", "dy"])
        self.assertEqual(list(inspect.signature(_common._around).parameters), ["cx", "cy", "r", "size"])
        for name in ("adjacency", "decision", "figure", "matrix", "structure", "timeline", "tree"):
            self.assertNotIn("items", registry.KINDS[name].LIMITS, name)

    def test_a_number_that_is_not_finite_is_refused_naming_the_field_S26(self):
        record = stamped()
        record["components"][0]["data"]["items"][0]["value"] = float("nan")
        record["components"][1]["data"]["items"][0]["value"] = float("inf")
        self.assertEqual(
            refused(record),
            [
                "components[0].data.items[0].value: nan is not a finite number; use a number",
                "components[1].data.items[0].value: inf is not a finite number; use a number",
            ],
        )

    def test_a_negative_count_is_refused_with_its_limit_S26(self):
        record = stamped()
        record["components"][0]["data"]["items"][0]["value"] = -3
        self.assertEqual(shape(record), ['components[0].data.items[0].value: must be at least 0 (when kind is "demo")'])


class Registry(unittest.TestCase):
    def test_the_registry_holds_the_modules_of_components_S6(self):
        for name, module in registry.KINDS.items():
            with self.subTest(name):
                self.assertEqual(module.KIND, name)
                for function in ("check", "scene", "text", "sample"):
                    self.assertTrue(callable(getattr(module, function)), function)
                for attribute in ("TASK", "NAME", "SIZE", "LIMITS", "SCHEMA"):
                    self.assertTrue(hasattr(module, attribute), attribute)

    def test_the_library_lists_the_23_kinds_S6(self):
        self.assertEqual(len(registry.KINDS), 23)
        self.assertEqual(len(spec.EXPECTED_KINDS), 23)

    def test_text_without_spaces_is_measured_and_wrapped_S46(self):
        name = "支払い方法が有効化されていません確認"
        self.assertEqual(scene.text_width(name, 10), 10 * len(name))
        self.assertEqual(scene.text_width("e\u0301", 10), scene.text_width("e", 10))
        lines = _common.wrap(name, 10, 65)
        self.assertEqual("".join(lines), name)  # no hyphen: this script has none
        self.assertTrue(all(scene.text_width(line, 10) <= 65 for line in lines), lines)
        self.assertEqual(_common.wrap("internationalisation", 10, 65)[0][-1], "-")
        part = (10, 400, "sans", 12, 0, 0)
        self.assertEqual(canvas._lines(name, 65, part), 3)
        self.assertEqual(canvas._lines("a " + name, 65, part), 4)
        self.assertEqual(canvas._lines("one two", 1000, part), 1)

    def test_a_section_that_names_a_tag_keeps_its_link_in_markdown_S108(self):
        source = {"section": "The <svg> element"}
        component = {"id": "c1", "group": "g1", "kind": "none", "point": "A point", "source": source}
        canvas = {"title": "T", "document": {"address": "https://e.org/d"}, "groups": [{"id": "g1", "title": "G"}]}
        with mock.patch.object(reading, "text_of", return_value=[]):
            shown = reading.render_text({**canvas, "components": [component]}, markdown=True)
        self.assertIn("The &lt;svg> element", shown)
        self.assertIn("<https://e.org/d#the-svg-element>", shown)

    def test_a_kinds_module_holds_its_order_and_field_meanings_A88(self):
        orders = [module.ORDER for module in registry.KINDS.values()]
        self.assertEqual(len(set(orders)), len(orders))
        for name, module in registry.KINDS.items():
            with self.subTest(name):
                self.assertEqual(sorted(module.MEANINGS), sorted(docs.field_paths(module)))
        for required in ("ORDER", "MEANINGS", "highlights(data)", "spoken(data)", "unnamed(", "test_show_spec"):
            self.assertIn(required, registry.__doc__)

    def test_no_retired_name_is_a_live_kind_S4(self):
        self.assertFalse(set(registry.RETIRED) & set(spec.EXPECTED_KINDS))

    def test_an_empty_components_folder_gives_an_empty_registry(self):
        self.assertIsInstance(registry.KINDS, dict)


class LogEvents(unittest.TestCase):
    """S17, S19, S20, S29: the moves and the boxes the user left in the log."""

    def box(self, ident, note="here", **over):
        return {"type": "box", "id": ident, "x": 1, "y": 2, "w": 300, "h": 200, "note": note, "by": "user", **over}

    def move(self, component, x=10, y=20):
        return {"type": "move", "component": component, "x": x, "y": y, "by": "user"}

    def test_live_boxes_are_the_latest_box_not_deleted(self):
        events = [
            self.box("b1", "one"),
            self.box("b2", "two"),
            self.box("b1", "one again"),
            {"type": "delete", "to": "b2", "by": "user"},
            "junk",
        ]
        self.assertEqual({k: v["note"] for k, v in spec.live_boxes(events).items()}, {"b1": "one again"})

    def test_a_malformed_box_change_is_ignored_and_never_raises(self):
        good = {"x": 5, "y": 6, "w": 700, "h": 500}
        bad = [
            {"type": "box_change", "to": ["b1"], **good},
            {"type": "box_change", "to": {"id": "b1"}, **good},
            {"type": "box_change", "to": None, **good},
            {"type": "box_change", "to": "b1", **{**good, "x": "10"}},
            {"type": "box_change", "to": "b1", **{**good, "w": True}},
            {"type": "box_change", "to": "b1", **{**good, "h": float("nan")}},
            {"type": "box_change", "to": "b1", "x": 5, "y": 6, "w": 700},
        ]
        live = spec.live_boxes([self.box("b1"), *bad])
        self.assertEqual({k: live["b1"][k] for k in ("x", "y", "w", "h")}, {"x": 1, "y": 2, "w": 300, "h": 200})

    def test_live_boxes_take_the_latest_box_change_of_each_box_D24(self):
        def change(to, x, y, w, h):
            return {"type": "box_change", "to": to, "x": x, "y": y, "w": w, "h": h, "by": "user"}

        events = [
            self.box("b1", "one"),
            self.box("b2", "two"),
            change("b1", 100, 120, 900, 800),
            change("b1", 140, 160, 1000, 840),
            change("b9", 1, 1, 1, 1),  # no such box: nothing
            self.box("b3", "three"),
            {"type": "delete", "to": "b3", "by": "user"},
            change("b3", 5, 5, 500, 500),  # a deleted box stays deleted
        ]
        live = spec.live_boxes(events)
        self.assertEqual(set(live), {"b1", "b2"})
        self.assertEqual(
            {k: live["b1"][k] for k in ("x", "y", "w", "h", "note")},
            {"x": 140, "y": 160, "w": 1000, "h": 840, "note": "one"},
        )
        self.assertEqual((live["b2"]["x"], live["b2"]["w"]), (1, 300))
        self.assertEqual(events[0]["x"], 1, "the log's own lines are not changed")

    def test_the_latest_move_of_a_component_wins(self):
        events = [self.move("c1", 1, 2), self.move("c2"), self.move("c1", 5, 6)]
        self.assertEqual(spec.latest_moves(events), {"c1": (5, 6), "c2": (10, 20)})

    def test_a_move_for_a_component_the_spec_no_longer_holds_is_named_once_S17(self):
        events = [self.move("c7"), self.move("c7", 3, 4), self.move("c1")]
        with demo_kind():
            lines = spec.digest(stamped(), events)
        self.assertEqual(lines.count("move for 'c7' matches no component; ignored"), 1)
        self.assertFalse([line for line in lines if "'c1' matches" in line])

    def test_a_move_for_a_missing_component_is_no_error_S17(self):
        self.assertEqual(refused(stamped(), [self.move("c7")]), [])

    def test_a_live_box_nobody_fills_is_listed_with_its_note_S20(self):
        events = [self.box("b3", "show cost against time here"), self.box("b4", "gone"), {"type": "delete", "to": "b4"}]
        with demo_kind():
            lines = spec.digest(stamped(), events)
        self.assertIn('box b3 "show cost against time here": empty', lines)
        self.assertFalse([line for line in lines if "b4" in line])

    def test_a_box_a_component_fills_is_not_listed_S20(self):
        record = stamped()
        record["components"][0]["fills"] = "b3"
        with demo_kind():
            lines = spec.digest(record, [self.box("b3", "here")])
        self.assertFalse([line for line in lines if line.startswith("box ")])

    def test_fills_that_names_no_live_box_lists_the_live_boxes_S19(self):
        record = stamped()
        record["components"][0]["fills"] = "b9"
        record["components"][1]["fills"] = "b4"
        events = [self.box("b3"), self.box("b4"), {"type": "delete", "to": "b4"}]
        self.assertEqual(
            refused(record, events),
            ["components[0].fills: no box 'b9'; live boxes: b3"],  # b4 was deleted: c2 takes its computed place (S31)
        )

    def test_fills_with_no_box_at_all_says_so_S19(self):
        record = stamped()
        record["components"][0]["fills"] = "b1"
        self.assertEqual(refused(record), ["components[0].fills: no box 'b1'; live boxes: none"])

    def test_two_components_filling_one_box_are_refused_S19(self):
        record = stamped()
        record["components"][0]["fills"] = "b3"
        record["components"][1]["fills"] = "b3"
        self.assertEqual(
            refused(record, [self.box("b3"), self.box("b5")]),
            [
                # a 300-wide box is narrower than the demo drawing and its cell: refused, never shrunk (D8, D21)
                "components[0].data: needs at least 342 units wide; box 'b3' is narrower; a larger box, or less data",
                "components[1].data: needs at least 342 units wide; box 'b3' is narrower; a larger box, or less data",
                "components[1].fills: box 'b3' is filled by 'c1' already; live boxes: b3, b5",
            ],
        )


class Digest(unittest.TestCase):
    def test_the_digest_lists_per_component_its_point_values_and_source_S29(self):
        with demo_kind():
            lines = spec.digest(stamped(), [])
        self.assertEqual(
            lines,
            [
                "TITLE: Costs rose.",
                "SUBTITLE: What changed?",
                "",
                "GROUP g1: Cost",
                "  c1 [demo] Cost doubled.",
                "    2023: 4",
                "    2024: 8 (yes)",
                "    source: report p. 3",
                "",
                "GROUP g2: Time",
                "  c2 [demo] Time held.",
                "    Q1: 3 weeks",
                "    source: the log, section 2",
                "",
                "LINK: Cost doubled. → Time held.: drives",
            ],
        )

    def test_the_moves_and_boxes_come_after_the_components_S29(self):
        events = [
            {"type": "move", "component": "c7", "x": 1, "y": 1},
            {"type": "box", "id": "b3", "x": 1, "y": 1, "w": 5, "h": 5, "note": "a chart here"},
        ]
        with demo_kind():
            lines = spec.digest(stamped(), events)
        self.assertEqual(
            lines[-3:], ["", "move for 'c7' matches no component; ignored", 'box b3 "a chart here": empty']
        )

    def test_check_prints_the_digest_and_an_error_prints_no_digest_S29(self):
        with tempfile.TemporaryDirectory() as tmp, demo_kind():
            repository(tmp)
            self.assertEqual(
                call(SKILL, "create", UNIT, "--by", "t", stdin=json.dumps(fields()), cwd=tmp).returncode, 0
            )
            done = call(SKILL, "check", UNIT, cwd=tmp)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("  c1 [demo] Cost doubled.\n    2023: 4\n", done.stdout)
            path = Path(tmp, UNIT, "spec.json")
            head = json.loads(path.read_text())
            head["links"][0]["to"] = "zz"
            path.write_text(json.dumps(head))
            done = call(SKILL, "check", UNIT, cwd=tmp)
            self.assertEqual(done.returncode, 1)
            self.assertIn("spec.json:1: links[0].to: no component 'zz'; components: c1, c2", done.stdout)
            self.assertNotIn("TITLE:", done.stdout)


class CreateAndSet(Cli):
    def test_create_writes_type_canvas_and_format_1_S42(self):
        with demo_kind():
            self.create()
        head = self.head()
        self.assertEqual((head["type"], head["format"], head["by"]), ("canvas", 1, "tester"))
        self.assertEqual(list(head)[:4], ["type", "at", "by", "format"])
        self.assertRegex(head["at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_create_with_format_1_given_is_the_same_and_another_format_is_refused_S42(self):
        with demo_kind():
            done = self.better("create", UNIT, "--by", "t", stdin=json.dumps({**fields(), "format": 1}))
            self.assertEqual(done.returncode, 0, done.stderr)
            done = self.better("create", ".show/two", "--by", "t", stdin=json.dumps({**fields(), "format": 2}))
        self.assertEqual(done.returncode, 1)
        self.assertIn("format: must be 1", done.stdout + done.stderr)
        self.assertFalse(Path(self.cwd, ".show", "two", "spec.json").exists())

    def test_create_with_an_invalid_spec_leaves_no_spec_S37(self):
        bad = fields(links=[{"from": "c1", "to": "nowhere", "label": "l"}])
        with demo_kind():
            done = self.better("create", UNIT, "--by", "t", stdin=json.dumps(bad))
        self.assertEqual(done.returncode, 1)
        self.assertIn("links[0].to: no component 'nowhere'; components: c1, c2", done.stderr + done.stdout)
        self.assertFalse(Path(self.cwd, UNIT, "spec.json").exists())

    def test_set_with_an_invalid_field_leaves_the_spec_as_it_was_S37(self):
        with demo_kind():
            self.create()
            before = Path(self.cwd, UNIT, "spec.json").read_text()
            bad = [{**component(), "kind": "svg"}]
            done = self.better("set", UNIT, "canvas", stdin=json.dumps({"components": bad}))
        self.assertEqual(done.returncode, 1)
        self.assertIn("components[0].kind: kind 'svg' is retired; write it as a sentence", done.stderr + done.stdout)
        self.assertEqual(Path(self.cwd, UNIT, "spec.json").read_text(), before)

    def test_set_cannot_unset_or_change_the_format_S42(self):
        with demo_kind():
            self.create()
            for args, stdin in (
                (["--unset", "format"], ""),
                ([], json.dumps({"format": 2})),
                (["--unset", "format"], json.dumps({"title": "New."})),
            ):
                done = self.better("set", UNIT, "canvas", *args, stdin=stdin)
                self.assertEqual(done.returncode, 1, args)
                self.assertIn("format is stamped by create", done.stderr)
            self.assertEqual(self.head()["format"], 1)
            self.assertEqual(self.better("check", UNIT).returncode, 0)
            self.assertEqual(self.better("set", UNIT, "canvas", stdin=json.dumps({"format": 1})).returncode, 0)

    def test_set_replaces_a_whole_field_and_keeps_format_S37(self):
        with demo_kind():
            self.create()
            only = [component(id="c9", point="One alone.")]
            done = self.better(
                "set",
                UNIT,
                "canvas",
                stdin=json.dumps({"components": only, "groups": [{"id": "g1", "title": "G"}], "links": []}),
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        head = self.head()
        self.assertEqual([c["id"] for c in head["components"]], ["c9"])
        self.assertEqual((head["type"], head["format"], head["title"]), ("canvas", 1, "Costs rose."))

    def test_a_canvas_with_no_component_is_valid_the_agent_is_preparing_it_S37(self):
        done = self.better(
            "create", UNIT, "--by", "t", stdin=json.dumps({"title": "Soon.", "subtitle": "What changed?"})
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.better("check", UNIT).returncode, 0)

    def test_examine_reads_the_log_of_the_unit_S29(self):
        with demo_kind():
            folder = self.create()
            (folder / "conversation.jsonl").write_text(
                json.dumps({"type": "move", "component": "c7", "x": 1, "y": 1, "by": "user"}) + "\n"
            )
            unit = commands.paths.resolve_unit(
                str(folder), commands.cli.load(resources.build_info({"BETTER_AI_SKILL": SKILL}))
            )
            seen = commands.examine(unit, NOW, better.TEST_CUTOFF)
        self.assertEqual(seen.errors, [])
        self.assertIn("move for 'c7' matches no component; ignored", seen.digest)


class TextRendering(unittest.TestCase):
    """S22: the title and question, each group as a heading, each component, then the links."""

    def spec(self):
        record = stamped()
        record["components"][1]["source"] = {"text": "the log", "section": "2", "url": "https://example.org/log"}
        return record

    def test_text_prints_the_groups_the_components_and_the_links_S22(self):
        with demo_kind():
            out = reading.render_text(self.spec(), 72, False, False)
        self.assertEqual(
            out,
            "Costs rose.\n"
            "What changed?\n"
            "\n"
            "== Cost ==\n"
            "\n"
            "Cost doubled.\n"
            "  2023: 4\n"
            "  2024: 8 (yes)\n"
            "  Source: report p. 3\n"
            "\n"
            "== Time ==\n"
            "\n"
            "Time held.\n"
            "  Q1: 3 weeks\n"
            "  Source: the log, section 2 <https://example.org/log>\n"
            "\n"
            "Links:\n"
            "Cost doubled. → Time held.: drives\n",
        )

    def test_md_prints_headings_and_lists_S22(self):
        with demo_kind():
            out = reading.render_text(self.spec(), 72, False, True)
        self.assertEqual(out.splitlines()[:5], ["# Costs rose.", "", "What changed?", "", "## Cost"])
        self.assertIn("### Cost doubled.\n\n- 2023: 4\n- 2024: 8 (yes)\n\nSource: report p. 3\n", out)
        self.assertTrue(out.endswith("## Links\n\n- Cost doubled. → Time held.: drives\n"))

    def test_ascii_uses_only_ascii_S22(self):
        with demo_kind():
            out = reading.render_text(self.spec(), 72, True, False)
        out.encode("ascii")
        self.assertIn("Cost doubled. -> Time held.: drives", out)

    def test_screen_reader_prints_the_same_order_as_sentences_S22(self):
        with demo_kind():
            out = reading.render_screen_reader(self.spec(), 72)
        lines = out.splitlines()
        self.assertEqual(lines[:2], ["Costs rose.", "What changed?"])
        order = [lines.index(x) for x in ("Group: Cost.", "Group: Time.")]
        self.assertEqual(order, sorted(order))
        self.assertIn("Demo list, for a short list of marked values: Cost doubled.", lines)
        self.assertIn("Source: report p. 3.", lines)
        self.assertIn("Link from Cost doubled. to Time held.: drives.", lines)
        self.assertFalse([line for line in lines if line and set(line) <= set("─│┌┐└┘├┤═╔╗╚╝-=")])

    def test_render_prints_each_format_through_the_command_S22(self):
        with tempfile.TemporaryDirectory() as tmp, demo_kind():
            repository(tmp)
            call(SKILL, "create", UNIT, "--by", "t", stdin=json.dumps(fields()), cwd=tmp)
            for flags, first in (
                (["--format", "text"], "Costs rose.\nWhat changed?\n"),
                (["--format", "md"], "# Costs rose.\n"),
                (["--format", "text", "--screen-reader"], "Costs rose.\nWhat changed?\n"),
            ):
                with self.subTest(flags):
                    done = call(SKILL, "render", UNIT, *flags, cwd=tmp)
                    self.assertEqual(done.returncode, 0, done.stderr)
                    self.assertTrue(done.stdout.startswith(first), done.stdout)
            self.assertEqual(call(SKILL, "render", UNIT, "--screen-reader", cwd=tmp).returncode, 1)


if __name__ == "__main__":
    unittest.main()

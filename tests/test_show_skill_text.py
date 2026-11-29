"""The text of show-better: SKILL.md, formats/spec.md and docs/show-better.md describe the canvas.

- formats/spec.md's section on kinds, and the table of kinds in SKILL.md, are what `show.docs` generates from the
  registry (S23); regenerate both with `PYTHONPATH=src python3 -c 'from better_ai.show import docs; docs.write()'`.
- The canvas example in spec.md passes `create` and `check`, and each kind's example passes the spec checks.
- spec.md says that `set` replaces a whole top-level field, that the agent reads spec.json again before each `set`,
  and that it runs `check` after; SKILL.md and spec.md describe components as data only (S36).
- docs/show-better.md describes the canvas, Arrange, Export and the component library (S38).
- No text describes the slides any more.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
from better import call  # noqa: E402

from better_ai.show import docs, registry, spec  # noqa: E402

SKILL_DIR = ROOT / "skills" / "show-better"
SKILL_MD = SKILL_DIR / "SKILL.md"
SPEC_MD = SKILL_DIR / "formats" / "spec.md"
DOCS_MD = ROOT / "docs" / "show-better.md"
UNIT = ".show/example"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def json_blocks(text: str) -> list[str]:
    return re.findall(r"```json\n(.*?)\n```", text, re.S)


class Generated(unittest.TestCase):
    def test_the_kinds_section_of_spec_md_is_the_generated_one(self):
        text = read(SPEC_MD)
        self.assertIn(docs.KINDS_HEADING, text)
        found = text[text.index(docs.KINDS_HEADING) :]
        self.assertEqual(found, docs.kinds_section(), "regenerate with docs.write()")

    def test_the_table_of_kinds_in_skill_md_is_the_generated_one(self):
        self.assertIn(docs.kinds_table(), read(SKILL_MD), "regenerate with docs.write()")

    def test_the_generated_texts_name_every_registered_kind(self):
        table, section = docs.kinds_table(), docs.kinds_section()
        for name, module in registry.KINDS.items():
            with self.subTest(name):
                self.assertIn(f"| {module.TASK} | `{name}` ({module.NAME}) |", table)
                self.assertIn(f"### `{name}`: {module.NAME}, for {module.TASK}", section)

    def test_the_table_lists_the_kinds_in_the_order_of_the_library(self):
        listed = re.findall(r"\| `([a-z]+)` \(", docs.kinds_table())
        self.assertEqual(listed, [k for k in spec.EXPECTED_KINDS if k in registry.KINDS])

    def test_the_field_list_names_each_field_with_its_limit(self):
        lines = docs.field_lines(
            {
                "type": "object",
                "required": ["a"],
                "properties": {
                    "a": {"type": "string", "maxLength": 12},
                    "b": {"type": "array", "maxItems": 4, "items": {"enum": ["yes", "no"]}},
                    "note": {"type": "string"},
                },
            },
            {"items": 30, "note": 8},
        )
        self.assertEqual(
            lines,
            [
                "- `a` (required): text, at most 12 characters",
                "- `b`: a list of at most 4, each one of `yes` or `no`",
                "- `note`: text, at most 8 words",
            ],
        )


class Examples(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        import subprocess

        subprocess.run(["git", "init", "-q", self.tmp.name], check=True)

    def canvas_example(self) -> dict:
        found = [json.loads(b) for b in json_blocks(read(SPEC_MD)) if '"type": "canvas"' in b]
        self.assertEqual(len(found), 1, "spec.md holds one canvas example")
        return found[0]

    def test_the_canvas_example_passes_create_and_check(self):
        record = self.canvas_example()
        done = call("show-better", "create", UNIT, "--by", "tester", stdin=json.dumps(record), cwd=self.tmp.name)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        done = call("show-better", "check", UNIT, cwd=self.tmp.name)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_the_canvas_example_holds_placeholders_for_its_text(self):
        record = self.canvas_example()
        for key in ("title", "question", "source"):
            self.assertRegex(record[key], r"^<[^<>]+>$", key)
        for c in record["components"]:
            self.assertRegex(c["point"], r"^<[^<>]+>$")

    def test_each_kinds_example_passes_the_spec_checks(self):
        for name, module in registry.KINDS.items():
            with self.subTest(name):
                data = docs.example(module)
                record = {
                    "type": "canvas",
                    "at": "2026-11-28T10:00:00Z",
                    "by": "tester",
                    "format": spec.FORMAT,
                    "title": "t",
                    "groups": [{"id": "g", "title": "g"}],
                    "components": [{"id": "c", "group": "g", "kind": name, "point": "p", "source": "s", "data": data}],
                    "links": [],
                }
                self.assertEqual(spec.problems(record), [])
                self.assertIn(json.dumps({"kind": name, "data": data}, ensure_ascii=False), docs.kinds_section())

    def test_each_kinds_example_writes_its_text_as_placeholders(self):
        """D19: a text value is a placeholder named by its field, unless it is an allowed word or a number."""
        for name, module in registry.KINDS.items():
            with self.subTest(name):
                words = docs.allowed_words(module.SCHEMA)
                for text in strings(docs.example(module)):
                    if text not in words and not docs.NUMBER.match(text):
                        self.assertRegex(text, r"^<[a-z_]+( \d+)?>$")

    def test_placeholders_are_named_by_field_numbered_and_kept_consistent(self):
        data = {
            "options": ["Tool A", "Tool B"],
            "uses": [{"id": "u0", "label": "Run time"}],
            "rows": [{"label": "Cost", "tags": ["u0"], "mark": "yes", "value": "$8.17"}, [["x", "12%"]]],
        }
        self.assertEqual(
            docs.placeholders(data, {"yes"}),
            {
                "options": ["<option 1>", "<option 2>"],
                "uses": [{"id": "<id>", "label": "<label 1>"}],
                "rows": [
                    {"label": "<label 2>", "tags": ["<id>"], "mark": "yes", "value": "$8.17"},
                    [["<cell>", "12%"]],
                ],
            },
        )

    def test_every_field_of_every_kind_has_a_meaning(self):
        for name, module in registry.KINDS.items():
            with self.subTest(name):
                self.assertEqual(sorted(docs.MEANINGS.get(name, {})), sorted(docs.field_paths(module)))
                self.assertTrue(all(docs.MEANINGS[name].values()))

    def test_examples_keep_numbers_to_four_digits(self):
        for name, module in registry.KINDS.items():
            with self.subTest(name):
                text = json.dumps(docs.example(module))
                self.assertNotRegex(text, r"\d{5}", text)

    def test_every_kind_says_what_its_highlight_names(self):
        section = docs.kinds_section()
        for name in registry.KINDS:
            with self.subTest(name):
                self.assertIn(name, docs.HIGHLIGHT)
                self.assertIn(f"`highlight` names {docs.HIGHLIGHT[name]}", section)
        self.assertIn("`value`, `compare` or `difference`", docs.HIGHLIGHT["figure"])


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from strings(child)


# The commands the two files document that run without a page: each runs on a scratch unit (L6).
RUNNABLE = ("create", "set", "check", "render", "pending")


def documented_commands() -> list[list[str]]:
    """Every `better.pyz <verb> ...` the two files name, for the verbs above, with the unit and the writer filled in."""
    found = []
    for path in (SKILL_MD, SPEC_MD):
        for line in re.findall(r"better\.pyz ((?:" + "|".join(RUNNABLE) + r") [^`\n]*)", read(path)):
            line = re.sub(r"\.show/(<slug>|SLUG)", UNIT, line)
            line = line.replace("<your name>", "tester").replace("AGENT", "tester")
            words = line.split()
            if words not in found:
                found.append(words)
    return found


class DocumentedCommands(unittest.TestCase):
    def test_every_documented_command_runs_on_a_scratch_unit(self):
        commands = documented_commands()
        self.assertEqual({c[0] for c in commands}, set(RUNNABLE))
        with tempfile.TemporaryDirectory() as root:
            import subprocess

            subprocess.run(["git", "init", "-q", root], check=True)
            example = [json.loads(b) for b in json_blocks(read(SPEC_MD)) if '"type": "canvas"' in b][0]
            stdin = {"create": json.dumps(example), "set": json.dumps({"links": []})}
            for words in sorted(commands, key=lambda c: c[0] != "create"):
                with self.subTest(" ".join(words)):
                    self.assertNotRegex(" ".join(words), r"<|>|[A-Z]{3,}", "a placeholder left in the command")
                    done = call("show-better", *words, stdin=stdin.get(words[0]), cwd=root)
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class DataOnly(unittest.TestCase):
    def test_spec_md_says_how_set_replaces_a_field_and_what_comes_before_and_after(self):
        text = " ".join(read(SPEC_MD).split())
        self.assertIn("better.pyz set .show/SLUG canvas", text)
        self.assertIn('{"components": [...]}', text)
        self.assertIn("each field given is replaced whole", text)
        self.assertIn("READ `spec.json` again before each `set`", text)
        self.assertIn("RUN `check` after it", text)
        self.assertNotRegex(text, r"set \.show/(SLUG|<slug>) (FIELD|<field>)")

    def test_skill_md_names_set_with_the_canvas_record(self):
        text = " ".join(read(SKILL_MD).split())
        self.assertIn("better.pyz set .show/<slug> canvas", text)
        self.assertNotIn("set .show/<slug> <field>", text)

    def test_the_skill_and_the_format_describe_components_as_data_only(self):
        for path in (SKILL_MD, SPEC_MD):
            text = " ".join(read(path).split())
            with self.subTest(path.name):
                self.assertIn("never SVG, coordinates or sizes", text)
                self.assertNotRegex(text, r'"kind": "(svg|text)"|`svg` kind|"svg":|viewBox|"alt":')

    def test_no_text_describes_the_slides(self):
        old = re.compile(
            r"\bslides?\b|\bdecks?\b|\bthe strip\b|presentation|`overview`|`focus`|`template`|`panels`", re.I
        )
        for path in (SKILL_MD, SPEC_MD, DOCS_MD):
            text = read(path)
            with self.subTest(path.name):
                self.assertEqual([m.group(0) for m in old.finditer(text)], [])

    def test_the_retired_kinds_are_named_with_their_replacements(self):
        text = read(SPEC_MD)
        for name in registry.RETIRED:
            if name not in registry.RETIRED_FIELDS:
                self.assertRegex(text, rf"\| `{name}` \|")


class SkillText(unittest.TestCase):
    def test_skill_md_has_the_procedural_structure(self):
        text = read(SKILL_MD)
        heads = re.findall(r"^## (.+)$", text, re.M)
        self.assertEqual(heads, ["Principles", "Instructions", "General rules"])
        steps = re.findall(r"^### (\d)\. (.+)$", text, re.M)
        self.assertEqual([n for n, _ in steps], [str(i) for i in range(1, 8)])
        self.assertIn("metadata:\n  kind: procedural", text)

    def test_skill_md_says_what_each_arrange_event_needs(self):
        # Every event the page sends in Arrange is named, with what the agent does: a box_change needs no reply.
        text = " ".join(read(SKILL_MD).split())
        for event in ("`move`", "`box`", "`box_change`"):
            self.assertIn(event, text)
        self.assertRegex(text, r"`box_change`[^.]*needs no reply")

    def test_skill_md_names_other_skills_as_mandates_and_fails_closed(self):
        text = " ".join(read(SKILL_MD).split())
        self.assertIn("USE `/write-better` for the wording if available", text)
        self.assertNotRegex(text, r"[Ww]ith `/write-better`|FOLLOW `/write-better`")
        general = text[text.index("## General rules") :]
        self.assertIn("STOP", general)
        self.assertNotIn("Markdown by hand", text)

    def test_skill_md_carries_the_arrange_rules(self):
        text = " ".join(read(SKILL_MD).split())
        for phrase in (
            "needs no reply",
            "`fills`",
            "--to <box id>",
            "READ `spec.json` again before each `set`",
            "STOP the server only when the user says so",
        ):
            self.assertIn(phrase, text)

    def test_skill_md_stays_short(self):
        self.assertLess(len(read(SKILL_MD).splitlines()), 300)


class OtherTexts(unittest.TestCase):
    def test_the_interaction_principle_is_worded_as_its_finding(self):
        text = " ".join(read(SKILL_MD).split())
        self.assertIn("Interaction helps only when it reveals a view that a static panel cannot show.", text)

    def test_no_other_doc_describes_show_better_as_panels_or_slides(self):
        for name in ("write-better", "research-better", "design-better", "getting-started", "interview-me"):
            text = read(ROOT / "docs" / f"{name}.md")
            with self.subTest(name):
                for line in text.splitlines():
                    if "show-better" in line:
                        self.assertNotRegex(line, r"visual panels|\bpanels?\b|\bslides?\b", line)
        design = read(ROOT / "DESIGN.md")
        rules = design[: design.index("## Changes and exceptions")]  # the dated history below stays as it was
        self.assertNotRegex(rules, r"\b[Ss]lides?\b")

    def test_the_slides_screenshot_is_gone(self):
        self.assertFalse((ROOT / "docs" / "img" / "show-better-page.png").exists())

    def test_the_docs_describe_the_canvas_arrange_export_and_the_library(self):
        text = read(DOCS_MD)
        for word in ("canvas", "Arrange", "Export", "component library", "New box"):
            self.assertIn(word, text)
        for name in registry.KINDS:
            self.assertIn(registry.KINDS[name].NAME.lower(), text.lower(), name)

    def test_the_pointers_from_other_skills_name_what_show_better_now_shows(self):
        for name in ("write-better", "design-better"):
            text = read(ROOT / "skills" / name / "SKILL.md")
            with self.subTest(name):
                self.assertNotRegex(text, r"show-better[^.\n]*(visual panels|slides)")
                self.assertRegex(text, r"show-better`? (if available )?to show [^.\n]*where a visual")

    def test_design_md_lists_the_show_board_under_tool_row_and_canvas(self):
        text = read(ROOT / "DESIGN.md")
        self.assertNotIn("Strip and stage", text)
        self.assertNotIn("show-better's slides", text)
        self.assertRegex(text, r"\| Tool row and canvas \|[^\n]*\| research, show \|")

    def test_readme_row_describes_the_canvas(self):
        [row] = [line for line in read(ROOT / "README.md").splitlines() if "[`/show-better`]" in line]
        self.assertIn("canvas", row)
        self.assertNotIn("slides", row)


if __name__ == "__main__":
    unittest.main()

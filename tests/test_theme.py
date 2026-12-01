"""Brand themes: a project's `.better/theme.json`, or the user's `~/.config/better-ai/theme.json`, gives every colour role
and, optionally, the sans and serif fonts. show-better draws its components in the theme, the pages link /theme.css
after page.css, and a show-better export names the theme's fonts without carrying their files. A theme that is not
valid is refused, and a pair of colours below 4.5:1 is reported, never changed.

The fonts here are made by `sfnt()`: a small TrueType, CFF or WOFF file with known advance widths, so the tests need
no font file of their own.
"""

import json
import os
import random
import re
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
import architect_views  # noqa: E402
import better  # noqa: E402
from test_page_shell import Fixture  # noqa: E402
from test_show_spec import fields as demo_fields  # noqa: E402
from test_show_spec import repository  # noqa: E402

from better_ai import page  # noqa: E402
from better_ai.architect import diagram  # noqa: E402
from better_ai.page import fonts, theme  # noqa: E402
from better_ai.show import canvas, registry, spec  # noqa: E402
from better_ai.show import commands as show_commands  # noqa: E402
from better_ai.show import scene as sc  # noqa: E402

ROOT = HERE.parent
ROLES = (
    "background",
    "surface",
    "field",
    "primary",
    "on-primary",
    "ink",
    "heading",
    "muted",
    "highlight",
    "highlight-text",
    "done",
    "done-fill",
    "border",
    "rule",
    "error",
    "series-1",
    "series-2",
    "series-3",
    "series-4",
)
# A brand with no value in common with n14n, so a colour that leaks from n14n shows.
BRAND = {
    "background": "#FAFBFF",
    "surface": "#EEF1F8",
    "field": "#FFFFFE",
    "primary": "#12306B",
    "on-primary": "#FFFFFD",
    "ink": "#1F2430",
    "heading": "#0B0F19",
    "muted": "#535B6B",
    "highlight": "#F2A900",
    "highlight-text": "#7A4F00",
    "done": "#1E6B3A",
    "done-fill": "#2E8B57",
    "border": "#A9B4C8",
    "rule": "#D5DBE6",
    "error": "#A1162B",
    "series-1": "#1D4E9E",
    "series-2": "#2F6B4F",
    "series-3": "#9DB3D9",
    "series-4": "#E3E8F2",
}
N14N_IN_PAGE_CSS = {
    "background": "--background",
    "surface": "--surface",
    "field": "--field",
    "primary": "--primary",
    "on-primary": "--on-primary",
    "ink": "--ink",
    "heading": "--heading",
    "muted": "--muted",
    "highlight": "--highlight",
    "highlight-text": "--highlight-text",
    "done": "--done",
    "done-fill": "--done-fill",
    "border": "--border",
    "rule": "--rule",
    "error": "--error",
}
FIRST, LAST = 32, 126


def fields(**over):
    """A valid canvas of a real kind: test_show_spec's, with each component a line chart of its sample data."""
    data = registry.KINDS["line"].sample(random.Random(3))
    base = demo_fields()
    base["components"] = [{**c, "kind": "line", "data": data} for c in base["components"]]
    return {**base, **over}


# ---------------------------------------------------------------- fonts made for the tests


def advance(char: str, bold: bool = False) -> int:
    """The made-up advance width of a printable ASCII character, in font units."""
    return 300 + (ord(char) % 7) * 50 + (40 if bold else 0)


def _cmap(fmt: int) -> bytes:
    """A cmap with one subtable that maps 32..126 to glyphs 1..95."""
    if fmt == 4:
        ends, starts, deltas = [LAST, 0xFFFF], [FIRST, 0xFFFF], [(1 - FIRST) % 65536, 1]
        seg = len(ends)
        body = struct.pack(">HHHH", seg * 2, 2, 0, 2)
        body += struct.pack(f">{seg}H", *ends) + b"\0\0" + struct.pack(f">{seg}H", *starts)
        body += struct.pack(f">{seg}H", *deltas) + struct.pack(f">{seg}H", 0, 0)
        sub = struct.pack(">HHH", 4, 6 + len(body), 0) + body
        encoding = 1
    else:
        sub = struct.pack(">HHIII", 12, 0, 16 + 12, 0, 1) + struct.pack(">III", FIRST, LAST, 1)
        encoding = 10
    return struct.pack(">HH", 0, 1) + struct.pack(">HHI", 3, encoding, 12) + sub


def sfnt(bold=False, upem=1000, outlines="glyf", cmap=4, extra=()) -> bytes:
    """A font file whose glyph for each printable ASCII character has the width `advance` gives."""
    glyphs = 1 + (LAST - FIRST + 1)
    widths = [500] + [advance(chr(c), bold) for c in range(FIRST, LAST + 1)]
    head = bytearray(54)
    struct.pack_into(">IIII", head, 0, 0x00010000, 0, 0, 0x5F0F3CF5)
    struct.pack_into(">H", head, 18, upem)
    hhea = bytearray(36)
    struct.pack_into(">I", hhea, 0, 0x00010000)
    struct.pack_into(">H", hhea, 34, glyphs)
    tables = {
        "head": bytes(head),
        "hhea": bytes(hhea),
        "maxp": struct.pack(">IH", 0x00005000, glyphs),
        "hmtx": b"".join(struct.pack(">Hh", w, 0) for w in widths),
        "cmap": _cmap(cmap),
        outlines: b"\0" * 8,
    }
    for tag in extra:
        tables[tag] = b"\0" * 8
    version = b"OTTO" if outlines == "CFF " else struct.pack(">I", 0x00010000)
    tags = sorted(tables)
    out = version + struct.pack(">HHHH", len(tags), 0, 0, 0)
    offset = 12 + 16 * len(tags)
    records, data = b"", b""
    for tag in tags:
        body = tables[tag]
        records += tag.encode("ascii") + struct.pack(">III", 0, offset + len(data), len(body))
        data += body + b"\0" * (-len(body) % 4)
    return out + records + data


def woff(font: bytes) -> bytes:
    """The same font in a WOFF 1 container, each table compressed with zlib."""
    flavor, count = font[:4], struct.unpack(">H", font[4:6])[0]
    entries = []
    for i in range(count):
        tag, _, offset, length = struct.unpack(">4sIII", font[12 + 16 * i : 28 + 16 * i])
        entries.append((tag, font[offset : offset + length]))
    out_offset = 44 + 20 * count
    directory, data = b"", b""
    for tag, body in entries:
        packed = zlib.compress(body)
        if len(packed) >= len(body):
            packed = body
        directory += tag + struct.pack(">IIII", out_offset + len(data), len(packed), len(body), 0)
        data += packed + b"\0" * (-len(packed) % 4)
    total = 44 + len(directory) + len(data)
    header = b"wOFF" + flavor + struct.pack(">IHHIHHIIIII", total, count, 0, len(font), 1, 0, 0, 0, 0, 0, 0)
    return header + directory + data


# ---------------------------------------------------------------- themes on disk


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(os.path.realpath(tmp.name))
        self.project = self.root / "project"
        self.project.mkdir()
        repository(str(self.project))
        self.home = self.root / "config"
        self.home.mkdir()
        self.addCleanup(theme.set_active, None)

    def write_theme(self, where: Path, body=None, fonts_files=None) -> Path:
        path = where / "theme.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        for name, data in (fonts_files or {}).items():
            (path.parent / name).write_bytes(data)
        path.write_text(json.dumps({"colours": dict(BRAND)} if body is None else body), encoding="utf-8")
        return path

    def project_theme(self, body=None, fonts_files=None) -> Path:
        return self.write_theme(self.project / ".better", body, fonts_files)

    def global_theme(self, body=None) -> Path:
        return self.write_theme(self.home / "better-ai", body)

    def env(self):
        return {"XDG_CONFIG_HOME": str(self.home)}

    def with_sans(self, url=None) -> dict:
        body = {"colours": dict(BRAND), "fonts": {"sans": {"family": "Acme Sans", "regular": "r.ttf", "bold": "b.ttf"}}}
        if url:
            body["fonts"]["sans"]["url"] = url
        return body

    def font_files(self):
        return {"r.ttf": sfnt(), "b.ttf": sfnt(bold=True)}

    def refused(self, body=None, fonts_files=None) -> str:
        path = self.project_theme(body, fonts_files)
        with self.assertRaises(theme.Refused) as caught:
            theme.load(path)
        return str(caught.exception)


class Locate(Base):
    def test_the_project_theme_wins_over_the_global_one(self):
        self.global_theme()
        mine = self.project_theme()
        self.assertEqual(theme.locate(self.project, self.env()), mine)

    def test_the_global_theme_applies_when_the_project_has_none(self):
        theirs = self.global_theme()
        self.assertEqual(theme.locate(self.project, self.env()), theirs)

    def test_a_subfolder_of_the_project_finds_the_project_theme(self):
        mine = self.project_theme()
        inner = self.project / "a" / "b"
        inner.mkdir(parents=True)
        self.assertEqual(theme.locate(inner, self.env()), mine)

    def test_without_xdg_the_global_theme_is_under_home_dot_config(self):
        theirs = self.write_theme(self.root / "home" / ".config" / "better-ai")
        self.assertEqual(theme.locate(self.project, {"HOME": str(self.root / "home")}), theirs)

    def test_a_theme_in_home_dot_better_applies_to_every_project(self):
        home = self.root / "home"
        theirs = self.write_theme(home / ".better")
        self.write_theme(home / ".config" / "better-ai")
        self.assertEqual(theme.locate(self.project, {"HOME": str(home)}), theirs)

    def test_the_project_theme_wins_over_home_dot_better(self):
        home = self.root / "home"
        self.write_theme(home / ".better")
        mine = self.project_theme()
        self.assertEqual(theme.locate(self.project, {"HOME": str(home)}), mine)

    def test_no_theme_anywhere_is_n14n(self):
        self.assertIsNone(theme.locate(self.project, self.env()))
        self.assertIsNone(theme.default().path)


class Refusals(Base):
    def test_json_that_does_not_parse(self):
        path = self.project / ".better" / "theme.json"
        path.parent.mkdir()
        path.write_text("{", encoding="utf-8")
        with self.assertRaises(theme.Refused) as caught:
            theme.load(path)
        self.assertIn(str(path), str(caught.exception))

    def test_an_unknown_key(self):
        self.assertIn("colors", self.refused({"colours": dict(BRAND), "colors": {}}))

    def test_each_missing_role(self):
        for role in ROLES:
            with self.subTest(role=role):
                colours = {k: v for k, v in BRAND.items() if k != role}
                self.assertIn(f"colours.{role}", self.refused({"colours": colours}))

    def test_an_unknown_role(self):
        self.assertIn("colours.accent", self.refused({"colours": {**BRAND, "accent": "#000000"}}))

    def test_a_colour_that_is_not_rrggbb(self):
        for value in ("#12345", "red", "rgb(1,2,3)", "#FFF", 7):
            with self.subTest(value=value):
                self.assertIn("colours.primary", self.refused({"colours": {**BRAND, "primary": value}}))

    def test_a_font_file_that_does_not_exist(self):
        self.assertIn("fonts.sans.regular", self.refused(self.with_sans(), {"b.ttf": sfnt(bold=True)}))

    def test_a_font_without_a_bold_file(self):
        body = self.with_sans()
        del body["fonts"]["sans"]["bold"]
        self.assertIn("fonts.sans.bold", self.refused(body, self.font_files()))

    def test_a_url_that_is_not_https(self):
        message = self.refused(self.with_sans(url="http://fonts.example/acme.css"), self.font_files())
        self.assertIn("fonts.sans.url", message)

    def test_woff2_a_collection_and_a_variable_font(self):
        for data, word in (
            (b"wOF2" + b"\0" * 60, "WOFF2"),
            (b"ttcf" + b"\0" * 60, "collection"),
            (sfnt(extra=("fvar",)), "variable"),
        ):
            with self.subTest(word=word):
                message = self.refused(self.with_sans(), {"r.ttf": data, "b.ttf": sfnt(bold=True)})
                self.assertIn("fonts.sans.regular", message)
                self.assertIn(word, message)

    def test_the_commands_refuse_and_write_no_page(self):
        self.project_theme({"colours": {**BRAND, "primary": "blue"}})
        unit = Path(self.project, ".show", "deck")
        done = better.call(
            "show-better",
            "create",
            ".show/deck",
            "--by",
            "t",
            stdin=json.dumps(fields()),
            cwd=self.project,
            env=self.env(),
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for argv in (("render", ".show/deck", "--format", "html"), ("theme",), ("serve", ".show/deck", "--no-browser")):
            with self.subTest(argv=argv):
                done = better.call("show-better", *argv, cwd=self.project, env=self.env())
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertIn("theme.json", done.stderr)
                self.assertIn("colours.primary", done.stderr)
        self.assertFalse((unit / show_commands.PAGE).exists())


class Default(Base):
    def test_n14n_holds_the_values_of_page_css(self):
        css = (ROOT / "src" / "better_ai" / "page" / "page.css").read_text(encoding="utf-8")
        root = css.split(":root {", 1)[1].split("\n}", 1)[0]
        values = dict(re.findall(r"(--[a-z0-9-]+):(#[0-9A-Fa-f]{6})", root))
        n14n = theme.default().colours
        for role, name in N14N_IN_PAGE_CSS.items():
            self.assertEqual(n14n[role].upper(), values[name].upper(), role)

    def test_n14n_holds_todays_values(self):
        self.assertEqual(
            theme.default().colours,
            {
                "background": "#FFFCF7",
                "surface": "#F2EDE5",
                "field": "#FFFFFF",
                "primary": "#5C4033",
                "on-primary": "#FFFCF7",
                "ink": "#33302B",
                "heading": "#1C1A17",
                "muted": "#78736B",
                "highlight": "#E8725C",
                "highlight-text": "#AA5141",
                "done": "#66795A",
                "done-fill": "#6B7F5E",
                "border": "#C4B69C",
                "rule": "#DDD6CA",
                "error": "#9A3B2A",
                "series-1": "#5C4033",
                "series-2": "#66795A",
                "series-3": "#C4B69C",
                "series-4": "#F2EDE5",
            },
        )

    def test_without_a_theme_the_shell_links_no_theme_css(self):
        theme.set_active(theme.default())
        self.assertNotIn("/theme.css", page.shell(show_commands.PAGE_SPEC))
        self.assertEqual(theme.css(theme.default(), served=True), "")


def kinds_svg():
    """Every kind's sample, drawn."""
    for kind, module in sorted(registry.KINDS.items()):
        data = spec.without_nulls(module.sample(random.Random(7)))
        frame = sc.Box(0, 0, *module.SIZE)
        names = module.highlights(data)
        yield kind, sc.to_svg(module.scene(data, frame, names[:1]), "x")


class ShowColours(Base):
    def test_every_kind_draws_only_theme_colours(self):
        theme.set_active(theme.load(self.project_theme()))
        allowed = {v.upper() for v in BRAND.values()}
        for kind, svg in kinds_svg():
            with self.subTest(kind=kind):
                used = {c.upper() for c in re.findall(r'(?:fill|stroke)="(#[0-9A-Fa-f]{6})"', svg)}
                self.assertTrue(used, "no colour found")
                self.assertLessEqual(used, allowed)

    def test_without_a_theme_every_kind_draws_n14n_colours(self):
        theme.set_active(theme.default())
        allowed = {v.upper() for v in theme.default().colours.values()}
        for kind, svg in kinds_svg():
            with self.subTest(kind=kind):
                used = {c.upper() for c in re.findall(r'(?:fill|stroke)="(#[0-9A-Fa-f]{6})"', svg)}
                self.assertLessEqual(used, allowed)


class Fonts(Base):
    def expected(self, bold=False, upem=1000):
        return tuple(advance(chr(c), bold) / upem for c in range(FIRST, LAST + 1))

    def check(self, data, bold=False, upem=1000):
        path = self.root / "f.bin"
        path.write_bytes(data)
        got = fonts.advances(path)
        self.assertEqual(len(got), LAST - FIRST + 1)
        for a, b in zip(got, self.expected(bold, upem), strict=True):
            self.assertAlmostEqual(a, b, places=6)

    def test_truetype(self):
        self.check(sfnt())

    def test_truetype_with_2048_units_and_a_format_12_cmap(self):
        self.check(sfnt(upem=2048, cmap=12), upem=2048)

    def test_cff_opentype(self):
        self.check(sfnt(outlines="CFF ", bold=True), bold=True)

    def test_woff(self):
        self.check(woff(sfnt(bold=True)), bold=True)


class Widths(Base):
    def test_text_is_measured_with_the_theme_font_and_written_with_its_family(self):
        theme.set_active(theme.load(self.project_theme(self.with_sans(), self.font_files())))
        self.assertAlmostEqual(sc.text_width("Ab", 10, 400, "sans"), (advance("A") + advance("b")) / 1000 * 10)
        self.assertAlmostEqual(sc.text_width("Ab", 10, 700, "sans"), (advance("A", 1) + advance("b", 1)) / 1000 * 10)
        svg = sc.to_svg(sc.Scene(sc.Box(0, 0, 100, 20), [sc.Text(0, 10, "Ab", 10)]), "x")
        self.assertIn('font-family="Acme Sans, sans-serif"', svg)

    def test_a_role_the_theme_leaves_out_keeps_the_n14n_font(self):
        theme.set_active(theme.load(self.project_theme(self.with_sans(), self.font_files())))
        loaded = theme.active()
        n14n = theme.default()
        self.assertEqual(loaded.widths("serif", 400), n14n.widths("serif", 400))
        self.assertIn("Libre Baskerville", loaded.family("serif"))


class Served(Fixture, Base):
    def setUp(self):
        Base.setUp(self)
        Fixture.setUp(self)

    def test_the_shell_links_theme_css_after_page_css(self):
        theme.set_active(theme.load(self.project_theme(self.with_sans(), self.font_files())))
        html = page.shell(self.spec)
        self.assertLess(html.index('href="/page.css"'), html.index('href="/theme.css"'))

    def test_theme_css_sets_every_role_and_declares_the_fonts(self):
        theme.set_active(theme.load(self.project_theme(self.with_sans(), self.font_files())))
        server, host = self.serve()
        status, body, kind = self.get(host, "/theme.css", with_type=True)
        self.assertEqual(status, 200)
        self.assertIn("text/css", kind)
        text = body.decode()
        for role in N14N_IN_PAGE_CSS:
            self.assertIn(f"--{role}:{BRAND[role]}", text)
        self.assertIn("--saya:none", text)
        self.assertIn("Acme Sans", text)
        for weight in ("400", "700"):
            self.assertIn(f"/theme/fonts/sans-{weight}", text)
            status, data = self.get(host, f"/theme/fonts/sans-{weight}")
            self.assertEqual(status, 200)
            self.assertEqual(data, sfnt(bold=weight == "700"))
        self.assertEqual(self.get(host, "/theme/fonts/../theme.json")[0], 404)

    def test_static_page_inlines_theme(self):
        theme.set_active(theme.load(self.project_theme(self.with_sans(), self.font_files())))
        html = page.static_page(self.spec, {"unit": "fix"})
        self.assertIn(f"--primary:{BRAND['primary']}", html)
        self.assertNotIn("/theme/fonts/", html)


class Banner(Base):
    def test_the_tab_icon_and_banner_take_the_theme(self):
        theme.set_active(theme.load(self.project_theme()))
        icon = page.banner.icon_link("show-better")
        self.assertIn(BRAND["primary"].replace("#", "%23"), icon)
        self.assertIn(BRAND["on-primary"].replace("#", "%23"), icon)
        css = theme.css(theme.active(), served=True)
        self.assertIn("--saya:none", css)
        page_css = (ROOT / "src" / "better_ai" / "page" / "page.css").read_text(encoding="utf-8")
        self.assertRegex(page_css, r"header \{[^}]*background:var\(--primary\); color:var\(--on-primary\)")


class Export(Base):
    def standalone(self):
        record = {"type": "canvas", "at": "2026-11-28T10:00:00Z", "by": "t", "format": 1, **fields()}
        return canvas.standalone(spec.without_nulls(record), [])

    def test_the_export_holds_the_colours_and_links_the_font_url(self):
        url = "https://fonts.example.com/css?family=Acme+Sans"
        theme.set_active(theme.load(self.project_theme(self.with_sans(url), self.font_files())))
        html = self.standalone()
        self.assertIn(f"--primary:{BRAND['primary']}", html)
        self.assertIn(BRAND["series-1"], html)
        self.assertIn(f'href="{url}"', html.replace("&amp;", "&"))
        self.assertNotIn("@font-face", html)
        self.assertNotIn("/theme/fonts/", html)
        # serif is still n14n's, so its Google Fonts link stays
        self.assertIn("fonts.googleapis.com", html)
        self.assertIn("Libre+Baskerville", html)
        self.assertNotIn("Space+Grotesk", html)

    def test_both_fonts_themed_drop_the_google_link(self):
        body = self.with_sans()
        body["fonts"]["serif"] = {"family": "Acme Serif", "regular": "r.ttf", "bold": "b.ttf"}
        theme.set_active(theme.load(self.project_theme(body, self.font_files())))
        self.assertNotIn("fonts.googleapis.com", self.standalone())

    def test_without_a_theme_the_export_is_as_today(self):
        theme.set_active(theme.default())
        html = self.standalone()
        self.assertIn("family=Libre+Baskerville:ital,wght@0,400;0,700;1,400&amp;family=Space+Grotesk", html)
        self.assertNotIn("--saya:none", html)


class Contrast(Base):
    def test_n14n_reports_nothing(self):
        self.assertEqual(theme.contrast(theme.default()), [])

    def test_a_pair_below_4_5_is_reported_and_not_changed(self):
        loaded = theme.load(self.project_theme({"colours": {**BRAND, "muted": "#A0A0A0"}}))
        lines = theme.contrast(loaded)
        self.assertTrue(any(line.startswith("muted on background:") and "4.5:1" in line for line in lines), lines)
        self.assertEqual(loaded.colours["muted"], "#A0A0A0")

    def test_primary_as_text_on_surface_and_field_is_checked(self):
        loaded = theme.load(
            self.project_theme({"colours": {**BRAND, "primary": "#6E6E6E", "surface": "#C8C8C8", "field": "#C8C8C8"}})
        )
        lines = theme.contrast(loaded)
        for pair in ("primary on surface:", "primary on field:"):
            self.assertTrue(any(line.startswith(pair) for line in lines), lines)

    def test_on_primary_on_ink_is_checked(self):
        loaded = theme.load(self.project_theme({"colours": {**BRAND, "ink": "#7A7A7A"}}))
        self.assertTrue(any(line.startswith("on-primary on ink:") for line in theme.contrast(loaded)))

    def test_the_commands_print_it_on_stderr(self):
        self.project_theme({"colours": {**BRAND, "muted": "#A0A0A0"}})
        done = better.call("show-better", "theme", cwd=self.project, env=self.env())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("muted on background:", done.stderr)


class Verb(Base):
    def test_it_names_the_project_theme(self):
        path = self.project_theme()
        for skill in ("show-better", "research-better", "code-better"):
            with self.subTest(skill=skill):
                done = better.call(skill, "theme", cwd=self.project, env=self.env())
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn(str(path), done.stdout)

    def test_without_a_theme_it_says_n14n(self):
        done = better.call("show-better", "theme", cwd=self.project, env=self.env())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("n14n", done.stdout)


class StyleField(Base):
    def test_a_spec_with_style_is_refused_and_names_the_theme_file(self):
        stdin = json.dumps({**fields(), "style": {"ink": "#000000"}})
        done = better.call(
            "show-better", "create", ".show/deck", "--by", "t", stdin=stdin, cwd=self.project, env=self.env()
        )
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn(".better/theme.json", done.stdout + done.stderr)


class Drawings(Base):
    """The drawings of the other skills: architect-better's diagrams and register, research-better's map and legend,
    and design-better's comment pins."""

    def test_architect_diagrams_take_the_theme(self):
        theme.set_active(theme.load(self.project_theme(self.with_sans(), self.font_files())))
        allowed = {v.upper() for v in BRAND.values()}
        for name in ("architect-example", "architect-logic"):
            for svg in architect_views.views(name):
                used = {c.upper() for c in re.findall(r'(?:fill|stroke)="(#[0-9A-Fa-f]{6})"', svg)}
                self.assertTrue(used, name)
                self.assertLessEqual(used, allowed, name)
                self.assertIn("Acme Sans", svg)

    def test_architect_without_a_theme_is_unchanged(self):
        theme.set_active(theme.default())
        for name in ("architect-example", "architect-logic"):
            expected = (HERE / "fixtures" / name / "n14n-views.svg.txt").read_text(encoding="utf-8")
            self.assertEqual("\n".join(architect_views.views(name)) + "\n", expected, name)

    def test_the_register_takes_the_theme(self):
        theme.set_active(theme.load(self.project_theme(self.with_sans(), self.font_files())))
        page = diagram.register()
        for role in ("background", "ink", "heading", "highlight", "muted", "border", "surface"):
            self.assertIn(BRAND[role], page, role)
        self.assertIn("Acme Sans", page)
        theme.set_active(theme.default())
        self.assertNotIn(BRAND["background"], diagram.register())

    def test_pages_name_no_fixed_colour(self):
        surround = {"#F5F5F5", "#1E1E1E"}  # design-better's untinted backgrounds, never themed
        for name in ("research/board.js", "research/board.html", "design/canvas.js"):
            text = (ROOT / "src" / "better_ai" / name).read_text(encoding="utf-8")
            fixed = {c.upper() for c in re.findall(r"#[0-9A-Fa-f]{6}\b", text)} - surround
            self.assertEqual(fixed, set(), name)
            self.assertNotRegex(text, r"rgba?\(\s*\d", name)


if __name__ == "__main__":
    unittest.main()

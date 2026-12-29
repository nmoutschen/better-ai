"""The compare page: the versions of a screen at the same screen sizes, from a unit's `canvas.json`.

`serve` (the shared page module) shows it live; `render` writes the same page as one file, `index.html`, in the unit.
The page builds its frames from the data `load` returns, so what the unit holds is never put into the page's markup.
A version's HTML is read from the unit, and the files it links by a relative path, when they are in the unit, are
embedded in it, so the page needs no other file. `render` and `serve` warn about each link that stays as it was.
"""

from __future__ import annotations

import base64
import html
import json
import mimetypes
import os
import posixpath
import re
import sys
import urllib.parse
from html.parser import HTMLParser

from .. import cli, page, paths
from ..paths import Refused, Unit
from ..skill import Skill
from .checks import PAGE, is_page, page_reason, version_path

SIZE = re.compile(r"(\d{3,4})(?:x(\d{3,4}))?")  # the whole value: fullmatch
# What a style sheet loads: url() and @import. A comment is matched first, so a link inside one is left alone.
CSS_LINK = re.compile(
    r"""/\*.*?\*/|url\(\s*(?:"([^"]*)"|'([^']*)'|([^"'()\s]+))\s*\)|@import\s+(?:"([^"]*)"|'([^']*)')""", re.I | re.S
)
# The files image-set() names as plain strings; a function inside it, such as url() or type(), is matched whole.
IMAGE_SET = re.compile(r"""image-set\((?:[^()"']|"[^"]*"|'[^']*'|\((?:[^()"']|"[^"]*"|'[^']*')*\))*\)""", re.I)
SET_ITEM = re.compile(r"""[\w-]+\((?:[^()"']|"[^"]*"|'[^']*')*\)|"([^"]*)"|'([^']*)'""")
# A relative module a script imports: a `data:` or `srcdoc` script has no folder to find it in.
IMPORT = re.compile(r"""\b(?:import|from)\s*\(?\s*["'](\.{0,2}/[^"']+)["']""")
# One candidate of a `srcset`: its address, which may hold commas (a data: address does), and its descriptor.
CANDIDATE = re.compile(r"[\s,]*(\S*[^\s,])(?:,+|(\s[^,]*))?")
REMOTE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//|#)", re.I)
MAX_EMBED = 5_000_000  # bytes of one embedded file; a larger one stays a link
DEFAULTS = ("1280x800", "375x700")


def sizes(widths: list[str]) -> list[dict]:
    """The screen sizes of `canvas.json`: width, height and the name the page shows for each."""
    found = []
    for text in widths:
        match = SIZE.fullmatch(text)
        w = int(match.group(1))
        h = int(match.group(2)) if match.group(2) else (800 if w >= 768 else 700)
        found.append({"w": w, "h": h, "name": "Desktop" if w >= 1024 else "Tablet" if w >= 600 else "Mobile"})
    return found


def read_head(unit: Unit) -> dict:
    """`canvas.json` as a dict. A unit without a valid head has no page to show: the refusal says how to make one."""
    try:
        raw = paths.read_bytes(unit, "canvas.json")
    except FileNotFoundError:
        raise Refused(
            f"{unit.label}: there is no canvas.json. Make the unit first: create {unit.label} --by <your name>"
        ) from None
    try:
        head = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        head = None
    if not isinstance(head, dict):
        raise Refused(f"{unit.label}/canvas.json is not a JSON object. Fix it, then run check {unit.label}")
    return head


def _read(unit: Unit, path: str | None) -> tuple[bytes, str]:
    """The bytes of a file of the unit, or why it cannot be had, as words that follow "which is"."""
    if path is None:
        return b"", "outside the unit"
    try:
        return paths.read_bytes(unit, path), ""
    except FileNotFoundError:
        return b"", "not a file of the unit"
    except Refused as error:
        if "symlink" in str(error):
            return b"", "a symlink (copy the file into the unit)"
        return b"", "not a file of the unit"
    except (OSError, ValueError) as error:
        return b"", f"not readable ({getattr(error, 'strerror', None) or error})"


class _Embedder:
    """Puts into one file of the unit the files it links by a relative path. `file` is the file read, `seen` the files
    it was reached through, so that two files that link each other end."""

    def __init__(self, unit: Unit, file: str, warnings: set, seen: tuple = ()):
        self.unit, self.file, self.warnings, self.seen = unit, file, warnings, (*seen, file)

    def warn(self, link: str, reason: str) -> None:
        self.warnings.add(f"{self.file} links {link}, which {reason}: the page may not show it.")

    def address(self, link: str) -> str | None:
        """The `data:` address of the file a relative `link` names, or None: the link then stays as it was."""
        link = link.strip()
        if REMOTE.match(link):
            return None
        named = urllib.parse.unquote(link.split("#")[0].split("?")[0])
        if not named:
            return None
        path = version_path(posixpath.normpath(posixpath.join(posixpath.dirname(self.file), named)))
        data, reason = _read(self.unit, path)
        if not reason and len(data) > MAX_EMBED:
            reason = f"over {MAX_EMBED // 1_000_000} MB"
        if reason:
            self.warn(link, f"is {reason}")
            return None
        kind = mimetypes.guess_type(path)[0] or "application/octet-stream"
        if kind in ("text/css", "text/html") and path not in self.seen:  # its own links are relative to it
            inner = _Embedder(self.unit, path, self.warnings, self.seen)
            text = data.decode("utf-8", "replace")
            data = (inner.css(text) if kind == "text/css" else inner.html(text)).encode("utf-8")
        if kind in ("text/javascript", "application/javascript"):
            _Embedder(self.unit, path, self.warnings).script(data.decode("utf-8", "replace"))
        if kind in ("text/css", "text/javascript", "application/javascript", "text/html"):
            kind += ";charset=utf-8"
        return f"data:{kind};base64,{base64.b64encode(data).decode('ascii')}"

    def css(self, text: str) -> str:
        def swap(match):
            link = next((g for g in match.groups() if g is not None), None)
            found = self.address(link) if link is not None else None
            if not found:
                return match.group(0)
            return f'url("{found}")' if match.group(0)[:1] != "@" else f'@import url("{found}")'

        def strings(match):
            whole = match.group(0)
            return whole[:10] + SET_ITEM.sub(swap, whole[10:-1]) + ")"

        return IMAGE_SET.sub(strings, CSS_LINK.sub(swap, text))

    def script(self, text: str) -> None:
        for link in IMPORT.findall(text):
            self.warn(link, "a script of an embedded page cannot import (put the module in the version)")

    def attribute(self, tag: str, name: str, value: str) -> str:
        """The value an attribute of a start tag gets."""
        if name == "style":
            return self.css(value)
        if name in ("srcset", "imagesrcset"):
            found = [(url, self.address(url) or url, size or "") for url, size in CANDIDATE.findall(value)]
            if all(url == new for url, new, _ in found):
                return value
            return ", ".join(new + size for _, new, size in found)
        if tag == "use" and name in ("href", "xlink:href"):
            # A browser does not load a `data:` address here, so embedding the file would not help.
            if value.strip() and not REMOTE.match(value.strip()):
                self.warn(value, "an embedded page cannot load (put the symbol in the version)")
            return value
        linked = name in ("src", "poster", "background") or (tag == "object" and name == "data")
        linked = linked or (tag in ("link", "image", "feimage", "script") and name in ("href", "xlink:href"))
        return (self.address(value) or value) if linked else value

    def html(self, document: str) -> str:
        parser = _Tags(self, document)
        try:
            parser.feed(document)
            parser.close()
        except AssertionError:  # what Python's parser raises for some broken markup
            self.warnings.add(f"{self.file} cannot be read as HTML: the files it links are not all embedded.")
        out, done = [], 0
        for start, end, text in parser.edits:
            out += [document[done:start], text]
            done = end
        return "".join(out) + document[done:]


class _Tags(HTMLParser):
    """The parts of a document to replace, as (start, end, text): each start tag with a link to embed, and each style
    sheet. Everything else stays as it is written."""

    def __init__(self, embedder: _Embedder, document: str):
        super().__init__(convert_charrefs=False)
        self.embedder, self.edits, self.inside = embedder, [], ""
        self.lines = [0, *(m.end() for m in re.finditer("\n", document))]

    def replace(self, old: str, new: str) -> None:
        line, column = self.getpos()
        start = self.lines[line - 1] + column
        if new != old:
            self.edits.append((start, start + len(old), new))

    def handle_starttag(self, tag, attrs):
        self.inside = tag if tag in ("style", "script") else ""
        changed = [(n, v if v is None else self.embedder.attribute(tag, n, v)) for n, v in attrs]
        if changed != attrs:
            raw = self.get_starttag_text()
            written = "".join(f" {n}" if v is None else f' {n}="{html.escape(v)}"' for n, v in changed)
            self.replace(raw, f"<{tag}{written}{'/' if raw.endswith('/>') else ''}>")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.inside = ""

    def handle_endtag(self, tag):
        self.inside = ""

    def handle_data(self, data):
        if self.inside == "style":
            self.replace(data, self.embedder.css(data))
        elif self.inside == "script":
            self.embedder.script(data)


def version_data(unit: Unit, version: dict, warnings: list) -> dict:
    """One version as the page loads it: `srcdoc` (its HTML) for a file, `src` for an address."""
    label = str(version["label"])
    if isinstance(version.get("address"), str):
        warnings.append(
            f"{version['address']} is loaded when the page is viewed: it shows only while that address answers."
        )
        return {"label": label, "src": version["address"]}
    file = version.get("file")
    path = version_path(file)
    data, reason = _read(unit, path)
    if reason:
        problem = f"{file} is {reason}."
        warnings.append(problem)
        shown = html.escape(problem, quote=False)
        return {"label": label, "srcdoc": f"<p style='font:16px sans-serif;padding:1em'>{shown}</p>"}
    missed: set = set()
    doc = _Embedder(unit, path, missed).html(data.decode("utf-8", "replace"))
    warnings.extend(sorted(missed))
    return {"label": label, "srcdoc": doc}


def data_of(unit: Unit) -> tuple[dict, list]:
    """What the page shows, and what to warn about."""
    head = read_head(unit)
    warnings: list = []
    listed = head.get("versions") if isinstance(head.get("versions"), list) else []
    versions = [version_data(unit, v, warnings) for v in listed if isinstance(v, dict) and "label" in v]
    listed = head.get("widths") if isinstance(head.get("widths"), list) else []
    widths = [w for w in listed if isinstance(w, str) and SIZE.fullmatch(w)] or list(DEFAULTS)
    title, question = head.get("title"), head.get("question")
    data = {
        "title": title if isinstance(title, str) and title else "Versions",
        "question": question if isinstance(question, str) else "",
        "sizes": sizes(widths),
        "versions": versions,
    }
    return data, warnings


REPORTED: set = set()  # the warnings `serve` has printed, as (unit, warning): each is printed once


@page.serve_guard("design-better")  # so that `serve` warns as it starts, before any page asks for the data
def load(unit: Unit) -> dict:
    """`/data`: a head or a version that cannot be read is an `error` the page shows, never a failed request. `serve`
    prints what `render` warns about."""
    try:
        data, warnings = data_of(unit)
    except Refused as error:
        return {"error": str(error), "title": "Versions", "question": "", "sizes": [], "versions": []}
    for warning in warnings:
        if (unit.path, warning) not in REPORTED:
            REPORTED.add((unit.path, warning))
            print(f"warning: {warning}", file=sys.stderr, flush=True)
    return data


def revision(unit: Unit) -> str:
    """What the page reloads on: the head, and every file of the unit, since a version may embed any of them. The log
    and the page `render` writes are left out: neither changes what a version shows."""
    try:
        head = read_head(unit)
    except Refused:
        return "missing"
    own = {os.path.join(unit.path, name) for name in (page.LOG, PAGE)}
    files = sorted(page.unit_files(unit.path).items())
    changed = [f"{path}:{stat}" for path, stat in files if path not in own and not path.endswith(".tmp")]
    return page.revision_of(json.dumps(head, sort_keys=True), *changed)


def static_data(unit: Unit, run: cli.Run) -> dict:
    """What `render` embeds: the page's data, once no version is a file the page itself owns; each warning is printed."""
    data, warnings = data_of(unit)
    listed = read_head(unit).get("versions")
    for version in listed if isinstance(listed, list) else []:
        named = version_path(version.get("file")) if isinstance(version, dict) else None
        if is_page(named):
            raise Refused(f"{unit.label}: {page_reason(named)}. set {unit.label} canvas")
    for warning in warnings:
        run.err(f"warning: {warning}")
    return data


def heading(data) -> tuple[object, object]:
    """The banner: the canvas's title, and the question to the user, else what the canvas is for."""
    return data.get("title"), page.banner.text(data.get("question")) or "Compare the versions side by side"


SPEC = page.PageSpec(
    skill="design-better",
    heading=heading,
    title="Versions",
    agent="agent",
    main="design/canvas.html",
    load=load,
    events="canvas-events.schema.json",
    assets={"/canvas.css": "design/canvas.css", "/canvas.js": "design/canvas.js"},
    css=("/canvas.css",),
    js=("/canvas.js",),
    capabilities=("pins", "accept", "approve"),
    methods=("verdict",),
    empty="Nothing yet. Click any part of a version to comment on it, or write to the agent below.",
    revision=revision,
    static_data=static_data,
)


def register(skill: Skill) -> None:
    page.register(skill, SPEC)

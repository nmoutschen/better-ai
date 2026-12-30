"""The shell: what a skill fills in the shared page, and the page as it is served or written to a file."""

from __future__ import annotations

import contextlib
import html
import json
import os
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from .. import cli, resources, schema
from ..paths import Refused, Unit
from ..skill import Skill
from . import banner, theme
from .conversation import Conversation, load_docs

QUIET_AFTER = timedelta(minutes=30)  # how long an agent at work may go without a record before its page says so
# What each shared capability lets the page send, and which of those events the agent tracks with a status.
CAPABILITIES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "pins": (("comment", "delete"), ("comment",)),  # numbered pins on the page, and taking a comment back
    "accept": (("accept", "reopen"), ()),  # the user accepts what the agent finished, or puts it back
    "decisions": (("answer",), ("answer",)),  # the user answers a decision question
    "confirm": (("confirm",), ()),  # the user confirms a requirement in the wording shown: no reply needed (D8)
    "approve": (("approve",), ("approve",)),  # the user approves, or asks for a review again
}
CONTENT_TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
}
SHARED_ASSETS = {"/page.js": "page/page.js", "/page.css": "page/page.css"}
# Shared files a page links only if it lists them in its `js`, before its own script: viewport.js is the shared pan and
# zoom.
SHARED_SCRIPTS = {"/viewport.js": "page/viewport.js"}


@dataclass(frozen=True)
class PageSpec:
    """What a skill fills in the shared page; the docstring of page/__init__.py describes each field."""

    title: str
    agent: str
    main: str
    load: Callable[[Unit], dict]
    skill: str = ""
    heading: Callable[[Mapping[str, Any]], tuple[object, object]] | None = None
    events: str | None = None
    assets: Mapping[str, str] = field(default_factory=dict)
    css: tuple[str, ...] = ()
    js: tuple[str, ...] = ()
    capabilities: tuple[str, ...] = ()
    methods: tuple[str, ...] = ()
    items: tuple[str, ...] | None = None
    empty: str | None = None
    rendered: str = "index.html"
    static_data: Callable[[Unit, cli.Run], Mapping[str, Any]] | None = None
    aside: str | None = None
    revision: Callable[[Unit], str] | None = None
    stopped: Callable[[Unit], bool] | None = None
    tick: Callable[[Unit, Conversation], None] | None = None
    old_count: Callable[[Unit], int] | None = None
    problems: Callable[[Unit], list[schema.Error]] | None = None
    keep_data: bool = False
    downloads: Mapping[str, Callable[[Unit], tuple[str, bytes]]] = field(default_factory=dict)

    def sendable(self) -> tuple[str, ...]:
        """The events the page may send: notes, and those of each capability and of `methods`."""
        return tuple(
            dict.fromkeys(["note", *(m for c in self.capabilities for m in CAPABILITIES[c][0]), *self.methods])
        )

    def tracked(self) -> tuple[str, ...]:
        """The events the agent tracks with a status."""
        if self.items is not None:
            return self.items
        return tuple(dict.fromkeys(["note", *(m for c in self.capabilities for m in CAPABILITIES[c][1])]))

    def table(self) -> dict[str, str]:
        """URL path to bundled file, for every file the page serves besides the shell."""
        return {**SHARED_ASSETS, **SHARED_SCRIPTS, **self.assets}


PAGES: dict[str, PageSpec] = {}


def register(skill: Skill, spec: PageSpec) -> PageSpec:
    """Register a skill's page. A spec that names an unknown capability, an asset that is not in its table or has no known
    content type, or a bundled file that is not there is a bug in the source, found here and not by a user."""
    if spec.skill != skill.name or spec.heading is None:
        raise ValueError(f"{skill.name}: a page names its skill and gives its heading")
    for name in spec.capabilities:
        if name not in CAPABILITIES:
            raise ValueError(f"{skill.name}: unknown page capability {name!r}")
    for url, name in spec.assets.items():
        if not url.startswith("/") or ".." in url or os.path.splitext(url)[1] not in CONTENT_TYPES:
            raise ValueError(f"{skill.name}: asset {url!r} is not a path with a known file type")
        if url in SHARED_ASSETS or url in SHARED_SCRIPTS:
            raise ValueError(f"{skill.name}: asset {url!r} is the shared page's own")
        if not resources.exists(name):
            raise ValueError(f"{skill.name}: asset {url!r} names {name!r}, which is not bundled")
    for url in (*spec.css, *spec.js):
        if url not in spec.assets and url not in SHARED_SCRIPTS:
            raise ValueError(f"{skill.name}: {url!r} is linked but not in the asset table")
    if not resources.exists(spec.main):
        raise ValueError(f"{skill.name}: the main section {spec.main!r} is not bundled")
    if spec.aside and not resources.exists(spec.aside):
        raise ValueError(f"{skill.name}: the side section {spec.aside!r} is not bundled")
    PAGES[skill.name] = spec
    return spec


def spec_of(skill: Skill) -> PageSpec:
    spec = PAGES.get(skill.name)
    if spec is None:
        raise Refused(f"{skill.name} has no page")
    return spec


def _named_in(ident: Any, prefixes: tuple[str, ...]) -> str | None:
    """The agent an id carries after one of the prefixes: `analyst-2` in `E-analyst-2-3` for the prefix `E-`."""
    if isinstance(ident, str):
        for prefix in prefixes:
            rest = ident[len(prefix) :]
            if ident.startswith(prefix) and "-" in rest:
                return rest.rsplit("-", 1)[0]
    return None


def _written_at(record: Mapping[str, Any]) -> datetime | None:
    try:
        return datetime.strptime(record["at"], schema.TIME).replace(tzinfo=timezone.utc)
    except (KeyError, TypeError, ValueError):
        return None


def last_word(records: Iterable[Any], agent: str, id_prefixes: tuple[str, ...] = ()) -> datetime | None:
    """An agent's last word: the latest `at` among the records whose `by` is the agent, or None. Every page that says
    an agent has gone quiet reads it from here, and compares it with QUIET_AFTER. A board whose records another agent
    rewrites names the agent in the id too: with `id_prefixes` (`("E-", "S-")`), a record whose id is a prefix, the
    agent's name and a number counts as the agent's."""
    latest = None
    for record in records:
        if not isinstance(record, Mapping):
            continue
        if record.get("by") != agent and (not id_prefixes or _named_in(record.get("id"), id_prefixes) != agent):
            continue
        at = _written_at(record)
        if at is not None and (latest is None or at > latest):
            latest = at
    return latest


def last_words(records: Iterable[Any], agents: Iterable[str]) -> dict[str, str | None]:
    """Each agent's last word as a page's data gives it: the time in the form of `at`, or None. The records are read
    once, however many agents there are."""
    found: dict[str, datetime | None] = dict.fromkeys(agents)
    for record in records:
        by = record.get("by") if isinstance(record, Mapping) else None
        if not isinstance(by, str) or by not in found:
            continue
        at, latest = _written_at(record), found[by]
        if at is not None and (latest is None or at > latest):
            found[by] = at
    return {agent: at.strftime(schema.TIME) if at else None for agent, at in found.items()}


def page_data(data: Mapping[str, Any], spec: PageSpec | None = None) -> dict:
    """What every page's data holds besides its own: `quiet_after`, the seconds of QUIET_AFTER, and `heading`, the
    banner's title and sub-title, from the skill's `heading`."""
    out = {**data, "quiet_after": int(QUIET_AFTER.total_seconds())}
    if spec is not None:
        out["heading"] = banner.heading(spec.heading, data)
    return out


def old_format_count(unit: Unit, docs: dict[str, dict], cutoff: str | None) -> int:
    """How many lines of the unit are in the format before this change (kept as is): the one count a served page and a
    rendered page show. A unit that cannot be read counts none."""
    notices: list[schema.Error] = []
    with contextlib.suppress(OSError, Refused):
        schema.check_paths([unit.path], docs=docs, now=None, cutoff=cutoff, notices=notices)
    return len(notices)


OLD_NOTE = '<p class="oldnote" id="oldnote" role="status" hidden></p>'


def old_note_text(count: int) -> str:
    """The words of the count, the same as page.js writes on a served page."""
    noun = "record" if count == 1 else "records"
    return f"{count} {noun} in the format before this change: kept as is, not converted."


def with_old_note(unit: Unit, page_html: str) -> str:
    """A page written by `render`, with the unit's old-format count filled into it, so it shows without a script."""
    count = old_count_of(unit)
    if not count or OLD_NOTE not in page_html:
        return page_html
    return page_html.replace(OLD_NOTE, f'<p class="oldnote" id="oldnote" role="status">{old_note_text(count)}</p>', 1)


def old_count_of(unit: Unit) -> int:
    """The old-format count for a page written by `render`: the skill's own `old_count`, which knows it from what `load`
    read, else `old_format_count` for the unit's skill and this build's cutoff."""
    known = spec_of(unit.skill).old_count
    if known:
        return known(unit)
    return old_format_count(unit, load_docs(unit.skill), resources.build_info().cutoff)


# ---------------------------------------------------------------- the shell


def _json_for_html(value: Any) -> str:
    """JSON that sits in a <script> element: `<`, `>` and `&` escaped, so nothing in it can end the element."""
    return json.dumps(value).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


THEME_URL = "/theme.css"


def shell(spec: PageSpec, served: bool = True) -> str:
    """The page: shell.html with the page's main section and bundled files, and constants escaped. Never record data."""
    title, agent = html.escape(spec.title), html.escape(spec.agent)
    empty = spec.empty or f"Nothing yet. Write to the {spec.agent} below."
    active = theme.active()
    config = {"title": spec.title, "agent": spec.agent, "capabilities": list(spec.capabilities)}
    fills = {
        "%%TITLE%%": title,
        "%%AGENT%%": agent,
        "%%EMPTY%%": html.escape(empty),
        "%%STYLES%%": "\n".join(f'<link href="{html.escape(url)}" rel="stylesheet">' for url in spec.css),
        "%%SCRIPTS%%": "\n".join(f'<script src="{html.escape(url)}"></script>' for url in spec.js),
        "%%CONFIG%%": _json_for_html(config),
        "%%MAIN%%": resources.read_text(spec.main),
        "%%BANNER%%": banner.html(spec.skill, spec.title, "", "Loading…"),
        "%%ICON%%": banner.icon_link(spec.skill),
        "%%ASIDE%%": resources.read_text(spec.aside) if spec.aside else "",
        # The brand theme, after page.css; nothing at all for n14n, so the page is as it was.
        "%%THEME%%": f'\n<link href="{THEME_URL}" rel="stylesheet">' if active.path else "",
        "%%FONTS%%": theme.link_tags(active, served),
    }
    text = resources.read_text("page/shell.html")
    # One pass over the shell, so a value that holds a marker is not filled in again.
    parts = text.split("%%")
    out = [parts[0]]
    for index in range(1, len(parts), 2):
        marker = f"%%{parts[index]}%%"
        out.append(fills.get(marker, marker))
        out.append(parts[index + 1] if index + 1 < len(parts) else "")
    return "".join(out)


def static_page(spec: PageSpec, data: Mapping[str, Any]) -> str:
    """The page as one file that opens without a server: the shell with each style sheet and script it links written
    into it, and `data`, what the page would fetch from /data, in a JSON element with the id `page-data`. What the user
    writes in it stays in the page; nothing reaches the agent."""
    text = shell(spec, served=False)
    styles = theme.css(theme.active(), served=False)
    if styles:  # the theme's colours and font names; its font files stay on the agent's machine
        text = text.replace(f'<link href="{THEME_URL}" rel="stylesheet">', f"<style>\n{styles}</style>", 1)
    for url in ("/page.css", *spec.css, "/page.js", *spec.js):
        body = resources.read_text(spec.table()[url])
        if url.endswith(".css"):
            if "</style" in body.lower():
                raise ValueError(f"{url} holds a closing tag that would end its element")
            tag, inline = f'<link href="{html.escape(url)}" rel="stylesheet">', f"<style>\n{body}\n</style>"
        else:
            script = body.replace("</", "<\\/")  # a script cannot end its own element
            tag, inline = f'<script src="{html.escape(url)}"></script>', f"<script>\n{script}\n</script>"
        if tag not in text:
            raise ValueError(f"the shell does not link {url}")
        text = text.replace(tag, inline, 1)
    config = '<script type="application/json" id="page-config">'
    return text.replace(
        config,
        f'<script type="application/json" id="page-data">{_json_for_html(page_data(data, spec))}</script>\n{config}',
        1,
    )


def use_theme(run: cli.Run) -> theme.Theme:
    """The theme of this command, read now so that a theme that is not valid refuses before anything is written; its
    pairs of colours under 4.5:1 are warnings on stderr. Read again by each command, even one run in the same process."""
    theme.set_active(None)
    active = theme.active()
    theme.report(active, run.err)
    return active

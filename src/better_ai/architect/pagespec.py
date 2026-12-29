"""The architecture page on the shared shell: its main section, its own stylesheet and script, and what it loads."""

from __future__ import annotations

import hashlib

from .. import page, paths, resources
from ..paths import Unit
from . import SKILL, model
from .commands import RENDER_FOLDER, static_data


def load(unit: Unit) -> dict:
    return model.load(unit)


def revision(unit: Unit) -> str:
    """What the page reloads on: the unit's record files, the design document and the repo standards they name, and the
    page's own files. The conversation is not in it."""
    digest = hashlib.sha256()
    for name in model.named_files(unit):
        try:
            digest.update(paths.read_repo_file(unit, name))
        except (OSError, paths.Refused):
            digest.update(b"-")
    for name in model.FILES:
        try:
            digest.update(paths.read_bytes(unit, name))
        except (OSError, paths.Refused):
            digest.update(b"-")
    for name in ("architect/page.html", "architect/page.js", "architect/page.css"):
        digest.update(resources.read_bytes(name))
    return digest.hexdigest()


def heading(data) -> tuple[object, object]:
    """The banner: the design's title, and its summary, else the request it answers."""
    return data.get("title"), page.banner.text(data.get("summary")) or data.get("request")


SPEC = page.register(
    SKILL,
    page.PageSpec(
        skill=SKILL.name,
        heading=heading,
        title="Architecture design",
        agent="architect",
        main="architect/page.html",
        aside="page/agents.html",
        load=load,
        events="architect-events.schema.json",
        assets={"/architect.css": "architect/page.css", "/architect.js": "architect/page.js"},
        css=("/architect.css",),
        js=("/viewport.js", "/architect.js"),
        capabilities=("pins", "accept", "confirm", "approve"),
        empty="Click a box, arrow or step to comment on it, or write to the architect below.",
        revision=revision,
        rendered=f"{RENDER_FOLDER}/index.html",
        static_data=static_data,
    ),
)

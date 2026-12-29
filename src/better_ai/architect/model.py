"""What the architecture page shows, read from a change folder: the records of each file, checked one by one, the
diagram's parts and their fingerprints, the fingerprints of the requirements and of each section of the design document,
what changed since the last review, and which perspectives must run again.

`load(unit)` is the page's payload and never raises for a bad file: what is wrong is in `errors`, each with its file,
line, field and reason, and a bad record stays on the page without the fields that failed. `read_folder` is the same
read for the commands (`review`, `specs`, `render`).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from .. import paths, resources, schema
from ..paths import Unit
from . import checks, diagram
from .checks import is_logic

FILES = (
    "architect.json",
    "design.json",
    "requirements.jsonl",
    "perspectives.jsonl",
    "findings.jsonl",
    "reviews.jsonl",
    "decisions.jsonl",
    "spec.jsonl",
    "agents.jsonl",
)
CHECKED_ONLY = ("conversation.jsonl",)  # the page's log: checked here, read by the page module
TABS = ("requirements", "containers", "flows", "perspectives", "decisions", "spec")


def require(condition, message):
    if not condition:
        raise ValueError(message)


class Reader:
    """Reads the files of one change folder record by record through `schema.read_records`: the records come back, and
    each invalid one goes to `errors` with its file, line, field, reason and, if it parsed, its `by`."""

    def __init__(self, unit: Unit):
        self.unit, self.errors, self.cache = unit, [], {}
        self.docs = schema.docs_for("architect")
        self.now, self.cutoff = datetime.now(timezone.utc), resources.cutoff()

    def error(self, name, line, field, message):
        self.errors.append({"file": name, "line": line, "field": field, "message": message})

    def records(self, name: str, keep_invalid: bool = False) -> list:
        """The records of one file, in line order; with `keep_invalid`, a record with errors stays without the fields
        that failed, so the page can show what it can of it."""
        read = schema.read_records(self.unit, name, self.docs, self.cache, self.now, self.cutoff, keep_invalid)
        self.errors += read.errors
        return read.records


def blank(name: str, errors: list) -> dict:
    return {
        "errors": errors,
        "architect": {},
        "design": None,
        "parts": {},
        "hashes": {},
        "before": {},
        "requirements": [],
        "perspectives": [],
        "findings": [],
        "reviews": [],
        "decisions": [],
        "spec": [],
        "agents": [],
        "texts": {},
        "reads": {},
        "name": name,
    }


def read_design(reader: Reader):
    """The design as far as it is usable, with its parts and their fingerprints; no design if it cannot be drawn."""
    records = reader.records("design.json", keep_invalid=True)
    if not os.path.lexists(reader.unit.path / "design.json"):
        reader.error("design.json", 1, "(file)", "missing file")
    design = records[0] if records else None
    if design is None:
        return None, {}, ({}, {})
    drawn = {"containers": design.get("containers"), "flows": design.get("flows") or []}
    if design.get("alternatives"):
        drawn["alternatives"] = design["alternatives"]
    usable = diagram.without_nulls(drawn)
    if not isinstance(usable.get("containers"), dict):
        return None, {}, ({}, {})
    try:
        parts, hashes, before = diagram_parts(usable)
        return usable, parts, (hashes, before)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
        reader.error("design.json", 1, "(diagram)", str(exc))
        return None, {}, ({}, {})


def read_folder(unit: Unit) -> dict:
    """Read and validate the folder's files, record by record: the records, the diagram's parts, and `errors`."""
    try:
        reader = Reader(unit)
    except schema.SchemaError as exc:
        return blank(unit.slug, [{"file": "schemas", "line": 1, "field": "(schemas)", "message": str(exc)}])
    meta = reader.records("architect.json", keep_invalid=True)
    if not os.path.lexists(unit.path / "architect.json"):
        reader.error("architect.json", 1, "(file)", "missing file")
    architect = meta[0] if meta else {}
    design, parts, (hashes, before) = read_design(reader)
    data = blank(unit.slug, reader.errors)
    data.update(architect=architect, design=design, parts=parts, hashes=hashes)
    for name in FILES[2:]:
        data[Path(name).stem] = reader.records(name, keep_invalid=True)
    for name in CHECKED_ONLY:
        reader.records(name)
    data["texts"], before_texts = text_hashes(unit, architect, data["requirements"], reader)
    data["before"] = {**before, **before_texts}
    data["reads"] = read_hashes(unit, design, data["perspectives"])
    return data


fingerprint = schema.fingerprint  # the shared one: canonical JSON without `at` and `by`


def stored_fingerprint(value) -> str:
    """The fingerprint as reviews recorded it before the shared one, kept only so that a review written then still
    matches what it reviewed. Never written again."""
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def document_sections(text: str) -> dict[str, str]:
    """The sections of a Markdown document by their `## ` heading; what comes before the first is under `(start)`. A
    heading inside a fenced code block is text, and a heading used twice is numbered from its second use: `Risks (2)`."""
    sections: dict[str, list[str]] = {"(start)": []}
    current, fence = "(start)", None
    for line in text.splitlines():
        stripped = line.lstrip()
        if fence is None and stripped[:3] in ("```", "~~~"):
            fence = stripped[:3]
        elif fence is not None and stripped.startswith(fence):
            fence = None
        elif fence is None and line.startswith("## "):
            heading = line[3:].strip().rstrip("#").strip() or "(untitled)"
            current, n = heading, 1
            while current in sections:
                n += 1
                current = f"{heading} ({n})"
            sections[current] = []
            continue
        sections[current].append(line)
    return {heading: "\n".join(lines).strip() for heading, lines in sections.items()}


def text_label(key: str) -> str:
    """A key of a review's `texts` or `reads` in words, such as `section:<heading>` or `requirement:<id>`."""
    kind, _, name = key.partition(":")
    words = {"section": "Design section", "requirement": "Requirement", "group": "Group", "flow": "Flow"}
    return f"{words.get(kind, 'Standard')} {name}"


def document_text(unit: Unit, architect: dict, reader: Reader) -> str | None:
    """The text of the design document architect.json names; None if it names none, or one the source-file-exists
    check refuses (that check reports why)."""
    document = architect.get("document")
    name = document.get("file") if isinstance(document, dict) else None
    if not isinstance(name, str) or not name:
        return None
    try:
        return checks.read_repo_file(unit.root, name).decode("utf-8")
    except (paths.Refused, FileNotFoundError, IsADirectoryError):
        return None
    except (OSError, UnicodeDecodeError) as exc:
        reader.error("architect.json", 1, "document.file", f"cannot be read: {paths.reason(exc)}")
        return None


def text_hashes(
    unit: Unit, architect: dict, requirements: list, reader: Reader
) -> tuple[dict[str, str], dict[str, str]]:
    """The fingerprint of each requirement, without when and by whom it was written, and of each section of the design
    document: a review records them, so a change to either makes the review due again. Also the same in the form
    reviews stored before the shared fingerprint (`stored_fingerprint`)."""
    values = {
        f"requirement:{r['id']}": {k: v for k, v in r.items() if k not in ("at", "by")}
        for r in requirements
        if isinstance(r.get("id"), str)
    }
    text = document_text(unit, architect, reader)
    if text is not None:
        values.update((f"section:{heading}", body) for heading, body in document_sections(text).items())
    return (
        {key: fingerprint(value) for key, value in values.items()},
        {key: stored_fingerprint(value) for key, value in values.items()},
    )


def read_hashes(unit: Unit, design: dict | None, perspectives: list) -> dict[str, str]:
    """The fingerprint of what else a reviewer reads, besides the parts, the requirements and the design document: each
    group and each flow apart from its steps, for every perspective, and each repo standard, for the perspective of its
    own reviewer. The order of members and of participants means nothing, so it is not in them; the order of the steps
    is in the order of a review's `hashes` (see `moved_steps`)."""
    values: dict[str, object] = {}
    for group in groups_of(design):
        values[f"group:{group['id']}"] = {**group, "members": sorted(map(str, list_of(group, "members")))}
    for flow in (design or {}).get("flows", []):
        own = {key: value for key, value in flow.items() if key not in ("steps", "nodes", "edges")}
        if not is_logic(flow):
            own["participants"] = sorted(flow["participants"], key=lambda participant: participant["id"])
        values[f"flow:{flow['id']}"] = own
    for perspective in perspectives:
        name = standard_file(perspective)
        if name and perspective.get("applies") is True and isinstance(perspective.get("id"), str):
            with contextlib.suppress(OSError, paths.Refused):
                content = checks.read_repo_file(unit.root, name)
                values[f"standard:{perspective['id']}"] = hashlib.sha256(content).hexdigest()
    return {key: fingerprint(value, drop=()) for key, value in values.items()}


def groups_of(design: dict | None) -> list[dict]:
    """The groups of a design that have an id: a group that is not valid may have lost it."""
    groups = list_of((design or {}).get("containers", {}), "groups")
    return [group for group in groups if isinstance(group, dict) and isinstance(group.get("id"), str)]


def standard_file(perspective: dict) -> str | None:
    """The file of the repo standard a perspective reviews against; None for a built-in perspective."""
    source = perspective.get("from")
    name = source.get("file") if isinstance(source, dict) and source.get("type") == "standard" else None
    return name if isinstance(name, str) and name else None


def named_files(unit: Unit) -> list[str]:
    """The files of the repository that the records name and the page depends on: the design document and the repo
    standards. Read without checking the records, since the page asks often."""
    records = []
    for name in ("architect.json", "perspectives.jsonl"):
        with contextlib.suppress(OSError, paths.Refused, ValueError):
            text = paths.read_bytes(unit, name).decode("utf-8")
            records += (
                [json.loads(line) for line in text.splitlines() if line.strip()]
                if name[-1] == "l"
                else [json.loads(text)]
            )
    records = [record for record in records if isinstance(record, dict)]
    document = next((record["document"] for record in records if isinstance(record.get("document"), dict)), {})
    return [name for name in (document.get("file"), *map(standard_file, records)) if isinstance(name, str) and name]


def read_labels(design: dict | None, perspectives: list) -> dict[str, str]:
    """The keys of `read_hashes` in words."""
    return {
        **{f"group:{group['id']}": f"Group {text_of(group, 'label', group['id'])}" for group in groups_of(design)},
        **{
            f"flow:{flow['id']}": f"Flow {text_of(flow, 'name', flow['id'])}"
            for flow in (design or {}).get("flows", [])
        },
        **{f"standard:{p['id']}": f"Standard {standard_file(p)}" for p in perspectives if standard_file(p)},
    }


def step_label_numbers(flow, states, nodes):
    """The number of each step for its label: the one of the first version after the change that draws it, else the one
    Before gives it."""
    numbers = [diagram.step_numbers(flow, state, nodes) for state in (*states[1:], states[0])]
    return [next((n for n in column if n), "") for column in zip(*numbers, strict=True)]


def diagram_parts(design):
    """Index the same boxes, arrows and steps across all versions for links and comments, with each part's
    fingerprint, and the same in the form reviews stored before the shared fingerprint."""
    parts, hashes, before = {}, {}, {}
    states = [state for state, _ in diagram.versions(design)]

    def add(key, item, part):
        require(key not in parts, f"duplicate diagram part {key!r}")
        parts[key] = {**part, "key": key}
        hashes[key] = fingerprint(item, drop=())
        before[key] = stored_fingerprint(item)

    def ids(view, kind, ident):
        return [diagram.part_id(f"{view}-{state}", kind, ident) for state in states]

    groupings = ["systems", *(key for key, _ in diagram.overlays(design))]

    def container_ids(kind, ident):
        """A box or an arrow is drawn once per grouping of the Containers view."""
        return [diagram.part_id(diagram.container_prefix(s, g), kind, ident) for g in groupings for s in states]

    nodes = {node["id"]: node for node in design["containers"]["nodes"]}
    for ident, node in nodes.items():
        add(
            f"box:{ident}",
            node,
            {
                "label": node["label"],
                "kind": "box",
                "ids": container_ids("box", ident),
                "view": "containers",
                "icon": diagram.glyph(node["kind"]),
            },
        )
    for edge in design["containers"].get("edges", []):
        ident = edge["id"]
        route = f"{nodes[edge['from']]['label']} to {nodes[edge['to']]['label']}"
        add(
            f"edge:{ident}",
            edge,
            {
                "label": f"{route}: {edge.get('label', '')}",
                "route": route,
                "kind": "edge",
                "view": "containers",
                "ids": container_ids("edge", ident),
            },
        )
    for i, flow in enumerate(design["flows"], 1):
        view = f"flow{i}"  # the drawing's own name for the flow; no stored key uses it
        if is_logic(flow):
            logic_parts(flow, view, nodes, add, ids)
            continue
        participants = {p["id"]: nodes[p["box"]]["label"] for p in flow["participants"]}
        for participant in flow["participants"]:
            parts[f"box:{participant['box']}"]["ids"].extend(ids(view, "box", participant["id"]))
        for step, number in zip(flow["steps"], step_label_numbers(flow, states, nodes), strict=True):
            ident = step["id"]
            route = f"{participants[step['from']]} to {participants[step['to']]}"
            description = f"{step.get('label', '')} (Flows, step {number})"
            add(
                f"step:{flow['id']}/{ident}",
                step,
                {
                    "label": f"{route}: {description}",
                    "description": description,
                    "kind": "step",
                    "ids": ids(view, "step", ident),
                    "view": "flows",
                    "mark": f"{view}:step:{ident}",
                },
            )
    return parts, hashes, before


def logic_parts(flow, view, boxes, add, ids):
    """The nodes and edges of a logic flow, each a step of its flow: a node by its label, an edge by the labels of its
    ends and its own."""
    nodes = {node["id"]: node for node in flow["nodes"]}

    def name(node):
        if node["type"] == "start":
            return "Start"
        actor = boxes.get(node.get("by"))
        return node.get("label", "") + (f" ({actor['label']})" if actor else "")

    for item in [*flow["nodes"], *flow["edges"]]:
        ident = item["id"]
        if "type" in item:
            description = f"{name(item)} (Flows, {flow['name']})"
            label = description
        else:
            route = f"{name(nodes[item['from']])} to {name(nodes[item['to']])}"
            description = f"{item.get('label', '')} (Flows, {flow['name']})"
            label = f"{route}: {description}"
        add(
            f"step:{flow['id']}/{ident}",
            item,
            {
                "label": label,
                "description": description,
                "kind": "step",
                "ids": ids(view, "step", ident),
                "view": "flows",
                "mark": f"{view}:step:{ident}",
            },
        )


def _changed(now: dict, previous: dict, before: dict | None) -> list[str]:
    """The keys whose fingerprint differs from the one a review recorded, in either form it may have recorded."""
    before = before or {}
    return [
        key
        for key in dict.fromkeys((*now, *previous))
        if previous.get(key) != now.get(key) and (key not in before or previous.get(key) != before[key])
    ]


def changed_parts(data, review):
    """The parts that changed since a review, and the steps of a sequence flow that stand in another order."""
    previous = review["hashes"] if review else {}
    changed = _changed(data["hashes"], previous, data["before"])
    return list(dict.fromkeys(changed + moved_steps(data["design"], previous)))


def moved_steps(design, previous):
    """The steps of each sequence flow that have another place among the steps a review also covered: its `hashes` hold
    them in the order they had."""
    moved = []
    for flow in (design or {}).get("flows", []):
        if not is_logic(flow):
            now = [key for key in (f"step:{flow['id']}/{step['id']}" for step in flow["steps"]) if key in previous]
            kept = set(now)
            then = [key for key in previous if key in kept]
            moved += [key for key, earlier in zip(now, then, strict=True) if key != earlier]
    return moved


def changed_texts(texts, review, before=None):
    """The requirements and design sections that changed since a review; none for a review that recorded no texts."""
    previous = review.get("texts") if review else None
    if previous is None:
        return []
    return _changed(texts, previous, before)


def changed_reads(reads, review, perspective=None):
    """The groups, flows and standards that changed since a review, or only what the reviewer of `perspective` reads of
    them; none for a review that did not record them."""
    previous = review.get("reads") if review else None
    if previous is None:
        return []
    keys = _changed(reads, previous, None)
    return [
        key
        for key in keys
        if perspective is None or key == f"standard:{perspective}" or not key.startswith("standard:")
    ]


def render_diagrams(design, marks):
    """The drawings of each version: the containers, each flow with how each version shows it (`current`, `new` or
    `removed`), and an empty drawing in a version that does not draw it, and the containers in each other grouping
    the design uses (Trust, Where it runs)."""
    try:
        layout = diagram.layout({**design, "findings": marks})
        states = [state for state, _ in diagram.versions(design)]
        containers = {s: diagram.svg_containers(layout, s) for s in states}
        overlays = [
            {"id": key, "name": name, "drawings": {s: diagram.svg_containers(layout, s, key) for s in states}}
            for key, name in diagram.overlays(design)
        ]
        flows = [
            {
                "name": flow["name"],
                "status": {s: diagram.appearance(flow, s) for s in states if diagram.visible(flow, s)},
                "versions": {
                    s: diagram.svg_flow(flow, s, layout, f"flow{i}") if diagram.visible(flow, s) else "" for s in states
                },
            }
            for i, flow in enumerate(design["flows"], 1)
        ]
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"design.json:1: {exc}") from exc
    return containers, flows, overlays


def text_of(record, key, default=""):
    value = record.get(key)
    return value if isinstance(value, str) else default


def list_of(record, key):
    value = record.get(key)
    return value if isinstance(value, list) else []


def shown(record, **defaults):
    """A record as the page draws it: the fields it has, and a harmless default for each one it lost to an error."""
    record = {k: v for k, v in record.items() if v is not None}  # an optional field that is null is absent
    return {**{k: v for k, v in defaults.items() if k not in record}, **record}


REQUIREMENT_KINDS = ("functional", "quality", "constraint")


def requirement_order(requirement):
    """Where a requirement sits on the page: by kind, then by the number in its ID (F2 before F10), whatever the order of
    the lines; a record whose kind or ID is not valid goes after the valid ones, in line order."""
    kind, ident = requirement["kind"], requirement.get("id", "")
    number = re.fullmatch(r"[A-Z]+([0-9]+)", ident) if isinstance(ident, str) else None
    if kind not in REQUIREMENT_KINDS or number is None:
        return len(REQUIREMENT_KINDS), float("inf")
    return REQUIREMENT_KINDS.index(kind), int(number[1])


def model(data):
    """What the page shows: the records, the diagrams with the findings marked, what changed since the last review and
    which perspectives must run again, and `errors`. It draws what it is given: a record that is not valid arrives
    without the fields that failed."""
    errors = list(data["errors"])
    design, parts = data["design"], data["parts"]
    reviews = [
        shown(r, perspectives=[], changed=[], hashes={}, labels={}, texts=None, reads=None) for r in data["reviews"]
    ]
    review = reviews[-1] if reviews else None
    texts = data.get("texts", {})
    before = data.get("before", {})
    reads = data.get("reads", {})
    changes = dict.fromkeys(changed_parts(data, review) if design else [])
    changes.update(
        dict.fromkeys(changed_texts(texts, review, before) + (changed_reads(reads, review) if design else []))
    )
    known = set(parts)
    for recorded in reviews:
        known.update(recorded["hashes"])
    marks, findings_by_perspective = {}, {}
    findings = [shown(f, perspective="", parts=[], text="", confirmed=False, status="open") for f in data["findings"]]
    for finding in findings:
        keys = {part for group in finding["parts"] for part in group.split("+") if part in known}
        findings_by_perspective.setdefault(finding["perspective"], set()).update(keys)
        if review:
            for key in sorted(keys.intersection(parts)):
                target = parts[key].get("mark", key.removeprefix("box:"))
                marks.setdefault(target, []).append([finding["id"], finding["text"], finding["perspective"]])
        finding["handled_by"] = finding.get("handled_by") if finding["status"] == "handled" else None

    with_findings = set().union(*findings_by_perspective.values())
    last_reviews, labels = {}, {}
    for recorded in reviews:
        labels.update(recorded["labels"])
        for ident in recorded["perspectives"]:
            last_reviews[ident] = recorded
    labels.update((key, part["label"]) for key, part in parts.items())
    labels.update(read_labels(design, data["perspectives"]))

    perspectives = [
        shown(p, name=p["id"], applies=False, why="", **{"from": {"type": "missing"}}) for p in data["perspectives"]
    ]
    rerun = []
    for perspective in perspectives:
        if perspective["applies"] is not True or not design:
            continue
        ident = perspective["id"]
        last = last_reviews.get(ident)
        own_findings = findings_by_perspective.get(ident, set())
        affected = (
            [key for key in changed_parts(data, last) if key in own_findings or key not in with_findings]
            if last
            else []
        )
        rewritten = changed_texts(texts, last, before) + changed_reads(reads, last, ident)
        if last is None or affected or rewritten:
            rerun.append(ident)
            changes.update(dict.fromkeys(affected + rewritten))
    states = diagram.versions(design) if design else [("before", "Before")]
    versions = [{"id": state, "name": name} for state, name in states]
    containers, flows, overlays = {version["id"]: "" for version in versions}, [], []
    if design:
        try:
            containers, flows, overlays = render_diagrams(design, marks)
        except ValueError as exc:
            errors.append({"file": "design.json", "line": 1, "field": "(diagram)", "message": str(exc)})
    meta = data["architect"]
    requirements = [shown(r, kind="", text="", source={"type": "missing"}) for r in data["requirements"]]
    requirements.sort(key=requirement_order)  # stable: equal keys keep their line order
    return {
        "errors": errors,
        "title": text_of(meta, "title", data["name"]),
        "summary": text_of(meta, "summary"),
        "request": text_of(meta.get("request") if isinstance(meta.get("request"), dict) else {}, "text"),
        "scope": text_of(meta, "scope"),
        "accepted": [t for t in list_of(meta, "accepted") if t in TABS],
        "requirements": [{**req, "wording": hashlib.sha256(req["text"].encode()).hexdigest()} for req in requirements],
        "perspectives": perspectives,
        "findings": findings,
        "reviews": reviews,
        "decisions": [shown(d, title="", drivers=[], chosen="", rejected=[], drawback="") for d in data["decisions"]],
        "spec": [shown(r, statement="", source=None, checked_by="") for r in data["spec"]],
        # The agents at work: the side column lists them.
        "agents": [
            shown(a, name="", what="", task="")
            for a in data["agents"]
            if a.get("status") == "running" and isinstance(a.get("at"), str)
        ],
        "parts": parts,
        "since": list(changes),
        "removed": [key for key in changes if key not in parts and key not in texts and key not in reads],
        "change_labels": {key: labels.get(key) or text_label(key) for key in changes},
        "removed_labels": {key: labels.get(key, key) for key in known if key not in parts},
        "rerun": rerun,
        "versions": versions,
        "alternatives": design.get("alternatives", []) if design else [],
        "containers": containers,
        "overlays": overlays,
        "flows": flows,
    }


def load(unit: Unit) -> dict:
    """The page's payload for a unit. A bad file is in `errors`; a failure in this code is a bug, not an error."""
    return model(read_folder(unit))

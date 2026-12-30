"""Fuzz tests for show-better (#177, S7, S27): random valid data for every kind, random valid canvases, and random small
damage to a valid spec, all from fixed seeds.

- Kinds: for every kind in the registry, data from the kind's own `sample()`, data generated from the kind's `SCHEMA`
  and `LIMITS`, and a sample with its text replaced by random text (ordinary words, runs of W and M) and its numbers by
  random numbers. Each case is drawn at the preferred size and at a random frame 240-1600 wide. A case that
  `spec.problems` accepts must draw without a scene problem and without a text cut with an ellipsis; nothing may raise.
- Canvases: up to 12 components of mixed kinds in up to 4 groups, up to 10 labelled links, random moves, boxes, deletes
  and fills. A spec that `spec.problems` accepts must give page data with no overlap of computed placements, every link
  ending at its target with room for the arrowhead, and a standalone file with the data inline.
- Validators: a valid spec with a field dropped, a wrong type, an unknown kind, a value out of range, a huge string or
  deep nesting must pass or give error lines naming a field, never raise.

A pull request runs a sample of the cases (`tests/sweep.py`), `BETTER_AI_SWEEP=full` runs every case. A failing case
prints its kind, seed and index; `replay_kind(kind, source, index)` and `random_canvas(seed)` redraw it.

Run with `python3 tests/run.py test_show_fuzz`.
"""

import contextlib
import copy
import functools
import json
import math
import random
import sys
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
import sweep  # noqa: E402
from show_fuzz_known import KNOWN  # noqa: E402

from better_ai import schema  # noqa: E402
from better_ai.show import canvas, registry, spec  # noqa: E402
from better_ai.show import scene as sc  # noqa: E402

SEED = 20261128
SOURCES = ("sample", "schema", "perturbed")
PER_SOURCE = 40  # cases of one source of one kind
DRAWN = 8  # cases of each source that the generator test counts
CANVASES = 150  # random canvases
MUTATIONS = 300  # damaged specs
WORDS = (
    "cost time review round finding source value total share rate model agent page canvas group result change "
    "interview survey quarter budget release defect user session policy report"
).split()
RUNS = ("W", "M", "WW", "MMM", "WMWMWM", "WWWWWWWWWWWW", "MMMMMMMMMMMMMMMMMMMM")
LONG = 10_000
DATE = "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
REFERS = ("from", "to", "actor")  # fields whose text names the `id` of another item of the data


# ---------------------------------------------------------------- random data from a schema


def text(rng, most, words_limit=False):
    """Random text of at most `most` characters (`most` words if `words_limit`): ordinary words, runs of W and M, or
    both."""
    if most <= 0:
        return ""
    if words_limit:
        return " ".join(rng.choice(WORDS) for _ in range(rng.randint(1, most)))
    style = rng.choice(("words", "runs", "mixed", "max"))
    target = most if style == "max" else rng.randint(1, most)
    out = ""
    while len(out) < target:
        if style == "words" or (style in ("mixed", "max") and rng.random() < 0.5):
            piece = rng.choice(WORDS)
        else:
            piece = rng.choice(RUNS)
        out += (" " if out else "") + piece
    out = out[:target].rstrip()
    return out or rng.choice(WORDS)[:most]


def number(rng, schema_, whole):
    low, high = schema_.get("minimum"), schema_.get("maximum")
    if schema_.get("exclusiveMinimum") is not None:
        low = schema_["exclusiveMinimum"] + 1
    pick = rng.random()
    if low is None and high is None:
        if pick < 0.1:
            return 0
        if pick < 0.3:
            return rng.choice((-1, -7, -250, -3_000_000))
        if pick < 0.45:
            return rng.choice((10**6, 10**9, 10**12, 3 * 10**15))
        if whole:
            return rng.randint(1, 1000)
        return round(rng.uniform(0, 1000), rng.choice((0, 1, 3)))
    low = -1000 if low is None else low
    high = max(low, low + 10**6) if high is None else high
    value = rng.choice((low, high, (low + high) / 2, rng.uniform(low, high)))
    if whole:
        return int(min(max(round(value), math.ceil(low)), math.floor(high)))
    return round(min(max(value, low), high), rng.choice((0, 1, 3)))


class Maker:
    """Random values of a kind's schema, inside its limits."""

    def __init__(self, module, rng):
        self.rng = rng
        self.root = module.SCHEMA
        self.limits = registry.limits_of(module)

    def ref(self, node):
        if "$ref" not in node:
            return node
        target = node["$ref"]
        if target == "#":
            return self.root
        return self.root["$defs"][target.rsplit("/", 1)[1]]

    def make(self, node, key=None, depth=0, small=False):
        rng = self.rng
        node = self.ref(node)
        if "enum" in node:
            return rng.choice(node["enum"])
        if "const" in node:
            return node["const"]
        for name in ("oneOf", "anyOf"):
            if name in node:
                return self.make(rng.choice(node[name]), key, depth, small)
        kind = node.get("type")
        if isinstance(kind, list):
            kind = rng.choice([k for k in kind if k != "null"] or kind)
        if kind == "object" or "properties" in node:
            out = {}
            required = set(node.get("required", ()))
            for name, child in node.get("properties", {}).items():
                if name in required or rng.random() < 0.6:
                    out[name] = self.make(child, name, depth + 1, small)
            return out
        if kind == "array":
            cap = node.get("maxItems", 20)
            if key in self.limits and key != "items":
                cap = min(cap, self.limits[key])
            else:
                cap = min(cap, self.limits["items"])
            low = min(node.get("minItems", 0), cap)
            if depth > 4 or small:
                cap = low  # inside a very long list, the shortest lists
            count = rng.choice((low, cap, rng.randint(low, cap), rng.randint(low, min(cap, low + 3))))
            return [self.make(node.get("items", {}), None, depth + 1, small or count > 20) for _ in range(count)]
        if kind == "string" and node.get("pattern") == DATE:
            return f"{rng.randint(1990, 2030):04d}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
        if kind == "string":
            most = node.get("maxLength", 40)
            words = key in registry.WORDS
            if key in self.limits and key != "items":
                most = min(most, self.limits[key])
            out = text(rng, most, words)
            while len(out) < node.get("minLength", 0):
                out += rng.choice(WORDS)
            return out
        if kind == "integer":
            return number(rng, node, True)
        if kind == "number":
            return number(rng, node, False)
        if kind == "boolean":
            return rng.random() < 0.5
        return None


def repaired(data, rng):
    """`data` with each `id` made unique, each field that names an id (`from`, `to`, `actor`, the items of a `nodes`
    list) naming one that exists, and an interval's `from` not after its `to`. The schema alone cannot say these."""
    ids = []

    def collect(value):
        if isinstance(value, dict):
            if isinstance(value.get("id"), str):
                value["id"] = f"{value['id'][:36]}~{len(ids)}"
                ids.append(value["id"])
            for v in value.values():
                collect(v)
        elif isinstance(value, list):
            for v in value:
                collect(v)

    collect(data)
    if not ids:
        return data

    def refer(value, key=None):
        if isinstance(value, dict):
            for k, v in list(value.items()):
                if k in REFERS and isinstance(v, str):
                    value[k] = rng.choice(ids)
                elif k == "nodes" and isinstance(v, list) and all(isinstance(x, str) for x in v):
                    value[k] = [rng.choice(ids) for _ in v]
                else:
                    refer(v, k)
            if isinstance(value.get("from"), str) and isinstance(value.get("to"), str) and key == "interval":
                value["from"], value["to"] = sorted((value["from"], value["to"]))
        elif isinstance(value, list):
            for v in value:
                refer(v)

    refer(data)
    return data


def unique(values, rng):
    """`values` (text or numbers) with no value twice."""
    seen, out = set(), []
    for n, v in enumerate(values):
        if v in seen:
            v = f"{str(v)[:18]}~{n}"
        seen.add(v)
        out.append(v)
    return out


def repair_series(data, rng):
    """line and multiples: each x once, each series a value for each x, a note on a series at an x."""
    data["x"] = unique(data["x"], rng)
    n = len(data["x"])
    for series in data["series"]:
        values = series["values"]
        series["values"] = (values + [rng.randint(0, 100) for _ in range(n)])[:n]
    names = [s.get("id") or s["label"] for s in data["series"]]
    for note in data.get("notes", []):
        note["line"] = rng.choice(names)
        note["at"] = rng.choice(data["x"])


def repair_bars(data, rng):
    """bars: a value or segments for each item, one segment for each category, `change` naming two items."""
    categories = data.get("categories")
    items = data["items"]
    for item in items:
        if item.get("segments") is not None and categories:
            item.pop("value", None)
            item["segments"] = [rng.randint(0, 50) for _ in categories]
        else:
            item.pop("segments", None)
            if item.get("value") is None and rng.random() < 0.8:
                item["value"] = rng.randint(0, 100)
            elif item.get("value") is None:
                item["value"] = None
    labels = unique([i["label"] for i in items], rng)
    for item, label in zip(items, labels, strict=True):
        item["label"] = label
    if "change" in data:
        if len(items) >= 2:
            data["change"] = {"from": labels[0], "to": labels[1]}
        else:
            del data["change"]


def repair_matrix(data, rng):
    """matrix: one cell for each option in each row."""
    n = len(data["options"])
    uses = [u["id"] for u in data.get("uses", [])]
    rows = [row for group in data["groups"] for row in group["rows"]]
    for row, label in zip(rows, unique([r["label"] for r in rows], rng), strict=True):
        row["label"] = label
    for group in data["groups"]:
        for row in group["rows"]:
            if "tags" in row:
                row["tags"] = rng.sample(uses, min(len(row["tags"]), len(uses)))
                if not row["tags"]:
                    del row["tags"]
            cells = row["cells"]
            while len(cells) < n:
                cells.append({"mark": rng.choice(("yes", "partly", "no", "unknown"))})
            del cells[n:]


def repair_table(data, rng):
    """table: one cell for each column in each row."""
    n = len(data["columns"])
    for row in data["rows"]:
        while len(row) < n:
            row.append(rng.choice(("a", 3, "b 2")))
        del row[n:]


def repair_route(data, rng):
    """route: links between two different nodes, once each, and a path of different nodes along links."""
    ids = [n["id"] for n in data["nodes"]]
    path = rng.sample(ids, rng.randint(2, min(len(ids), 6)))
    pairs = list(zip(path, path[1:], strict=False))
    while len(pairs) < len(data["links"]):
        a, b = rng.sample(ids, 2)
        if (a, b) not in pairs and (b, a) not in pairs:
            pairs.append((a, b))
        elif len(pairs) >= len(ids) * (len(ids) - 1) // 2:
            break
    links = data["links"]
    while len(links) < len(pairs):
        links.append({"from": "", "to": ""})
    for link, (a, b) in zip(links, pairs, strict=False):
        link["from"], link["to"] = a, b
    del links[len(pairs) :]
    data["path"]["nodes"] = path


REPAIRS = {
    "route": repair_route,
    "line": repair_series,
    "multiples": repair_series,
    "bars": repair_bars,
    "matrix": repair_matrix,
    "table": repair_table,
}


def perturb(value, rng, module, key=None):
    """`value` with every free text replaced by random text of up to its limit, and every number by a random number of
    the same sort. Names that other fields point at, and the words the kind reads, stay as they are."""
    limits = registry.limits_of(module)
    if isinstance(value, dict):
        return {k: perturb(v, rng, module, k) for k, v in value.items()}
    if isinstance(value, list):
        return [perturb(v, rng, module, None) for v in value]
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, str):
        if key in ("id", "from", "to", "unit", "mark", "kind", "style", "side", "dir", "direction") or key is None:
            return value
        if rng.random() < 0.3:
            return value
        most = limits.get(key, 40)
        return text(rng, most if key not in registry.WORDS else most, key in registry.WORDS)
    if isinstance(value, (int, float)) and rng.random() < 0.7:
        scaled = value * rng.choice((0, 0.1, 0.5, 2, 10, 1000)) if value else rng.choice((0, 1, 5))
        return int(scaled) if isinstance(value, int) else round(scaled, 3)
    return value


# ---------------------------------------------------------------- the kinds


def case_rng(kind, source, index):
    return random.Random(f"{SEED}:{kind}:{source}:{index}")


def record_of(kind, data):
    return {
        "type": "canvas",
        "at": "2026-11-28T10:00:00Z",
        "by": "fuzz",
        "format": 1,
        "title": "t",
        "subtitle": "q",
        "lang": "en",
        "groups": [{"id": "g", "title": "G"}],
        "components": [{"id": "c", "group": "g", "kind": kind, "point": "p", "source": "s", "data": data}],
        "links": [],
    }


def accepts(kind, data):
    return not spec.problems(record_of(kind, data), [])


TRIES = {"sample": 1, "schema": 12, "perturbed": 8}


def draw_case(kind, source, index):
    """`(data, rng)` of one case. Each case has its own random stream, so a case is redrawn from its three names. A
    source that is refused is drawn again, up to a few times: the case is the first draw `spec.problems` accepts, or the
    last one. Drawn once per process: the tests share the data and must not change it; `rng` is each caller's own."""
    data, state = drawn(kind, source, index)
    rng = random.Random()
    rng.setstate(state)
    return data, rng


@functools.cache
def drawn(kind, source, index):
    """`draw_case`'s data, and the state its random stream is in after drawing it."""
    module = registry.KINDS[kind]
    rng = case_rng(kind, source, index)
    for _ in range(TRIES[source]):
        if source == "sample":
            data = module.sample(rng)
        elif source == "schema":
            data = repaired(Maker(module, rng).make(module.SCHEMA), rng)
            if kind in REPAIRS:
                REPAIRS[kind](data, rng)
        else:
            data = perturb(module.sample(rng), rng, module)
        if accepts(kind, data):
            break
    return data, rng.getstate()


def points_of(data):
    """The ids an item of the data holds, for the point."""
    found = []

    def walk(value):
        if isinstance(value, dict):
            if isinstance(value.get("id"), str):
                found.append(value["id"])
            for v in value.values():
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)

    walk(data)
    return found


def frames_of(module, rng):
    """The preferred size, and two random frames from the preferred width to 1600 wide (D21: a kind is never given a
    frame narrower than its SIZE) with a height in the preferred shape."""
    w, h = module.SIZE
    out = [sc.Box(0, 0, w, h)]
    for _ in range(2):
        width = rng.randint(w, 1600)
        out.append(sc.Box(0, 0, width, max(240, round(width * h / w * rng.uniform(0.7, 1.3)))))
    return out


def cut(scene):
    """The texts of a scene that end in an ellipsis."""
    return [s.text for s in scene.shapes if isinstance(s, sc.Text) and s.text.rstrip().endswith(("…", "..."))]


def check_case(kind, source, index):
    """Draw one case. Returns `None` if `spec.problems` refuses the data (the case does not count), else the list of
    what is wrong with the drawings (empty when all is right). An exception is not caught."""
    module = registry.KINDS[kind]
    data, rng = draw_case(kind, source, index)
    if not accepts(kind, data):
        return None
    data = spec.without_nulls(data)  # the page reads the spec without its nulls
    wrong = []
    ids = points_of(data)
    for frame in frames_of(module, rng):
        for point in ([], rng.sample(ids, min(2, len(ids)))):
            scene = module.scene(data, frame, point)
            for line in sc.problems(scene):
                wrong.append(f"frame {frame.w}x{frame.h}, point {point}: {line}")
            for t in cut(scene):
                wrong.append(f"frame {frame.w}x{frame.h}: text ends in an ellipsis: {t!r}")
            sc.to_svg(scene, "label")
    for width in (24, 72, 160):
        for markdown in (False, True):
            lines = module.text(data, width, markdown)
            if not all(isinstance(line, str) for line in lines):
                wrong.append(f"text({width}, {markdown}) holds a line that is not text")
    return wrong


def kind_cases():
    """`(kind, source, index)` of every case. The first case of each kind and source that `spec.problems` accepts comes
    first, so that the sample of a pull request draws it."""
    names = sorted(registry.KINDS)
    return [(k, s, i) for k in names for s in SOURCES for i in range(PER_SOURCE)]


def counted(kind, source, index):
    return accepts(kind, draw_case(kind, source, index)[0])


def stub_kind(scene):
    """A kind module whose scene is `scene(data, frame, point)`, for tests of the oracle."""
    return types.SimpleNamespace(
        KIND="stub",
        SIZE=(400, 300),
        LIMITS={},
        SCHEMA={"type": "object"},
        check=lambda data, where: [],
        scene=scene,
        text=lambda data, width, markdown: [],
        sample=lambda rng: {},
    )


@contextlib.contextmanager
def accepted_stub(scene):
    """The stub kind in the registry, with the check accepting its data: the check itself refuses a scene that collides,
    which would leave the oracle nothing to see."""
    with (
        mock.patch.dict(registry.KINDS, {"stub": stub_kind(scene)}),
        mock.patch.object(spec, "problems", return_value=[]),
    ):
        yield


def gap_scene(data, frame, point):
    out = sc.Scene(frame)
    out.add(sc.Text(20, 50, "hello", 14))
    out.add(sc.Text(20 + sc.text_width("hello", 14) + 2, 50, "world", 14))
    return out


def crossing_scene(data, frame, point):
    out = sc.Scene(frame)
    out.add(sc.Rect(100, 100, 60, 60))
    out.add(sc.Line(50, 130, 250, 130))
    return out


def clean_scene(data, frame, point):
    out = sc.Scene(frame)
    out.add(sc.Text(20, 50, "hello", 14))
    out.add(sc.Rect(100, 100, 60, 60))
    return out


class Oracle(unittest.TestCase):
    """The fuzz suite finds a defect only if its oracle does: `scene.problems` and `check_case` must report the defects
    they are there for."""

    def test_scene_problems_reports_texts_two_units_apart_and_a_line_through_a_rect(self):
        frame = sc.Box(0, 0, 400, 300)
        self.assertTrue(any("within 4 units" in line for line in sc.problems(gap_scene(None, frame, []))))
        self.assertTrue(sc.problems(crossing_scene(None, frame, [])))
        self.assertEqual(sc.problems(clean_scene(None, frame, [])), [])

    def test_check_case_reports_what_the_scene_does_wrong(self):
        for scene, phrase in ((gap_scene, "within 4 units"), (crossing_scene, "")):
            with accepted_stub(scene):
                wrong = check_case("stub", "sample", 0)
            with self.subTest(scene=scene.__name__):
                self.assertTrue(wrong, "check_case saw nothing wrong")
                self.assertTrue(all(phrase in line for line in wrong))

    def test_check_case_is_silent_on_a_clean_scene(self):
        with accepted_stub(clean_scene):
            self.assertEqual(check_case("stub", "sample", 0), [])

    def test_check_case_reports_a_text_cut_with_an_ellipsis(self):
        def cut_scene(data, frame, point):
            out = sc.Scene(frame)
            out.add(sc.Text(20, 50, "a long label cut…", 14))
            return out

        with accepted_stub(cut_scene):
            wrong = check_case("stub", "sample", 0)
        self.assertTrue(any("ellipsis" in line for line in wrong), wrong)


class Kinds(unittest.TestCase):
    """Every kind of the registry, on random valid data (S7)."""

    def test_every_case_is_replayable(self):
        a, _ = draw_case("bars", "schema", 3)
        b, _ = drawn.__wrapped__("bars", "schema", 3)
        self.assertEqual(a, b)

    def test_the_generators_make_data_the_check_accepts(self):
        """A generator whose data `spec.problems` refuses tests nothing. Every kind must count samples and perturbed
        samples. The schema source repairs the references between fields and the dates, so that it counts for every kind."""
        counted = {}
        for kind in sorted(registry.KINDS):
            for source in SOURCES:
                counted[kind, source] = sum(accepts(kind, draw_case(kind, source, i)[0]) for i in range(DRAWN))
        for kind in sorted(registry.KINDS):
            with self.subTest(kind=kind):
                self.assertEqual(counted[kind, "sample"], DRAWN)
                self.assertGreaterEqual(counted[kind, "schema"], 1, f"no schema data accepted in {DRAWN}")
                self.assertGreaterEqual(
                    counted[kind, "perturbed"], 1, f"{counted[kind, 'perturbed']} of {DRAWN} accepted"
                )

    def test_the_schema_source_reaches_the_limits_of_a_matrix(self):
        """The schema generator makes a matrix with as many groups as its limit, and the check accepts it."""
        cap = registry.limits_of(registry.KINDS["matrix"])["groups"]
        reached = [i for i in range(60) if len(draw_case("matrix", "schema", i)[0]["groups"]) == cap]
        self.assertTrue(reached, f"no matrix of {cap} groups in 60 draws")
        self.assertTrue(any(counted("matrix", "schema", i) for i in reached), "the matrices at the limit are refused")

    def test_random_valid_data_draws_cleanly(self):
        every = [c for c in kind_cases() if sweep.full() or c[2] < 8]
        for kind, source, index in sweep.cases([c for c in every if counted(*c)], key=lambda c: c[:2]):
            with self.subTest(kind=kind, source=source, index=index):
                try:
                    wrong = check_case(kind, source, index)
                except Exception as error:
                    self.fail(f"kind={kind} seed={SEED}:{source} index={index} raised {type(error).__name__}: {error}")
                phrase = KNOWN.get((kind, source, index))
                name = f"kind={kind} seed={SEED}:{source} index={index}"
                if wrong and phrase is None:
                    self.fail(f"{name}\n  " + "\n  ".join(wrong[:6]))
                if phrase is not None and not wrong:
                    self.fail(f"{name} is clean now: remove it from KNOWN")
                if phrase is not None and any(phrase not in line for line in wrong):
                    other = [line for line in wrong if phrase not in line]
                    self.fail(f"{name} fails, but not only with {phrase!r}:\n  " + "\n  ".join(other[:4]))


# ---------------------------------------------------------------- canvases


def words(rng, most):
    return text(rng, most).capitalize()


def overlap(a, b, gap=0.0):
    return a.x < b.x + b.w + gap and b.x < a.x + a.w + gap and a.y < b.y + b.h + gap and b.y < a.y + a.h + gap


def rect(r):
    return sc.Box(r["x"], r["y"], r["w"], r["h"])


def random_canvas(seed, kinds=None):
    """A canvas that `spec.problems` accepts, and a log: up to 12 components of mixed kinds in up to 4 groups, up to 10
    labelled links, and moves, boxes, deletes and fills. Moved components and boxes are put in free space."""
    rng = random.Random(f"{SEED}:canvas:{seed}")
    names = sorted(kinds or registry.KINDS)
    groups = [{"id": f"g{i}", "title": words(rng, rng.choice((6, 20, 40)))} for i in range(rng.randint(1, 4))]
    components = []
    for i in range(rng.randint(len(groups), 12)):
        kind = rng.choice(names)
        module = registry.KINDS[kind]
        data = module.sample(rng)
        if rng.random() < 0.3:
            data = perturb(data, rng, module)
            probe = {"components": [{"id": "c", "group": "g", "kind": kind, "data": data}], "groups": [{"id": "g"}]}
            if spec.problems(probe, []):
                data = module.sample(rng)
        components.append(
            {
                "id": f"c{i}",
                "group": groups[i]["id"] if i < len(groups) else rng.choice(groups)["id"],
                "kind": kind,
                "point": words(rng, rng.choice((20, 60, 119))) + ".",
                "source": words(rng, 50),
                "data": data,
            }
        )
    links = [
        {
            "from": rng.choice(components)["id"],
            "to": rng.choice(components)["id"],
            "label": text(rng, rng.choice((6, 14, 40))),
        }
        for _ in range(rng.randint(0, 10))
    ]
    record = {
        "type": "canvas",
        "at": "2026-11-28T10:00:00Z",
        "by": "fuzz",
        "format": 1,
        "title": words(rng, 60) + ".",
        "subtitle": words(rng, 60) + "?",
        "lang": rng.choice(("en", "fr", "de")),
        "groups": groups,
        "components": components,
        "links": links,
    }
    events = []
    if rng.random() < 0.7:
        sizes = {c["id"]: (c["w"], c["h"]) for c in canvas.page_data(spec.without_nulls(record), [])["components"]}
        fixed = []

        def free_spot(w, h):
            for _ in range(200):
                x, y = rng.randint(40, 5000), rng.randint(40, 4000)
                spot = sc.Box(x, y, w, h)
                if not any(overlap(spot, other, 100) for other in fixed):
                    fixed.append(spot)
                    return x, y
            return None

        filled = set()
        for b in range(rng.choice((0, 1, 2, 3))):
            free = [c for c in components if c["id"] not in filled]
            chosen = rng.choice(free) if free and rng.random() < 0.4 else None
            if chosen is not None:
                cw, ch = sizes[chosen["id"]]
                w, h = math.ceil(cw * rng.uniform(0.3, 1.4)), math.ceil(ch * rng.uniform(0.3, 1.4))
            else:
                w, h = rng.randint(200, 900), rng.randint(200, 700)
            spot = free_spot(w, h)
            if spot is None:
                continue
            events.append({"type": "box", "id": f"b{b}", "x": spot[0], "y": spot[1], "w": w, "h": h, "note": "here"})
            if chosen is not None:
                chosen["fills"] = f"b{b}"
                filled.add(chosen["id"])
            elif rng.random() < 0.4:
                events.append({"type": "delete", "to": f"b{b}"})
        for c in components:
            if c["id"] not in filled and rng.random() < 0.15:
                spot = free_spot(*sizes[c["id"]])
                if spot is not None:
                    events.append({"type": "move", "component": c["id"], "x": spot[0], "y": spot[1]})
    return record, events


@functools.cache
def valid_canvas(seed):
    """`(record, events, refused)`: the random canvas with the `fills` the check refuses taken off (a box too small or
    too narrow for its component's drawing). `refused` lists `(component id, line)` for each. Any other refusal is the
    generator's fault and is left in, for the test to report. Made once per process: the tests share it and must not
    change it."""
    record, events = random_canvas(seed)
    refused = []
    for field, line in spec.problems(record, events):
        for c in record["components"]:
            index = record["components"].index(c)
            if c.get("fills") is not None and field.startswith(f"components[{index}]"):
                refused.append((c["id"], f"{field}: {line}"))
                c.pop("fills")
                break
    return record, events, refused


def on_edge(point, box, tol=0.5):
    x, y = point
    in_x = box.x - tol <= x <= box.x + box.w + tol
    in_y = box.y - tol <= y <= box.y + box.h + tol
    on_x = abs(x - box.x) <= tol or abs(x - (box.x + box.w)) <= tol
    on_y = abs(y - box.y) <= tol or abs(y - (box.y + box.h)) <= tol
    return in_x and in_y and (on_x or on_y)


def whole_scene(data, titles=()):
    """The canvas as one scene: each component, box and group outline as a rect, each group title as text, each link as
    a path with its arrowhead and each label as text."""
    out = sc.Scene(sc.Box(0, 0, data["size"]["w"], data["size"]["h"]))
    for r in data["components"] + data["boxes"]:
        out.add(sc.Rect(r["x"], r["y"], r["w"], r["h"]))
    for title in titles:
        out.add(title)
    for link in data["links"]:
        out.add(sc.Path([tuple(p) for p in link["path"]], arrow=True))
        out.add(sc.Text(link["label_at"][0], link["label_at"][1], link["label"], 14))
    return out


def canvas_wrong(record, events):
    """What is wrong with the page data of an accepted canvas, as lines."""
    wrong = []
    record = spec.without_nulls(record)  # the page reads the spec without its nulls
    data = canvas.page_data(record, events)
    boxes = spec.live_boxes(events)
    by_id = {c["id"]: c for c in record["components"]}
    filling = {c["id"] for c in record["components"] if c.get("fills") in boxes}
    computed = [c for c in data["components"] if not c["moved"] and c["id"] not in filling]
    fixed = [c for c in data["components"] if c["moved"] or c["id"] in filling] + data["boxes"]
    outlines = {g["id"]: rect(g) for g in data["groups"]}
    for i, a in enumerate(computed):
        for b in computed[i + 1 :]:
            if overlap(rect(a), rect(b)):
                wrong.append(f"components {a['id']} and {b['id']} overlap")
        for b in fixed:
            if overlap(rect(a), rect(b)):
                wrong.append(f"component {a['id']} overlaps {b.get('id')}")
        for gid, outline in outlines.items():
            if gid != by_id[a["id"]]["group"] and overlap(rect(a), outline):
                wrong.append(f"component {a['id']} overlaps the outline of group {gid}")
    where = {c["id"]: rect(c) for c in data["components"]}
    if len(data["links"]) != len(record["links"]):
        wrong.append("a link is missing from the page data")
    for link in data["links"]:
        path = link["path"]
        if len(path) < 2:
            wrong.append(f"link {link['from']}->{link['to']} has no run")
            continue
        if not on_edge(path[0], where[link["from"]]):
            wrong.append(f"link {link['from']}->{link['to']} does not start at its source")
        if not on_edge(path[-1], where[link["to"]]):
            wrong.append(f"link {link['from']}->{link['to']} does not end at its target")
        if not link["label"]:
            wrong.append(f"link {link['from']}->{link['to']} has no label")
    titles = canvas.place(record, events).titles
    wrong += [f"scene: {line}" for line in sc.problems(whole_scene(data, titles))]
    covered = [("component " + c["id"], rect(c)) for c in data["components"]]
    covered += [("box " + b["id"], rect(b)) for b in data["boxes"]]
    covered += [("group title", sc.shape_box(t)) for t in titles]
    for link in data["links"]:
        label = sc.shape_box(sc.Text(link["label_at"][0], link["label_at"][1], link["label"], 14))
        for name, box in covered:
            if overlap(label, box):
                wrong.append(f"the label of link {link['from']}->{link['to']} lies over {name}")
    page = canvas.standalone(record, events)
    if not isinstance(page, str) or not page.lstrip().lower().startswith("<!doctype html"):
        wrong.append("standalone is not an html file")
    else:
        for c in data["components"]:
            if c["id"] not in page:
                wrong.append(f"standalone lacks component {c['id']}")
    return wrong


class Canvases(unittest.TestCase):
    """Random valid canvases (S27)."""

    def test_random_canvases_place_route_and_export_cleanly(self):
        for seed in sweep.cases(range(CANVASES), key=lambda s: s // 10):
            with self.subTest(seed=seed):
                try:
                    record, events, _ = valid_canvas(seed)
                    problems = spec.problems(record, events)
                    self.assertEqual(problems, [], f"the generator made a canvas the check refuses (seed {seed})")
                    wrong = canvas_wrong(record, events)
                except AssertionError:
                    raise
                except Exception as error:
                    self.fail(f"canvas seed={SEED}:{seed} raised {type(error).__name__}: {error}")
                if wrong:
                    self.fail(f"canvas seed={SEED}:{seed}\n  " + "\n  ".join(wrong[:8]))

    def test_a_box_too_small_for_its_component_is_refused_by_name(self):
        """Boxes from 0.3 of the component's size reach the refusal: some canvases have a fill that is refused, and
        the refusal names the filling component and the box."""
        seeds = list(sweep.cases(range(CANVASES), key=lambda s: s // 10))
        if not sweep.full():
            seeds += range(CANVASES, CANVASES + 60)
        found = 0
        for seed in seeds:
            refused = valid_canvas(seed)[2]
            if not refused:
                continue
            components = random_canvas(seed)[0]["components"]  # with the fills the refusal is about
            ids = [c["id"] for c in components]
            for ident, line in refused:
                found += 1
                at = ids.index(ident)
                with self.subTest(seed=seed, component=ident):
                    self.assertRegex(line, rf"^components\[{at}\]\.data: .*box '{components[at]['fills']}'")
        self.assertTrue(found, "no random fill was too small: the box sizes do not reach the refusal")

    def test_the_standalone_file_holds_the_data_inline(self):
        record, events, _ = valid_canvas(7)
        page = canvas.standalone(record, events)
        data = canvas.page_data(spec.without_nulls(record), events)
        for c in data["components"]:
            self.assertIn(c["id"], page)
        self.assertNotIn("http://localhost", page)


# ---------------------------------------------------------------- validators

PATH = Path(".show/fuzz/spec.json")
NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)


def shapes_in(value, path=()):
    """Every path into a JSON value, with the value there; a value nested deeper than 12 is not entered."""
    yield path, value
    if len(path) > 12:
        return
    if isinstance(value, dict):
        for k, v in value.items():
            yield from shapes_in(v, path + (k,))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from shapes_in(v, path + (i,))


def deep(n):
    out = "x"
    for _ in range(n):
        out = [out]
    return out


RANDOM_OPS = ("drop", "type", "range", "huge", "deep", "empty", "unknown")
# Damage that a spec never survives: the class, and the field a refusal names (`{i}` is the component or link hit).
ALWAYS = {
    "unknown_kind": "components[{i}].kind",
    "missing_link": "links[{i}].from",
    "duplicate_id": "components[{i}].id",
    "unknown_group": "components[{i}].group",
    "text_over_limit": "components[{i}].point",
    "list_over_limit": "components[{i}].data",
}
OPS = RANDOM_OPS + tuple(ALWAYS)


def over_limit_list(component):
    """The path of a list in the component's data that can be made longer than its limit, with that limit."""
    module = registry.KINDS.get(component["kind"])
    limits = registry.limits_of(module)
    for path, value in shapes_in(component["data"]):
        if isinstance(value, list) and path and isinstance(path[-1], str) and value:
            key = path[-1]
            cap = limits[key] if key in limits and key != "items" else limits["items"]
            return path, cap
    return None


def always(record, rng, op):
    """Apply one damage that always invalidates the spec. Returns the field a refusal must name, or None if the spec has
    nothing to apply it to."""
    components = record["components"]
    i = rng.randrange(len(components))
    if op == "unknown_kind":
        components[i]["kind"] = rng.choice(("nope", "deck", "svg", "Bars", "bar", "", 7, None))
    elif op == "missing_link":
        record["links"].append({"from": "zz", "to": components[0]["id"], "label": "x"})
        i = len(record["links"]) - 1
    elif op == "duplicate_id":
        components.append(copy.deepcopy(components[i]))
        i = len(components) - 1
    elif op == "unknown_group":
        components[i]["group"] = "no-such-group"
    elif op == "text_over_limit":
        components[i]["point"] = "W" * (registry.LIMITS["point"] + 50)
    else:
        found = over_limit_list(components[i])
        if found is None:
            return None
        path, cap = found
        target = components[i]["data"]
        for step in path:
            target = target[step]
        while len(target) <= cap:
            target.append(copy.deepcopy(target[0]))
    return ALWAYS[op].format(i=i)


def damage(record, rng, first=None):
    """`(record, classes, expected)`: `record` with one to three small changes, the damage classes applied, and, if the
    damage is one of `ALWAYS` (applied alone), the field a refusal must name. `first` names the class of the first
    change."""
    record = copy.deepcopy(record)
    first = first or rng.choice(OPS)
    if first in ALWAYS:
        expected = always(record, rng, first)
        return record, [first], expected
    classes = []
    for n in range(rng.randint(1, 3)):
        op = first if n == 0 else rng.choice(RANDOM_OPS)
        classes.append(op)
        found = list(shapes_in(record))
        path, value = rng.choice(found[1:])
        parent = record
        for step in path[:-1]:
            parent = parent[step]
        last = path[-1]
        if op == "drop":
            if isinstance(parent, dict):
                del parent[last]
            else:
                parent.pop(last)
        elif op == "type":
            parent[last] = rng.choice((None, 3, -1, 2.5, "x", [], {}, True, [1], {"a": 1}, ""))
        elif op == "range":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                parent[last] = rng.choice((10**30, -(10**30), 1e308, 0.0, -0.0))
            else:
                parent[last] = rng.choice((10**30, -(10**30), 1e308, -1, 0, value * 10**6, 2**63))
        elif op == "huge":
            parent[last] = rng.choice(("W" * LONG, "M " * LONG, "é" * LONG, "\u0000" * 50))
        elif op == "deep":
            parent[last] = deep(rng.choice((50, 200, 400)))
        elif op == "empty":
            parent[last] = rng.choice(("", [], {}, " "))
        elif op == "unknown":
            record["components"][rng.randrange(len(record["components"]))][rng.choice(("x", "w", "svg", "panels"))] = 1
    return record, classes, None


def examine(record, events=None):
    """What `show check` does with a spec: the lines it would print. Raises if our own code does. The shape is checked
    without the `fills` fields (the log is not on disk), then the hook is run with the log."""
    held = record.get("components")
    plain = {
        **record,
        "components": [{k: v for k, v in c.items() if k != "fills"} if isinstance(c, dict) else c for c in held]
        if isinstance(held, list)
        else held,
    }
    text_ = json.dumps(plain)
    lines = schema.check_text(PATH, text_, schema.docs_for("show"), {}, now=NOW)
    if lines:
        return [(e.field, str(e)) for e in lines]
    found = [(field, f"{field}: {message}") for field, message in spec.problems(record, events or [])]
    if not found:
        with contextlib.suppress(RecursionError):  # `show check` reports a nesting too deep to read
            spec.digest(spec.without_nulls(record), events or [])
    return found


class Validators(unittest.TestCase):
    """Small damage to a valid spec gives lines that name a field, never an exception (#177)."""

    def test_valid_canvases_pass(self):
        for seed in sweep.cases(range(30), key=lambda s: s // 10):
            record, events, _ = valid_canvas(seed)
            with self.subTest(seed=seed):
                self.assertEqual(examine(record, events), [])

    def test_damaged_specs_pass_or_name_a_field(self):
        """The class of the first change is the number of the case modulo the classes, so the sample of a pull request
        holds every class, the unknown kind and the missing link among them."""
        for n in sweep.cases(range(MUTATIONS), key=lambda n: n % len(OPS)):
            rng = random.Random(f"{SEED}:damage:{n}")
            record, events, _ = valid_canvas(n % 40)
            broken, classes, expected = damage(record, rng, OPS[n % len(OPS)])
            with self.subTest(seed=SEED, index=n, classes=classes):
                try:
                    lines = examine(broken, events)
                except Exception as error:
                    self.fail(f"damage seed={SEED} index={n} raised {type(error).__name__}: {str(error)[:200]}")
                for field, line in lines:
                    self.assertIsInstance(field, str, line)
                    self.assertTrue(field.strip() or "(" in line, f"damage index={n}: no field in {line[:200]!r}")
                if expected is not None:
                    self.assertTrue(
                        any(f.startswith(expected) for f, _ in lines),
                        f"damage index={n} {classes}: no line names {expected}; lines: {[ln for _, ln in lines][:3]}",
                    )

    def test_damage_that_always_invalidates_is_refused_by_name(self):
        """Each class of `ALWAYS`, on several canvases: some line names the field. The unknown kind and the missing link
        are in the sample of a pull request with a few canvases, the rest with every canvas of a full sweep."""
        for op in ALWAYS:
            canvases = range(40) if sweep.full() or op in ("unknown_kind", "missing_link") else range(6)
            for seed in canvases:
                record, events, _ = valid_canvas(seed)
                rng = random.Random(f"{SEED}:always:{op}:{seed}")
                broken, classes, expected = damage(record, rng, op)
                if expected is None:
                    continue
                with self.subTest(op=op, seed=seed):
                    lines = examine(broken, events)
                    self.assertTrue(
                        any(f.startswith(expected) for f, _ in lines),
                        f"{op} (canvas {seed}): no line names {expected}; lines: {[ln for _, ln in lines][:3]}",
                    )

    def test_a_spec_nested_very_deeply_is_read_without_raising(self):
        """The file text nests deeper than Python recurses: the check answers with lines (or nothing), never raises."""
        record, _ = random_canvas(1)
        for depth in (500, 5000, 100_000):
            body = json.dumps(record)[:-1] + ', "extra": ' + "[" * depth + "]" * depth + "}"
            try:
                schema.check_text(PATH, body, schema.docs_for("show"), {}, now=NOW)
            except RecursionError:
                self.fail(f"a spec nested {depth} deep raised RecursionError")
            except Exception as error:
                self.fail(f"a spec nested {depth} deep raised {type(error).__name__}")

    def test_a_spec_with_junk_in_its_log_is_checked_without_raising(self):
        record, _ = random_canvas(3)
        rng = random.Random(SEED)
        junk = [None, 3, "x", [], {}, {"type": "box"}, {"type": "box", "id": 3, "x": "a"}, {"type": "move"}]
        for _ in range(60):
            events = [rng.choice(junk) for _ in range(rng.randint(0, 6))]
            try:
                spec.problems(record, events)
            except Exception as error:
                self.fail(f"events {events!r} raised {type(error).__name__}: {error}")


if __name__ == "__main__":
    unittest.main()

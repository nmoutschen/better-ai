"""Random designs and random changes for the fuzz tests of architect-better (#177), each from a seed.

`logic_flow(rng)` gives a flow the logic-flow rules accept (one start, each decision with two labelled outcomes or more,
each node reachable from the start and able to reach an exit); `containers(rng)` gives a Containers view with boxes of
known kinds, labelled edges and groups of every kind. `design(seed)` puts both in one design. `change(rng, value)` makes
one to three small random changes to any JSON value, such as a design or a record."""

import copy
import random

SEED = 20261129

WORDS = (
    "draft review answer wait retry remind check approve reject timeout send read write ask the user agent again "
    "every 24 h queue job model page server records change open closed"
).split()
# Words longer than a label's line: identifiers, addresses, long plain words and text without spaces.
LONG_WORDS = (
    "PAYMENT_METHOD_UNACTIVATED",
    "PaymentMethodAuthorizationFailed",
    "orders.payments.settlement-completed",
    "https://api.example.com/v2/orders/{id}/refunds?expand=lines",
    "/var/log/service/2026-11-29/errors.jsonl",
    "unauthenticated",
    "internationalisation",
    "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "支払い方法が有効化されていません",
    "주문확인🚀",
)
KINDS = ("person", "page", "service", "job", "store", "files", "queue", "agent", "model", "cache", "gateway")
TYPES = ("step", "state", "decision")


def words(rng, low=1, high=6):
    return " ".join(rng.choice(WORDS) for _ in range(rng.randint(low, high)))


def logic_flow(rng: random.Random, ident: str = "f") -> dict:
    """A random logic flow: a start, 2-9 inner nodes, 1-3 exits. The inner nodes form a chain from the start, each
    reaching an exit; random extra edges go forward, back, or from a node to itself."""
    inner = [f"n{i}" for i in range(rng.randint(2, 9))]
    exits = [f"x{i}" for i in range(rng.randint(1, 3))]
    types = {n: rng.choice(TYPES) for n in inner}
    nodes = [{"id": "s", "type": "start"}]
    nodes += [{"id": n, "type": types[n], "label": words(rng, 1, 5)} for n in inner]
    nodes += [
        {"id": x, "type": "exit", "label": words(rng, 1, 3), "outcome": rng.choice(("positive", "negative"))}
        for x in exits
    ]
    edges = []

    def edge(source, target, label=None):
        item = {"id": f"e{len(edges)}", "from": source, "to": target}
        text = label if label is not None else (words(rng) if rng.random() < 0.7 else None)
        if text:
            item["label"] = text
        edges.append(item)

    edge("s", inner[0], label="")
    for a, b in zip(inner, inner[1:], strict=False):
        edge(a, b)
    edge(inner[-1], rng.choice(exits))
    for x in exits:  # every exit is reached
        if not any(e["to"] == x for e in edges):
            edge(rng.choice(inner), x)
    for _ in range(rng.randint(0, len(inner) + 2)):
        source = rng.choice(inner)
        pick = rng.random()
        if pick < 0.3:
            target = source  # a loop on its own node
        elif pick < 0.6:
            target = rng.choice(inner[: inner.index(source) + 1])  # back
        elif pick < 0.85:
            target = rng.choice(inner[inner.index(source) :] + exits)  # forward
        else:
            target = rng.choice(exits)
        edge(source, target)
    for n in inner:  # a decision has two labelled outcomes or more
        if types[n] != "decision":
            continue
        out = [e for e in edges if e["from"] == n]
        while len(out) < 2:
            edge(n, rng.choice(exits))
            out = [e for e in edges if e["from"] == n]
        for e in out:
            e.setdefault("label", words(rng, 1, 3))
    rng.shuffle(edges)
    return {"id": ident, "name": words(rng, 1, 4), "kind": "logic", "nodes": nodes, "edges": edges}


def containers(rng: random.Random) -> dict:
    """A random Containers view: 2-10 boxes, random labelled edges (no two with the same ends), and groups of each
    kind, each box in one group of a kind at most."""
    count = rng.randint(2, 10)
    ids = [f"b{i}" for i in range(count)]
    nodes = []
    for i in ids:
        node = {"id": i, "label": words(rng, 1, 3), "kind": rng.choice(KINDS)}
        if rng.random() < 0.6:
            node["detail"] = words(rng, 1, 8)
        nodes.append(node)
    pairs = [(a, b) for a in ids for b in ids if a != b]
    rng.shuffle(pairs)
    edges = []
    for a, b in pairs[: rng.randint(1, min(len(pairs), 2 * count))]:
        item = {"id": f"c{len(edges)}", "from": a, "to": b}
        if rng.random() < 0.8:
            item["label"] = words(rng)
        edges.append(item)
    groups = []
    for kind in ("boundary", "trust", "runs"):
        free = list(ids)
        rng.shuffle(free)
        for _ in range(rng.randint(0, 2)):
            if not free:
                break
            members = [free.pop() for _ in range(rng.randint(1, min(3, len(free))))]
            group = {"id": f"g{len(groups)}", "label": words(rng, 1, 3), "members": members}
            if kind != "boundary" or rng.random() < 0.5:
                group["kind"] = kind
            groups.append(group)
    return {"nodes": nodes, "edges": edges, "groups": groups}


def with_long_words(rng: random.Random, value):
    """`value` with about one word in four of its labels and details replaced by one of LONG_WORDS."""
    if isinstance(value, dict):
        return {
            key: " ".join(rng.choice(LONG_WORDS) if rng.random() < 0.25 else word for word in inner.split())
            if key in ("label", "detail")
            else with_long_words(rng, inner)
            for key, inner in value.items()
        }
    return [with_long_words(rng, inner) for inner in value] if isinstance(value, list) else value


def design(seed: int, long_words: bool = False) -> dict:
    """A design of a random Containers view and one random logic flow, both from `seed`; with `long_words`, the same
    design with some words of its labels replaced by long ones."""
    made = _design(seed)
    return with_long_words(random.Random(seed), made) if long_words else made


def _design(seed: int) -> dict:
    rng = random.Random(SEED * 100_000 + seed)
    return {
        "type": "design",
        "at": "2026-11-29T10:00:00Z",
        "by": "architect",
        "containers": containers(rng),
        "flows": [logic_flow(rng)],
    }


# ---------------------------------------------------------------- small random changes

WRONG = ([1], {"k": 1}, {}, [], 0, -1, 1.5, True, None, "", "x", "a b", "a:b", "after", "before", "s", "n0", "b0")
FIELDS = ("from", "to", "members", "within", "in", "type", "kind", "outcome", "by", "box", "id", "label")


def paths_of(value, path=()):
    """Every path into `value`: the keys and indexes that lead to each value inside it, the whole first."""
    yield path
    if isinstance(value, dict):
        for key, inner in value.items():
            yield from paths_of(inner, (*path, key))
    elif isinstance(value, list):
        for index, inner in enumerate(value):
            yield from paths_of(inner, (*path, index))


def strings_at(value, key):
    """The strings found under `key` anywhere in `value`: the ids, references and words a change can borrow."""
    found = []
    for path in paths_of(value):
        if path and path[-1] == key:
            inner = value
            for part in path:
                inner = inner[part]
            if isinstance(inner, str):
                found.append(inner)
    return found


def change(rng: random.Random, value):
    """`value` (a copy) with one to three small random changes: a value replaced by a wrong one, by another of the
    document's ids or by a value it holds elsewhere; a key or a list item deleted; a list item repeated; a key added."""
    value = copy.deepcopy(value)
    ids = strings_at(value, "id") + ["after", "before"]
    for _ in range(rng.randint(1, 3)):
        paths = [p for p in paths_of(value) if p]
        if not paths:
            return rng.choice(WRONG)
        path = rng.choice(paths)
        parent = value
        for part in path[:-1]:
            parent = parent[part]
        last = path[-1]
        pick = rng.random()
        if pick < 0.3 and (last in FIELDS or isinstance(parent, list)):
            parent[last] = rng.choice(ids) if not isinstance(parent[last], list) else [rng.choice(ids)]
        elif pick < 0.55:
            parent[last] = rng.choice(WRONG)
        elif pick < 0.7:
            del parent[last]
        elif pick < 0.8 and isinstance(parent, list):
            parent.insert(rng.randrange(len(parent) + 1), parent[last])  # an item twice
        elif pick < 0.9 and isinstance(parent, dict):
            parent[rng.choice((*FIELDS, "extra"))] = rng.choice((*WRONG, *ids))
        else:
            others = [p for p in paths if p != path]
            source = value
            for part in rng.choice(others) if others else path:
                source = source[part]
            parent[last] = copy.deepcopy(source)  # a value the document holds elsewhere
    return value

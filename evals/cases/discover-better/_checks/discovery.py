"""Read a discovery in the format of skills/discover-better/formats/records.md, for the hidden checks."""

import json
import sys
from pathlib import Path


def fail(message: str) -> None:
    print(message)
    sys.exit(1)


def the_unit() -> Path:
    """The one discovery in .discover/; fails unless there is exactly one."""
    found = sorted(p.parent for p in Path(".discover").glob("*/discover.json"))
    if len(found) != 1:
        fail(f"expected one discovery with a discover.json in .discover/, found {len(found)}")
    return found[0]


def head(unit: Path) -> dict:
    """The discovery's head record."""
    try:
        return json.loads((unit / "discover.json").read_text(encoding="utf-8"))
    except ValueError:
        fail("discover.json is not a JSON record")
        return {}


def lines(unit: Path, name: str) -> list:
    """The records of a JSONL file, in order; a missing file has none. A line that is not JSON fails the check."""
    path = unit / name
    out = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines() if path.is_file() else [], 1):
        if line.strip():
            try:
                out.append(json.loads(line))
            except ValueError:
                fail(f"{name} line {number} is not JSON")
    return out


def by_id(records: list) -> dict:
    """Records by id; a later line for the same id replaces the earlier one."""
    return {r.get("id"): r for r in records if isinstance(r, dict)}


def folder(unit: Path, name: str) -> dict:
    """The records of a folder of JSON files (evidence, sources), by id."""
    out = {}
    for path in sorted((unit / name).glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            fail(f"{name}/{path.name} is not a JSON record")
        out[record.get("id") or path.stem] = record
    return out


def last_state(changes: list, item: str):
    """An item's state: the `to` of its last state change."""
    found = [c for c in changes if c.get("field") == "state" and (c.get("about") or {}).get("item") == item]
    return found[-1].get("to") if found else None


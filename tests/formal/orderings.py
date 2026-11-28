"""Every ordering a replay can make, for each flow config formal.json marks `"replay": true`, as
tests/formal/<flow>/orderings.json: TLC explores the config, and `harness.orderings` reads its state graph.
tests/test_formal_flows.py replays them against the real commands (without TLC) and checks the file is current (with
TLC).

    python3 tests/formal/orderings.py          write every flow's orderings.json (needs TLA2TOOLS)
    python3 tests/formal/orderings.py --check  exit 1 if one is not what TLC gives now
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import harness  # noqa: E402
import tlc  # noqa: E402

FLOWS = sorted(p.parent for p in HERE.glob("*/formal.json"))


def generate(folder: Path) -> dict | None:
    """{config file: [ordering, ...]} for the flow in FOLDER, or None when it marks no config for replay."""
    formal = json.loads((folder / "formal.json").read_text())
    configs = [c["file"] for c in formal["configs"] if c.get("replay")]
    if not configs:
        return None
    return {config: harness.orderings(folder, formal, config) for config in configs}


def text(data: dict) -> str:
    """One ordering per line, so a change to the model shows as a readable diff."""
    parts = []
    for config, found in data.items():
        rows = ",\n".join("    " + json.dumps(o, separators=(", ", ": ")) for o in found)
        parts.append(f"  {json.dumps(config)}: [\n{rows}\n  ]")
    return "{\n" + ",\n".join(parts) + "\n}\n"


def load(folder: Path) -> dict | None:
    path = folder / "orderings.json"
    return json.loads(path.read_text()) if path.is_file() else None


def main(argv: list[str]) -> int:
    reason = tlc.missing()
    if reason:
        print(reason, file=sys.stderr)
        return 2
    stale = []
    for folder in FLOWS:
        data = generate(folder)
        if "--check" in argv:
            if load(folder) != data:
                stale.append(folder.name)
            continue
        if data is not None:
            (folder / "orderings.json").write_text(text(data))
            print(f"wrote {folder.name}/orderings.json: " + ", ".join(f"{c} {len(o)}" for c, o in data.items()))
    if stale:
        print("not what TLC gives now: " + ", ".join(stale) + "; run python3 tests/formal/orderings.py")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

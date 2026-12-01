"""Every view of an architect-better design as SVG text: the containers and each flow, before and after."""

import json
from pathlib import Path

from better_ai.architect import diagram

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def views(name: str) -> list[str]:
    design = json.loads((FIXTURES / name / "design.json").read_text(encoding="utf-8"))
    layout = diagram.layout(design)
    out = []
    for state in ("before", "after"):
        out.append(diagram.svg_containers(layout, state))
        for i, flow in enumerate(design.get("flows", []), 1):
            draw = diagram.svg_logic if flow.get("kind") == "logic" else diagram.svg_flow
            out.append(draw(flow, state, layout, f"flow{i}"))
    return out


if __name__ == "__main__":
    for name in ("architect-example", "architect-logic"):
        (FIXTURES / name / "n14n-views.svg.txt").write_text("\n".join(views(name)) + "\n", encoding="utf-8")

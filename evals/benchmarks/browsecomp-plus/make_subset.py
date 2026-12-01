"""Write subset.yaml: a seeded random sample of BrowseComp-Plus query ids, so the pilot runs the same questions.

    python3 -I make_subset.py <BROWSECOMP_PLUS_DATA>/data/queries.tsv

`queries.tsv` comes from the benchmark's decrypt_dataset.py (`--generate-tsv`); only its first column, the query
id, is read, and only ids are written.
"""

import random
import sys
from pathlib import Path

SEED, SIZE = 101, 25
UPSTREAM = "texttron/BrowseComp-Plus"
COMMIT = "046949032b0328319cc9a02663a759ec601d9402"


def main(path: str) -> None:
    """Sample SIZE ids with SEED from the sorted ids and write them in run order."""
    ids = sorted({line.split("\t", 1)[0] for line in Path(path).read_text().splitlines() if line.strip()}, key=int)
    chosen = random.Random(SEED).sample(ids, SIZE)
    lines = [
        "# BrowseComp-Plus pilot subset, written by make_subset.py. Query ids only: the questions and answers stay",
        "# encrypted upstream and are decrypted outside the repository (see README.md).",
        f"upstream: {UPSTREAM}",
        f"commit: {COMMIT}",
        f"seed: {SEED}",
        f"from: {len(ids)} queries",
        "query_ids:",
        *(f'  - "{query_id}"' for query_id in chosen),
    ]
    folder = Path(__file__).parent
    (folder / "subset.yaml").write_text("\n".join(lines) + "\n")
    # The report groups results by priority category: the pilot's questions are one category, research-better's first.
    priorities = [
        "# The pilot's one category, for tools.report --priorities. Written by make_subset.py.",
        "categories:",
        "  - name: Reaches a sound answer",
        "    does: Answers hard questions correctly from a fixed corpus it searches",
        "    rules: [browsecomp-plus-answer]",
        "    cases:",
        *(f"      - q{query_id}" for query_id in chosen),
    ]
    (folder / "priorities.yaml").write_text("\n".join(priorities) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])

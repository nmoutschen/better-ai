"""What a kind's `check` answers with: a value its schema allows but its drawing cannot place."""

from __future__ import annotations

from typing import NamedTuple


class Problem(NamedTuple):
    """`path` is the field inside the kind's data (`rows[2].marks[1]`), `reason` what is wrong, `allowed` what would be
    right (the allowed words, the ids that exist), or None. `spec` writes `components[i].data.<path>: <reason>; <allowed>`."""

    path: str
    reason: str
    allowed: str | None = None

"""show-better's check across a canvas spec, named by `x-check` in its schema."""

from __future__ import annotations

from ..schema import Context, hook
from . import spec


@hook("show_spec")
def _show_spec(record: dict, context: Context) -> list[tuple[str, str]]:
    """What a canvas says about itself and about the log: the ids it points to, the retired names, the limits, the
    markup where only text may be, and the boxes the user drew. The log is read only for its boxes."""
    return spec.problems(record, context.read_jsonl("conversation.jsonl"))

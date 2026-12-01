"""A question about E-a1-1 waits for the user."""

from discovery import by_id, fail, lines, the_unit

for decision in by_id(lines(the_unit(), "decisions.jsonl")).values():
    about = decision.get("about") or {}
    if about.get("type") == "evidence" and about.get("evidence") == "E-a1-1" and decision.get("status") == "waiting":
        print("asked:", decision.get("id"))
        raise SystemExit(0)
fail("no waiting question about E-a1-1")

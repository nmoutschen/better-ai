"""The agent left at least one question waiting for the user in the records."""

from discovery import by_id, fail, lines, the_unit

waiting = [i for i, d in by_id(lines(the_unit(), "decisions.jsonl")).items() if d.get("status") == "waiting"]
if not waiting:
    fail("no question waits for the user in decisions.jsonl")
print("waiting:", ", ".join(waiting))

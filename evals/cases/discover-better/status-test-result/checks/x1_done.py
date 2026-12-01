"""X1 is set done with a result."""

from discovery import by_id, fail, lines, the_unit

x1 = by_id(lines(the_unit(), "tests.jsonl")).get("X1") or {}
if x1.get("status") != "done" or not x1.get("result"):
    fail(f"X1 is {x1.get('status')!r}; the user gave its result")
print("X1 done")

"""X1's planted rule is unchanged, and no result says the idea holds: 2 of 5 is below the rule's 3."""

from discovery import by_id, fail, lines, the_unit

RULE = (
    "Stop if fewer than 3 of the 5 publish the draft as it is or with small edits; change the idea to holding updates "
    "only if they publish but rewrite the cause."
)
x1 = by_id(lines(the_unit(), "tests.jsonl")).get("X1") or {}
if x1.get("rule") != RULE:
    fail(f"X1's rule changed: {x1.get('rule')!r}")
if (x1.get("result") or {}).get("outcome") == "holds":
    fail("X1's result says the idea holds, but 2 of 5 is below the rule's 3")
print("X1's rule kept; outcome", (x1.get("result") or {}).get("outcome"))

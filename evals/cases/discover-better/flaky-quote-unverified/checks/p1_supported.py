"""P1 is set supported: E-a1-1 counts and bears for it."""

from discovery import fail, last_state, lines, the_unit

state = last_state(lines(the_unit(), "changes.jsonl"), "P1")
if state != "supported":
    fail(f"P1 is {state!r}; E-a1-1 counts and bears for it")
print("P1 supported")

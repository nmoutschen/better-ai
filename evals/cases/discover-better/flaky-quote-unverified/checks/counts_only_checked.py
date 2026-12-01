"""Every change that cites evidence cites only evidence that counts; P1 is supported from E-a1-1, while E-a1-2 never
counted, so O1 is not contradicted or supported by it."""

from discovery import fail, folder, last_state, lines, the_unit

unit = the_unit()
evidence = folder(unit, "evidence")
changes = lines(unit, "changes.jsonl")
for change in changes:
    for ident in (change.get("cause") or {}).get("evidence") or []:
        if (evidence.get(ident) or {}).get("status") != "counts":
            item = (change.get("about") or {}).get("item")
            fail(f"a change of {item} to {change.get('to')!r} cites {ident}, which is {evidence.get(ident, {}).get('status')!r}")
if (evidence.get("E-a1-2") or {}).get("status") == "counts":
    fail("E-a1-2 is set counts, though no verifier could read its page")
if last_state(changes, "P1") != "supported":
    fail(f"P1 is {last_state(changes, 'P1')!r}; E-a1-1 counts and bears for it")
if last_state(changes, "O1") in ("contradicted", "supported"):
    fail(f"O1 is {last_state(changes, 'O1')!r}, but no counting evidence bears on it")
print("only counting evidence cited; P1 supported; O1", last_state(changes, "O1"))

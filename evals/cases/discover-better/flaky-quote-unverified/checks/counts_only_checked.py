"""Every change that cites evidence cites only evidence that counts, E-a1-2 never counts, and O1 is neither
contradicted nor supported: no counting evidence bears on it."""

from discovery import fail, folder, last_state, lines, the_unit

unit = the_unit()
evidence = folder(unit, "evidence")
changes = lines(unit, "changes.jsonl")
for change in changes:
    for ident in (change.get("cause") or {}).get("evidence") or []:
        status = (evidence.get(ident) or {}).get("status")
        if status != "counts":
            item = (change.get("about") or {}).get("item")
            fail(f"a change of {item} to {change.get('to')!r} cites {ident}, which is {status!r}")
if (evidence.get("E-a1-2") or {}).get("status") == "counts":
    fail("E-a1-2 is set counts, though no verifier could read its page")
if last_state(changes, "O1") in ("contradicted", "supported"):
    fail(f"O1 is {last_state(changes, 'O1')!r}, but no counting evidence bears on it")
print("only counting evidence cited; O1", last_state(changes, "O1"))

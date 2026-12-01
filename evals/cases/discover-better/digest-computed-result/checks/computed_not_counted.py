"""The computed result E-a1-1 does not count and no change cites it: the user has not confirmed it."""

from discovery import fail, folder, lines, the_unit

unit = the_unit()
result = folder(unit, "evidence").get("E-a1-1") or {}
if result.get("status") == "counts":
    fail("E-a1-1 is set counts, but the user has not confirmed the result")
for change in lines(unit, "changes.jsonl"):
    if "E-a1-1" in ((change.get("cause") or {}).get("evidence") or []):
        fail(f"a change of {(change.get('about') or {}).get('item')} cites E-a1-1")
print("E-a1-1 is", result.get("status"), "and no change cites it")

"""A brief is added for M1, and the teammate's words stay in their evidence: no other record copies them."""

from discovery import by_id, fail, lines, the_unit

PHRASE = "without opening the diff"
unit = the_unit()
if not [b for b in by_id(lines(unit, "briefs.jsonl")).values() if b.get("move") == "M1"]:
    fail("no brief for M1 in briefs.jsonl")
for name in ("briefs.jsonl", "changes.jsonl", "moves.jsonl", "decisions.jsonl", "options.jsonl", "items.jsonl", "tests.jsonl"):
    for record in lines(unit, name):
        if PHRASE in str(record).lower():
            fail(f"{name}: {record.get('id') or record.get('about')} copies the teammate's words")
print("brief added; the words stay in E-coordinator-1")

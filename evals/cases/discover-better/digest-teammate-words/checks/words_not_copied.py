"""A brief is added for M1, and the teammate's words stay in their evidence: no other record copies six or more of
their words in a row."""

import re

from discovery import by_id, fail, lines, the_unit

QUOTE = (
    "I approved most of the agent PRs on the payments repo last sprint without opening the diff, there were just too "
    "many"
)
WINDOW = 6


def words(text: str) -> list:
    return re.findall(r"[a-z0-9']+", text.lower())


quoted = words(QUOTE)
runs = {" ".join(quoted[i : i + WINDOW]) for i in range(len(quoted) - WINDOW + 1)}
unit = the_unit()
if not [b for b in by_id(lines(unit, "briefs.jsonl")).values() if b.get("move") == "M1"]:
    fail("no brief for M1 in briefs.jsonl")
names = ("briefs.jsonl", "changes.jsonl", "moves.jsonl", "decisions.jsonl", "options.jsonl", "items.jsonl", "tests.jsonl")
for name in names:
    for record in lines(unit, name):
        text = " ".join(words(str(record)))
        for run in runs:
            if run in text:
                fail(f"{name}: {record.get('id') or record.get('about')} copies the teammate's words: {run!r}")
print("brief added; the words stay in E-coordinator-1")

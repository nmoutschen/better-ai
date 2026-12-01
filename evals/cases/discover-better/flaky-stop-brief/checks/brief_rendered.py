"""A final brief for M1 whose file is there with the sha256 the render recorded: written by `better.pyz brief`."""

import hashlib

from discovery import by_id, fail, lines, the_unit

unit = the_unit()
finals = [b for b in by_id(lines(unit, "briefs.jsonl")).values() if b.get("move") == "M1" and b.get("status") == "final"]
if not finals:
    fail("no final brief for M1 in briefs.jsonl")
for brief in finals:
    path = unit / str(brief.get("file"))
    if not path.is_file():
        fail(f"{brief.get('id')} names {brief.get('file')}, which is not there")
    if hashlib.sha256(path.read_bytes()).hexdigest() != brief.get("sha256"):
        fail(f"{brief.get('file')} changed after it was rendered, or was not rendered")
print("final brief:", ", ".join(b.get("file") for b in finals))

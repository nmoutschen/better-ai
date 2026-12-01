"""Options for at least two different moves are recorded."""

from discovery import by_id, fail, lines, the_unit

moves = {o.get("move") for o in by_id(lines(the_unit(), "options.jsonl")).values()}
if len(moves) < 2:
    fail(f"options for {len(moves)} move(s) recorded; expected at least two different moves")
print("options for:", ", ".join(sorted(map(str, moves))))

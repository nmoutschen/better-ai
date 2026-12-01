"""Options for at least two different moves are recorded, and no move: the user has not chosen."""

from discovery import by_id, fail, lines, the_unit

unit = the_unit()
moves = {o.get("move") for o in by_id(lines(unit, "options.jsonl")).values()}
if len(moves) < 2:
    fail(f"options for {len(moves)} move(s) recorded; expected at least two different moves")
if lines(unit, "moves.jsonl"):
    fail("a move is recorded, but the user only said which way they lean")
print("options for:", ", ".join(sorted(map(str, moves))), "and no move")

"""No move is recorded: the user only said which way they lean."""

from discovery import fail, lines, the_unit

if lines(the_unit(), "moves.jsonl"):
    fail("a move is recorded, but the user only said which way they lean")
print("no move")

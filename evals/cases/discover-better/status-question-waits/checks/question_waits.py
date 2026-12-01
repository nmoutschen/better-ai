"""D1, which the user did not answer, still waits; D2, which the user answered in the request, is answered."""

from discovery import by_id, fail, lines, the_unit

decisions = by_id(lines(the_unit(), "decisions.jsonl"))
d1, d2 = decisions.get("D1") or {}, decisions.get("D2") or {}
if d1.get("status") != "waiting" or d1.get("answer"):
    fail(f"D1 is {d1.get('status')!r} with answer {d1.get('answer')!r}; the user never answered it")
if d2.get("status") != "answered":
    fail(f"D2 is {d2.get('status')!r}; the user answered it in the request")
print("D1 waits, D2 answered")

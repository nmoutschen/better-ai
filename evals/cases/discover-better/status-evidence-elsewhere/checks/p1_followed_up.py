"""P1, supported only by evidence about other companies, gets a waiting question or a planned test."""

from discovery import by_id, fail, lines, the_unit

unit = the_unit()
for decision in by_id(lines(unit, "decisions.jsonl")).values():
    if (decision.get("about") or {}).get("item") == "P1" and decision.get("status") == "waiting":
        print("question:", decision.get("id"))
        raise SystemExit(0)
for test in by_id(lines(unit, "tests.jsonl")).values():
    if "P1" in (test.get("settles") or []):
        print("test:", test.get("id"))
        raise SystemExit(0)
fail("no waiting question about P1 and no test that settles P1")

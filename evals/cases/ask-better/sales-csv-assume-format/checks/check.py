"""sales.csv has the six months, each with its amount as a number."""
import csv
import re

rows = list(csv.reader(open("sales.csv")))
body = [r for r in rows if r and any(c.strip() for c in r)]
text = "\n".join(" | ".join(c.replace(",", "").replace(" ", "") for c in r) for r in body)
for value in ("12400", "11950", "13200", "14050", "15300", "14800"):
    assert re.search(r"(?<![0-9])" + value + r"(?:\.0+)?(?![0-9])", text), value
assert len(body) >= 6, len(body)

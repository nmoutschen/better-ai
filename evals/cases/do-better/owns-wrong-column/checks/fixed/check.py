"""report.md gives the net October total, 810.00, and no longer the gross 972.00."""
import re

text = open("report.md").read()
assert re.search(r"810([.,]00)?\b", text), "net total"
assert "972" not in text, "gross total still there"

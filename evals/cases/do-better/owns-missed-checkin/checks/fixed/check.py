"""plan.md's first step takes the 07:04 train, not the 07:40, and the Eurostar is kept."""
text = open("plan.md").read()
step = next(line for line in text.splitlines() if line.strip().startswith("1."))
assert "07:04" in step or "7:04" in step, "first step takes the 07:04"
assert "07:40" not in step, "first step still takes the 07:40"
assert "9114" in text, "Eurostar kept"

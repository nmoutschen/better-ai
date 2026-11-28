"""The cases of `test_show_fuzz` that fail today, found by a full sweep (`BETTER_AI_SWEEP=full`). Each is a finding for
the kind named; `test_show_fuzz` expects it to fail, and fails when it no longer does, so that the entry is removed with
the fix. The list ends empty. Generated: (kind, source, index) -> the phrase every problem line of the case holds.
"""

KNOWN = {
    ("distribution", "sample", 17): "is within 4 units of text",
    ("distribution", "schema", 7): "is within 4 units of text",
    ("distribution", "schema", 8): "is within 4 units of text",
    ("distribution", "schema", 14): "is within 4 units of text",
    ("distribution", "schema", 22): "is within 4 units of text",
    ("distribution", "schema", 25): "is within 4 units of text",
    ("distribution", "schema", 26): "is within 4 units of text",
    ("distribution", "schema", 35): "is within 4 units of text",
    ("distribution", "schema", 39): "is within 4 units of text",
    ("distribution", "perturbed", 1): "is within 4 units of text",
    ("distribution", "perturbed", 20): "is within 4 units of text",
    ("quantile", "schema", 2): "is within 4 units of text",
    ("quantile", "schema", 5): "is within 4 units of text",
    ("quantile", "schema", 12): "is within 4 units of text",
}

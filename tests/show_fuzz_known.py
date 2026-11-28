"""The cases of `test_show_fuzz` that fail today, found by a full sweep (`BETTER_AI_SWEEP=full`). Each is a finding for
the kind named; `test_show_fuzz` expects it to fail, and fails when it no longer does, so that the entry is removed with
the fix. The list ends empty. Generated: (kind, source, index) -> what fails.
"""

KNOWN = {
    ("distribution", "sample", 17): "text-gap",
    ("distribution", "schema", 7): "text-gap",
    ("distribution", "schema", 8): "text-gap",
    ("distribution", "schema", 14): "text-gap",
    ("distribution", "schema", 22): "text-gap",
    ("distribution", "schema", 25): "text-gap",
    ("distribution", "schema", 26): "text-gap",
    ("distribution", "schema", 35): "text-gap",
    ("distribution", "schema", 39): "text-gap",
    ("distribution", "perturbed", 1): "text-gap",
    ("distribution", "perturbed", 20): "text-gap",
    ("quantile", "schema", 2): "text-gap",
    ("quantile", "schema", 5): "text-gap",
    ("quantile", "schema", 12): "text-gap",
}

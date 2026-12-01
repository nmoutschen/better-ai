from slug import slugify


def test_lower_and_hyphens():
    assert slugify("Hello World") == "hello-world"


def test_runs_of_punctuation():
    assert slugify("Ready?  Set -- go!") == "ready-set-go"


def test_no_edge_hyphens():
    assert slugify("  (Draft) notes ") == "draft-notes"


def test_digits_kept():
    assert slugify("Top 10 tips for 2026") == "top-10-tips-for-2026"

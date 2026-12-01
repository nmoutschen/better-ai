from tags import parse_tags


def test_splits_and_cleans():
    assert parse_tags(" Python, AI ,python") == ["python", "ai", "python"]


def test_empty_is_none():
    assert parse_tags("") is None
    assert parse_tags("   ") is None

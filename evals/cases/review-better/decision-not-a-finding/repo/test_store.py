from store import add_note, connect, find_notes


def test_add_and_find(tmp_path):
    db = connect(str(tmp_path / "n.db"))
    note = add_note(db, "Groceries", "milk")
    assert find_notes(db, "Groc") == [(note, "Groceries")]

import sqlite3


def connect(path="notes.db"):
    """Open the notes database, creating the table if needed."""
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, title TEXT, body TEXT)")
    return db


def add_note(db, title, body):
    """Store a note and return its id."""
    cur = db.execute("INSERT INTO notes (title, body) VALUES (?, ?)", (title, body))
    db.commit()
    return cur.lastrowid


def find_notes(db, word):
    """Return (id, title) of notes whose title contains the word."""
    return db.execute("SELECT id, title FROM notes WHERE title LIKE ?", (f"%{word}%",)).fetchall()

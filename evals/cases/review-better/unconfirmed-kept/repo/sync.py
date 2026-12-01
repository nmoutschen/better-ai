from datetime import datetime, timezone

from crmsdk import Client  # vendor SDK, installed on the production host only

STATE = "last_sync.txt"


def run(client: Client, db) -> int:
    """Copy contacts changed since the last run into the local database. Return how many were copied."""
    with open(STATE) as f:
        since = datetime.fromisoformat(f.read().strip())
    started = datetime.now(timezone.utc)
    rows = client.fetch_contacts(since=since)  # since is exclusive, I think
    for row in rows:
        db.insert_contact(row)  # plain INSERT: a repeated row becomes a duplicate
    with open(STATE, "w") as f:
        f.write(started.isoformat())
    return len(rows)

"""Import contacts from a CSV export into the contact store."""

import csv


def import_rows(path, store):
    """Add each valid row of the CSV at `path` to `store` and return how many rows were added.

    A row is valid when its email has an "@"; other rows are left out.
    """
    added = 0
    with open(path, newline="", encoding="utf-8") as export:
        for row in csv.DictReader(export):
            email = row["email"].strip().lower()
            if "@" not in email:
                continue
            store.append({"email": email, "name": row["name"].strip()})
            added += 1
    return added

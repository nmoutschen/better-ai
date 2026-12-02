"""Nightly sync from the CRM export. Alerts the on-call channel when an export adds nothing."""

from importer import import_rows


def sync(path, store, alert):
    """Import the export at `path` into `store` and return how many rows were added."""
    added = import_rows(path, store)
    if added == 0:
        alert(f"nightly import of {path} added no contacts")
    return added

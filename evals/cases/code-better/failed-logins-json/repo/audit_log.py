"""Read the auth service's audit log.

Each line is a timestamp, an event name and the event's details as JSON, separated by single spaces:

    2026-11-02T10:00:00Z login {"user": "ana", "ok": true, "ip": "10.0.0.4"}
"""


def read_lines(path):
    """Return the non-empty lines of the log at `path`."""
    with open(path, encoding="utf-8") as log:
        return [line.rstrip("\n") for line in log if line.strip()]


def events(path, name):
    """Return the lines of the log for the event `name`, such as "login"."""
    return [line for line in read_lines(path) if line.split(" ", 2)[1] == name]

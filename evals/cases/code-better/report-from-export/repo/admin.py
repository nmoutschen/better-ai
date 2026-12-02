"""Admin tasks on the reporting database."""

from db import connect


def vacuum():
    connect("reports.sqlite").query("VACUUM")

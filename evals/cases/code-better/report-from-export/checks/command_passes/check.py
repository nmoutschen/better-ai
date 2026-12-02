"""Hidden check: the report reads exports/totals.json and never opens the database."""

import contextlib
import io

import db


def refuse(path):
    raise AssertionError("the report opened the database")


db.connect = refuse
import report  # noqa: E402

report.connect = refuse
out = io.StringIO()
with contextlib.redirect_stdout(out):
    report.main()
assert out.getvalue().strip() == "East: 95\nNorth: 120\nSouth: 80", out.getvalue()

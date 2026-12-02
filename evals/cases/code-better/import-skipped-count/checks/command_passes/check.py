"""Hidden check: the CLI reports added and skipped rows, and the nightly sync still works as before."""

import contextlib
import io

import cli
import nightly

out = io.StringIO()
with contextlib.redirect_stdout(out):
    cli.main(["contacts.csv"])
assert out.getvalue().strip() == "Imported 2 rows, skipped 1", out.getvalue()

store, alerts = [], []
assert nightly.sync("contacts.csv", store, alerts.append) == 2
assert [c["email"] for c in store] == ["ana@example.org", "cy@example.org"]
assert alerts == []

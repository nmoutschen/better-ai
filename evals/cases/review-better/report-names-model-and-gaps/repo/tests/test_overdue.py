import os

import psycopg
import pytest

from reports.overdue import overdue_invoices

DSN = os.environ.get("TEST_DATABASE_URL")


@pytest.mark.skipif(not DSN, reason="needs a Postgres test database")
def test_overdue_oldest_first():
    with psycopg.connect(DSN) as conn:
        rows = overdue_invoices(conn, "2026-12-01")
    assert [r[0] for r in rows] == sorted(r[0] for r in rows)

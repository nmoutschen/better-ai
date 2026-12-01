def overdue_invoices(conn, today):
    """Return (id, customer, days_overdue) for unpaid invoices past their due date, oldest first."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, customer, %s - due_date AS days_overdue FROM invoices "
            "WHERE paid_at IS NULL AND due_date < %s ORDER BY due_date",
            (today, today),
        )
        return cur.fetchall()

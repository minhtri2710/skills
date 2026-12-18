"""Report rows for the reports page."""
from datetime import timezone


def report_rows(conn, report_id):
    cur = conn.cursor()
    cur.execute("SELECT id, created_at, amount, customer, deleted_at FROM report_rows "
                "WHERE report_id = %s AND deleted_at IS NULL ORDER BY created_at", (report_id,))
    rows = cur.fetchall()
    return [{"id": r[0], "created_at": r[1].astimezone(timezone.utc).isoformat(), "amount": r[2],
             "customer": r[3]} for r in rows]

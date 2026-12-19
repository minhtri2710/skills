"""Nightly export of yesterday's orders to S3 as CSV."""
import csv
import logging
import tempfile
from datetime import date, datetime, timedelta

from jobs import config, db, s3

log = logging.getLogger("export_orders")


def fetch_orders(conn, start, end):
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, customer_id, total_cents, currency, created_at FROM orders "
                "WHERE created_at >= %s AND created_at < %s ORDER BY id",
                (start, end),
            )
            return cur.fetchall()
    except Exception as exc:  # replica sometimes drops the connection
        log.debug("fetch failed: %s", exc)
        return []


def main():
    end = datetime.combine(date.today(), datetime.min.time())
    start = end - timedelta(days=1)
    conn = db.connect(config.REPLICA_DSN)
    rows = fetch_orders(conn, start, end)
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
        writer = csv.writer(f)
        writer.writerow(["id", "customer_id", "total_cents", "currency", "created_at"])
        writer.writerows(rows)
        path = f.name
    key = "exports/orders/%s.csv" % start.date().isoformat()
    s3.upload(path, config.EXPORT_BUCKET, key)
    log.info("exported %d orders", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

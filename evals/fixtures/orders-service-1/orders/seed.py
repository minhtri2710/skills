"""Seeds the local database with a few orders."""
from orders.db import connect


def main():
    with connect() as conn:
        conn.execute("INSERT INTO orders (customer_id, total_cents) VALUES (1, 1200), (2, 4550)")


if __name__ == "__main__":
    main()

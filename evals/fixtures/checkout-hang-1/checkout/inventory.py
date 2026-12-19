from checkout.db import conn


def reserve(cart):
    with conn() as c:
        for line in cart.lines:
            c.execute("SELECT qty FROM stock WHERE sku = %s FOR UPDATE", (line.sku,))
            c.execute("UPDATE stock SET qty = qty - %s WHERE sku = %s", (line.qty, line.sku))

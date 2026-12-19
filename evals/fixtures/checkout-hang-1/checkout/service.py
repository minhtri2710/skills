import threading

from checkout import inventory, payments

_reserve_lock = threading.Lock()


def place_order(cart, card):
    with _reserve_lock:  # serializes all checkouts across the process
        inventory.reserve(cart)
    charge = payments.charge(card, cart.total_cents)
    return {"order_id": charge.reference, "status": "paid"}

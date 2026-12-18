"""Calls from the shop to the payment provider and the mailer. Every call retries on a timeout."""
import uuid

from clients import TimeoutError_, mailer, provider

ATTEMPTS = 3


def _retry(call):
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return call()
        except TimeoutError_:
            if attempt == ATTEMPTS:
                raise


def charge(order):
    return _retry(lambda: provider.post("/charges", {"order": order.id, "amount": order.total},
                                        idempotency_key=f"charge:{order.id}"))


def refund(order, amount):
    return _retry(lambda: provider.post("/refunds", {"order": order.id, "amount": amount},
                                        idempotency_key=str(uuid.uuid4())))


def cancel_subscription(subscription):
    return _retry(lambda: provider.put(f"/subscriptions/{subscription.id}", {"state": "cancelled"}))


def update_address(customer, address):
    return _retry(lambda: provider.put(f"/customers/{customer.id}/address", address))


def send_receipt(order):
    return _retry(lambda: mailer.post("/messages", {"to": order.email, "template": "receipt",
                                                   "tag": f"receipt:{order.id}"}))

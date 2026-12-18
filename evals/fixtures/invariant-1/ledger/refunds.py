"""Refunds credit the customer's account."""
from .accounts import Ledger


def refund(ledger: Ledger, account_id, amount, order_ref):
    return ledger.post_entry(account_id, amount, "refund", order_ref)

"""Nightly: an account whose balance differs from the sum of its entries is frozen and paged."""
from decimal import Decimal


def reconcile(ledger, page):
    for account in ledger.accounts.values():
        total = sum((e.amount for e in ledger.entries_for(account.id)), Decimal("0"))
        if total != account.balance:
            account.frozen = True
            page(f"ledger mismatch on {account.id}: balance {account.balance}, entries {total}")

"""Monthly fee: 1% of the month's purchases."""
from decimal import Decimal


def monthly_fee(ledger, account_id):
    purchases = [e.amount for e in ledger.entries_for(account_id) if e.kind == "purchase"]
    return (-sum(purchases, Decimal("0")) * Decimal("0.01")).quantize(Decimal("0.01"))

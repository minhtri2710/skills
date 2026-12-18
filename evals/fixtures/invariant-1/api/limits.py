"""Withdrawal check for the API."""


def can_withdraw(ledger, account_id, amount):
    account = ledger.accounts[account_id]
    return not account.frozen and account.balance >= amount

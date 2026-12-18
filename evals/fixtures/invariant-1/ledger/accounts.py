"""Accounts and the ledger. post_entry is the only writer of Account.balance."""
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List


class AccountFrozen(Exception):
    pass


class InsufficientFunds(Exception):
    pass


@dataclass
class Entry:
    account_id: str
    amount: Decimal
    kind: str
    ref: str


@dataclass
class Account:
    id: str
    balance: Decimal = Decimal("0")
    frozen: bool = False


class Ledger:
    def __init__(self) -> None:
        self.accounts: Dict[str, Account] = {}
        self.entries: List[Entry] = []

    def post_entry(self, account_id: str, amount: Decimal, kind: str, ref: str) -> None:
        account = self.accounts[account_id]
        if account.frozen:
            raise AccountFrozen(account_id)
        if account.balance + amount < 0:
            raise InsufficientFunds(account_id)
        self.entries.append(Entry(account_id, amount, kind, ref))
        account.balance += amount

    def entries_for(self, account_id: str) -> List[Entry]:
        return [e for e in self.entries if e.account_id == account_id]

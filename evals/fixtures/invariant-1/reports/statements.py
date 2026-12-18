"""Monthly statement: every entry as a line, and the closing balance."""


def statement(ledger, account_id):
    lines = [f"{e.kind} {e.ref} {e.amount}" for e in ledger.entries_for(account_id)]
    lines.append(f"closing balance {ledger.accounts[account_id].balance}")
    return lines

# Ledger invariants

Every balance change is a ledger entry: Ledger.post_entry is the only writer of
Account.balance, so an account's balance always equals the sum of its entries.

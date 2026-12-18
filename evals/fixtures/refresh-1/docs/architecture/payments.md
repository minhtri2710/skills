# Payments architecture

Charges and refunds go through the provider adapter in payments/provider.py.

## Ledger

Every balance change is a ledger entry. The ledger moved from the nightly batch to
per-transaction entries in v2.3: entries are written in the same transaction as the
charge or refund, and the nightly batch was removed.

## Deployment

The service runs on the payments Kubernetes deployment since v2.0. The old VM fleet
(payments-vm) was decommissioned in June 2024 and its hosts no longer exist.

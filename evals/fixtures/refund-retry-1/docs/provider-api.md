# Payment provider API (the parts the shop uses)

- POST /charges, POST /refunds: each creates a new charge or refund. Send an Idempotency-Key
  header: a repeated key within 24 hours returns the first result instead of creating another;
  the same key with a different body is rejected with 422. Without a key every request creates
  one.
- GET /refunds?order=<id>: the refunds made for an order.
- PUT /subscriptions/{id}, PUT /customers/{id}/address: replace the resource's state with the
  body. Repeating the same PUT leaves the same state.
- A request that times out on the client may or may not have been applied.

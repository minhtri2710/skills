# Mailer API

- POST /messages: sends one email per request. There is no idempotency key: a repeated request
  sends the email again.
- GET /messages?tag=<tag>: messages sent with that tag in the last 30 days.

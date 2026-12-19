import os

REPLICA_DSN = os.environ.get("ORDERS_REPLICA_DSN", "postgresql://export@replica-2.internal/orders")
EXPORT_BUCKET = os.environ.get("EXPORT_BUCKET", "acme-data-exports")
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")

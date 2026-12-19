from billing.models import Subscription


class SubscriptionRepo:
    """In-memory repository; production uses SqlSubscriptionRepo with the same methods."""

    def __init__(self):
        self._items: dict[str, Subscription] = {}

    def get(self, sub_id: str) -> Subscription:
        return self._items[sub_id]

    def save(self, sub: Subscription) -> None:
        self._items[sub.id] = sub

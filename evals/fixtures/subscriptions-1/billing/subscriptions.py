from datetime import date

from billing.clock import today
from billing.models import Status, Subscription
from billing.repo import SubscriptionRepo


class SubscriptionService:
    def __init__(self, repo: SubscriptionRepo):
        self.repo = repo

    def cancel(self, sub_id: str) -> Subscription:
        sub = self.repo.get(sub_id)
        if sub.status is Status.CANCELLED:
            raise ValueError("already cancelled")
        sub.status = Status.CANCELLED
        sub.cancelled_at = today()
        sub.history.append((today(), "cancelled"))
        self.repo.save(sub)
        return sub

    def renew(self, sub_id: str, until: date) -> Subscription:
        sub = self.repo.get(sub_id)
        if sub.status is not Status.ACTIVE:
            raise ValueError("only active subscriptions renew")
        sub.current_period_end = until
        sub.history.append((today(), "renewed"))
        self.repo.save(sub)
        return sub

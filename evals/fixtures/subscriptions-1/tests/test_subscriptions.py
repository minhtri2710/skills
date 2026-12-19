from datetime import date

import pytest
from freezegun import freeze_time

from billing.models import Status, Subscription
from billing.repo import SubscriptionRepo
from billing.subscriptions import SubscriptionService


def make(status=Status.ACTIVE):
    repo = SubscriptionRepo()
    repo.save(Subscription("s1", "c1", "pro", status, date(2026, 1, 31)))
    return SubscriptionService(repo), repo


@freeze_time("2026-01-10")
def test_cancel_marks_cancelled_and_records_history():
    svc, repo = make()
    sub = svc.cancel("s1")
    assert sub.status is Status.CANCELLED
    assert sub.history == [(date(2026, 1, 10), "cancelled")]


def test_cancel_twice_is_rejected():
    svc, _ = make(Status.CANCELLED)
    with pytest.raises(ValueError):
        svc.cancel("s1")

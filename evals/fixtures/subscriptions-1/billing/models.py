from dataclasses import dataclass, field
from datetime import date
from enum import Enum


class Status(str, Enum):
    ACTIVE = "active"
    CANCELLED = "cancelled"


@dataclass
class Subscription:
    id: str
    customer_id: str
    plan: str
    status: Status
    current_period_end: date
    cancelled_at: date | None = None
    history: list[tuple[date, str]] = field(default_factory=list)

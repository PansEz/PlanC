"""Subscription plans and expiry-date arithmetic (all times are UTC)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class Plan:
    key: str
    name: str
    days: int
    price: int  # THB

    @property
    def label(self) -> str:
        return f"{self.name} ({self.days} days)"


PLANS = {
    plan.key: plan
    for plan in (
        Plan("weekly", "Weekly", 7, 99),
        Plan("monthly", "Monthly", 30, 399),
        Plan("yearly", "Yearly", 365, 4999),
    )
}
DEFAULT_PLAN = "monthly"


def get_plan(key: str | None) -> Plan:
    """Look up a plan, falling back to the default for unknown keys."""
    return PLANS.get(key or "", PLANS[DEFAULT_PLAN])


def parse_expiry(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value) if value else None
    except ValueError:
        return None


def is_active(expiry: str | None) -> bool:
    date = parse_expiry(expiry)
    return date is not None and date >= datetime.utcnow()


def extend_expiry(plan: Plan, current_expiry: str | None = None) -> str:
    """Add the plan's days to the remaining time, or to now if it has lapsed."""
    base = parse_expiry(current_expiry) if is_active(current_expiry) else datetime.utcnow()
    return (base + timedelta(days=plan.days)).isoformat(timespec="seconds")

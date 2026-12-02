"""Plan catalogue: limits and pricing. One source of truth for enforcement and billing."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Plan:
    key: str
    name: str
    monthly_price_cents: int
    included_voice_minutes: int
    overage_cents_per_minute: int  # 0 on free = hard cap
    max_agents: int
    max_concurrent: int
    requests_per_minute: int

    @property
    def hard_cap_minutes(self) -> float:
        """Paid plans may exceed the included minutes (billed as overage) up to a safety ceiling."""
        return self.included_voice_minutes if self.overage_cents_per_minute == 0 else self.included_voice_minutes * 5


PLANS: dict[str, Plan] = {
    "free": Plan("free", "Free", 0, 10, 0, 2, 1, 60),
    "pro": Plan("pro", "Pro", 2900, 300, 12, 20, 5, 600),
    "scale": Plan("scale", "Scale", 19900, 2000, 8, 200, 25, 3000),
}


def get_plan(key: str) -> Plan:
    return PLANS.get(key, PLANS["free"])

"""Money math is done in code, not by the LLM (LLMs are unreliable at arithmetic)."""
import math

from .schemas import DayPlan

# Fallback nightly price for the whole group, per room, by budget (USD)
ROOM_PRICE = {"low": 25, "medium": 80, "high": 250}


def rooms_needed(travelers: int) -> int:
    return math.ceil(travelers / 2)


def nights(num_days: int) -> int:
    return max(1, num_days - 1)


def total_cost(days: list[DayPlan], accommodation_per_night: float, num_days: int) -> float:
    activities = sum(a.estimated_cost for d in days for a in d.activities)
    return round(activities + accommodation_per_night * nights(num_days), 2)


def default_accommodation(budget: str, travelers: int) -> float:
    return ROOM_PRICE[budget] * rooms_needed(travelers)

from __future__ import annotations

from datetime import datetime, timezone

from .storage import State


class SerpApiQuota:
    """Tracks SerpApi searches used this calendar month (UTC) in State."""

    def __init__(self, state: State, monthly_budget: int, reserve: int = 0):
        self.state = state
        self.budget = int(monthly_budget)
        self.reserve = int(reserve)

    @staticmethod
    def _month_key(now: datetime | None = None) -> str:
        now = now or datetime.now(timezone.utc)
        return now.strftime("%Y-%m")

    @property
    def used(self) -> int:
        return int(self.state.data["serpapi_usage"].get(self._month_key(), 0))

    @property
    def remaining(self) -> int:
        return max(0, self.budget - self.reserve - self.used)

    def can_spend(self, n: int = 1) -> bool:
        return self.remaining >= n

    def spend(self, n: int = 1) -> None:
        key = self._month_key()
        self.state.data["serpapi_usage"][key] = self.used + n
        # keep only current + previous month
        for k in list(self.state.data["serpapi_usage"].keys()):
            if k < self._month_key() and k != self._previous_month_key():
                del self.state.data["serpapi_usage"][k]

    @classmethod
    def _previous_month_key(cls) -> str:
        now = datetime.now(timezone.utc)
        y, m = now.year, now.month - 1
        if m == 0:
            y, m = y - 1, 12
        return f"{y:04d}-{m:02d}"

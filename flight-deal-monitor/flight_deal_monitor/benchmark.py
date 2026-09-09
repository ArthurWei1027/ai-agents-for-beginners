from __future__ import annotations

import statistics
from collections import defaultdict
from typing import Iterable, Optional

from .config import Settings
from .models import Observation, Verdict


class Benchmark:
    """Evaluates observations against (1) own rolling history, (2) Google's price_insights, (3) hard floors."""

    def __init__(self, settings: Settings, history: Iterable[Observation]):
        cfg = settings.section("benchmark")
        self.window_days = int(cfg.get("window_days", 60))
        self.min_samples = int(cfg.get("min_samples", 5))
        self.discount_threshold = float(cfg.get("discount_threshold", 0.15))
        self.zscore_threshold = float(cfg.get("zscore_threshold", -2.0))
        self.use_google_low = bool(cfg.get("google_low_level", True))
        self.settings = settings
        self._by_route: dict[str, list[int]] = defaultdict(list)
        for o in history:
            if o.price > 0:
                self._by_route[o.route_key].append(o.price)

    def stats(self, route_key: str) -> tuple[Optional[float], Optional[float], int]:
        prices = self._by_route.get(route_key, [])
        n = len(prices)
        if n == 0:
            return None, None, 0
        med = float(statistics.median(prices))
        sd = float(statistics.pstdev(prices)) if n >= 2 else 0.0
        return med, sd, n

    def evaluate(self, obs: Observation) -> Verdict:
        reasons: list[str] = []
        med, sd, n = self.stats(obs.route_key)
        discount = None
        z = None
        if med and n >= self.min_samples:
            discount = (med - obs.price) / med
            if sd and sd > 0:
                z = (obs.price - med) / sd
            if discount >= self.discount_threshold:
                reasons.append(f"低於 {self.window_days} 天中位數 NT${med:,.0f} 約 {discount * 100:.0f}%")
            if z is not None and z <= self.zscore_threshold:
                reasons.append(f"統計異常 z={z:.1f}（n={n}）")
        elif med:
            discount = (med - obs.price) / med

        if self.use_google_low and obs.price_level == "low":
            reasons.append("Google 標示為低價")
        if obs.typical_low and obs.price < obs.typical_low:
            reasons.append(f"低於 Google 典型區間下限 NT${obs.typical_low:,}")

        dest = self.settings.destination_for_airport(obs.destination)
        floor = dest.floor_price if dest else None
        if floor and obs.cabin == "economy" and obs.trip == "one-way" and obs.price <= floor:
            reasons.append(f"低於硬性底價 NT${floor:,}")

        return Verdict(
            observation=obs,
            is_deal=bool(reasons),
            reasons=reasons,
            median=med,
            zscore=z,
            sample_size=n,
            discount_pct=discount,
        )

    def evaluate_many(self, observations: Iterable[Observation]) -> list[Verdict]:
        return [self.evaluate(o) for o in observations]

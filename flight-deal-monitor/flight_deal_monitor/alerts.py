from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterable

from .config import Settings
from .models import Verdict
from .storage import State


class AlertFilter:
    """Dedup + cooldown so the same deal is not re-sent every run."""

    def __init__(self, settings: Settings, state: State, now: datetime | None = None):
        cfg = settings.section("alerts")
        self.cooldown = timedelta(hours=float(cfg.get("cooldown_hours", 24)))
        self.redrop_pct = float(cfg.get("redrop_pct", 0.05))
        self.max_items = int(cfg.get("max_items_per_message", 8))
        self.state = state
        self.now = now or datetime.now(timezone.utc)

    def _suppressed_by(self, last: dict | None, price: int) -> bool:
        """True when a previous alert is still within cooldown and the new price is not a meaningful re-drop."""
        if not last:
            return False
        try:
            last_at = datetime.fromisoformat(last["at"])
            if last_at.tzinfo is None:
                last_at = last_at.replace(tzinfo=timezone.utc)
        except (KeyError, ValueError):
            return False
        if self.now - last_at >= self.cooldown:
            return False
        last_price = int(last.get("price", 0)) or 0
        if last_price and price <= last_price * (1 - self.redrop_pct):
            return False
        return True

    def should_send(self, v: Verdict) -> bool:
        if not v.is_deal:
            return False
        o = v.observation
        # same route + same departure date
        if self._suppressed_by(self.state.last_alert(o.alert_key), o.price):
            return False
        # same route, any departure date: avoid re-announcing a chronically cheap route every run
        if self._suppressed_by(self.state.last_route_alert(o.route_key), o.price):
            return False
        return True

    def select(self, verdicts: Iterable[Verdict]) -> list[Verdict]:
        # one entry per alert key (cheapest wins), then rank by score
        best: dict[str, Verdict] = {}
        for v in verdicts:
            if not self.should_send(v):
                continue
            k = v.observation.alert_key
            if k not in best or v.observation.price < best[k].observation.price:
                best[k] = v
        ranked = sorted(best.values(), key=lambda v: (-v.score, v.observation.price))
        # diversify: at most 2 departure dates per route in one message
        per_route: dict[str, int] = {}
        out: list[Verdict] = []
        for v in ranked:
            rk = v.observation.route_key
            if per_route.get(rk, 0) >= 2:
                continue
            per_route[rk] = per_route.get(rk, 0) + 1
            out.append(v)
            if len(out) >= self.max_items:
                break
        return out

    def mark_sent(self, verdicts: Iterable[Verdict]) -> None:
        at = self.now.astimezone(timezone.utc).replace(microsecond=0).isoformat()
        for v in verdicts:
            self.state.record_alert(v.observation.alert_key, v.observation.route_key, v.observation.price, at)

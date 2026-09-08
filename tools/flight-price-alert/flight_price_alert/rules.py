from __future__ import annotations

from flight_price_alert.models import NotifyDecision

MIN_INTERVAL_MINUTES = 15


def clamp_interval_minutes(minutes: int) -> int:
    if minutes < MIN_INTERVAL_MINUTES:
        return MIN_INTERVAL_MINUTES
    return minutes


def evaluate_alert(
    current_price: float,
    previous_price: float | None,
    last_notified_price: float | None,
    max_price: float | None,
    drop_percent: float,
) -> NotifyDecision:
    """Decide whether to notify. Never triggers a purchase."""
    reasons: list[str] = []

    hits_threshold = max_price is not None and current_price <= max_price
    hits_drop = False
    if previous_price is not None and previous_price > 0:
        drop = (previous_price - current_price) / previous_price * 100
        if drop >= drop_percent:
            hits_drop = True
            reasons.append(f"較上次下跌 {drop:.1f}%（門檻 {drop_percent:g}%）")

    if hits_threshold:
        reasons.insert(0, f"低於或等於門檻 {max_price:g}")

    if not (hits_threshold or hits_drop):
        return NotifyDecision(False, ())

    if last_notified_price is not None and current_price >= last_notified_price:
        return NotifyDecision(False, ())

    return NotifyDecision(True, tuple(reasons))

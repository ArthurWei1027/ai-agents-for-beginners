from __future__ import annotations

from typing import Protocol

from flight_price_alert.models import Offer, Route


class PriceProvider(Protocol):
    def fetch(self, route: Route, currency: str) -> Offer | None:
        """Return the cheapest cached/public offer, or None if none found."""

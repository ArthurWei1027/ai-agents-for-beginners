from __future__ import annotations

from flight_price_alert.models import Offer, Route


class MockPriceProvider:
    """Deterministic prices from routes.yaml. Used for tests and dry-run."""

    def fetch(self, route: Route, currency: str) -> Offer | None:
        if route.mock_price is None:
            return None
        return Offer(
            origin=route.origin,
            destination=route.destination,
            departure_date=route.departure_date,
            return_date=route.return_date,
            price=route.mock_price,
            currency=route.currency or currency,
            airline=route.mock_airline,
        )

from __future__ import annotations

from typing import Any

import httpx

from flight_price_alert.models import Offer, Route

PRICES_FOR_DATES = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"


class TravelpayoutsPriceProvider:
    """Public cached fares from the Aviasales Data API. Search only."""

    def __init__(self, token: str, client: httpx.Client | None = None) -> None:
        if not token:
            raise ValueError("TRAVELPAYOUTS_TOKEN 未設定")
        self.token = token
        self._client = client

    def fetch(self, route: Route, currency: str) -> Offer | None:
        params: dict[str, Any] = {
            "origin": route.origin,
            "destination": route.destination,
            "departure_at": route.departure_date,
            "currency": (route.currency or currency).lower(),
            "sorting": "price",
            "limit": 10,
            "token": self.token,
        }
        if route.return_date:
            params["return_at"] = route.return_date
            params["one_way"] = "false"
        else:
            params["one_way"] = "true"

        market = "tw" if (route.currency or currency).upper() == "TWD" else None
        if market:
            params["market"] = market

        client = self._client or httpx.Client(timeout=20.0)
        owns_client = self._client is None
        try:
            response = client.get(
                PRICES_FOR_DATES,
                params=params,
                headers={"Accept-Encoding": "gzip, deflate"},
            )
            response.raise_for_status()
            payload = response.json()
        finally:
            if owns_client:
                client.close()

        if not payload.get("success"):
            raise RuntimeError(payload.get("error") or "Travelpayouts 查價失敗")

        rows = payload.get("data") or []
        if isinstance(rows, dict):
            rows = list(rows.values())
        if not rows:
            return None

        cheapest = min(rows, key=lambda item: float(item["price"]))
        return Offer(
            origin=str(cheapest.get("origin") or route.origin),
            destination=str(cheapest.get("destination") or route.destination),
            departure_date=_date_only(cheapest.get("departure_at")) or route.departure_date,
            return_date=_date_only(cheapest.get("return_at")) or route.return_date,
            price=float(cheapest["price"]),
            currency=(payload.get("currency") or route.currency or currency).upper(),
            airline=(str(cheapest["airline"]).upper() if cheapest.get("airline") else None),
            flight_number=str(cheapest["flight_number"]) if cheapest.get("flight_number") else None,
            affiliate_path=cheapest.get("link"),
        )


def _date_only(value: object) -> str | None:
    if not value:
        return None
    text = str(value)
    return text[:10] if len(text) >= 10 else text

from __future__ import annotations

import logging
from typing import Any, Optional

from ..config import Settings
from ..models import Observation
from .serpapi_client import SerpApiClient

log = logging.getLogger(__name__)

CABIN_CODE = {"economy": 1, "premium-economy": 2, "business": 3, "first": 4}


def _itineraries(data: dict[str, Any]) -> list[dict[str, Any]]:
    return list(data.get("best_flights") or []) + list(data.get("other_flights") or [])


def parse_flights_response(
    data: dict[str, Any],
    *,
    origin: str,
    destination: str,
    city: str,
    depart_date: str,
    return_date: Optional[str],
    cabin: str,
    currency: str,
) -> Optional[Observation]:
    """Return the cheapest itinerary as one Observation, decorated with price_insights."""
    its = [i for i in _itineraries(data) if i.get("price") not in (None, "")]
    if not its:
        return None
    cheapest = min(its, key=lambda i: float(i["price"]))
    legs = cheapest.get("flights") or []
    airlines = sorted({leg.get("airline", "") for leg in legs if leg.get("airline")})
    insights = data.get("price_insights") or {}
    typical = insights.get("typical_price_range") or []
    return Observation(
        origin=origin,
        destination=destination,
        city=city,
        depart_date=depart_date,
        return_date=return_date,
        trip="round-trip" if return_date else "one-way",
        cabin=cabin,
        price=int(round(float(cheapest["price"]))),
        currency=currency,
        airline="/".join(airlines),
        stops=max(len(legs) - 1, 0) if legs else -1,
        source="serpapi_flights",
        price_level=insights.get("price_level"),
        typical_low=int(typical[0]) if len(typical) >= 1 and typical[0] is not None else None,
        typical_high=int(typical[1]) if len(typical) >= 2 and typical[1] is not None else None,
    )


class SerpApiFlightsSource:
    """Precise per-route/per-date search; used to confirm candidates and get Google's benchmark."""

    name = "serpapi_flights"

    def __init__(self, client: SerpApiClient, settings: Settings):
        self.client = client
        self.settings = settings

    def fetch(
        self,
        origin: str,
        destination: str,
        city: str,
        depart_date: str,
        return_date: Optional[str] = None,
        cabin: str = "economy",
    ) -> Optional[Observation]:
        params = {
            "engine": "google_flights",
            "departure_id": origin,
            "arrival_id": destination,
            "outbound_date": depart_date,
            "type": 1 if return_date else 2,
            "travel_class": CABIN_CODE.get(cabin, 1),
            "currency": self.settings.currency,
            "gl": self.settings.gl,
            "hl": self.settings.hl,
            "adults": self.settings.adults,
            "sort_by": 2,
        }
        if return_date:
            params["return_date"] = return_date
        data = self.client.search(params)
        return parse_flights_response(
            data,
            origin=origin,
            destination=destination,
            city=city,
            depart_date=depart_date,
            return_date=return_date,
            cabin=cabin,
            currency=self.settings.currency,
        )

from __future__ import annotations

import logging
from typing import Any

from ..config import Settings
from ..models import Observation
from .serpapi_client import SerpApiClient

log = logging.getLogger(__name__)


def parse_explore_response(data: dict[str, Any], settings: Settings, origin: str, currency: str) -> list[Observation]:
    """Map google_travel_explore destinations onto configured cities."""
    out: list[Observation] = []
    for d in data.get("destinations", []) or []:
        code = ((d.get("destination_airport") or {}).get("code") or "").upper()
        price = d.get("flight_price")
        if not code or price in (None, ""):
            continue
        dest = settings.destination_for_airport(code)
        if dest is None:
            continue
        out.append(
            Observation(
                origin=origin,
                destination=code,
                city=dest.city,
                depart_date=d.get("start_date") or "",
                return_date=d.get("end_date"),
                trip="round-trip" if d.get("end_date") else "one-way",
                price=int(round(float(price))),
                currency=currency,
                airline=d.get("airline") or d.get("airline_code") or "",
                stops=int(d.get("number_of_stops", -1)) if d.get("number_of_stops") is not None else -1,
                source="serpapi_explore",
            )
        )
    return out


class SerpApiExploreSource:
    """One call returns cheapest flexible-date fares for many cities in an area."""

    name = "serpapi_explore"

    def __init__(self, client: SerpApiClient, settings: Settings):
        self.client = client
        self.settings = settings

    def fetch_area(self, area_kgmid: str, trip_type: int = 1) -> list[Observation]:
        cfg = self.settings.section("explore")
        origin = ",".join(self.settings.origin_airports)
        params = {
            "engine": "google_travel_explore",
            "departure_id": origin,
            "arrival_area_id": area_kgmid,
            "type": trip_type,
            "travel_duration": int(cfg.get("travel_duration", 2)),
            "stops": int(cfg.get("stops", 0)),
            "currency": self.settings.currency,
            "gl": self.settings.gl,
            "hl": self.settings.hl,
            "adults": self.settings.adults,
        }
        data = self.client.search(params)
        obs = parse_explore_response(data, self.settings, self.settings.origin_airports[0], self.settings.currency)
        log.info("explore %s -> %d matching destinations", area_kgmid, len(obs))
        return obs

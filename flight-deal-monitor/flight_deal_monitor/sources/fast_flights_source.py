from __future__ import annotations

import logging
from typing import Optional

from ..config import Settings
from ..models import Observation

log = logging.getLogger(__name__)


class FastFlightsSource:
    """Free, unofficial Google Flights scraper (PyPI: fast-flights). May break when Google changes formats."""

    name = "fast_flights"

    def __init__(self, settings: Settings):
        self.settings = settings

    def fetch(
        self,
        origin: str,
        destination: str,
        city: str,
        depart_date: str,
        return_date: Optional[str] = None,
        cabin: str = "economy",
        max_stops: Optional[int] = None,
    ) -> Optional[Observation]:
        try:
            from fast_flights import FlightQuery, Passengers, create_query, get_flights
        except ImportError:  # pragma: no cover - dependency optional at import time
            log.warning("fast-flights not installed; skipping")
            return None

        if max_stops is None:
            ms = self.settings.section("sampling").get("max_stops")
            max_stops = int(ms) if ms is not None else None
        flights = [FlightQuery(date=depart_date, from_airport=origin, to_airport=destination)]
        if return_date:
            flights.append(FlightQuery(date=return_date, from_airport=destination, to_airport=origin))
        q = create_query(
            flights=flights,
            seat=cabin,
            trip="round-trip" if return_date else "one-way",
            passengers=Passengers(adults=self.settings.adults),
            currency=self.settings.currency,
            language="en",
            max_stops=max_stops,
        )
        try:
            result = get_flights(q)
        except IndexError:
            # fast-flights raises IndexError when Google returns no itineraries for the route/date
            log.info("fast-flights: no itineraries %s-%s %s", origin, destination, depart_date)
            return None
        except Exception as exc:  # network / parse errors: degrade gracefully
            log.warning("fast-flights failed %s-%s %s: %s", origin, destination, depart_date, exc)
            return None
        items = [f for f in result if getattr(f, "price", None)]
        if not items:
            return None
        cheapest = min(items, key=lambda f: f.price)
        legs = getattr(cheapest, "flights", []) or []
        return Observation(
            origin=origin,
            destination=destination,
            city=city,
            depart_date=depart_date,
            return_date=return_date,
            trip="round-trip" if return_date else "one-way",
            cabin=cabin,
            price=int(cheapest.price),
            currency=self.settings.currency,
            airline="/".join(cheapest.airlines or []),
            stops=max(len(legs) - 1, 0) if legs else -1,
            source=self.name,
        )

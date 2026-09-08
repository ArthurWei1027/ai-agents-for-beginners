from __future__ import annotations

from urllib.parse import quote_plus

AVIASALES_BASE = "https://www.aviasales.com"
GOOGLE_FLIGHTS = "https://www.google.com/travel/flights"


def google_flights_url(
    origin: str,
    destination: str,
    departure_date: str,
    return_date: str | None = None,
    currency: str = "TWD",
) -> str:
    """Search URL only. The user completes any purchase on Google Flights."""
    if return_date:
        query = f"Flights from {origin} to {destination} on {departure_date} through {return_date}"
    else:
        query = f"Flights from {origin} to {destination} on {departure_date}"
    return f"{GOOGLE_FLIGHTS}?hl=zh-TW&curr={currency}&q={quote_plus(query)}"


def aviasales_search_url(affiliate_path: str | None) -> str | None:
    """Optional reference link from the data API. Not used to place an order."""
    if not affiliate_path:
        return None
    path = affiliate_path if affiliate_path.startswith("/") else f"/{affiliate_path}"
    return f"{AVIASALES_BASE}{path}"

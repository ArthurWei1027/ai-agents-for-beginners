from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Optional

import requests

log = logging.getLogger(__name__)

BASE_URL = "https://seats.aero/partnerapi"


@dataclass
class AwardSeat:
    date: str
    source: str            # mileage program id, e.g. "alaska"
    cabin: str             # J | F | W | Y
    miles: int
    taxes: Optional[int]
    seats: int
    airlines: str
    direct: bool
    origin: str = ""
    destination: str = ""
    city: str = ""

    def as_text(self) -> str:
        d = "直飛" if self.direct else "轉機"
        route = f"{self.city}（{self.origin}→{self.destination}） " if self.origin else ""
        return f"{route}{self.date} {self.source} {self.cabin} {self.miles:,} 哩 x{self.seats} {self.airlines} {d}"


CABIN_FIELD = {"business": "J", "first": "F", "premium-economy": "W", "economy": "Y"}


def parse_cached_search(data: dict[str, Any], cabin: str) -> list[AwardSeat]:
    key = CABIN_FIELD.get(cabin, "J")
    out: list[AwardSeat] = []
    for item in data.get("data", []) or []:
        if not item.get(f"{key}Available"):
            continue
        miles_raw = item.get(f"{key}MileageCost") or "0"
        try:
            miles = int(str(miles_raw).replace(",", ""))
        except ValueError:
            continue
        if miles <= 0:
            continue
        seats = int(item.get(f"{key}RemainingSeats") or 0)
        taxes = item.get(f"{key}TotalTaxes")
        out.append(
            AwardSeat(
                date=item.get("Date", ""),
                source=item.get("Source", ""),
                cabin=key,
                miles=miles,
                taxes=int(taxes) if taxes not in (None, "") else None,
                seats=seats,
                airlines=item.get(f"{key}Airlines") or "",
                direct=bool(item.get(f"{key}Direct")),
            )
        )
    out.sort(key=lambda s: (s.miles, s.date))
    return out


class SeatsAeroSource:
    """Optional: award availability via seats.aero Partner API (Pro subscription, personal use only)."""

    name = "seats_aero"

    def __init__(self, api_key: str, timeout: int = 30, session: requests.Session | None = None):
        self.api_key = api_key
        self.timeout = timeout
        self.session = session or requests.Session()

    def cached_search(
        self,
        origin: str,
        destination: str,
        start_date: str,
        end_date: str,
        cabin: str = "business",
        take: int = 100,
    ) -> list[AwardSeat]:
        params = {
            "origin_airport": origin,
            "destination_airport": destination,
            "start_date": start_date,
            "end_date": end_date,
            "cabin": {"premium-economy": "premium"}.get(cabin, cabin),
            "take": take,
            "order_by": "lowest_mileage",
        }
        headers = {"Partner-Authorization": self.api_key, "Accept": "application/json"}
        try:
            resp = self.session.get(f"{BASE_URL}/search", params=params, headers=headers, timeout=self.timeout)
        except requests.RequestException as exc:
            log.warning("seats.aero request failed: %s", exc)
            return []
        if resp.status_code != 200:
            log.warning("seats.aero HTTP %s: %s", resp.status_code, resp.text[:200])
            return []
        return parse_cached_search(resp.json(), cabin)

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class Route:
    id: str
    origin: str
    destination: str
    departure_date: str
    return_date: Optional[str] = None
    max_price: Optional[float] = None
    drop_percent: Optional[float] = None
    mock_price: Optional[float] = None
    mock_airline: str = "XX"
    currency: Optional[str] = None


@dataclass(frozen=True)
class Offer:
    origin: str
    destination: str
    departure_date: str
    return_date: Optional[str]
    price: float
    currency: str
    airline: Optional[str] = None
    flight_number: Optional[str] = None
    affiliate_path: Optional[str] = None


@dataclass(frozen=True)
class NotifyDecision:
    should_notify: bool
    reasons: tuple[str, ...] = ()


@dataclass
class RouteSnapshot:
    last_price: Optional[float] = None
    last_checked_at: Optional[str] = None
    last_notified_at: Optional[str] = None
    last_notified_price: Optional[float] = None


@dataclass
class Settings:
    provider: str
    min_interval_minutes: int
    currency: str
    drop_percent: float
    snapshot_path: str
    routes: list[Route] = field(default_factory=list)
    travelpayouts_token: Optional[str] = None
    line_channel_access_token: Optional[str] = None
    line_user_id: Optional[str] = None


@dataclass(frozen=True)
class CheckResult:
    route_id: str
    status: str
    detail: str
    offer: Optional[Offer] = None
    notified: bool = False

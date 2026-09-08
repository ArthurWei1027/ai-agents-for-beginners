from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone
from typing import Optional


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class Observation:
    """One observed fare for a route on a date."""

    origin: str
    destination: str
    city: str
    depart_date: str
    price: int
    currency: str
    cabin: str = "economy"           # economy | business
    trip: str = "one-way"            # one-way | round-trip
    return_date: Optional[str] = None
    airline: str = ""
    stops: int = -1                  # -1 unknown
    source: str = ""                 # serpapi_explore | serpapi_flights | fast_flights
    price_level: Optional[str] = None      # low | typical | high (Google)
    typical_low: Optional[int] = None
    typical_high: Optional[int] = None
    observed_at: str = field(default_factory=utcnow_iso)

    @property
    def route_key(self) -> str:
        return f"{self.origin}-{self.destination}|{self.cabin}|{self.trip}"

    @property
    def alert_key(self) -> str:
        return f"{self.route_key}|{self.depart_date}"

    def to_row(self) -> dict:
        d = asdict(self)
        for k, v in d.items():
            if v is None:
                d[k] = ""
        return d

    _INT_FIELDS = ("price", "stops", "typical_low", "typical_high")
    _NULLABLE = ("return_date", "price_level", "typical_low", "typical_high")

    @classmethod
    def from_row(cls, row: dict) -> "Observation":
        kwargs = {}
        for f in fields(cls):
            v = row.get(f.name, "")
            if v is None or v == "":
                if f.name in cls._NULLABLE:
                    kwargs[f.name] = None
                elif f.name == "stops":
                    kwargs[f.name] = -1
                elif f.name == "price":
                    kwargs[f.name] = 0
                elif f.name == "observed_at":
                    kwargs[f.name] = utcnow_iso()
                else:
                    kwargs[f.name] = ""
                continue
            kwargs[f.name] = int(float(v)) if f.name in cls._INT_FIELDS else v
        return cls(**kwargs)


@dataclass
class Verdict:
    """Result of evaluating an observation against benchmarks."""

    observation: Observation
    is_deal: bool
    reasons: list[str] = field(default_factory=list)
    median: Optional[float] = None
    zscore: Optional[float] = None
    sample_size: int = 0
    discount_pct: Optional[float] = None   # vs median, positive = cheaper

    @property
    def score(self) -> float:
        """Higher = better deal, used for ranking."""
        s = 0.0
        if self.discount_pct:
            s += self.discount_pct * 100
        if self.zscore is not None and self.zscore < 0:
            s += -self.zscore * 5
        if self.observation.price_level == "low":
            s += 10
        return s


@dataclass
class MilesComparison:
    city: str
    cabin: str
    cash_price: int
    program: str
    points: int
    tax_twd: int
    value_per_point: float          # TWD per point
    point_cost_twd: float
    recommendation: str             # "cash" | "miles"

    def as_text(self) -> str:
        arrow = "用現金" if self.recommendation == "cash" else "考慮里程"
        return (
            f"商務現金 NT${self.cash_price:,}｜{self.program} {self.points:,} 點+稅 NT${self.tax_twd:,}"
            f" → 每點 NT${self.value_per_point:.2f}（成本 {self.point_cost_twd:.2f}）→ {arrow}"
        )

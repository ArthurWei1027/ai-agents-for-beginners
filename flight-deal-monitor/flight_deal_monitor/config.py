from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = PACKAGE_ROOT / "config" / "routes.yaml"
DEFAULT_AWARD_CHARTS = PACKAGE_ROOT / "config" / "award_charts.yaml"
DEFAULT_DATA_DIR = PACKAGE_ROOT / "data"


@dataclass
class Destination:
    city: str
    country: str
    airports: list[str]
    origins: list[str]
    floor_price: Optional[int] = None
    explicit_routes: list[tuple[str, str]] = field(default_factory=list)

    def routes(self) -> list[tuple[str, str]]:
        if self.explicit_routes:
            return list(self.explicit_routes)
        return [(o, a) for o in self.origins for a in self.airports]


@dataclass
class Settings:
    raw: dict[str, Any]
    destinations: list[Destination]
    data_dir: Path
    award_charts: dict[str, Any] = field(default_factory=dict)

    # --- convenience accessors -------------------------------------------------
    @property
    def origin_airports(self) -> list[str]:
        return list(self.raw["origin"]["airports"])

    @property
    def currency(self) -> str:
        return self.raw["origin"].get("currency", "TWD")

    @property
    def gl(self) -> str:
        return self.raw["origin"].get("gl", "tw")

    @property
    def hl(self) -> str:
        return self.raw["origin"].get("hl", "zh-TW")

    @property
    def adults(self) -> int:
        return int(self.raw["origin"].get("adults", 1))

    def section(self, name: str) -> dict[str, Any]:
        return dict(self.raw.get(name) or {})

    def destination_for_airport(self, code: str) -> Optional[Destination]:
        for d in self.destinations:
            if code in d.airports:
                return d
        return None

    def destination_for_city(self, name: str) -> Optional[Destination]:
        for d in self.destinations:
            if d.city == name:
                return d
        return None

    def all_routes(self) -> list[tuple[Destination, str, str]]:
        out = []
        for d in self.destinations:
            for o, a in d.routes():
                out.append((d, o, a))
        return out

    # --- secrets (env) -----------------------------------------------------------
    @property
    def serpapi_key(self) -> Optional[str]:
        return os.environ.get("SERPAPI_KEY") or None

    @property
    def line_token(self) -> Optional[str]:
        return os.environ.get("LINE_CHANNEL_ACCESS_TOKEN") or None

    @property
    def line_user_id(self) -> Optional[str]:
        return os.environ.get("LINE_USER_ID") or None

    @property
    def seats_aero_key(self) -> Optional[str]:
        return os.environ.get("SEATS_AERO_API_KEY") or None


def load_settings(
    config_path: Optional[str | Path] = None,
    award_charts_path: Optional[str | Path] = None,
    data_dir: Optional[str | Path] = None,
) -> Settings:
    cfg_path = Path(config_path or os.environ.get("FDM_CONFIG") or DEFAULT_CONFIG)
    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    default_origins = list(raw["origin"]["airports"])
    destinations = []
    for item in raw.get("destinations", []):
        explicit = []
        for r in item.get("routes") or []:
            o, _, a = str(r).partition("-")
            if not (o and a):
                raise ValueError(f"routes 格式須為 ORG-DST，得到 {r!r}（{item['city']}）")
            explicit.append((o.strip().upper(), a.strip().upper()))
        destinations.append(
            Destination(
                city=item["city"],
                country=item.get("country", ""),
                airports=list(item["airports"]),
                origins=list(item.get("origins") or default_origins),
                floor_price=item.get("floor_price"),
                explicit_routes=explicit,
            )
        )
    charts_path = Path(award_charts_path or os.environ.get("FDM_AWARD_CHARTS") or DEFAULT_AWARD_CHARTS)
    charts = {}
    if charts_path.exists():
        charts = yaml.safe_load(charts_path.read_text(encoding="utf-8")) or {}
    dd = Path(data_dir or os.environ.get("FDM_DATA_DIR") or DEFAULT_DATA_DIR)
    dd.mkdir(parents=True, exist_ok=True)
    return Settings(raw=raw, destinations=destinations, data_dir=dd, award_charts=charts)

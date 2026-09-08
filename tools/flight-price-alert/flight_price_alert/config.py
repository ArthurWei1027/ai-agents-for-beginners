from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
import os

from flight_price_alert.models import Route, Settings
from flight_price_alert.rules import MIN_INTERVAL_MINUTES, clamp_interval_minutes

TOOL_ROOT = Path(__file__).resolve().parent.parent


def load_env(env_file: Path | None = None) -> None:
    path = env_file or (TOOL_ROOT / ".env")
    load_dotenv(path)


def _require_str(raw: dict[str, Any], key: str) -> str:
    value = raw.get(key)
    if value is None or str(value).strip() == "":
        raise ValueError(f"routes.yaml 缺少欄位：{key}")
    return str(value).strip()


def parse_route(raw: dict[str, Any], default_currency: str) -> Route:
    max_price = raw.get("max_price")
    drop_percent = raw.get("drop_percent")
    mock_price = raw.get("mock_price")
    return Route(
        id=_require_str(raw, "id"),
        origin=_require_str(raw, "origin").upper(),
        destination=_require_str(raw, "destination").upper(),
        departure_date=_require_str(raw, "departure_date"),
        return_date=str(raw["return_date"]) if raw.get("return_date") else None,
        max_price=float(max_price) if max_price is not None else None,
        drop_percent=float(drop_percent) if drop_percent is not None else None,
        mock_price=float(mock_price) if mock_price is not None else None,
        mock_airline=str(raw.get("mock_airline") or "XX").upper(),
        currency=str(raw["currency"]).upper() if raw.get("currency") else default_currency,
    )


def load_settings(routes_path: Path, env_file: Path | None = None) -> Settings:
    load_env(env_file)
    with routes_path.open(encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}

    currency = str(raw.get("currency") or "TWD").upper()
    provider = str(raw.get("provider") or "mock").strip().lower()
    interval = clamp_interval_minutes(int(raw.get("min_interval_minutes") or 30))
    drop_percent = float(raw.get("drop_percent") or 10)
    snapshot = str(raw.get("snapshot_path") or "data/snapshot.json")
    snapshot_path = snapshot if Path(snapshot).is_absolute() else str(routes_path.parent / snapshot)

    routes_raw = raw.get("routes") or []
    if not routes_raw:
        raise ValueError("routes.yaml 沒有任何航線")

    routes = [parse_route(item, currency) for item in routes_raw]
    return Settings(
        provider=provider,
        min_interval_minutes=max(interval, MIN_INTERVAL_MINUTES),
        currency=currency,
        drop_percent=drop_percent,
        snapshot_path=snapshot_path,
        routes=routes,
        travelpayouts_token=os.getenv("TRAVELPAYOUTS_TOKEN") or None,
        line_channel_access_token=os.getenv("LINE_CHANNEL_ACCESS_TOKEN") or None,
        line_user_id=os.getenv("LINE_USER_ID") or None,
    )

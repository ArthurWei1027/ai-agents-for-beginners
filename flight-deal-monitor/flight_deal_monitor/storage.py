from __future__ import annotations

import csv
import json
from dataclasses import fields
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from .models import Observation

PRICES_FILE = "prices.csv"
STATE_FILE = "state.json"

_FIELDNAMES = [f.name for f in fields(Observation)]


class PriceStore:
    """Append-only CSV of observations."""

    def __init__(self, data_dir: Path):
        self.path = Path(data_dir) / PRICES_FILE

    def append(self, observations: Iterable[Observation]) -> int:
        obs = list(observations)
        if not obs:
            return 0
        new_file = not self.path.exists() or self.path.stat().st_size == 0
        with self.path.open("a", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=_FIELDNAMES)
            if new_file:
                writer.writeheader()
            for o in obs:
                writer.writerow(o.to_row())
        return len(obs)

    def load(self, since_days: int | None = None) -> list[Observation]:
        if not self.path.exists():
            return []
        cutoff = None
        if since_days is not None:
            cutoff = datetime.now(timezone.utc) - timedelta(days=since_days)
        out: list[Observation] = []
        with self.path.open(newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                try:
                    o = Observation.from_row(row)
                except (ValueError, TypeError):
                    continue
                if cutoff is not None:
                    try:
                        ts = datetime.fromisoformat(o.observed_at)
                        if ts.tzinfo is None:
                            ts = ts.replace(tzinfo=timezone.utc)
                    except ValueError:
                        continue
                    if ts < cutoff:
                        continue
                out.append(o)
        return out


class State:
    """Small JSON document: quota counters, alert history, rotation indexes."""

    def __init__(self, data_dir: Path):
        self.path = Path(data_dir) / STATE_FILE
        self.data: dict[str, Any] = {}
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8")) or {}
            except json.JSONDecodeError:
                self.data = {}
        self.data.setdefault("serpapi_usage", {})   # {"YYYY-MM": count}
        self.data.setdefault("alerts", {})          # {alert_key: {"price": int, "at": iso}}
        self.data.setdefault("route_alerts", {})    # {route_key: {"price": int, "at": iso}}
        self.data.setdefault("rotation", {})        # {"explore": idx, "sampling": idx, "business": idx}
        self.data.setdefault("runs", 0)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")

    # rotation helpers
    def next_index(self, name: str, modulo: int) -> int:
        if modulo <= 0:
            return 0
        idx = int(self.data["rotation"].get(name, 0)) % modulo
        self.data["rotation"][name] = (idx + 1) % modulo
        return idx

    # alert helpers
    def last_alert(self, key: str) -> dict[str, Any] | None:
        return self.data["alerts"].get(key)

    def last_route_alert(self, route_key: str) -> dict[str, Any] | None:
        return self.data["route_alerts"].get(route_key)

    def record_alert(self, key: str, route_key: str, price: int, at: str) -> None:
        self.data["alerts"][key] = {"price": price, "at": at}
        prev = self.data["route_alerts"].get(route_key)
        # several dates of one route sent in the same run: keep the cheapest as the route reference
        if prev is not None and prev.get("at") == at:
            price = min(price, int(prev.get("price", price)))
        self.data["route_alerts"][route_key] = {"price": price, "at": at}

    def prune_alerts(self, keep_days: int = 120) -> None:
        cutoff = datetime.now(timezone.utc) - timedelta(days=keep_days)
        for bucket in ("alerts", "route_alerts"):
            for k in list(self.data[bucket].keys()):
                try:
                    ts = datetime.fromisoformat(self.data[bucket][k]["at"])
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
                except (KeyError, ValueError):
                    del self.data[bucket][k]
                    continue
                if ts < cutoff:
                    del self.data[bucket][k]

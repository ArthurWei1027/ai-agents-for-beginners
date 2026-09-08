from __future__ import annotations

import json
from pathlib import Path

from flight_price_alert.models import RouteSnapshot


class SnapshotStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._data: dict[str, RouteSnapshot] = {}

    def load(self) -> None:
        if not self.path.exists():
            self._data = {}
            return
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        routes = payload.get("routes") or {}
        self._data = {
            key: RouteSnapshot(
                last_price=_as_float(item.get("last_price")),
                last_checked_at=item.get("last_checked_at"),
                last_notified_at=item.get("last_notified_at"),
                last_notified_price=_as_float(item.get("last_notified_price")),
            )
            for key, item in routes.items()
        }

    def get(self, route_id: str) -> RouteSnapshot:
        return self._data.get(route_id, RouteSnapshot())

    def put(self, route_id: str, snapshot: RouteSnapshot) -> None:
        self._data[route_id] = snapshot

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "routes": {
                key: {
                    "last_price": item.last_price,
                    "last_checked_at": item.last_checked_at,
                    "last_notified_at": item.last_notified_at,
                    "last_notified_price": item.last_notified_price,
                }
                for key, item in self._data.items()
            }
        }
        self.path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _as_float(value: object) -> float | None:
    if value is None or value == "":
        return None
    return float(value)

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from flight_price_alert.messages import format_alert
from flight_price_alert.models import CheckResult, Offer, RouteSnapshot, Settings
from flight_price_alert.notifiers.base import Notifier
from flight_price_alert.providers.base import PriceProvider
from flight_price_alert.providers.mock import MockPriceProvider
from flight_price_alert.providers.travelpayouts import TravelpayoutsPriceProvider
from flight_price_alert.rules import evaluate_alert
from flight_price_alert.snapshot import SnapshotStore


def build_provider(settings: Settings, client=None) -> PriceProvider:
    if settings.provider == "mock":
        return MockPriceProvider()
    if settings.provider == "travelpayouts":
        return TravelpayoutsPriceProvider(settings.travelpayouts_token or "", client=client)
    raise ValueError(f"不支援的 provider：{settings.provider}")


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def run_check(
    settings: Settings,
    provider: PriceProvider,
    notifier: Notifier,
    store: SnapshotStore,
    now: datetime | None = None,
    force: bool = False,
) -> list[CheckResult]:
    now = now or datetime.now(timezone.utc)
    results: list[CheckResult] = []
    min_delta = timedelta(minutes=settings.min_interval_minutes)

    for route in settings.routes:
        snapshot = store.get(route.id)
        last_checked = _parse_iso(snapshot.last_checked_at)
        if not force and last_checked and now - last_checked < min_delta:
            results.append(
                CheckResult(
                    route_id=route.id,
                    status="skipped_interval",
                    detail=f"距上次查詢未滿 {settings.min_interval_minutes} 分鐘",
                )
            )
            continue

        try:
            offer = provider.fetch(route, settings.currency)
        except Exception as exc:  # noqa: BLE001 — keep other routes running
            results.append(CheckResult(route_id=route.id, status="error", detail=str(exc)))
            continue

        snapshot.last_checked_at = now.isoformat()
        if offer is None:
            store.put(route.id, snapshot)
            results.append(CheckResult(route_id=route.id, status="no_offer", detail="沒有找到公開票價"))
            continue

        decision = evaluate_alert(
            current_price=offer.price,
            previous_price=snapshot.last_price,
            last_notified_price=snapshot.last_notified_price,
            max_price=route.max_price,
            drop_percent=route.drop_percent if route.drop_percent is not None else settings.drop_percent,
        )
        snapshot.last_price = offer.price

        if not decision.should_notify:
            store.put(route.id, snapshot)
            results.append(
                CheckResult(
                    route_id=route.id,
                    status="quiet",
                    detail="未達通知條件或已通知過此價格",
                    offer=offer,
                )
            )
            continue

        text = format_alert(route, offer, decision.reasons, settings.currency)
        notifier.send(text)
        snapshot.last_notified_at = now.isoformat()
        snapshot.last_notified_price = offer.price
        store.put(route.id, snapshot)
        results.append(
            CheckResult(
                route_id=route.id,
                status="notified",
                detail="；".join(decision.reasons),
                offer=offer,
                notified=True,
            )
        )

    store.save()
    return results


def default_store(settings: Settings) -> SnapshotStore:
    store = SnapshotStore(Path(settings.snapshot_path))
    store.load()
    return store


def cheapest_offer_summary(offer: Offer | None) -> str:
    if offer is None:
        return "—"
    return f"{offer.currency} {offer.price:,.0f}"

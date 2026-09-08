from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flight_price_alert.checker import run_check
from flight_price_alert.models import Route, Settings
from flight_price_alert.providers.mock import MockPriceProvider
from flight_price_alert.snapshot import SnapshotStore


class RecordingNotifier:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def send(self, text: str) -> None:
        self.messages.append(text)


def _settings(snapshot_path: Path, routes: list[Route], interval: int = 30) -> Settings:
    return Settings(
        provider="mock",
        min_interval_minutes=interval,
        currency="TWD",
        drop_percent=10,
        snapshot_path=str(snapshot_path),
        routes=routes,
    )


class CheckerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.snapshot_path = Path(self.tmp.name) / "snapshot.json"
        self.store = SnapshotStore(self.snapshot_path)
        self.store.load()
        self.notifier = RecordingNotifier()
        self.now = datetime(2026, 9, 8, 4, 0, tzinfo=timezone.utc)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_notifies_only_when_price_hits_threshold(self) -> None:
        routes = [
            Route(
                id="deal",
                origin="TPE",
                destination="NRT",
                departure_date="2026-10-12",
                max_price=9000,
                mock_price=7200,
                mock_airline="CI",
            ),
            Route(
                id="expensive",
                origin="TPE",
                destination="KIX",
                departure_date="2026-11-05",
                max_price=6000,
                mock_price=9800,
                mock_airline="IT",
            ),
        ]
        results = run_check(
            _settings(self.snapshot_path, routes),
            MockPriceProvider(),
            self.notifier,
            self.store,
            now=self.now,
        )
        statuses = {item.route_id: item.status for item in results}
        self.assertEqual(statuses["deal"], "notified")
        self.assertEqual(statuses["expensive"], "quiet")
        self.assertEqual(len(self.notifier.messages), 1)
        self.assertIn("TPE → NRT", self.notifier.messages[0])
        self.assertIn("請自行到官方頁下單", self.notifier.messages[0])

    def test_respects_minimum_interval(self) -> None:
        route = Route(
            id="deal",
            origin="TPE",
            destination="NRT",
            departure_date="2026-10-12",
            max_price=9000,
            mock_price=7200,
        )
        settings = _settings(self.snapshot_path, [route], interval=30)
        run_check(settings, MockPriceProvider(), self.notifier, self.store, now=self.now)
        self.notifier.messages.clear()
        later = SnapshotStore(self.snapshot_path)
        later.load()
        results = run_check(
            settings,
            MockPriceProvider(),
            self.notifier,
            later,
            now=self.now + timedelta(minutes=10),
        )
        self.assertEqual(results[0].status, "skipped_interval")
        self.assertEqual(self.notifier.messages, [])

    def test_force_ignores_interval_but_still_does_not_buy(self) -> None:
        route = Route(
            id="deal",
            origin="TPE",
            destination="NRT",
            departure_date="2026-10-12",
            max_price=9000,
            mock_price=6500,
        )
        settings = _settings(self.snapshot_path, [route], interval=30)
        run_check(settings, MockPriceProvider(), self.notifier, self.store, now=self.now)
        later = SnapshotStore(self.snapshot_path)
        later.load()
        results = run_check(
            settings,
            MockPriceProvider(),
            self.notifier,
            later,
            now=self.now + timedelta(minutes=5),
            force=True,
        )
        self.assertEqual(results[0].status, "quiet")
        self.assertEqual(len(self.notifier.messages), 1)


if __name__ == "__main__":
    unittest.main()

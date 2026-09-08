from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import httpx
import yaml

from flight_price_alert.cli import main
from flight_price_alert.notifiers.line import LINE_PUSH_URL, LineNotifier
from flight_price_alert.providers.travelpayouts import PRICES_FOR_DATES, TravelpayoutsPriceProvider
from flight_price_alert.models import Route


class FakeTransport(httpx.BaseTransport):
    def __init__(self, handler) -> None:
        self.handler = handler
        self.requests: list[httpx.Request] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.handler(request)


class TravelpayoutsTests(unittest.TestCase):
    def test_picks_cheapest_offer_and_does_not_book(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertTrue(str(request.url).startswith(PRICES_FOR_DATES))
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "currency": "twd",
                    "data": [
                        {"price": 9100, "airline": "IT", "departure_at": "2026-10-12T09:00:00+08:00", "link": "/search/b"},
                        {
                            "price": 7200,
                            "airline": "CI",
                            "flight_number": "110",
                            "departure_at": "2026-10-12T08:00:00+08:00",
                            "return_at": "2026-10-19T12:00:00+09:00",
                            "origin": "TPE",
                            "destination": "NRT",
                            "link": "/search/a",
                        },
                    ],
                },
            )

        transport = FakeTransport(handler)
        client = httpx.Client(transport=transport)
        provider = TravelpayoutsPriceProvider("token-demo", client=client)
        offer = provider.fetch(
            Route(
                id="tpe-nrt",
                origin="TPE",
                destination="NRT",
                departure_date="2026-10-12",
                return_date="2026-10-19",
            ),
            "TWD",
        )
        self.assertIsNotNone(offer)
        assert offer is not None
        self.assertEqual(offer.price, 7200)
        self.assertEqual(offer.airline, "CI")
        self.assertEqual(offer.affiliate_path, "/search/a")
        self.assertEqual(len(transport.requests), 1)
        self.assertNotIn("order", str(transport.requests[0].url))
        self.assertNotIn("booking", str(transport.requests[0].url))


class LineNotifierTests(unittest.TestCase):
    def test_sends_push_text_only(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(str(request.url), LINE_PUSH_URL)
            body = request.read()
            self.assertIn("機票價格提醒".encode("utf-8"), body)
            self.assertNotIn(b"checkout", body)
            return httpx.Response(200, json={})

        transport = FakeTransport(handler)
        client = httpx.Client(transport=transport)
        LineNotifier("line-token", "U123", client=client).send("機票價格提醒（僅通知）")
        self.assertEqual(len(transport.requests), 1)


class DryRunCliTests(unittest.TestCase):
    def test_dry_run_prints_alert_and_skips_line(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            routes_path = Path(tmp) / "routes.yaml"
            routes_path.write_text(
                yaml.safe_dump(
                    {
                        "provider": "mock",
                        "min_interval_minutes": 30,
                        "currency": "TWD",
                        "drop_percent": 10,
                        "snapshot_path": str(Path(tmp) / "snapshot.json"),
                        "routes": [
                            {
                                "id": "tpe-nrt-below-threshold",
                                "origin": "TPE",
                                "destination": "NRT",
                                "departure_date": "2026-10-12",
                                "return_date": "2026-10-19",
                                "max_price": 9000,
                                "mock_price": 7200,
                                "mock_airline": "CI",
                            }
                        ],
                    },
                    allow_unicode=True,
                ),
                encoding="utf-8",
            )
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = main(["--routes", str(routes_path), "--dry-run", "--force"])
            output = buffer.getvalue()
            self.assertEqual(code, 0)
            self.assertIn("NOTIFY", output)
            self.assertIn("請自行到官方頁下單", output)
            self.assertIn("https://www.google.com/travel/flights", output)


class ConfigClampTests(unittest.TestCase):
    def test_load_settings_clamps_interval(self) -> None:
        from flight_price_alert.config import load_settings

        with tempfile.TemporaryDirectory() as tmp:
            routes_path = Path(tmp) / "routes.yaml"
            routes_path.write_text(
                yaml.safe_dump(
                    {
                        "provider": "mock",
                        "min_interval_minutes": 1,
                        "routes": [
                            {
                                "id": "x",
                                "origin": "TPE",
                                "destination": "NRT",
                                "departure_date": "2026-10-12",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            settings = load_settings(routes_path)
            self.assertEqual(settings.min_interval_minutes, 15)


if __name__ == "__main__":
    unittest.main()

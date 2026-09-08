from __future__ import annotations

import unittest

from flight_price_alert.links import aviasales_search_url, google_flights_url
from flight_price_alert.messages import format_alert
from flight_price_alert.models import Offer, Route


class LinkTests(unittest.TestCase):
    def test_google_flights_url_is_search_only(self) -> None:
        url = google_flights_url("TPE", "NRT", "2026-10-12", "2026-10-19")
        self.assertTrue(url.startswith("https://www.google.com/travel/flights"))
        self.assertIn("TPE", url)
        self.assertIn("NRT", url)
        self.assertNotIn("checkout", url.lower())

    def test_alert_message_points_user_to_manual_purchase(self) -> None:
        route = Route(
            id="tpe-nrt",
            origin="TPE",
            destination="NRT",
            departure_date="2026-10-12",
            return_date="2026-10-19",
            max_price=9000,
        )
        offer = Offer(
            origin="TPE",
            destination="NRT",
            departure_date="2026-10-12",
            return_date="2026-10-19",
            price=7200,
            currency="TWD",
            airline="CI",
            affiliate_path="/search/TPE12OCTNRT19OCT1",
        )
        text = format_alert(route, offer, ("低於或等於門檻 9000",), "TWD")
        self.assertIn("僅通知，請自行到官方頁下單", text)
        self.assertIn("https://www.google.com/travel/flights", text)
        self.assertIn("https://www.aviasales.com/search/", text)
        self.assertNotIn("已為你下單", text)

    def test_aviasales_url_optional(self) -> None:
        self.assertIsNone(aviasales_search_url(None))
        self.assertEqual(
            aviasales_search_url("/search/demo"),
            "https://www.aviasales.com/search/demo",
        )


if __name__ == "__main__":
    unittest.main()

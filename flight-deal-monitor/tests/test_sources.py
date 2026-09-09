import pytest

from flight_deal_monitor.quota import SerpApiQuota
from flight_deal_monitor.sources.seats_aero import parse_cached_search
from flight_deal_monitor.sources.serpapi_client import QuotaExhausted, SerpApiClient
from flight_deal_monitor.sources.serpapi_explore import SerpApiExploreSource, parse_explore_response
from flight_deal_monitor.sources.serpapi_flights import SerpApiFlightsSource, parse_flights_response
from flight_deal_monitor.storage import State


def test_parse_explore_maps_only_configured_cities(settings, explore_json):
    obs = parse_explore_response(explore_json, settings, "TPE", "TWD")
    cities = sorted(o.city for o in obs)
    assert cities == ["大阪", "東京", "福岡"]  # Sapporo (CTS) is not configured
    tokyo = next(o for o in obs if o.city == "東京")
    assert tokyo.destination == "NRT"
    assert tokyo.price == 7800
    assert tokyo.trip == "round-trip"
    assert tokyo.return_date == "2026-11-10"
    assert tokyo.stops == 0
    assert tokyo.source == "serpapi_explore"


def test_parse_flights_cheapest_with_insights(flights_json):
    o = parse_flights_response(
        flights_json,
        origin="TPE",
        destination="BKK",
        city="曼谷",
        depart_date="2026-10-15",
        return_date=None,
        cabin="economy",
        currency="TWD",
    )
    assert o is not None
    assert o.price == 5788
    assert o.airline == "THAI"
    assert o.stops == 0
    assert o.price_level == "low"
    assert (o.typical_low, o.typical_high) == (6500, 9500)
    assert o.trip == "one-way"


def test_parse_flights_empty_returns_none():
    assert parse_flights_response({}, origin="TPE", destination="BKK", city="曼谷", depart_date="2026-10-15", return_date=None, cabin="economy", currency="TWD") is None


def test_serpapi_client_counts_quota_and_stops(settings, fake_session, fake_response, flights_json):
    state = State(settings.data_dir)
    quota = SerpApiQuota(state, monthly_budget=3, reserve=1)
    session = fake_session(router=lambda m, u, p, j: fake_response(200, flights_json))
    client = SerpApiClient("k", quota, session=session)
    src = SerpApiFlightsSource(client, settings)
    assert src.fetch("TPE", "BKK", "曼谷", "2026-10-15") is not None
    assert quota.used == 1
    src.fetch("TPE", "BKK", "曼谷", "2026-10-16")
    assert quota.used == 2
    with pytest.raises(QuotaExhausted):
        src.fetch("TPE", "BKK", "曼谷", "2026-10-17")
    sent = session.calls[0][2]
    assert sent["engine"] == "google_flights" and sent["api_key"] == "k" and sent["currency"] == "TWD"


def test_explore_source_params(settings, fake_session, fake_response, explore_json):
    state = State(settings.data_dir)
    quota = SerpApiQuota(state, 250, 10)
    session = fake_session(router=lambda m, u, p, j: fake_response(200, explore_json))
    src = SerpApiExploreSource(SerpApiClient("k", quota, session=session), settings)
    obs = src.fetch_area("/m/03_3d")
    assert len(obs) == 3
    p = session.calls[0][2]
    assert p["engine"] == "google_travel_explore"
    assert p["arrival_area_id"] == "/m/03_3d"
    assert p["departure_id"] == "TPE"


def test_parse_seats_aero_cached():
    data = {
        "data": [
            {"Date": "2026-11-01", "Source": "alaska", "JAvailable": True, "JMileageCost": "25000", "JRemainingSeats": 2, "JAirlines": "JL", "JDirect": True, "JTotalTaxes": 1200},
            {"Date": "2026-11-02", "Source": "aeroplan", "JAvailable": False, "JMileageCost": "0"},
            {"Date": "2026-11-03", "Source": "qantas", "JAvailable": True, "JMileageCost": "41,500", "JRemainingSeats": 1, "JAirlines": "CX", "JDirect": False},
        ]
    }
    seats = parse_cached_search(data, "business")
    assert [s.miles for s in seats] == [25000, 41500]
    assert seats[0].taxes == 1200 and seats[0].direct is True
    assert "直飛" in seats[0].as_text()

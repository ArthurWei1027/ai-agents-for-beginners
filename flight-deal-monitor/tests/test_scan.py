import json
from datetime import date

from flight_deal_monitor.models import Observation
from flight_deal_monitor.scan import Scanner, sample_dates
from flight_deal_monitor.sources.seats_aero import AwardSeat
from flight_deal_monitor.storage import PriceStore, State


class FakeFast:
    """Deterministic stand-in for fast-flights: cheap BKK, normal elsewhere, business quotes for Tokyo."""

    name = "fast_flights"

    def __init__(self):
        self.calls = []

    def fetch(self, origin, destination, city, depart_date, return_date=None, cabin="economy", max_stops=None):
        self.calls.append((origin, destination, depart_date, cabin))
        if cabin == "business":
            price = 15500 if city == "東京" else 32000
        elif destination == "BKK":
            price = 2800          # below floor 3000 -> deal
        else:
            price = 12000
        return Observation(origin=origin, destination=destination, city=city, depart_date=depart_date, return_date=return_date, price=price, currency="TWD", cabin=cabin, trip="round-trip" if return_date else "one-way", airline="TEST", stops=0, source="fast_flights")


def test_sample_dates_rotate_and_bounds():
    d0 = sample_dates(date(2026, 9, 8), 7, 90, 3, run_index=0)
    d1 = sample_dates(date(2026, 9, 8), 7, 90, 3, run_index=1)
    assert len(d0) == 3 and d0 != d1
    for d in d0 + d1:
        assert date(2026, 9, 15) <= date.fromisoformat(d) <= date(2026, 12, 7)


def test_scan_dry_run_without_serpapi(settings, monkeypatch, capsys):
    monkeypatch.delenv("SERPAPI_KEY", raising=False)
    monkeypatch.delenv("LINE_CHANNEL_ACCESS_TOKEN", raising=False)
    fake = FakeFast()
    sc = Scanner(settings, dry_run=True, use_serpapi=False, fast_source=fake, today=date(2026, 9, 8))
    report = sc.run()
    out = capsys.readouterr().out
    assert report.observations, "should collect observations"
    assert any(v.is_deal for v in report.verdicts)
    assert report.deals_sent and all(v.observation.destination == "BKK" for v in report.deals_sent)
    assert "曼谷" in out and "NT$2,800" in out
    assert report.serpapi_used_this_run == 0
    # business quotes for rotation produce miles comparison
    assert any(c[3] == "business" for c in fake.calls)
    # dry-run must not record alerts, but must persist observations + run counter
    state = State(settings.data_dir)
    assert state.data["alerts"] == {}
    assert state.data["runs"] == 1
    assert len(PriceStore(settings.data_dir).load()) == len(report.observations)


def test_scan_with_serpapi_and_line(settings, monkeypatch, fake_session, fake_response, explore_json, flights_json):
    monkeypatch.setenv("SERPAPI_KEY", "serp")
    monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "tok")
    monkeypatch.setenv("LINE_USER_ID", "Uxyz")

    serp_calls = []

    def serp_router(method, url, params, body):
        serp_calls.append(params)
        if params.get("engine") == "google_travel_explore":
            return fake_response(200, explore_json)
        # google_flights confirmation: cheaper than candidate and flagged low by Google
        data = json.loads(json.dumps(flights_json))
        data["best_flights"][0]["price"] = 2750
        return fake_response(200, data)

    line_calls = []

    def line_router(method, url, params, body):
        if url.endswith("/quota/consumption"):
            return fake_response(200, {"totalUsage": 3})
        line_calls.append(body)
        return fake_response(200, {})

    fake = FakeFast()
    sc = Scanner(
        settings,
        dry_run=False,
        fast_source=fake,
        today=date(2026, 9, 8),
        serpapi_session=fake_session(serp_router),
        line_session=fake_session(line_router),
    )
    report = sc.run()
    engines = [p["engine"] for p in serp_calls]
    assert engines[0] == "google_travel_explore"
    assert engines.count("google_flights") == 2      # confirm_candidates_per_run
    assert report.serpapi_used_this_run == 3
    assert report.notified is True
    assert len(line_calls) == 1                        # exactly ONE push per run
    msgs = line_calls[0]["messages"]
    assert msgs[0]["type"] == "flex"
    assert line_calls[0]["to"] == "Uxyz"
    # confirmed observations replaced candidates and carry Google insights
    sent = report.deals_sent
    assert any(v.observation.source == "serpapi_flights" and v.observation.price_level == "low" for v in sent)
    # alerts recorded -> a second run right away sends nothing
    state = State(settings.data_dir)
    assert state.data["alerts"]
    assert state.data["serpapi_usage"]

    sc2 = Scanner(settings, dry_run=False, fast_source=FakeFast(), today=date(2026, 9, 8), serpapi_session=fake_session(serp_router), line_session=fake_session(line_router))
    r2 = sc2.run()
    assert len(line_calls) == 1
    assert r2.deals_sent == []
    assert any("不推播" in n for n in r2.notes)


def test_quota_exhaustion_degrades_gracefully(settings, monkeypatch, fake_session, fake_response):
    monkeypatch.setenv("SERPAPI_KEY", "serp")
    monkeypatch.delenv("LINE_CHANNEL_ACCESS_TOKEN", raising=False)
    state = State(settings.data_dir)
    from flight_deal_monitor.quota import SerpApiQuota

    q = SerpApiQuota(state, 250, 10)
    q.spend(240)
    state.save()
    calls = []
    sc = Scanner(settings, dry_run=True, fast_source=FakeFast(), today=date(2026, 9, 8), serpapi_session=fake_session(lambda *a: calls.append(a) or fake_response(200, {})))
    report = sc.run()
    assert calls == []                                 # never hit the network
    assert report.serpapi_used_this_run == 0
    assert any("budget" in n for n in report.notes)
    assert report.deals_sent                           # fast-flights still produced deals


class FakeSeats:
    def __init__(self):
        self.calls = []

    def cached_search(self, origin, destination, start_date, end_date, cabin="business", take=100):
        self.calls.append((origin, destination, start_date, end_date, cabin))
        return [
            AwardSeat(
                date="2026-11-01",
                source="alaska",
                cabin="J",
                miles=16500,
                taxes=900,
                seats=2,
                airlines="JL",
                direct=True,
            )
        ]


def test_scan_wires_seats_aero_when_key_present(settings, monkeypatch, capsys):
    monkeypatch.setenv("SEATS_AERO_API_KEY", "sk-test")
    monkeypatch.delenv("SERPAPI_KEY", raising=False)
    monkeypatch.delenv("LINE_CHANNEL_ACCESS_TOKEN", raising=False)
    seats = FakeSeats()
    sc = Scanner(
        settings,
        dry_run=True,
        use_serpapi=False,
        fast_source=FakeFast(),
        seats_source=seats,
        today=date(2026, 9, 8),
    )
    report = sc.run()
    assert seats.calls, "should query seats.aero when adapter is injected"
    assert report.award_seats
    assert report.award_seats[0].origin and report.award_seats[0].city
    out = capsys.readouterr().out
    assert "里程機位" in out and "16500" in out.replace(",", "")


def test_scan_skips_seats_aero_without_key(settings, monkeypatch):
    monkeypatch.delenv("SEATS_AERO_API_KEY", raising=False)
    sc = Scanner(settings, dry_run=True, use_serpapi=False, fast_source=FakeFast(), today=date(2026, 9, 8))
    report = sc.run()
    assert sc.seats is None
    assert report.award_seats == []

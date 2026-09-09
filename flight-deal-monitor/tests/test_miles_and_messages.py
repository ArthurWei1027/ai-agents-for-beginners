import json

from flight_deal_monitor.miles_value import compare_cash_vs_miles, miles_equivalent_cash
from flight_deal_monitor.models import Observation, Verdict
from flight_deal_monitor.notifiers import build_flex_message, build_text_message
from flight_deal_monitor.notifiers.line import LineNotifier, google_flights_url
from flight_deal_monitor.sources.seats_aero import AwardSeat


def test_compare_picks_best_option_and_recommends(settings):
    charts = settings.award_charts
    # Tokyo business cash NT$18,000: best option 16,500 pts + 900 tax -> (18000-900)/16500 = 1.036/pt > 0.4 -> miles
    cmp = compare_cash_vs_miles(charts, "東京", "business", 18000)
    assert cmp is not None
    assert cmp.points == 16500
    assert cmp.recommendation == "miles"
    assert cmp.value_per_point > 1.0
    # very cheap cash fare NT$6,000 -> (6000-900)/16500 = 0.31 < 0.4 -> cash
    cheap = compare_cash_vs_miles(charts, "東京", "business", 6000)
    assert cheap.recommendation == "cash"
    assert "用現金" in cheap.as_text()


def test_compare_unknown_city_or_no_options(settings):
    assert compare_cash_vs_miles(settings.award_charts, "火星", "business", 10000) is None
    assert compare_cash_vs_miles(settings.award_charts, "富國島", "business", 10000) is None
    assert compare_cash_vs_miles(settings.award_charts, "東京", "business", 0) is None


def test_miles_equivalent_cash():
    assert miles_equivalent_cash(16500, 900, 0.26) == 5190


def _deal(price=4400, city="曼谷", dest="BKK", cabin="economy"):
    o = Observation(origin="TPE", destination=dest, city=city, depart_date="2026-10-15", price=price, currency="TWD", airline="THAI", stops=0, cabin=cabin)
    return Verdict(observation=o, is_deal=True, reasons=["低於硬性底價 NT$4,500", "Google 標示為低價"], discount_pct=0.2)


def test_text_message_contents(settings):
    cmp = compare_cash_vs_miles(settings.award_charts, "東京", "business", 18000)
    msg = build_text_message([_deal()], [cmp])
    assert msg["type"] == "text"
    assert "曼谷（TPE→BKK）2026-10-15" in msg["text"]
    assert "NT$4,400" in msg["text"]
    assert "低於硬性底價" in msg["text"]
    assert "google.com/travel/flights" in msg["text"]
    assert "東京：商務現金 NT$18,000" in msg["text"]
    assert len(msg["text"]) <= 5000


def test_flex_message_structure(settings):
    deals = [_deal(price=4400 + i, dest="BKK") for i in range(14)]
    msgs = build_flex_message(deals, [])
    assert len(msgs) == 1
    flex = msgs[0]
    assert flex["type"] == "flex"
    assert flex["contents"]["type"] == "carousel"
    assert len(flex["contents"]["contents"]) == 12  # LINE cap
    bubble = flex["contents"]["contents"][0]
    assert bubble["footer"]["contents"][0]["action"]["uri"].startswith("https://www.google.com/travel/flights")
    json.dumps(flex)  # serialisable


def test_text_message_includes_award_seats():
    seat = AwardSeat(
        date="2026-11-01",
        source="alaska",
        cabin="J",
        miles=16500,
        taxes=900,
        seats=2,
        airlines="JL",
        direct=True,
        origin="TPE",
        destination="NRT",
        city="東京",
    )
    msg = build_text_message([_deal()], [], award_seats=[seat])
    assert "商務艙里程機位" in msg["text"]
    assert "東京（TPE→NRT）" in msg["text"]
    assert "16,500" in msg["text"]


def test_google_flights_url_encodes():
    url = google_flights_url(_deal())
    assert "Flights%20to%20BKK%20from%20TPE%20on%202026-10-15" in url


def test_line_notifier_push_and_quota_guard(fake_session, fake_response):
    def router(method, url, params, body):
        if url.endswith("/quota/consumption"):
            return fake_response(200, {"totalUsage": 12})
        return fake_response(200, {})

    s = fake_session(router)
    n = LineNotifier("tok", "Uabc", quota_stop_at=190, session=s)
    assert n.send([{"type": "text", "text": "hi"}]) is True
    push = [c for c in s.calls if c[0] == "POST"][0]
    assert push[2]["to"] == "Uabc" and push[3]["Authorization"] == "Bearer tok"

    def router_full(method, url, params, body):
        return fake_response(200, {"totalUsage": 195})

    n2 = LineNotifier("tok", "Uabc", quota_stop_at=190, session=fake_session(router_full))
    assert n2.send([{"type": "text", "text": "hi"}]) is False

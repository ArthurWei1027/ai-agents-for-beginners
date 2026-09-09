from datetime import datetime, timedelta, timezone

from flight_deal_monitor.alerts import AlertFilter
from flight_deal_monitor.benchmark import Benchmark
from flight_deal_monitor.models import Observation, Verdict
from flight_deal_monitor.storage import PriceStore, State


def _obs(price, depart="2026-10-15", dest="BKK", city="曼谷", cabin="economy", **kw):
    return Observation(origin="TPE", destination=dest, city=city, depart_date=depart, price=price, currency="TWD", cabin=cabin, **kw)


def _history(prices, dest="BKK", city="曼谷"):
    return [_obs(p, depart=f"2026-10-{(i % 28) + 1:02d}", dest=dest, city=city, observed_at="2026-09-01T00:00:00+00:00") for i, p in enumerate(prices)]


def test_benchmark_no_history_uses_floor_only(settings):
    b = Benchmark(settings, [])
    v = b.evaluate(_obs(2900))          # 曼谷 floor 3000
    assert v.is_deal and any("硬性底價" in r for r in v.reasons)
    v2 = b.evaluate(_obs(6000))
    assert not v2.is_deal and v2.sample_size == 0


def test_benchmark_median_discount_and_zscore(settings):
    hist = _history([7000, 7200, 6900, 7100, 7300, 7000, 6950, 7050])
    b = Benchmark(settings, hist)
    v = b.evaluate(_obs(5600))          # ~21% below median 7025
    assert v.is_deal
    assert v.discount_pct and v.discount_pct > 0.15
    assert any("中位數" in r for r in v.reasons)
    assert any("異常" in r for r in v.reasons)
    normal = b.evaluate(_obs(6900))
    assert not normal.is_deal


def test_benchmark_min_samples_guard(settings):
    hist = _history([9000, 9100, 9200])  # < min_samples (5)
    b = Benchmark(settings, hist)
    v = b.evaluate(_obs(7000))
    assert not v.is_deal               # not enough samples; above floor; no google signal
    assert v.sample_size == 3


def test_benchmark_google_signals(settings):
    b = Benchmark(settings, [])
    v = b.evaluate(_obs(6200, price_level="low", typical_low=6500, typical_high=9500))
    assert v.is_deal
    assert any("Google 標示" in r for r in v.reasons)
    assert any("典型區間" in r for r in v.reasons)


def test_floor_not_applied_to_business(settings):
    b = Benchmark(settings, [])
    v = b.evaluate(_obs(4000, cabin="business"))
    assert not v.is_deal


def test_alert_filter_dedup_cooldown_and_redrop(settings):
    state = State(settings.data_dir)
    now = datetime(2026, 9, 8, 12, 0, tzinfo=timezone.utc)
    f = AlertFilter(settings, state, now=now)
    v = Verdict(observation=_obs(4400), is_deal=True, reasons=["x"])
    assert f.should_send(v)
    f.mark_sent([v])
    # immediately again, same price -> suppressed
    assert not AlertFilter(settings, state, now=now + timedelta(hours=1)).should_send(v)
    # price re-drops >= 5% -> allowed
    cheaper = Verdict(observation=_obs(4100), is_deal=True, reasons=["x"])
    assert AlertFilter(settings, state, now=now + timedelta(hours=1)).should_send(cheaper)
    # after cooldown -> allowed
    assert AlertFilter(settings, state, now=now + timedelta(hours=25)).should_send(v)
    # same route, a different departure date at a similar price -> suppressed (route-level cooldown)
    other_date = Verdict(observation=_obs(4400, depart="2026-10-22"), is_deal=True, reasons=["x"])
    assert not AlertFilter(settings, state, now=now + timedelta(hours=1)).should_send(other_date)
    other_date_cheaper = Verdict(observation=_obs(4100, depart="2026-10-22"), is_deal=True, reasons=["x"])
    assert AlertFilter(settings, state, now=now + timedelta(hours=1)).should_send(other_date_cheaper)
    # a different route is unaffected
    tokyo = Verdict(observation=_obs(4400, dest="NRT", city="東京"), is_deal=True, reasons=["x"])
    assert AlertFilter(settings, state, now=now + timedelta(hours=1)).should_send(tokyo)
    # non-deals never sent
    assert not f.should_send(Verdict(observation=_obs(9000), is_deal=False))


def test_alert_filter_select_ranks_caps_and_diversifies(settings):
    state = State(settings.data_dir)
    f = AlertFilter(settings, state)
    verdicts = []
    for i in range(12):
        o = _obs(4000 + i * 10, depart=f"2026-11-{i + 1:02d}")
        verdicts.append(Verdict(observation=o, is_deal=True, reasons=["r"], discount_pct=0.30 - i * 0.01))
    # duplicate key with a cheaper price should win
    dup = Verdict(observation=_obs(3900, depart="2026-11-01"), is_deal=True, reasons=["r"], discount_pct=0.35)
    verdicts.append(dup)
    # other routes
    for i in range(6):
        verdicts.append(Verdict(observation=_obs(5000 + i, depart=f"2026-11-{i + 1:02d}", dest="NRT", city="東京"), is_deal=True, reasons=["r"], discount_pct=0.10))
        verdicts.append(Verdict(observation=_obs(4000 + i, depart=f"2026-11-{i + 1:02d}", dest="KIX", city="大阪"), is_deal=True, reasons=["r"], discount_pct=0.12))
    chosen = f.select(verdicts)
    assert len(chosen) == 6                          # 3 routes x max 2 dates
    assert chosen[0].observation.price == 3900
    routes = [v.observation.route_key for v in chosen]
    assert all(routes.count(r) <= 2 for r in set(routes))
    assert len({v.observation.alert_key for v in chosen}) == len(chosen)


def test_store_roundtrip(settings):
    store = PriceStore(settings.data_dir)
    o = _obs(5788, airline="THAI", stops=0, source="fast_flights", price_level="low", typical_low=6500, typical_high=9500)
    assert store.append([o]) == 1
    loaded = store.load()
    assert len(loaded) == 1
    got = loaded[0]
    assert got.price == 5788 and got.typical_high == 9500 and got.return_date is None and got.stops == 0
    assert got.route_key == o.route_key
    assert store.load(since_days=0) == [] or all(x.observed_at >= o.observed_at for x in store.load(since_days=0))

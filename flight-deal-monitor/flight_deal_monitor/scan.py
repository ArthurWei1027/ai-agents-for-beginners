from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Optional

from .alerts import AlertFilter
from .benchmark import Benchmark
from .config import Settings
from .miles_value import compare_cash_vs_miles, miles_equivalent_cash
from .models import MilesComparison, Observation, Verdict
from .notifiers import ConsoleNotifier, LineNotifier, build_flex_message, build_text_message
from .quota import SerpApiQuota
from .sources import AwardSeat, FastFlightsSource, SeatsAeroSource, SerpApiExploreSource, SerpApiFlightsSource
from .sources.serpapi_client import QuotaExhausted, SerpApiClient, SerpApiError
from .storage import PriceStore, State

log = logging.getLogger(__name__)


@dataclass
class ScanReport:
    observations: list[Observation] = field(default_factory=list)
    verdicts: list[Verdict] = field(default_factory=list)
    deals_sent: list[Verdict] = field(default_factory=list)
    miles: list[MilesComparison] = field(default_factory=list)
    award_seats: list[AwardSeat] = field(default_factory=list)
    serpapi_used_this_run: int = 0
    serpapi_used_month: int = 0
    notified: bool = False
    notes: list[str] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"observations={len(self.observations)} deals={sum(1 for v in self.verdicts if v.is_deal)} "
            f"sent={len(self.deals_sent)} miles_cmp={len(self.miles)} award={len(self.award_seats)} "
            f"serpapi_run={self.serpapi_used_this_run} serpapi_month={self.serpapi_used_month} notified={self.notified}"
        )


def sample_dates(today: date, min_lead: int, horizon: int, count: int, run_index: int) -> list[str]:
    """Evenly spaced departure dates across [today+min_lead, today+horizon], offset rotates per run."""
    span = max(horizon - min_lead, 1)
    count = max(1, min(count, span))
    step = span / count
    offset = int(run_index % max(int(step), 1))
    out = []
    for k in range(count):
        d = today + timedelta(days=min_lead + offset + int(k * step))
        if d > today + timedelta(days=horizon):
            d = today + timedelta(days=horizon)
        out.append(d.isoformat())
    return sorted(set(out))


class Scanner:
    def __init__(
        self,
        settings: Settings,
        *,
        dry_run: bool = False,
        use_serpapi: bool = True,
        use_fast_flights: bool = True,
        today: Optional[date] = None,
        fast_source: Any = None,
        serpapi_session: Any = None,
        line_session: Any = None,
        seats_source: Any = None,
        seats_session: Any = None,
    ):
        self.settings = settings
        self.dry_run = dry_run
        self.today = today or date.today()
        self.store = PriceStore(settings.data_dir)
        self.state = State(settings.data_dir)
        s_cfg = settings.section("serpapi")
        self.quota = SerpApiQuota(self.state, int(s_cfg.get("monthly_budget", 250)), int(s_cfg.get("reserve", 10)))
        self.confirm_per_run = int(s_cfg.get("confirm_candidates_per_run", 2))
        self.serpapi_client: Optional[SerpApiClient] = None
        if use_serpapi and settings.serpapi_key:
            self.serpapi_client = SerpApiClient(settings.serpapi_key, self.quota, session=serpapi_session)
        self.fast: Any = None
        if use_fast_flights:
            self.fast = fast_source or FastFlightsSource(settings)
        self.line_session = line_session
        self.seats: Any = seats_source
        if self.seats is None and settings.seats_aero_key and settings.section("seats_aero").get("enabled", True):
            self.seats = SeatsAeroSource(settings.seats_aero_key, session=seats_session)

    # ------------------------------------------------------------------ collection
    def _collect_explore(self, report: ScanReport) -> list[Observation]:
        cfg = self.settings.section("explore")
        if not cfg.get("enabled", True) or not self.serpapi_client:
            return []
        areas = list(cfg.get("areas") or [])
        if not areas:
            return []
        idx = self.state.next_index("explore", len(areas))
        area = areas[idx]
        src = SerpApiExploreSource(self.serpapi_client, self.settings)
        before = self.quota.used
        try:
            obs = src.fetch_area(area["kgmid"], trip_type=1)
            report.notes.append(f"explore {area.get('name', area['kgmid'])}: {len(obs)} 筆")
            return obs
        except QuotaExhausted as exc:
            report.notes.append(str(exc))
        except SerpApiError as exc:
            report.notes.append(f"explore 失敗: {exc}")
        finally:
            report.serpapi_used_this_run += self.quota.used - before
        return []

    def _collect_sampling(self, report: ScanReport) -> list[Observation]:
        cfg = self.settings.section("sampling")
        if not cfg.get("enabled", True) or self.fast is None:
            return []
        run_index = int(self.state.data.get("runs", 0))
        dates = sample_dates(
            self.today,
            int(cfg.get("min_lead_days", 7)),
            int(cfg.get("horizon_days", 90)),
            int(cfg.get("dates_per_route_per_run", 3)),
            run_index,
        )
        trip = cfg.get("trip", "one-way")
        stay = int(cfg.get("stay_days", 5))
        out: list[Observation] = []
        for dest, origin, airport in self.settings.all_routes():
            for d in dates:
                ret = (date.fromisoformat(d) + timedelta(days=stay)).isoformat() if trip == "round-trip" else None
                obs = self.fast.fetch(origin, airport, dest.city, d, ret, "economy")
                if obs:
                    out.append(obs)
        report.notes.append(f"sampling: {len(out)} 筆（{len(dates)} 個日期）")
        return out

    def _collect_business(self, report: ScanReport) -> list[Observation]:
        cfg = self.settings.section("sampling")
        n = int(cfg.get("business_routes_per_run", 0))
        if n <= 0 or self.fast is None:
            return []
        routes = self.settings.all_routes()
        if not routes:
            return []
        start = self.state.next_index("business", len(routes))
        picked = [routes[(start + i) % len(routes)] for i in range(min(n, len(routes)))]
        lead = int(cfg.get("min_lead_days", 7))
        horizon = int(cfg.get("horizon_days", 90))
        run_index = int(self.state.data.get("runs", 0))
        d = (self.today + timedelta(days=lead + (run_index * 7) % max(horizon - lead, 1))).isoformat()
        out = []
        for dest, origin, airport in picked:
            obs = self.fast.fetch(origin, airport, dest.city, d, None, "business")
            if obs:
                out.append(obs)
        report.notes.append(f"business: {len(out)} 筆")
        return out

    def _collect_award_seats(self, report: ScanReport) -> list[AwardSeat]:
        """Optional seats.aero Partner API: business award space on a rotating subset of routes."""
        cfg = self.settings.section("seats_aero")
        if self.seats is None or not cfg.get("enabled", True):
            return []
        routes = self.settings.all_routes()
        if not routes:
            return []
        n = int(cfg.get("routes_per_run", 2))
        per_route = int(cfg.get("max_seats_per_route", 3))
        start = self.state.next_index("seats_aero", len(routes))
        picked = [routes[(start + i) % len(routes)] for i in range(min(n, len(routes)))]
        samp = self.settings.section("sampling")
        lead = int(samp.get("min_lead_days", 7))
        horizon = int(samp.get("horizon_days", 90))
        start_date = (self.today + timedelta(days=lead)).isoformat()
        end_date = (self.today + timedelta(days=horizon)).isoformat()
        cabin = str(cfg.get("cabin", "business"))
        out: list[AwardSeat] = []
        for dest, origin, airport in picked:
            found = self.seats.cached_search(origin, airport, start_date, end_date, cabin=cabin) or []
            for s in found[:per_route]:
                s.origin = origin
                s.destination = airport
                s.city = dest.city
                out.append(s)
        report.notes.append(f"seats.aero: {len(out)} 筆（{len(picked)} 條航線）")
        return out

    # ------------------------------------------------------------------ confirmation
    def _confirm(self, candidates: list[Verdict], benchmark: Benchmark, report: ScanReport) -> list[Verdict]:
        """Re-check top candidates with SerpApi google_flights to attach Google's price_insights."""
        if not self.serpapi_client or self.confirm_per_run <= 0:
            return candidates
        src = SerpApiFlightsSource(self.serpapi_client, self.settings)
        confirmed: list[Verdict] = []
        budget = self.confirm_per_run
        for v in sorted(candidates, key=lambda x: -x.score):
            o = v.observation
            if budget <= 0 or o.source == "serpapi_flights":
                confirmed.append(v)
                continue
            before = self.quota.used
            try:
                fresh = src.fetch(o.origin, o.destination, o.city, o.depart_date, o.return_date, o.cabin)
            except (QuotaExhausted, SerpApiError) as exc:
                report.notes.append(f"confirm 失敗: {exc}")
                confirmed.append(v)
                continue
            finally:
                report.serpapi_used_this_run += self.quota.used - before
            budget -= 1
            if fresh is None:
                confirmed.append(v)
                continue
            report.observations.append(fresh)
            if fresh.price > o.price * 1.2:
                report.notes.append(f"丟棄 {o.alert_key}: 精查價 NT${fresh.price:,} 遠高於 NT${o.price:,}")
                continue
            nv = benchmark.evaluate(fresh)
            confirmed.append(nv if nv.is_deal else v)
        return confirmed

    # ------------------------------------------------------------------ miles
    def _miles(self, business_obs: list[Observation], verdicts: list[Verdict]) -> list[MilesComparison]:
        charts = self.settings.award_charts or {}
        low_cost = float((charts.get("point_cost_twd") or {}).get("low", 0.26))
        out: list[MilesComparison] = []
        by_key = {v.observation.alert_key: v for v in verdicts}
        for o in business_obs:
            cmp = compare_cash_vs_miles(charts, o.city, "business", o.price)
            if cmp is None:
                continue
            out.append(cmp)
            # cash beats even the cheapest possible points -> treat as a deal
            if o.price <= miles_equivalent_cash(cmp.points, cmp.tax_twd, low_cost):
                v = by_key.get(o.alert_key)
                if v is not None:
                    v.reasons.append(f"商務現金票低於里程票等值成本（{cmp.points:,} 點×{low_cost}+稅）")
                    v.is_deal = True
        return out

    # ------------------------------------------------------------------ run
    def run(self) -> ScanReport:
        report = ScanReport()
        bench_cfg = self.settings.section("benchmark")
        history = self.store.load(since_days=int(bench_cfg.get("window_days", 60)))
        benchmark = Benchmark(self.settings, history)

        explore_obs = self._collect_explore(report)
        sample_obs = self._collect_sampling(report)
        business_obs = self._collect_business(report)
        report.award_seats = self._collect_award_seats(report)
        new_obs = explore_obs + sample_obs + business_obs
        report.observations.extend(new_obs)

        verdicts = benchmark.evaluate_many(new_obs)
        report.miles = self._miles(business_obs, verdicts)
        candidates = [v for v in verdicts if v.is_deal]
        candidates = self._confirm(candidates, benchmark, report)
        report.verdicts = verdicts

        alerts = AlertFilter(self.settings, self.state)
        to_send = alerts.select(candidates)

        if to_send:
            miles_for_msg = report.miles[:4]
            seats_for_msg = report.award_seats[:6]
            notifier: Any
            if self.dry_run or not (self.settings.line_token and self.settings.line_user_id):
                notifier = ConsoleNotifier()
                messages = [build_text_message(to_send, miles_for_msg, award_seats=seats_for_msg)]
                if not self.dry_run:
                    report.notes.append("LINE 未設定（LINE_CHANNEL_ACCESS_TOKEN / LINE_USER_ID），改印到主控台")
            else:
                line_cfg = self.settings.section("line")
                notifier = LineNotifier(
                    self.settings.line_token,
                    self.settings.line_user_id,
                    quota_stop_at=int(line_cfg.get("quota_stop_at", 190)),
                    session=self.line_session,
                )
                messages = build_flex_message(to_send, miles_for_msg, award_seats=seats_for_msg)
            ok = notifier.send(messages)
            report.notified = ok and not self.dry_run
            if ok and not self.dry_run:
                alerts.mark_sent(to_send)
            report.deals_sent = to_send
        else:
            report.notes.append("無異常低價，不推播")

        self.store.append(report.observations)
        self.state.data["runs"] = int(self.state.data.get("runs", 0)) + 1
        self.state.prune_alerts()
        self.state.save()
        report.serpapi_used_month = self.quota.used
        return report

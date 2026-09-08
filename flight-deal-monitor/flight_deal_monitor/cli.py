from __future__ import annotations

import argparse
import logging
import statistics
import sys
from collections import defaultdict

from .config import load_settings
from .models import utcnow_iso
from .notifiers import LineNotifier
from .quota import SerpApiQuota
from .scan import Scanner
from .storage import PriceStore, State


def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--config", help="routes.yaml 路徑（預設 config/routes.yaml）")
    p.add_argument("--data-dir", help="資料目錄（預設 data/）")
    p.add_argument("-v", "--verbose", action="store_true")


def cmd_scan(args: argparse.Namespace) -> int:
    settings = load_settings(args.config, data_dir=args.data_dir)
    scanner = Scanner(
        settings,
        dry_run=args.dry_run,
        use_serpapi=not args.no_serpapi,
        use_fast_flights=not args.no_fast_flights,
    )
    report = scanner.run()
    print(report.summary())
    for n in report.notes:
        print(f"- {n}")
    if args.dry_run and not report.deals_sent:
        print("(dry-run) 本次沒有可推播的低價。")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    settings = load_settings(args.config, data_dir=args.data_dir)
    store = PriceStore(settings.data_dir)
    obs = store.load(since_days=args.days)
    if not obs:
        print("尚無歷史資料。")
        return 0
    by_route: dict[str, list[int]] = defaultdict(list)
    latest: dict[str, tuple[str, int, str]] = {}
    for o in obs:
        by_route[o.route_key].append(o.price)
        cur = latest.get(o.route_key)
        if cur is None or o.observed_at > cur[0]:
            latest[o.route_key] = (o.observed_at, o.price, o.depart_date)
    print(f"近 {args.days} 天觀測 {len(obs)} 筆，{len(by_route)} 條航線")
    print(f"{'航線':<28}{'n':>4}{'最低':>9}{'中位':>9}{'最新':>9}  最新出發日")
    for k in sorted(by_route):
        p = by_route[k]
        lt = latest[k]
        print(f"{k:<28}{len(p):>4}{min(p):>9,}{int(statistics.median(p)):>9,}{lt[1]:>9,}  {lt[2]}")
    return 0


def cmd_quota(args: argparse.Namespace) -> int:
    settings = load_settings(args.config, data_dir=args.data_dir)
    state = State(settings.data_dir)
    s_cfg = settings.section("serpapi")
    q = SerpApiQuota(state, int(s_cfg.get("monthly_budget", 250)), int(s_cfg.get("reserve", 10)))
    print(f"SerpApi 本月已用 {q.used} / {q.budget}（保留 {q.reserve}，可用 {q.remaining}）")
    print(f"累計執行次數 {state.data.get('runs', 0)}，記錄中的提醒 {len(state.data.get('alerts', {}))} 筆")
    if settings.line_token:
        used = LineNotifier(settings.line_token, settings.line_user_id or "").consumed_this_month()
        print(f"LINE 本月已用訊息 {used if used is not None else '未知'}")
    return 0


def cmd_notify_test(args: argparse.Namespace) -> int:
    settings = load_settings(args.config, data_dir=args.data_dir)
    if not (settings.line_token and settings.line_user_id):
        print("缺少 LINE_CHANNEL_ACCESS_TOKEN 或 LINE_USER_ID 環境變數", file=sys.stderr)
        return 2
    line_cfg = settings.section("line")
    n = LineNotifier(settings.line_token, settings.line_user_id, quota_stop_at=int(line_cfg.get("quota_stop_at", 190)))
    text = args.text or f"✈️ flight-deal-monitor 測試訊息 {utcnow_iso()}\n監控航線：" + "、".join(d.city for d in settings.destinations)
    ok = n.send([{"type": "text", "text": text}])
    print("已送出" if ok else "送出失敗")
    return 0 if ok else 1


def cmd_config_check(args: argparse.Namespace) -> int:
    settings = load_settings(args.config, data_dir=args.data_dir)
    routes = settings.all_routes()
    print(f"出發：{settings.origin_airports}  幣別：{settings.currency}")
    print(f"目的地 {len(settings.destinations)} 城 / {len(routes)} 條航線")
    for d in settings.destinations:
        pairs = ", ".join(f"{o}-{a}" for o, a in d.routes())
        print(f"  {d.city:<6} 底價 NT${d.floor_price or 0:>6,}  {pairs}")
    print(f"SerpApi key: {'有' if settings.serpapi_key else '無'}  LINE: {'有' if settings.line_token and settings.line_user_id else '無'}  seats.aero: {'有' if settings.seats_aero_key else '無'}")
    charts = settings.award_charts.get("destinations", {})
    print(f"里程參考表：{len(charts)} 城")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="flight-deal-monitor", description="TPE 出發機票低價監控 + LINE 通知")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("scan", help="執行一次掃描")
    _add_common(p)
    p.add_argument("--dry-run", action="store_true", help="不推播、不記錄提醒，只印出訊息")
    p.add_argument("--no-serpapi", action="store_true", help="不使用 SerpApi（不消耗配額）")
    p.add_argument("--no-fast-flights", action="store_true", help="不使用 fast-flights")
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("report", help="列出歷史價格摘要")
    _add_common(p)
    p.add_argument("--days", type=int, default=60)
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("quota", help="顯示 SerpApi / LINE 用量")
    _add_common(p)
    p.set_defaults(func=cmd_quota)

    p = sub.add_parser("notify-test", help="推一則測試訊息到 LINE")
    _add_common(p)
    p.add_argument("--text")
    p.set_defaults(func=cmd_notify_test)

    p = sub.add_parser("config-check", help="檢查設定與環境變數")
    _add_common(p)
    p.set_defaults(func=cmd_config_check)

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if getattr(args, "verbose", False) else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    return int(args.func(args))

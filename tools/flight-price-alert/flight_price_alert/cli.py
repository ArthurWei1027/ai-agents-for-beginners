from __future__ import annotations

import argparse
from pathlib import Path

from flight_price_alert.checker import build_provider, cheapest_offer_summary, default_store, run_check
from flight_price_alert.config import TOOL_ROOT, load_settings
from flight_price_alert.notifiers.line import LineNotifier
from flight_price_alert.notifiers.stdout import StdoutNotifier


def _default_routes_path() -> Path:
    candidate = TOOL_ROOT / "routes.yaml"
    if candidate.exists():
        return candidate
    return TOOL_ROOT / "routes.example.yaml"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="監控指定航線公開票價並通知。不會登入、不會下單、不會搶票。",
    )
    parser.add_argument(
        "--routes",
        type=Path,
        default=_default_routes_path(),
        help="航線設定檔（預設 routes.yaml，否則 routes.example.yaml）",
    )
    parser.add_argument("--env-file", type=Path, default=None, help="可選的 .env 路徑")
    parser.add_argument("--dry-run", action="store_true", help="只印出將送出的訊息，不推 LINE")
    parser.add_argument("--stdout", action="store_true", help="強制把通知印到終端，不推 LINE")
    parser.add_argument("--force", action="store_true", help="忽略最短輪詢間隔")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings(args.routes, env_file=args.env_file)

    if settings.provider == "travelpayouts" and not settings.travelpayouts_token:
        print("provider=travelpayouts 但未設定 TRAVELPAYOUTS_TOKEN")
        return 2

    use_stdout = args.dry_run or args.stdout
    if use_stdout:
        notifier = StdoutNotifier()
    else:
        if not settings.line_channel_access_token or not settings.line_user_id:
            print("未設定 LINE_CHANNEL_ACCESS_TOKEN / LINE_USER_ID。可用 --dry-run 先看訊息。")
            return 2
        notifier = LineNotifier(settings.line_channel_access_token, settings.line_user_id)

    provider = build_provider(settings)
    store = default_store(settings)
    results = run_check(settings, provider, notifier, store, force=args.force)

    print("查價結果（僅監控／通知，不下單）")
    for item in results:
        price = cheapest_offer_summary(item.offer)
        flag = "NOTIFY" if item.notified else item.status.upper()
        print(f"- {item.route_id}: {flag} | {price} | {item.detail}")

    return 0

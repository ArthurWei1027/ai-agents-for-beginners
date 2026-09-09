from __future__ import annotations

import logging
from typing import Any, Optional

import requests

from ..models import MilesComparison, Verdict
from ..sources.seats_aero import AwardSeat

log = logging.getLogger(__name__)

PUSH_URL = "https://api.line.me/v2/bot/message/push"
QUOTA_CONSUMPTION_URL = "https://api.line.me/v2/bot/message/quota/consumption"

_CABIN_LABEL = {"economy": "經濟", "business": "商務", "premium-economy": "豪經", "first": "頭等"}
_TRIP_LABEL = {"one-way": "單程", "round-trip": "來回"}


def google_flights_url(v: Verdict) -> str:
    o = v.observation
    q = f"Flights to {o.destination} from {o.origin} on {o.depart_date}"
    if o.return_date:
        q += f" through {o.return_date}"
    if o.cabin == "business":
        q += " business class"
    return "https://www.google.com/travel/flights?q=" + requests.utils.quote(q)


def _deal_line(v: Verdict) -> str:
    o = v.observation
    stops = "" if o.stops < 0 else ("直飛" if o.stops == 0 else f"{o.stops} 轉")
    parts = [
        f"{o.city}（{o.origin}→{o.destination}）{o.depart_date}",
        f"{_TRIP_LABEL.get(o.trip, o.trip)}{_CABIN_LABEL.get(o.cabin, o.cabin)} NT${o.price:,}",
    ]
    meta = " ".join(x for x in (o.airline, stops) if x)
    if meta:
        parts.append(meta)
    return " ".join(parts)


def _award_lines(award_seats: list[AwardSeat]) -> list[str]:
    if not award_seats:
        return []
    lines = ["", "🎟️ 商務艙里程機位（seats.aero）"]
    for s in award_seats[:6]:
        lines.append(f"· {s.as_text()}")
    return lines


def build_text_message(
    deals: list[Verdict],
    miles: list[MilesComparison],
    title: str = "✈️ 機票低價提醒",
    award_seats: Optional[list[AwardSeat]] = None,
) -> dict[str, Any]:
    lines = [title]
    for i, v in enumerate(deals, 1):
        lines.append(f"{i}. {_deal_line(v)}")
        for r in v.reasons[:2]:
            lines.append(f"   · {r}")
        lines.append(f"   {google_flights_url(v)}")
    if miles:
        lines.append("")
        lines.append("💺 商務艙：現金 vs 里程")
        for m in miles:
            lines.append(f"· {m.city}：{m.as_text()}")
    lines.extend(_award_lines(award_seats or []))
    text = "\n".join(lines)
    return {"type": "text", "text": text[:4900]}


def _bubble(v: Verdict) -> dict[str, Any]:
    o = v.observation
    body_rows = [
        {
            "type": "text",
            "text": f"{o.city}  {o.origin}→{o.destination}",
            "weight": "bold",
            "size": "lg",
            "wrap": True,
        },
        {"type": "text", "text": f"NT${o.price:,}", "weight": "bold", "size": "xxl", "color": "#D32F2F"},
        {
            "type": "text",
            "text": f"{o.depart_date}  {_TRIP_LABEL.get(o.trip, o.trip)}{_CABIN_LABEL.get(o.cabin, o.cabin)}",
            "size": "sm",
            "color": "#666666",
        },
    ]
    meta = " ".join(x for x in (o.airline, "" if o.stops < 0 else ("直飛" if o.stops == 0 else f"{o.stops} 轉")) if x)
    if meta:
        body_rows.append({"type": "text", "text": meta, "size": "sm", "color": "#666666", "wrap": True})
    for r in v.reasons[:3]:
        body_rows.append({"type": "text", "text": f"· {r}", "size": "xs", "color": "#1B5E20", "wrap": True})
    return {
        "type": "bubble",
        "size": "kilo",
        "body": {"type": "box", "layout": "vertical", "spacing": "sm", "contents": body_rows},
        "footer": {
            "type": "box",
            "layout": "vertical",
            "contents": [
                {
                    "type": "button",
                    "style": "primary",
                    "height": "sm",
                    "action": {"type": "uri", "label": "查看 Google Flights", "uri": google_flights_url(v)},
                }
            ],
        },
    }


def build_flex_message(
    deals: list[Verdict],
    miles: list[MilesComparison],
    award_seats: Optional[list[AwardSeat]] = None,
) -> list[dict[str, Any]]:
    """Flex carousel (max 12 bubbles) + optional text with miles / award seats. One push."""
    messages: list[dict[str, Any]] = []
    if deals:
        alt = f"機票低價提醒：{deals[0].observation.city} NT${deals[0].observation.price:,} 等 {len(deals)} 筆"
        messages.append(
            {
                "type": "flex",
                "altText": alt[:400],
                "contents": {"type": "carousel", "contents": [_bubble(v) for v in deals[:12]]},
            }
        )
    extra: list[str] = []
    if miles:
        extra.append("💺 商務艙：現金 vs 里程（BK 每點價值法）")
        extra.extend(f"· {m.city}：{m.as_text()}" for m in miles)
    extra.extend(_award_lines(award_seats or []))
    if extra:
        messages.append({"type": "text", "text": "\n".join(extra).lstrip()[:4900]})
    return messages


class LineNotifier:
    """LINE Official Account Messaging API push. One push (up to 5 message objects) = 1 quota unit per recipient."""

    name = "line"

    def __init__(self, channel_token: str, user_id: str, quota_stop_at: int = 190, timeout: int = 20, session: requests.Session | None = None):
        self.token = channel_token
        self.user_id = user_id
        self.quota_stop_at = quota_stop_at
        self.timeout = timeout
        self.session = session or requests.Session()

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}

    def consumed_this_month(self) -> Optional[int]:
        try:
            r = self.session.get(QUOTA_CONSUMPTION_URL, headers=self._headers(), timeout=self.timeout)
            if r.status_code == 200:
                return int(r.json().get("totalUsage", 0))
            log.warning("LINE quota check HTTP %s: %s", r.status_code, r.text[:200])
        except (requests.RequestException, ValueError) as exc:
            log.warning("LINE quota check failed: %s", exc)
        return None

    def send(self, messages: list[dict[str, Any]]) -> bool:
        if not messages:
            return True
        used = self.consumed_this_month()
        if used is not None and used >= self.quota_stop_at:
            log.warning("LINE monthly quota %s >= %s; skipping push", used, self.quota_stop_at)
            return False
        payload = {"to": self.user_id, "messages": messages[:5]}
        r = self.session.post(PUSH_URL, headers=self._headers(), json=payload, timeout=self.timeout)
        if r.status_code == 200:
            log.info("LINE push ok (%d message objects)", len(payload["messages"]))
            return True
        log.error("LINE push failed HTTP %s: %s", r.status_code, r.text[:300])
        return False

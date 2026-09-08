from __future__ import annotations

from flight_price_alert.links import aviasales_search_url, google_flights_url
from flight_price_alert.models import Offer, Route


def format_alert(route: Route, offer: Offer, reasons: tuple[str, ...], currency: str) -> str:
    buy_url = google_flights_url(
        origin=offer.origin,
        destination=offer.destination,
        departure_date=offer.departure_date,
        return_date=offer.return_date,
        currency=offer.currency or currency,
    )
    reference = aviasales_search_url(offer.affiliate_path)
    airline = offer.airline or "—"
    flight = f" {offer.flight_number}" if offer.flight_number else ""
    reason_text = "；".join(reasons) if reasons else "價格達標"

    lines = [
        "機票價格提醒（僅通知，請自行到官方頁下單）",
        "",
        f"航線：{offer.origin} → {offer.destination}",
        f"出發：{offer.departure_date}",
    ]
    if offer.return_date:
        lines.append(f"回程：{offer.return_date}")
    lines.extend(
        [
            f"最低價：{offer.currency} {offer.price:,.0f}（{airline}{flight}）",
            f"監控航線：{route.id}",
            f"原因：{reason_text}",
            "",
            "自行查閱／購買：",
            buy_url,
        ]
    )
    if reference:
        lines.extend(["", "資料來源參考連結：", reference])
    return "\n".join(lines)

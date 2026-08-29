from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs

from bot import messages
from bot.config import TICKET_COUNT, TRA_BOOKING_PAGE, get_settings
from bot.session import UserSession, store
from bot.tdx import TdxClient, TdxError, tdx_client
from bot.trains import (
    Train,
    direction_label,
    direction_stations,
    fare_map_from_payload,
    paginate,
    parse_trains,
    resolve_date_token,
    select_trains,
)

TEXT_ALIASES = {
    "北上": "dir=N",
    "去台北": "dir=N",
    "去臺北": "dir=N",
    "南下": "dir=S",
    "回家": "dir=S",
    "回豐原": "dir=S",
    "早上": "slot=AM",
    "下午": "slot=PM",
    "晚上": "slot=NT",
    "全部": "slot=ALL",
    "重來": "reset=all",
    "取消": "reset=all",
    "從頭": "reset=all",
    "幫忙": "help=SON",
    "找人幫忙": "help=SON",
    "找人": "help=SON",
}


@dataclass
class HandlerResult:
    messages: list[dict[str, Any]] = field(default_factory=list)
    push_to_son: str | None = None


def parse_postback(data: str) -> dict[str, str]:
    parsed = parse_qs(data or "", keep_blank_values=True)
    return {key: values[0] for key, values in parsed.items() if values}


def _error_result(text: str = "查詢暫時失敗，請稍後再試，或點「找人幫忙」。") -> HandlerResult:
    return HandlerResult(
        messages=[messages.text_message(text, messages.empty_slot_quick_reply())]
    )


def handle_follow() -> HandlerResult:
    return HandlerResult(messages=[messages.text_message(messages.WELCOME_TEXT)])


def handle_text(user_id: str, text: str, client: TdxClient | None = None) -> HandlerResult:
    stripped = (text or "").strip()
    if stripped in {"我的編號", "userid", "User ID"}:
        return HandlerResult(
            messages=[messages.text_message(f"您的 LINE 編號：\n{user_id}")]
        )
    if stripped in {"說明", "幫助", "help", "你好", "哈囉"}:
        return handle_follow()
    alias = TEXT_ALIASES.get(stripped)
    if alias:
        return handle_postback(user_id, alias, client=client)
    return HandlerResult(
        messages=[
            messages.text_message(
                "請點下面大按鈕，或傳「北上」「南下」。",
                messages.direction_quick_reply(),
            )
        ]
    )


def handle_postback(
    user_id: str,
    data: str,
    params: dict[str, str] | None = None,
    client: TdxClient | None = None,
) -> HandlerResult:
    payload = parse_postback(data)
    session = store.get(user_id)
    tdx = client or tdx_client
    params = params or {}

    if payload.get("help") == "SON":
        return _help_son(user_id, session)
    if payload.get("reset") == "all":
        store.reset(user_id)
        return HandlerResult(messages=[messages.text_message(messages.RESET_TEXT)])
    if payload.get("reset") == "slot":
        session.slot = None
        session.offset = 0
        if session.direction and session.date:
            return HandlerResult(
                messages=[
                    messages.ask_slot_message(
                        direction_label(session.direction), session.date
                    )
                ]
            )
        return handle_postback(user_id, "reset=all", client=tdx)
    if "book" in payload:
        return _book(payload, session, tdx)
    if "more" in payload:
        try:
            session.offset = int(payload["more"])
        except ValueError:
            session.offset = 0
        return _search(session, tdx)
    if payload.get("dir") == "ASK_TODAY":
        session.date = resolve_date_token("today")
        session.pending_today = True
        session.slot = None
        session.offset = 0
        return HandlerResult(messages=[messages.ask_direction_today_message()])
    if "dir" in payload:
        session.direction = payload["dir"]
        session.offset = 0
        if session.pending_today:
            session.pending_today = False
            session.slot = "ALL"
            if session.date:
                return _search(session, tdx)
        if not session.date:
            return HandlerResult(
                messages=[messages.ask_date_message(direction_label(session.direction))]
            )
        if not session.slot:
            return HandlerResult(
                messages=[
                    messages.ask_slot_message(
                        direction_label(session.direction), session.date
                    )
                ]
            )
        return _search(session, tdx)
    if "date" in payload:
        iso = resolve_date_token(payload["date"], params.get("date"))
        if not iso:
            return HandlerResult(messages=[messages.text_message("日期看不懂，請再選一次。")])
        session.date = iso
        session.offset = 0
        if not session.direction:
            return HandlerResult(messages=[messages.ask_direction_today_message()])
        return HandlerResult(
            messages=[
                messages.ask_slot_message(direction_label(session.direction), session.date)
            ]
        )
    if "slot" in payload:
        session.slot = payload["slot"]
        session.offset = 0
        if not session.direction:
            return HandlerResult(
                messages=[
                    messages.text_message("請先選北上或南下。", messages.direction_quick_reply())
                ]
            )
        if not session.date:
            return HandlerResult(
                messages=[messages.ask_date_message(direction_label(session.direction))]
            )
        return _search(session, tdx)
    return HandlerResult(
        messages=[
            messages.text_message("請點下面大按鈕開始。", messages.direction_quick_reply())
        ]
    )


def _help_son(user_id: str, session: UserSession) -> HandlerResult:
    direction_text = direction_label(session.direction) if session.direction else None
    summary = messages.session_summary(direction_text, session.date, session.slot)
    son_id = messages.configured_son_id()
    dad_text = messages.HELP_DAD_TEXT if son_id else messages.HELP_DAD_UNCONFIGURED
    result = HandlerResult(messages=[messages.text_message(dad_text)])
    if son_id:
        result.push_to_son = messages.help_son_text(user_id, summary)
    return result


def _search(session: UserSession, client: TdxClient) -> HandlerResult:
    if not session.direction or not session.date:
        return HandlerResult(messages=[messages.text_message("請先選方向和日期。")])
    origin, dest = direction_stations(session.direction)
    try:
        timetable = client.daily_timetable(origin, dest, session.date)
        try:
            fares = fare_map_from_payload(client.od_fare(origin, dest))
        except TdxError:
            fares = {}
    except TdxError:
        return _error_result()
    trains = select_trains(
        parse_trains(timetable, origin, dest, session.date, fares),
        session.slot or "ALL",
        session.date,
    )
    page, next_offset, has_more = paginate(trains, session.offset)
    if not page:
        return HandlerResult(
            messages=[
                messages.text_message(messages.NO_TRAINS_TEXT, messages.empty_slot_quick_reply())
            ]
        )
    return HandlerResult(
        messages=[
            messages.train_flex_message(
                page,
                direction_label(session.direction),
                session.date,
                session.slot or "ALL",
                has_more,
                next_offset,
            )
        ]
    )


def _book(payload: dict[str, str], session: UserSession, client: TdxClient) -> HandlerResult:
    train_no = payload.get("book", "").strip()
    direction = payload.get("dir") or session.direction
    date = payload.get("d") or session.date
    if not train_no or not direction or not date:
        return HandlerResult(messages=[messages.text_message("班次資料不足，請重新查一次。")])
    origin, dest = direction_stations(direction)
    try:
        timetable = client.daily_timetable(origin, dest, date)
        try:
            fares = fare_map_from_payload(client.od_fare(origin, dest))
        except TdxError:
            fares = {}
    except TdxError:
        train = Train(
            train_no=train_no,
            train_type_code="",
            train_type_name="列車",
            origin_id=origin,
            dest_id=dest,
            origin_name="豐原" if origin == "3230" else "臺北",
            dest_name="臺北" if dest == "1000" else "豐原",
            date=date,
            departure="",
            arrival="",
        )
        return HandlerResult(
            messages=messages.booking_messages(train, _booking_url(train, client))
        )
    trains = parse_trains(timetable, origin, dest, date, fares)
    match = next((item for item in trains if item.train_no == train_no), None)
    if match is None:
        match = Train(
            train_no=train_no,
            train_type_code="",
            train_type_name="列車",
            origin_id=origin,
            dest_id=dest,
            origin_name="豐原" if origin == "3230" else "臺北",
            dest_name="臺北" if dest == "1000" else "豐原",
            date=date,
            departure="",
            arrival="",
        )
    return HandlerResult(messages=messages.booking_messages(match, _booking_url(match, client)))


def _booking_url(train: Train, client: TdxClient) -> str:
    settings = get_settings()
    if settings.tdx_tra_deeplink_url:
        deeplink = client.booking_deeplink(
            {
                "originStationID": train.origin_id,
                "destinationStationID": train.dest_id,
                "trainDate": train.date,
                "trainNo": train.train_no,
                "ticket_type": "S",
                "quantity": str(TICKET_COUNT),
                "fareClass": "5",
            }
        )
        if deeplink:
            return deeplink
    return TRA_BOOKING_PAGE

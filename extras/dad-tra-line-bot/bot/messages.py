from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from bot.config import (
    PASSENGER_HINT,
    TICKET_COUNT,
    TICKET_LABEL,
    TRA_APP_HINT,
    TRA_BOOKING_PAGE,
    get_settings,
)
from bot.trains import Train, format_date_zh, max_booking_iso, today_iso

WELCOME_TEXT = (
    "爸，這是專給您用的訂票助手。\n"
    "只服務兩條線：\n"
    "① 豐原 → 臺北（北上）\n"
    "② 臺北 → 豐原（南下）\n\n"
    f"固定幫您訂 {TICKET_LABEL} {TICKET_COUNT} 張（{PASSENGER_HINT}）。\n"
    "選完日期後，會先列出上午 8:00–12:00 的車；\n"
    "沒有合適的再看下午 12:00–18:00。\n"
    "選班次後會打開台鐵官方畫面，再完成付款。"
)

HELP_DAD_TEXT = (
    "已通知家人。您也可以直接傳：北上或南下。"
)

HELP_DAD_UNCONFIGURED = (
    "目前還沒設定家人通知。請直接傳訊給家人，或傳「北上／南下」自己查班次。"
)

RESET_TEXT = "好，從頭開始。請點「北上」或「南下」。"

NO_TRAINS_TEXT = "這個時段目前沒有合適班次。"

BOOKING_HINT = (
    "即將打開台鐵官方訂票。\n"
    "請在官方畫面完成付款。\n"
    f"付完後，車票在「{TRA_APP_HINT}」。\n"
    f"請選「{TICKET_LABEL}」、張數選 {TICKET_COUNT} 張。\n"
    "是否有位子，以台鐵畫面為準。"
)

SLOT_LABELS = {
    "AM": "上午 8:00–12:00",
    "PM": "下午 12:00–18:00",
    "NT": "晚上",
    "ALL": "全部",
}

TYPE_COLORS = {
    "3": "#8B1E3F",
    "4": "#C45C26",
    "10": "#3D5A80",
    "6": "#4A5568",
}


def _postback(data: str, label: str) -> dict[str, str]:
    return {"type": "postback", "label": label, "data": data, "displayText": label}


def date_picker_action() -> dict[str, Any]:
    return {
        "type": "datetimepicker",
        "label": "選出發日期",
        "data": "date=pick",
        "mode": "date",
        "initial": max_booking_iso(),
        "min": today_iso(),
        "max": max_booking_iso(),
    }


def date_quick_reply() -> dict[str, Any]:
    return {"items": [{"type": "action", "action": date_picker_action()}]}


def slot_quick_reply() -> dict[str, Any]:
    return {
        "items": [
            {"type": "action", "action": _postback("slot=AM", "上午 8–12點")},
            {"type": "action", "action": _postback("slot=PM", "下午 12–18點")},
        ]
    }


def direction_quick_reply() -> dict[str, Any]:
    return {
        "items": [
            {"type": "action", "action": _postback("dir=N", "北上 豐原→臺北")},
            {"type": "action", "action": _postback("dir=S", "南下 臺北→豐原")},
        ]
    }


def other_slot(slot: str) -> str:
    return "PM" if slot != "PM" else "AM"


def other_slot_label(slot: str) -> str:
    return SLOT_LABELS[other_slot(slot)]


def empty_slot_quick_reply(slot: str = "AM") -> dict[str, Any]:
    return {
        "items": [
            {
                "type": "action",
                "action": _postback(f"slot={other_slot(slot)}", f"看{other_slot_label(slot)}"),
            },
            {"type": "action", "action": _postback("help=SON", "找人幫忙")},
        ]
    }


def text_message(text: str, quick_reply: dict[str, Any] | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"type": "text", "text": text}
    if quick_reply:
        payload["quickReply"] = quick_reply
    return payload


def large_text_message(text: str, quick_reply: dict[str, Any] | None = None) -> dict[str, Any]:
    """給長輩看的大字卡片。LINE Flex 最大字級是 5xl。"""
    payload: dict[str, Any] = {
        "type": "flex",
        "altText": " ".join(text.split())[:400],
        "contents": {
            "type": "bubble",
            "size": "mega",
            "body": {
                "type": "box",
                "layout": "vertical",
                "paddingAll": "20px",
                "contents": [
                    {
                        "type": "text",
                        "text": text,
                        "size": "5xl",
                        "weight": "bold",
                        "wrap": True,
                    }
                ],
            },
        },
    }
    if quick_reply:
        payload["quickReply"] = quick_reply
    return payload


def ask_date_message(direction_text: str) -> dict[str, Any]:
    picker = date_picker_action()
    return {
        "type": "flex",
        "altText": f"{direction_text}，請選出發日期",
        "contents": {
            "type": "bubble",
            "size": "mega",
            "body": {
                "type": "box",
                "layout": "vertical",
                "spacing": "md",
                "contents": [
                    {
                        "type": "text",
                        "text": f"好，{direction_text}",
                        "weight": "bold",
                        "size": "5xl",
                        "wrap": True,
                    },
                    {
                        "type": "text",
                        "text": (
                            "請直接點下面按鈕選出發日期。\n"
                            "台鐵大約可訂未來一個月內的車；"
                            "日曆會先停在最遠那天，再改成您要的日子。\n"
                            "選完後會先列出上午 8:00–12:00 的車。"
                        ),
                        "size": "4xl",
                        "weight": "bold",
                        "wrap": True,
                    },
                    {
                        "type": "text",
                        "text": f"固定：{TICKET_LABEL} {TICKET_COUNT} 張（{PASSENGER_HINT}）",
                        "size": "3xl",
                        "weight": "bold",
                        "wrap": True,
                    },
                ],
            },
            "footer": {
                "type": "box",
                "layout": "vertical",
                "contents": [
                    {
                        "type": "button",
                        "style": "primary",
                        "height": "md",
                        "action": picker,
                    }
                ],
            },
        },
        "quickReply": date_quick_reply(),
    }


def ask_slot_message(direction_text: str, iso_date: str) -> dict[str, Any]:
    return large_text_message(
        f"{format_date_zh(iso_date)}　{direction_text}\n想搭哪個時段？",
        slot_quick_reply(),
    )


def ask_direction_today_message() -> dict[str, Any]:
    return large_text_message("今天要北上還是南下？", direction_quick_reply())


def _fare_text(train: Train) -> str:
    if train.fare is None:
        return f"{TICKET_LABEL} {TICKET_COUNT} 張，票價以台鐵畫面為準"
    total = train.fare * TICKET_COUNT
    return f"{TICKET_LABEL} {TICKET_COUNT} 張約 ${total}（單張 ${train.fare}）"


def _train_bubble(train: Train, slot: str) -> dict[str, Any]:
    color = TYPE_COLORS.get(train.train_type_code, "#2F4F4F")
    book_data = urlencode(
        {
            "book": train.train_no,
            "dir": "N" if train.origin_id == "3230" else "S",
            "d": train.date,
        }
    )
    return {
        "type": "bubble",
        "size": "mega",
        "header": {
            "type": "box",
            "layout": "vertical",
            "backgroundColor": color,
            "paddingAll": "20px",
            "contents": [
                {
                    "type": "text",
                    "text": f"{train.train_type_name} {train.train_no}",
                    "color": "#FFFFFF",
                    "weight": "bold",
                    "size": "5xl",
                    "wrap": True,
                },
                {
                    "type": "text",
                    "text": f"{train.departure} → {train.arrival}",
                    "color": "#FFFFFF",
                    "size": "5xl",
                    "weight": "bold",
                    "margin": "md",
                    "wrap": True,
                },
            ],
        },
        "body": {
            "type": "box",
            "layout": "vertical",
            "spacing": "sm",
            "contents": [
                {
                    "type": "text",
                    "text": f"發車 {train.departure}  {train.origin_name}",
                    "size": "5xl",
                    "weight": "bold",
                    "wrap": True,
                },
                {
                    "type": "text",
                    "text": f"抵達 {train.arrival}  {train.dest_name}",
                    "size": "5xl",
                    "weight": "bold",
                    "wrap": True,
                },
                {
                    "type": "text",
                    "text": f"約 {train.duration_text}" if train.duration_text else " ",
                    "size": "4xl",
                    "weight": "bold",
                    "wrap": True,
                },
                {
                    "type": "text",
                    "text": _fare_text(train),
                    "size": "4xl",
                    "weight": "bold",
                    "wrap": True,
                },
            ],
        },
        "footer": {
            "type": "box",
            "layout": "vertical",
            "spacing": "sm",
            "contents": [
                {
                    "type": "button",
                    "style": "primary",
                    "height": "md",
                    "color": color,
                    "action": {
                        "type": "postback",
                        "label": "訂這班",
                        "data": book_data,
                        "displayText": f"訂 {train.train_type_name} {train.train_no}",
                    },
                },
                {
                    "type": "button",
                    "style": "link",
                    "action": _postback(
                        f"slot={other_slot(slot)}",
                        f"看{other_slot_label(slot)}",
                    ),
                },
            ],
        },
    }


def train_flex_message(
    trains: list[Train],
    direction_text: str,
    iso_date: str,
    slot: str,
    has_more: bool,
    next_offset: int,
) -> dict[str, Any]:
    slot_name = SLOT_LABELS.get(slot, "全部")
    bubbles = [_train_bubble(train, slot) for train in trains]
    if has_more:
        bubbles.append(
            {
                "type": "bubble",
                "size": "mega",
                "body": {
                    "type": "box",
                    "layout": "vertical",
                    "contents": [
                        {
                            "type": "text",
                            "text": "還有更晚的車",
                            "size": "5xl",
                            "weight": "bold",
                            "wrap": True,
                        }
                    ],
                },
                "footer": {
                    "type": "box",
                    "layout": "vertical",
                    "contents": [
                        {
                            "type": "button",
                            "style": "primary",
                            "action": _postback(f"more={next_offset}", "看更晚的車"),
                        }
                    ],
                },
            }
        )
    contents: dict[str, Any]
    if len(bubbles) == 1:
        contents = bubbles[0]
    else:
        contents = {"type": "carousel", "contents": bubbles}
    numbers = "、".join(train.train_no for train in trains)
    alt = f"{format_date_zh(iso_date)} {direction_text} {slot_name} {numbers}"
    return {
        "type": "flex",
        "altText": alt,
        "contents": contents,
    }


def booking_messages(train: Train, booking_url: str) -> list[dict[str, Any]]:
    details = (
        f"{BOOKING_HINT}\n\n"
        f"出發：{train.origin_name}\n"
        f"抵達：{train.dest_name}\n"
        f"日期：{format_date_zh(train.date)}\n"
        f"車次：{train.train_no}\n"
        f"票種：{TICKET_LABEL}\n"
        f"張數：{TICKET_COUNT}（爸、媽）"
    )
    return [
        large_text_message(details),
        {
            "type": "flex",
            "altText": f"打開台鐵訂票 車次 {train.train_no}",
            "contents": {
                "type": "bubble",
                "size": "mega",
                "body": {
                    "type": "box",
                    "layout": "vertical",
                    "contents": [
                        {
                            "type": "text",
                            "text": "打開台鐵官方訂票",
                            "weight": "bold",
                            "size": "5xl",
                            "wrap": True,
                        },
                        {
                            "type": "text",
                            "text": "不會在這個聊天室刷卡，請在台鐵畫面完成。",
                            "size": "4xl",
                            "weight": "bold",
                            "wrap": True,
                            "margin": "md",
                        },
                    ],
                },
                "footer": {
                    "type": "box",
                    "layout": "vertical",
                    "contents": [
                        {
                            "type": "button",
                            "style": "primary",
                            "height": "md",
                            "action": {
                                "type": "uri",
                                "label": "打開台鐵訂票",
                                "uri": booking_url or TRA_BOOKING_PAGE,
                            },
                        }
                    ],
                },
            },
        },
    ]


def help_son_text(user_id: str, summary: str) -> str:
    return f"爸需要幫忙訂票\nLINE userId：{user_id}\n{summary}"


def session_summary(direction_text: str | None, iso_date: str | None, slot: str | None) -> str:
    lines = [
        f"方向：{direction_text or '尚未選'}",
        f"日期：{format_date_zh(iso_date) if iso_date else '尚未選'}",
        f"時段：{SLOT_LABELS.get(slot or '', '尚未選') if slot else '尚未選'}",
        f"票種：{TICKET_LABEL} {TICKET_COUNT} 張",
    ]
    return "\n".join(lines)


def official_booking_url() -> str:
    return TRA_BOOKING_PAGE


def configured_son_id() -> str:
    return get_settings().line_son_user_id

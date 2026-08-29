from __future__ import annotations

import json
from typing import Any

from linebot.v3.messaging import (
    DatetimePickerAction,
    FlexContainer,
    FlexMessage,
    Message,
    PostbackAction,
    QuickReply,
    QuickReplyItem,
    TextMessage,
    URIAction,
)


def _action(raw: dict[str, Any]):
    kind = raw.get("type")
    if kind == "postback":
        return PostbackAction(
            label=raw.get("label"),
            data=raw.get("data"),
            display_text=raw.get("displayText"),
        )
    if kind == "datetimepicker":
        return DatetimePickerAction(
            label=raw.get("label"),
            data=raw.get("data"),
            mode=raw.get("mode"),
            initial=raw.get("initial"),
            min=raw.get("min"),
            max=raw.get("max"),
        )
    if kind == "uri":
        return URIAction(label=raw.get("label"), uri=raw.get("uri"))
    raise ValueError(f"不支援的 action：{kind}")


def _quick_reply(raw: dict[str, Any] | None) -> QuickReply | None:
    if not raw:
        return None
    items = [
        QuickReplyItem(action=_action(item["action"]))
        for item in raw.get("items") or []
    ]
    return QuickReply(items=items) if items else None


def to_line_messages(payloads: list[dict[str, Any]]) -> list[Message]:
    messages: list[Message] = []
    for item in payloads:
        kind = item.get("type")
        if kind == "text":
            messages.append(
                TextMessage(text=item["text"], quick_reply=_quick_reply(item.get("quickReply")))
            )
        elif kind == "flex":
            messages.append(
                FlexMessage(
                    alt_text=item.get("altText") or "班次",
                    contents=FlexContainer.from_json(json.dumps(item["contents"])),
                    quick_reply=_quick_reply(item.get("quickReply")),
                )
            )
        else:
            raise ValueError(f"不支援的訊息類型：{kind}")
    return messages

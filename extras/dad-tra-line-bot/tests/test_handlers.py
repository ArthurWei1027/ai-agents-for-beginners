from __future__ import annotations

import json
from pathlib import Path

from bot.handlers import handle_follow, handle_postback, handle_text
from bot.session import store

FIXTURES = Path(__file__).parent / "fixtures"


class FakeTdx:
    def __init__(self) -> None:
        self.timetable = json.loads((FIXTURES / "timetable.json").read_text(encoding="utf-8"))
        self.fares = json.loads((FIXTURES / "odfare.json").read_text(encoding="utf-8"))
        self.deeplink_calls: list[dict[str, str]] = []

    def daily_timetable(self, origin_id: str, dest_id: str, train_date: str) -> dict:
        assert origin_id == "3230"
        assert dest_id == "1000"
        return self.timetable

    def od_fare(self, origin_id: str, dest_id: str) -> dict:
        return self.fares

    def booking_deeplink(self, params: dict[str, str]) -> str | None:
        self.deeplink_calls.append(params)
        return None


def setup_function() -> None:
    store.reset("dad")


def test_welcome_and_northbound_date_prompt():
    welcome = handle_follow()
    assert "豐原 → 臺北" in welcome.messages[0]["text"]
    assert "敬老票 2 張" in welcome.messages[0]["text"]
    result = handle_postback("dad", "dir=N", client=FakeTdx())
    msg = result.messages[0]
    assert msg["type"] == "flex"
    assert "請直接點下面按鈕選出發日期" in str(msg)
    assert "今天" not in str(msg.get("quickReply", {}))
    assert "明天" not in str(msg.get("quickReply", {}))
    action = msg["contents"]["footer"]["contents"][0]["action"]
    assert action["type"] == "datetimepicker"
    assert action["initial"] == action["max"]


def _titles(flex: dict) -> list[str]:
    contents = flex["contents"]
    bubbles = contents["contents"] if contents.get("type") == "carousel" else [contents]
    return [
        bubble["header"]["contents"][0]["text"]
        for bubble in bubbles
        if "header" in bubble
    ]


def test_date_defaults_to_morning_then_afternoon():
    client = FakeTdx()
    handle_postback("dad", "dir=N", client=client)
    morning = handle_postback("dad", "date=2099-01-15", client=client)
    assert morning.messages[0]["type"] == "flex"
    morning_titles = _titles(morning.messages[0])
    assert morning_titles[0].startswith("自強 101")
    assert "看下午 12:00–18:00" in str(morning.messages[0])
    afternoon = handle_postback("dad", "slot=PM", client=client)
    titles = _titles(afternoon.messages[0])
    assert titles[0].startswith("自強 142")
    assert any(title.startswith("莒光 220") for title in titles)
    assert all("太魯閣" not in title for title in titles)


def test_book_opens_official_site():
    client = FakeTdx()
    result = handle_postback("dad", "book=142&dir=N&d=2099-01-15", client=client)
    texts = [msg.get("text", "") for msg in result.messages]
    assert any("車次：142" in text for text in texts)
    assert any("張數：2" in text for text in texts)
    assert any("敬老票" in text for text in texts)
    assert any("打開台鐵官方訂票" in str(msg) for msg in result.messages)
    uri = result.messages[1]["contents"]["footer"]["contents"][0]["action"]["uri"]
    assert "railway.gov.tw" in uri


def test_help_without_son_id(monkeypatch):
    monkeypatch.setattr("bot.messages.get_settings", lambda: type("S", (), {"line_son_user_id": ""})())
    result = handle_postback("dad", "help=SON", client=FakeTdx())
    assert result.push_to_son is None
    assert "家人通知" in result.messages[0]["text"]


def test_help_with_son_id(monkeypatch):
    monkeypatch.setattr(
        "bot.messages.get_settings",
        lambda: type("S", (), {"line_son_user_id": "Uson"})(),
    )
    handle_postback("dad", "dir=S", client=FakeTdx())
    result = handle_postback("dad", "help=SON", client=FakeTdx())
    assert result.push_to_son is not None
    assert "南下" in result.push_to_son or "臺北 → 豐原" in result.push_to_son
    assert "已通知家人" in result.messages[0]["text"]


def test_text_alias_and_user_id():
    result = handle_text("dad", "北上", client=FakeTdx())
    assert result.messages[0]["type"] == "flex"
    assert "選出發日期" in str(result.messages[0])
    ident = handle_text("U123", "我的編號")
    assert "U123" in ident.messages[0]["text"]


def test_today_trains_asks_direction_then_lists():
    client = FakeTdx()
    first = handle_postback("dad", "dir=ASK_TODAY", client=client)
    assert "北上還是南下" in first.messages[0]["text"]
    # 用未來日期避免「已發車」過濾影響假資料
    store.get("dad").date = "2099-01-15"
    result = handle_postback("dad", "dir=N", client=client)
    assert result.messages[0]["type"] == "flex"

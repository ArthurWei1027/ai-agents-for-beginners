from bot.line_adapter import to_line_messages
from bot.messages import ask_date_message, train_flex_message
from bot.trains import Train


def test_flex_converts_for_line_sdk():
    train = Train(
        train_no="142",
        train_type_code="3",
        train_type_name="自強",
        origin_id="3230",
        dest_id="1000",
        origin_name="豐原",
        dest_name="臺北",
        date="2099-01-15",
        departure="14:12",
        arrival="16:01",
        fare=375,
    )
    payload = train_flex_message([train], "豐原 → 臺北", "2099-01-15", "PM", False, 1)
    messages = to_line_messages([payload])
    assert messages[0].type == "flex"
    assert "142" in messages[0].alt_text


def test_date_picker_converts_for_line_sdk():
    messages = to_line_messages([ask_date_message("豐原 → 臺北")])
    assert messages[0].type == "text"
    labels = [item.action.label for item in messages[0].quick_reply.items]
    assert labels[:3] == ["今天", "明天", "後天"]
    assert messages[0].quick_reply.items[3].action.type == "datetimepicker"

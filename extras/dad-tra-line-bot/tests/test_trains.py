from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from bot.trains import (
    fare_map_from_payload,
    paginate,
    parse_trains,
    select_trains,
    today_iso,
)

FIXTURES = Path(__file__).parent / "fixtures"
TZ = ZoneInfo("Asia/Taipei")


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_parse_and_prefer_reserved_trains():
    fares = fare_map_from_payload(_load("odfare.json"))
    trains = parse_trains(
        _load("timetable.json"), "3230", "1000", "2099-01-15", fares
    )
    numbers = [train.train_no for train in trains]
    assert "999" not in numbers
    selected = select_trains(trains, "PM", "2099-01-15")
    assert [train.train_no for train in selected] == ["142", "220", "2183"]
    assert selected[0].fare == 188
    assert selected[1].fare == 145
    assert selected[0].duration_text == "1 小時 49 分"


def test_hide_taroko_when_preferred_exists():
    trains = parse_trains(_load("timetable.json"), "3230", "1000", "2099-01-15")
    selected = select_trains(trains, "ALL", "2099-01-15")
    assert "408" not in [train.train_no for train in selected]
    assert selected[0].train_type_code in {"3", "4"}


def test_morning_slot_only():
    trains = parse_trains(_load("timetable.json"), "3230", "1000", "2099-01-15")
    selected = select_trains(trains, "AM", "2099-01-15")
    assert [train.train_no for train in selected] == ["101"]


def test_paginate():
    trains = parse_trains(_load("timetable.json"), "3230", "1000", "2099-01-15")
    selected = select_trains(trains, "ALL", "2099-01-15")
    page, next_offset, has_more = paginate(selected, 0, page_size=2)
    assert len(page) == 2
    assert has_more is True
    assert next_offset == 2


def test_skip_already_departed_today(monkeypatch):
    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2099, 1, 15, 10, 0, tzinfo=TZ)

    monkeypatch.setattr("bot.trains.datetime", Frozen)
    date = today_iso()
    trains = parse_trains(_load("timetable.json"), "3230", "1000", date)
    selected = select_trains(trains, "ALL", date)
    assert "101" not in [train.train_no for train in selected]
    assert "142" in [train.train_no for train in selected]

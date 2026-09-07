from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Iterable

from bot.config import (
    BOOKING_WINDOW_DAYS,
    FALLBACK_TYPE_CODES,
    HIDDEN_TYPE_CODES,
    PAGE_SIZE,
    PREFERRED_TYPE_CODES,
    STATION_FENGYUAN,
    STATION_NAMES,
    STATION_TAIPEI,
    TAIPEI_TZ,
    TDX_CABIN_STANDARD,
    TDX_FARE_CLASS_SENIOR,
    TDX_TICKET_TYPE_NORMAL,
    SLOT_AM_END_MINUTES,
    SLOT_AM_START_MINUTES,
    SLOT_PM_END_MINUTES,
)

WEEKDAYS = "一二三四五六日"


@dataclass(frozen=True)
class Train:
    train_no: str
    train_type_code: str
    train_type_name: str
    origin_id: str
    dest_id: str
    origin_name: str
    dest_name: str
    date: str
    departure: str
    arrival: str
    fare: int | None = None

    @property
    def duration_text(self) -> str:
        minutes = _minutes_between(self.departure, self.arrival)
        if minutes is None:
            return ""
        hours, mins = divmod(minutes, 60)
        if hours and mins:
            return f"{hours} 小時 {mins} 分"
        if hours:
            return f"{hours} 小時"
        return f"{mins} 分"


def now_taipei() -> datetime:
    return datetime.now(TAIPEI_TZ)


def today_iso() -> str:
    return now_taipei().date().isoformat()


def max_booking_iso() -> str:
    return (now_taipei().date() + timedelta(days=BOOKING_WINDOW_DAYS)).isoformat()


def resolve_date_token(token: str, picked: str | None = None) -> str | None:
    if token == "pick":
        return picked
    base = now_taipei().date()
    if token == "today":
        return base.isoformat()
    if token == "tomorrow":
        return (base + timedelta(days=1)).isoformat()
    if token == "day2":
        return (base + timedelta(days=2)).isoformat()
    if _is_iso_date(token):
        return token
    return None


def _is_iso_date(value: str) -> bool:
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def format_date_zh(iso_date: str) -> str:
    day = datetime.strptime(iso_date, "%Y-%m-%d").date()
    weekday = WEEKDAYS[day.weekday()]
    return f"{day.month}/{day.day}（{weekday}）"


def direction_stations(direction: str) -> tuple[str, str]:
    if direction == "S":
        return STATION_TAIPEI, STATION_FENGYUAN
    return STATION_FENGYUAN, STATION_TAIPEI


def direction_label(direction: str) -> str:
    origin, dest = direction_stations(direction)
    return f"{STATION_NAMES[origin]} → {STATION_NAMES[dest]}"


def _zh_name(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("Zh_tw") or value.get("En") or "").strip()
    return str(value or "").strip()


def _minutes_since_midnight(hhmm: str) -> int | None:
    try:
        hours, minutes = hhmm.split(":")[:2]
        return int(hours) * 60 + int(minutes)
    except (ValueError, AttributeError):
        return None


def _minutes_between(start: str, end: str) -> int | None:
    start_mins = _minutes_since_midnight(start)
    end_mins = _minutes_since_midnight(end)
    if start_mins is None or end_mins is None:
        return None
    delta = end_mins - start_mins
    if delta < 0:
        delta += 24 * 60
    return delta


def _in_slot(departure: str, slot: str) -> bool:
    if slot in (None, "", "ALL"):
        return True
    minutes = _minutes_since_midnight(departure)
    if minutes is None:
        return False
    if slot == "AM":
        return SLOT_AM_START_MINUTES <= minutes < SLOT_AM_END_MINUTES
    if slot == "PM":
        return SLOT_AM_END_MINUTES <= minutes < SLOT_PM_END_MINUTES
    if slot == "NT":
        return minutes >= SLOT_PM_END_MINUTES
    return True


def _already_left(date: str, departure: str) -> bool:
    if date != today_iso():
        return False
    minutes = _minutes_since_midnight(departure)
    if minutes is None:
        return False
    now = now_taipei()
    return minutes + 1 < now.hour * 60 + now.minute


def _senior_standard_fares(od_payload: dict[str, Any]) -> dict[str, int]:
    result: dict[str, int] = {}
    for item in od_payload.get("ODFares") or []:
        code = str(item.get("TrainType") or "")
        fares = item.get("Fares") or []
        senior = next(
            (
                fare
                for fare in fares
                if fare.get("TicketType") == TDX_TICKET_TYPE_NORMAL
                and fare.get("FareClass") == TDX_FARE_CLASS_SENIOR
                and fare.get("CabinClass") == TDX_CABIN_STANDARD
            ),
            None,
        )
        if senior is not None:
            result[code] = int(senior["Price"])
    return result


def parse_trains(
    timetable: dict[str, Any],
    origin_id: str,
    dest_id: str,
    date: str,
    fares: dict[str, int] | None = None,
) -> list[Train]:
    trains: list[Train] = []
    fare_map = fares or {}
    for row in timetable.get("TrainTimetables") or []:
        info = row.get("TrainInfo") or {}
        if info.get("SuspendedFlag") == 1:
            continue
        stops = {str(stop.get("StationID")): stop for stop in row.get("StopTimes") or []}
        origin = stops.get(origin_id)
        dest = stops.get(dest_id)
        if not origin or not dest:
            continue
        if origin.get("SuspendedFlag") == 1 or dest.get("SuspendedFlag") == 1:
            continue
        departure = (origin.get("DepartureTime") or origin.get("ArrivalTime") or "").strip()
        arrival = (dest.get("ArrivalTime") or dest.get("DepartureTime") or "").strip()
        if not departure or not arrival:
            continue
        code = str(info.get("TrainTypeCode") or "")
        trains.append(
            Train(
                train_no=str(info.get("TrainNo") or "").strip(),
                train_type_code=code,
                train_type_name=_zh_name(info.get("TrainTypeName")) or "列車",
                origin_id=origin_id,
                dest_id=dest_id,
                origin_name=STATION_NAMES.get(origin_id, _zh_name(origin.get("StationName"))),
                dest_name=STATION_NAMES.get(dest_id, _zh_name(dest.get("StationName"))),
                date=date,
                departure=departure[:5],
                arrival=arrival[:5],
                fare=fare_map.get(code),
            )
        )
    trains.sort(key=lambda item: item.departure)
    return trains


def select_trains(trains: Iterable[Train], slot: str, date: str) -> list[Train]:
    filtered = [
        train
        for train in trains
        if _in_slot(train.departure, slot) and not _already_left(date, train.departure)
    ]
    preferred = [t for t in filtered if t.train_type_code in PREFERRED_TYPE_CODES]
    fallback = [t for t in filtered if t.train_type_code in FALLBACK_TYPE_CODES]
    others = [
        t
        for t in filtered
        if t.train_type_code not in PREFERRED_TYPE_CODES
        and t.train_type_code not in FALLBACK_TYPE_CODES
        and t.train_type_code not in HIDDEN_TYPE_CODES
    ]
    if preferred:
        extra = fallback + others
        return preferred + extra
    if fallback:
        return fallback + others
    return [t for t in filtered if t.train_type_code not in HIDDEN_TYPE_CODES] or filtered


def paginate(trains: list[Train], offset: int, page_size: int = PAGE_SIZE) -> tuple[list[Train], int, bool]:
    safe_offset = max(offset, 0)
    page = trains[safe_offset : safe_offset + page_size]
    next_offset = safe_offset + len(page)
    has_more = next_offset < len(trains)
    return page, next_offset, has_more


def fare_map_from_payload(payload: dict[str, Any]) -> dict[str, int]:
    return _senior_standard_fares(payload)

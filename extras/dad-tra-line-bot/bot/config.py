from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from zoneinfo import ZoneInfo

TAIPEI_TZ = ZoneInfo("Asia/Taipei")

STATION_FENGYUAN = "3230"
STATION_TAIPEI = "1000"
STATION_NAMES = {
    STATION_FENGYUAN: "豐原",
    STATION_TAIPEI: "臺北",
}

# TDX 車種簡碼：優先對號車，沒有才顯示區間
PREFERRED_TYPE_CODES = ("3", "4")  # 自強、莒光
FALLBACK_TYPE_CODES = ("10", "6")  # 區間快、區間
HIDDEN_TYPE_CODES = ("1", "2")  # 太魯閣、普悠瑪（豐原通常不適用）

TRA_BOOKING_PAGE = "https://www.railway.gov.tw/tra-tip-web/tip/tip001/tip123/query"
TRA_APP_HINT = "台鐵e訂通"
PAGE_SIZE = 5
# 台鐵對號車網路訂票約可訂未來 28 天；日曆預設停在最遠那天
BOOKING_WINDOW_DAYS = 28
TICKET_COUNT = 2
TICKET_LABEL = "敬老票"
PASSENGER_HINT = "您跟媽媽"
# 預設時段：上午 08:00–12:00；備選下午 12:00–18:00
DEFAULT_SLOT = "AM"
SLOT_AM_START_MINUTES = 8 * 60
SLOT_AM_END_MINUTES = 12 * 60
SLOT_PM_END_MINUTES = 18 * 60
# TDX：1 一般票 / 1 成人 / 5 敬老；艙等 1 標準座
TDX_TICKET_TYPE_NORMAL = 1
TDX_FARE_CLASS_SENIOR = 5
TDX_CABIN_STANDARD = 1

TDX_TOKEN_URL = (
    "https://tdx.transportdata.tw/auth/realms/TDXConnect/protocol/openid-connect/token"
)
TDX_API_BASE = "https://tdx.transportdata.tw/api/basic"


@dataclass(frozen=True)
class Settings:
    line_channel_secret: str
    line_channel_access_token: str
    line_son_user_id: str
    tdx_client_id: str
    tdx_client_secret: str
    tdx_tra_deeplink_url: str
    skip_signature: bool


def _flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        line_channel_secret=os.getenv("LINE_CHANNEL_SECRET", "").strip(),
        line_channel_access_token=os.getenv("LINE_CHANNEL_ACCESS_TOKEN", "").strip(),
        line_son_user_id=os.getenv("LINE_SON_USER_ID", "").strip(),
        tdx_client_id=os.getenv("TDX_CLIENT_ID", "").strip(),
        tdx_client_secret=os.getenv("TDX_CLIENT_SECRET", "").strip(),
        tdx_tra_deeplink_url=os.getenv("TDX_TRA_DEEPLINK_URL", "").strip(),
        skip_signature=_flag("LINE_SKIP_SIGNATURE"),
    )

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class UserSession:
    direction: str | None = None  # N=豐原→臺北, S=臺北→豐原
    date: str | None = None  # YYYY-MM-DD
    slot: str | None = None  # AM / PM / NT / ALL
    offset: int = 0
    pending_today: bool = False  # 點了「今天有什麼車」，接著只問方向


class SessionStore:
    def __init__(self) -> None:
        self._data: dict[str, UserSession] = {}

    def get(self, user_id: str) -> UserSession:
        if user_id not in self._data:
            self._data[user_id] = UserSession()
        return self._data[user_id]

    def reset(self, user_id: str) -> UserSession:
        self._data[user_id] = UserSession()
        return self._data[user_id]


store = SessionStore()

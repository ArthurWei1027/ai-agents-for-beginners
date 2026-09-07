from __future__ import annotations

import time
from typing import Any

import httpx

from bot.config import TDX_API_BASE, TDX_TOKEN_URL, get_settings


class TdxError(RuntimeError):
    pass


class TdxClient:
    def __init__(self, timeout: float = 20.0) -> None:
        self._timeout = timeout
        self._token: str | None = None
        self._token_exp: float = 0.0

    def _headers(self) -> dict[str, str]:
        settings = get_settings()
        if not settings.tdx_client_id or not settings.tdx_client_secret:
            return {}
        now = time.time()
        if not self._token or now >= self._token_exp:
            self._refresh_token()
        return {"Authorization": f"Bearer {self._token}"}

    def _refresh_token(self) -> None:
        settings = get_settings()
        with httpx.Client(timeout=self._timeout) as client:
            response = client.post(
                TDX_TOKEN_URL,
                data={
                    "grant_type": "client_credentials",
                    "client_id": settings.tdx_client_id,
                    "client_secret": settings.tdx_client_secret,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        if response.status_code >= 400:
            raise TdxError(f"TDX 認證失敗（{response.status_code}）")
        payload = response.json()
        self._token = payload.get("access_token")
        expires = int(payload.get("expires_in") or 86400)
        self._token_exp = time.time() + max(expires - 300, 60)

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        query = {"$format": "JSON"}
        if params:
            query.update(params)
        url = f"{TDX_API_BASE}{path}"
        with httpx.Client(timeout=self._timeout) as client:
            response = client.get(url, headers=self._headers(), params=query)
        if response.status_code >= 400:
            raise TdxError(f"TDX 查詢失敗（{response.status_code}）")
        data = response.json()
        if not isinstance(data, dict):
            raise TdxError("TDX 回傳格式不正確")
        return data

    def daily_timetable(self, origin_id: str, dest_id: str, train_date: str) -> dict[str, Any]:
        path = (
            f"/v3/Rail/TRA/DailyTrainTimetable/OD/"
            f"{origin_id}/to/{dest_id}/{train_date}"
        )
        return self._get(path)

    def od_fare(self, origin_id: str, dest_id: str) -> dict[str, Any]:
        path = f"/v3/Rail/TRA/ODFare/{origin_id}/to/{dest_id}"
        return self._get(path)

    def booking_deeplink(self, params: dict[str, str]) -> str | None:
        settings = get_settings()
        url = settings.tdx_tra_deeplink_url
        if not url:
            return None
        headers = self._headers()
        with httpx.Client(timeout=self._timeout, follow_redirects=False) as client:
            response = client.get(url, headers=headers, params=params)
        if response.status_code >= 400:
            return None
        try:
            payload = response.json()
        except ValueError:
            text = response.text.strip()
            return text or None
        if isinstance(payload, str) and payload.startswith("http"):
            return payload
        if isinstance(payload, dict):
            for key in ("url", "Url", "deeplink", "DeepLink", "bookingUrl"):
                value = payload.get(key)
                if isinstance(value, str) and value.startswith("http"):
                    return value
        return None


tdx_client = TdxClient()

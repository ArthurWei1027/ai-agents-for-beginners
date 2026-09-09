from __future__ import annotations

import logging
from typing import Any

import requests

from ..quota import SerpApiQuota

log = logging.getLogger(__name__)

SERPAPI_URL = "https://serpapi.com/search.json"


class SerpApiError(RuntimeError):
    pass


class QuotaExhausted(SerpApiError):
    pass


class SerpApiClient:
    """Thin wrapper around SerpApi with local monthly quota accounting."""

    def __init__(self, api_key: str, quota: SerpApiQuota, timeout: int = 60, session: requests.Session | None = None):
        self.api_key = api_key
        self.quota = quota
        self.timeout = timeout
        self.session = session or requests.Session()

    def search(self, params: dict[str, Any]) -> dict[str, Any]:
        if not self.quota.can_spend(1):
            raise QuotaExhausted(f"SerpApi monthly budget reached (used={self.quota.used})")
        payload = dict(params)
        payload["api_key"] = self.api_key
        payload.setdefault("output", "json")
        resp = self.session.get(SERPAPI_URL, params=payload, timeout=self.timeout)
        # SerpApi counts a search on any successful request, including empty results.
        self.quota.spend(1)
        if resp.status_code != 200:
            raise SerpApiError(f"SerpApi HTTP {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        if data.get("error"):
            raise SerpApiError(f"SerpApi error: {data['error']}")
        return data

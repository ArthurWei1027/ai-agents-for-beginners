import json
from pathlib import Path

import pytest

from flight_deal_monitor.config import DEFAULT_AWARD_CHARTS, DEFAULT_CONFIG, load_settings

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def settings(tmp_path):
    return load_settings(DEFAULT_CONFIG, DEFAULT_AWARD_CHARTS, data_dir=tmp_path / "data")


@pytest.fixture
def explore_json():
    return json.loads((FIXTURES / "explore_response.json").read_text(encoding="utf-8"))


@pytest.fixture
def flights_json():
    return json.loads((FIXTURES / "flights_response.json").read_text(encoding="utf-8"))


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.text = text or json.dumps(self._payload)

    def json(self):
        return self._payload


class FakeSession:
    """Records requests and returns queued responses (FIFO) or a router callable."""

    def __init__(self, router=None):
        self.calls = []
        self.router = router

    def get(self, url, params=None, headers=None, timeout=None, **kw):
        self.calls.append(("GET", url, dict(params or {}), headers))
        return self.router("GET", url, params or {}, None)

    def post(self, url, headers=None, json=None, timeout=None, **kw):
        self.calls.append(("POST", url, json, headers))
        return self.router("POST", url, {}, json)


@pytest.fixture
def fake_response():
    return FakeResponse


@pytest.fixture
def fake_session():
    return FakeSession

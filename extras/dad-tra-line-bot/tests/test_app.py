from fastapi.testclient import TestClient

from app import app


def test_health():
    client = TestClient(app)
    assert client.get("/health").text == "ok"
    assert "callback" in client.get("/").text

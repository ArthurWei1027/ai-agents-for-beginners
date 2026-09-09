import pytest
import yaml

from flight_deal_monitor.config import load_settings


def test_default_config_routes(settings):
    routes = settings.all_routes()
    pairs = {(o, a) for _, o, a in routes}
    assert ("TSA", "SHA") in pairs and ("TPE", "PVG") in pairs
    assert ("TPE", "SHA") not in pairs            # explicit routes override the cartesian product
    assert ("TPE", "BKK") in pairs and ("TPE", "DMK") in pairs
    assert settings.destination_for_airport("DMK").city == "曼谷"
    assert settings.destination_for_city("富國島").floor_price == 4500
    assert len(settings.destinations) == 10
    assert settings.section("seats_aero").get("enabled") is True
    assert settings.section("seats_aero").get("routes_per_run") == 2


def test_bad_route_format(tmp_path):
    cfg = {
        "origin": {"airports": ["TPE"]},
        "destinations": [{"city": "X", "airports": ["AAA"], "routes": ["TPEAAA"]}],
    }
    p = tmp_path / "r.yaml"
    p.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ValueError):
        load_settings(p, data_dir=tmp_path / "d")


def test_env_secrets(settings, monkeypatch):
    monkeypatch.delenv("SERPAPI_KEY", raising=False)
    assert settings.serpapi_key is None
    monkeypatch.setenv("SERPAPI_KEY", "abc")
    assert settings.serpapi_key == "abc"

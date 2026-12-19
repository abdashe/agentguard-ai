"""Dashboard delivery, local availability checks and access separation."""
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture
def dashboard(tmp_path):
    with TestClient(main.create_app(tmp_path / "dashboard.db")) as client:
        yield client


def test_dashboard_entrypoints_and_policy(dashboard):
    response = dashboard.get("/dashboard")
    assert response.status_code == 200
    assert response.content == dashboard.get("/").content
    assert '<html lang="fr">' in response.text
    assert 'src="/assets/app.js"' in response.text
    assert 'href="/assets/style.css"' in response.text
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-store"
    assert dashboard.get("/docs").status_code == 200
    paths = dashboard.get("/openapi.json").json()["paths"]
    assert "/dashboard" not in paths and "/api/v1/services" in paths


@pytest.mark.parametrize("asset", ["app.js", "icons.js", "charts.js", "demo.js", "mark.svg", "style.css"])
def test_local_assets(dashboard, asset):
    result = dashboard.get("/assets/" + asset)
    assert result.status_code == 200
    assert result.content == (Path(__file__).resolve().parents[1] / "dashboard" / "assets" / asset).read_bytes()
    if asset.endswith(".js"):
        assert "javascript" in result.headers["content-type"]


def test_demo_cannot_read_or_seed_private_data(dashboard):
    for route in ("tickets", "decisions", "approvals", "alerts", "stats", "logs", "users"):
        assert dashboard.get("/api/v1/" + route).status_code == 401
    for route in ("/assets/agentguard.sqlite3", "/assets/main.py", "/assets/trusted_model.sha256"):
        assert dashboard.get(route).status_code == 404
    assert dashboard.app.state.store.rows("SELECT username FROM accounts") == []
    assert dashboard.app.state.store.rows("SELECT id FROM tickets") == []


@pytest.mark.parametrize("payload,expected", [
    ({"models": [{"name": "qwen2.5:0.5b"}]}, "ready"),
    ({"models": [{"name": "another-model"}]}, "missing"),
    ({"models": []}, "missing"),
    ({"models": None}, "offline"),
    (None, "offline"),
])
def test_services_no_generation_or_token_forwarding(tmp_path, monkeypatch, payload, expected):
    calls = []

    def inventory(request):
        calls.append((request.method, str(request.url)))
        assert "authorization" not in request.headers
        assert request.content == b""
        if payload is None:
            raise httpx.ConnectError("local service stopped", request=request)
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(inventory)) as local:
        with TestClient(main.create_app(tmp_path / "health.db", ollama=local)) as client:
            monkeypatch.setattr(main, "start_detector", lambda: None)
            response = client.get("/api/v1/services", headers={"Authorization": "Bearer fixture"})
            assert response.json() == {"ollama": expected, "detector": "unavailable"}
            assert calls == [("GET", "http://127.0.0.1:11434/api/tags")]
            assert client.app.state.store.get_security_events() == []

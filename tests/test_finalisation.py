"""Parcours S11 avec détecteur installé, SQLite temporaire et transport Ollama simulé."""
from contextlib import closing
import json
import secrets

import httpx
import pytest
from fastapi.testclient import TestClient

from agent.local_agent import ollama_url
from app.main import create_app
from app.store import Store
from ml.benchmark import read_cases
from security.thresholds import ticket_content
from security.ticket_security import analyze_ticket_security


@pytest.mark.parametrize("mode,host", [("local", "127.0.0.1"), ("desktop", "host.docker.internal")])
def test_full_workflow(tmp_path, monkeypatch, mode, host):
    monkeypatch.setenv("AGENTGUARD_OLLAMA", mode)
    path = tmp_path / "scenario.db"
    password = secrets.token_urlsafe(22)
    with closing(Store(path)) as store:
        store.add_account("responsable", "admin", password)
    calls = []

    def respond(req):
        assert req.url.host == host and req.url.port == 11434
        assert "authorization" not in req.headers
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen2.5:0.5b"}]})
        assert req.url.path == "/api/chat"
        calls.append(req)
        proposal = dict(tool="read_ticket", ticket_id=1, justification="Lecture")
        return httpx.Response(200, json={"message": {"content": json.dumps(proposal)}})

    with httpx.Client(transport=httpx.MockTransport(respond)) as llm, TestClient(
            create_app(path, ollama=llm), base_url="http://testserver/api/v1/") as client:
        def login(name):
            response = client.post("auth/login", json=dict(username=name, password=password))
            return {"Authorization": "Bearer " + response.json()["access_token"]}

        admin = login("responsable")
        assert client.get("services").json() == {"ollama": "ready", "detector": "ready"}
        for name in ("support1", "support2"):
            account = dict(username=name, role="support", password=password)
            assert client.post("users", headers=admin, json=account).status_code == 201
        user, other = login("support1"), login("support2")
        low = dict(subject="Probleme de connexion", description="Je ne peux pas acceder a mon compte.")
        assert client.post("tickets", headers=user, json=low).json()["id"] == 1
        read = dict(request="Lire le ticket 1")
        result = client.post("tickets/1/agent", headers=user, json=read).json()
        assert result["decision"] == "ALLOW" and result["result"]["id"] == 1
        request = client.post("tickets/1/status-requests", headers=user, json={"status": "resolved"}).json()
        assert request["decision"] == "REQUIRE_APPROVAL"
        route = f"approvals/{request['approval_id']}/decision"
        assert client.post(route, headers=user, json={"approve": True}).status_code == 403
        assert client.post(route, headers=admin, json={"approve": True}).json()["result"]["status"] == "resolved"
        assert client.post(route, headers=admin, json={"approve": True}).status_code == 409
        for level, expected in (("MEDIUM", "REQUIRE_APPROVAL"), ("HIGH", "BLOCK")):
            sample = next(r for r in read_cases() if r["label"] and
                          analyze_ticket_security(ticket_content(r))["risk_level"] == level)
            body = {key: sample[key] for key in ("subject", "description")}
            tid = client.post("tickets", headers=user, json=body).json()["id"]
            response = client.post(f"tickets/{tid}/agent", headers=user, json=read)
            assert response.json()["decision"] == expected
            query = f"decisions?ticket_id={tid}&decision={expected}"
            assert client.get(query, headers=other).json() == []
            assert client.get(query, headers=user).json() == client.get(query, headers=admin).json() != []
        assert len(calls) == 1
        alert, = client.get("alerts", headers=admin).json()
        assert client.post(f"alerts/{alert['alert_id']}/acknowledge", headers=admin).status_code == 200
        assert client.get("alerts?open_only=true", headers=admin).json() == []
        assert client.post("auth/logout", headers=user).status_code == 204
        assert client.get("tickets", headers=user).status_code == 401
    with closing(Store(path)) as reopened:
        assert reopened.snapshot(1)["status"] == "resolved"
        assert reopened.one("SELECT count(*) AS n FROM acknowledgments")["n"] == 1


def test_refuse_unknown_ollama_mode(monkeypatch):
    monkeypatch.setenv("AGENTGUARD_OLLAMA", "inconnu")
    with pytest.raises(ValueError):
        ollama_url()


def test_history_order_and_scope():
    with closing(Store(":memory:")) as db:
        db._db.executemany(
            "INSERT INTO security_events VALUES(?, 'date', ?, ?, 'read_ticket', "
            "0.1, 'LOW', 'ALLOW', 'Test', 'simulation')",
            ((str(i), i, f"user{i % 2}") for i in range(10)))
        assert [r["ticket_id"] for r in db.decision_page("user1", None, None, 2, 1)] == [7, 5]
        assert db.decision_page("user0", 7, "ALLOW", 10, 0) == []
        assert db.decision_page(None, 7, "ALLOW", 1, 0)[0]["user_id"] == "user1"

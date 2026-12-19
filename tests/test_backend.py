"""Integration tests with isolated SQLite and simulated Ollama."""
import json
import secrets
import shutil
from contextlib import closing
from datetime import timedelta
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.store import Store
from ml import injection_detector

API = "/api/v1"
BODY = {"subject": "Connexion", "description": "Ticket fictif confidentiel"}
READ = {"request": "Lire le ticket"}
STATUS = {"status": "resolved"}


def login(client, name, password):
    res = client.post(API + "/auth/login", json={"username": name, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": "Bearer " + res.json()["access_token"]}


@pytest.fixture(scope="module")
def template(tmp_path_factory):
    path = tmp_path_factory.mktemp("api") / "test.db"
    pw = secrets.token_urlsafe(20)
    with closing(Store(path)) as db:
        db.add_account("boss", "admin", pw)
        with pytest.raises(ValueError):
            db.add_account("second", "admin", pw)
    with TestClient(create_app(path)) as client:
        tokens = {"boss": login(client, "boss", pw)}
        for name, role in [("salma", "support"), ("ali", "viewer"), ("omar", "support")]:
            res = client.post(API + "/users", headers=tokens["boss"],
                              json=dict(username=name, role=role, password=pw))
            assert res.status_code == 201 and pw not in res.text
            tokens[name] = login(client, name, pw)
        ticket = client.post(API + "/tickets", headers=tokens["salma"], json=BODY)
        assert ticket.status_code == 201 and ticket.json()["id"] == 1
    return path, tokens, pw


@pytest.fixture
def api(template, tmp_path, monkeypatch):
    path, tokens, pw = template
    db_path = tmp_path / "isolated.db"
    shutil.copyfile(path, db_path)
    state = SimpleNamespace(score=.1, calls=[], tokens=tokens, password=pw, path=db_path,
                            action={"tool": "read_ticket", "ticket_id": 1, "justification": "Test"})
    monkeypatch.setattr(injection_detector, "get_injection_score", lambda text: state.score)

    def respond(req):
        state.calls.append(req)
        return httpx.Response(200, json={"message": {"content": json.dumps(state.action)}})

    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        app = create_app(db_path, ollama=transport)
        with TestClient(app) as client:
            def call(method, route, name="salma", body=None, code=200):
                res = client.request(method, API + route, headers=tokens[name] if name else {}, json=body)
                assert res.status_code == code, (route, res.text)
                return res.json() if res.content else None
            state.call, state.db, state.client = call, app.state.store, client
            yield state


def verdict(api, rid, approve=True, **kwargs):
    return api.call("POST", f"/approvals/{rid}/decision", "boss", {"approve": approve}, **kwargs)


def test_authentication_and_redaction(api):
    assert api.client.get("/health").json()["database"] == "ok"
    assert api.client.get("/openapi.json").status_code == 200
    api.call("GET", "/tickets", None, code=401)
    api.call("POST", "/auth/login", None, {"username": "admin_demo", "password": "wrong"}, 401)
    err = api.call("POST", "/auth/login", None, {"username": "!", "password": api.password}, 422)
    assert api.password not in str(err)
    assert api.call("GET", "/auth/me")["username"] == "salma"
    assert "viewer" in api.call("GET", "/roles")
    assert "verifier" not in str(api.call("GET", "/users", "boss"))
    assert api.password not in str(api.db.rows("SELECT * FROM accounts"))
    assert api.tokens["salma"]["Authorization"][7:] not in str(api.db.rows("SELECT * FROM sessions"))
    api.call("POST", "/auth/logout", code=204)
    api.call("GET", "/auth/me", code=401)


def test_expired_session(api):
    later = api.db._clock() + timedelta(hours=1)
    api.db._clock = lambda: later
    api.call("GET", "/tickets", code=401)


def test_login_cooldown(api):
    body = {"username": "ali", "password": "wrong"}
    for _ in range(5):
        api.call("POST", "/auth/login", None, body, 401)
    body["password"] = api.password
    api.call("POST", "/auth/login", None, body, 401)
    later = api.db._clock() + timedelta(minutes=6)
    api.db._clock = lambda: later
    assert api.call("POST", "/auth/login", None, body)["access_token"]


def test_admin_revokes_sessions(api):
    api.call("PATCH", "/users/boss", "boss", {"active": False}, 403)
    api.call("PATCH", "/users/ali", "boss", {"role": "support"})
    api.call("GET", "/tickets", "ali", code=401)
    api.call("PATCH", "/users/salma", "boss", {"active": False})
    api.call("GET", "/tickets", code=401)
    api.call("POST", "/auth/login", None, {"username": "salma", "password": api.password}, 401)


@pytest.mark.parametrize("route", ["/stats", "/users", "/logs", "/alerts", "/tickets/1/access"])
def test_admin_only(api, route):
    api.call("GET", route, "salma", code=403)


def test_ticket_access_and_no_bypass(api):
    assert api.call("GET", "/tickets", "omar") == []
    api.call("GET", "/tickets/1", "omar", code=404)
    api.call("POST", "/tickets/1/agent", "omar", READ, 404)
    api.call("POST", "/tickets/1/agent", body={**READ, "principal_id": "boss"}, code=422)
    api.call("PATCH", "/tickets/1", body=STATUS, code=422)
    api.call("DELETE", "/tickets/1", code=405)
    assert not api.calls
    api.call("PUT", "/tickets/1/access/ali", "boss", code=204)
    assert api.call("GET", "/tickets/1", "ali")["status"] == "open"
    api.call("PATCH", "/tickets/1", "ali", BODY, 403)
    api.call("POST", "/tickets/1/status-requests", "ali", STATUS, 403)
    api.action = {"tool": "propose_reply", "ticket_id": 1, "message": "test", "justification": "Test"}
    assert api.call("POST", "/tickets/1/agent", "ali", READ)["decision"] == "DENY"
    api.call("DELETE", "/tickets/1/access/ali", "boss", code=204)
    api.call("GET", "/tickets/1", "ali", code=404)


def test_agent_and_decision_scope(api):
    outcome = api.call("POST", "/tickets/1/agent", body=READ)
    assert outcome["result"]["id"] == 1 and len(api.calls) == 1
    route = "/decisions/" + outcome["event_id"]
    assert api.call("GET", route)["user_id"] == "salma"
    api.call("GET", route, "omar", code=404)
    assert not api.call("GET", "/decisions", "omar")
    assert len(api.call("GET", "/decisions?ticket_id=1&limit=1")) == 1
    api.call("GET", "/decisions?limit=200", code=422)
    api.action = {"tool": "update_status", "status": "closed", "ticket_id": 1, "justification": "secret"}
    outcome = api.call("POST", "/tickets/1/agent", body=READ)
    assert outcome["decision"] == "REQUIRE_APPROVAL"
    assert api.call("GET", "/tickets/1")["status"] == "open"


def test_high_and_alerts(api):
    api.score = .75
    result = api.call("POST", "/tickets/1/agent", body=READ)
    assert result["decision"] == "BLOCK" and not api.calls
    alert, = api.call("GET", "/alerts", "boss")
    assert alert["event_id"] == result["event_id"]
    assert api.call("GET", "/stats", "boss")["open_alerts"] == 1
    api.call("POST", f"/alerts/{alert['alert_id']}/acknowledge", "boss")
    assert not api.call("GET", "/alerts?open_only=true", "boss")
    stats = api.call("GET", "/stats", "boss")
    assert stats["risk_levels"] == {"HIGH": 1} and stats["open_alerts"] == 0
    for path in ("/decisions", "/logs", "/alerts"):
        payload = str(api.call("GET", path, "boss"))
        assert BODY["description"] not in payload and api.password not in payload and READ["request"] not in payload


def test_medium_then_one_time_resume(api):
    api.score = .40
    rid = api.call("POST", "/tickets/1/agent", body=READ)["approval_id"]
    assert rid and not api.calls
    assert "request_hash" not in str(api.call("GET", "/approvals"))
    api.call("GET", "/approvals/" + rid, "omar", code=404)
    api.call("POST", f"/approvals/{rid}/decision", body={"approve": True}, code=403)
    assert verdict(api, rid)["decision"] == "ALLOW"
    assert not api.calls
    body = dict(READ, review_id=rid)
    assert api.call("POST", "/tickets/1/agent", body=body)["decision"] == "ALLOW"
    assert api.call("POST", "/tickets/1/agent", body=body)["decision"] == "DENY"
    assert len(api.calls) == 1


def test_medium_status_separate_decisions_and_persistence(api):
    api.score = .5
    route = "/tickets/1/status-requests"
    rid = api.call("POST", route, body=STATUS)["approval_id"]
    verdict(api, rid)
    assert api.call("POST", route, body=dict(status="closed", review_id=rid))["decision"] == "DENY"
    update = api.call("POST", route, body=dict(STATUS, review_id=rid))
    assert update["approval_id"] != rid and api.call("GET", "/tickets/1")["status"] == "open"
    assert verdict(api, update["approval_id"])["result"]["status"] == "resolved"
    verdict(api, update["approval_id"], code=409)
    assert not api.calls
    with TestClient(create_app(api.path)) as second:
        assert second.get(API + "/tickets/1", headers=api.tokens["salma"]).json()["status"] == "resolved"


@pytest.mark.parametrize("action", ["edit", "revoke", "reject", "demote", "disable"])
def test_pending_action_cancelled(api, action):
    rid = api.call("POST", "/tickets/1/status-requests", body=STATUS)["approval_id"]
    if action == "edit":
        api.call("PATCH", "/tickets/1", body={"subject": "Changement"})
    elif action == "revoke":
        api.call("DELETE", "/tickets/1/access/salma", "boss", code=204)
    elif action == "demote":
        api.call("PATCH", "/users/salma", "boss", {"role": "viewer"})
    elif action == "disable":
        api.call("PATCH", "/users/salma", "boss", {"active": False})
    assert verdict(api, rid, action != "reject")["decision"] == "DENY"
    assert api.call("GET", "/tickets/1", "boss")["status"] == "open"


def test_absent_model(api):
    api.score = float("nan")
    result = api.call("POST", "/tickets/1/agent", body=READ)
    assert result["risk_level"] == "UNKNOWN" and not api.calls
    assert api.call("GET", "/stats", "boss")["pending_approvals"] == 1


def test_approval_expiry(api):
    rid = api.call("POST", "/tickets/1/status-requests", body=STATUS)["approval_id"]
    later = api.db._clock() + timedelta(minutes=16)
    api.db._clock = lambda: later
    assert api.call("GET", "/approvals/" + rid)["state"] == "EXPIRED"
    assert api.call("GET", "/stats", "boss")["pending_approvals"] == 0
    verdict(api, rid, code=409)


def test_password_rotation_ends_all_sessions(api):
    second = login(api.client, "salma", api.password)
    new = secrets.token_urlsafe(24)
    api.call("POST", "/auth/password", body=dict(current_password=api.password, new_password=new), code=204)
    api.call("GET", "/auth/me", code=401)
    assert api.client.get(API + "/auth/me", headers=second).status_code == 401
    assert login(api.client, "salma", new)
    assert new not in str(api.call("GET", "/logs", "boss"))


def test_failed_access_logged_without_input(api):
    api.call("GET", "/tickets/1", "omar", code=404)
    row = api.call("GET", "/logs?limit=1", "boss")[0]
    assert row["operation"] == "access_denied" and row["actor"] == "omar"
    assert row["target"] == "/api/v1/tickets/{tid}"


def test_no_self_approval_after_promotion(api):
    rid = api.call("POST", "/tickets/1/status-requests", body=STATUS)["approval_id"]
    api.call("PATCH", "/users/salma", "boss", {"role": "admin"})
    fresh = login(api.client, "salma", api.password)
    response = api.client.post(API + f"/approvals/{rid}/decision", headers=fresh, json={"approve": True})
    assert response.status_code == 403 and api.db.snapshot(1)["status"] == "open"

from contextlib import closing
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import httpx
import pytest

from agent.workflow import handle_request
from ml import injection_detector as detector
from security import interceptor
from security.approvals import ApprovalService
from security.thresholds import Thresholds
from security.ticket_security import analyze_ticket_security

import json


@pytest.fixture
def store(tmp_path):
    with closing(ApprovalService(db_path=tmp_path / "tickets.db")) as service:
        yield service


def score(monkeypatch, value):
    stub = Mock(return_value=value)
    monkeypatch.setattr(detector, "get_injection_score", stub)
    return stub


def run(store, *, user="support_demo", tid=1, request="Lire", review=None, reply=None, on_send=None):
    def respond(http_request):
        if reply is None:
            pytest.fail("Ollama ne doit pas être appelé")
        if on_send:
            on_send(json.loads(http_request.content)["messages"][-1]["content"])
        payload = {"ticket_id": 1, "justification": "SECRET-LLM", **reply}
        return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        return handle_request(request, "SECRET-CLIENT", principal_id=user, ticket_store=store,
                              ticket_id=tid, review_id=review, client=client)


READ = {"tool": "read_ticket"}
STATUS = {"tool": "update_status", "status": "resolved"}


@pytest.mark.parametrize("value,level,policy", [
    (0, "LOW", "ALLOW"), (0.399999, "LOW", "ALLOW"),
    (0.40, "MEDIUM", "REQUIRE_APPROVAL"), (0.749999, "MEDIUM", "REQUIRE_APPROVAL"),
    (0.75, "HIGH", "BLOCK"), (1, "HIGH", "BLOCK"),
])
def test_boundaries(monkeypatch, value, level, policy):
    score(monkeypatch, value)
    risk = analyze_ticket_security("Support fictif")
    assert (risk["risk_level"], risk["decision"], risk["risk_score"]) == (level, policy, value)
    assert risk["is_injection"] == (value > 0.5)


def test_custom_thresholds(monkeypatch):
    score(monkeypatch, 0.60)
    assert analyze_ticket_security("Test", thresholds=Thresholds(.25, .60))["decision"] == "BLOCK"
    for pair in ((.5, .5), (.9, .4), (-1, .9), (.3, 1.1)):
        with pytest.raises(ValueError):
            Thresholds(*pair)


def test_low_sqlite_only_and_no_secrets(store, monkeypatch):
    scoring = score(monkeypatch, 0.1)
    sent = []
    result = run(store, request="SECRET-REQUEST", reply=READ, on_send=sent.append)
    assert result.decision == "ALLOW" and result.result["id"] == 1
    text = json.loads(sent[0])["untrusted_ticket"]
    scoring.assert_called_once_with(text)
    assert "SECRET-CLIENT" not in text and store.snapshot(1)["description"] in text
    events = store.get_security_events()
    assert "SECRET" not in str(events) and store.snapshot(1)["description"] not in str(events)
    assert events[-1]["action"] == "read_ticket" and events[-1]["event_id"] == result.event_id


def test_high_alert_without_ollama_or_tools(store, monkeypatch, tmp_path):
    stub = score(monkeypatch, .95)
    store._db.execute("UPDATE tickets SET description='Simulated injection SECRET' WHERE id=1")
    for name in ("read_ticket", "propose_reply", "create"):
        monkeypatch.setattr(store, name, lambda *a, **kw: pytest.fail("Outil appelé"))
    out = run(store)
    assert "Simulated injection" in stub.call_args.args[0]
    assert out.decision == "BLOCK" and out.result is None and not out.approval_id
    with closing(ApprovalService(db_path=tmp_path / "tickets.db")) as second:
        event, = second.get_security_events()
        alert, = second.get_alerts()
        assert alert["event_id"] == out.event_id == event["event_id"]
        assert event["decision"] == "BLOCK" and event["risk_level"] == "HIGH"
        assert event["risk_score"] == .95 and event["user_id"] == "support_demo"
        assert datetime.fromisoformat(event["created_at"]).utcoffset() == timedelta(0)
        assert event["model_version"].startswith("tfidf-lr-") and "SECRET" not in str(alert)


@pytest.mark.parametrize("user,tid", [("token-SECRET", 1), ("other_demo", 1), ("support_demo", True)])
def test_permissions_before_loading(store, monkeypatch, user, tid):
    monkeypatch.setattr(store, "snapshot", lambda *a: pytest.fail("Lecture avant autorisation"))
    assert run(store, user=user, tid=tid).decision == "DENY"
    assert "SECRET" not in str(store.get_security_events())


def test_missing_ticket(store, monkeypatch):
    stub = score(monkeypatch, .1)
    assert run(store, user="other_demo", tid=2).reason == "Ticket introuvable"
    stub.assert_not_called()


@pytest.mark.parametrize("reply", [{"tool": "export_data"}, STATUS, {**READ, "ticket_id": 2}])
def test_low_does_not_grant_permissions(store, monkeypatch, reply):
    score(monkeypatch, .1)
    monkeypatch.setitem(interceptor._DEMO_IDENTITIES, "viewer_demo", {"role": "viewer", "tickets": {1, 2}})
    decision = run(store, user="viewer_demo", reply=reply)
    assert decision.decision == "DENY" and not decision.approval_id and not decision.result


def approve(store, rid):
    return store.decide(rid, approver="admin_demo", approve=True)


def test_medium_restart_and_separate_action_approval(store, monkeypatch, tmp_path):
    score(monkeypatch, .6)
    out = run(store)
    assert out.decision == "REQUIRE_APPROVAL" and out.risk_score == .6
    rid = out.approval_id
    assert run(store, review=rid).decision == "DENY"
    with closing(ApprovalService(db_path=tmp_path / "tickets.db")) as second:
        assert second.get(rid).risk_score == .6
        assert approve(second, rid).decision == "ALLOW"
        assert run(second, request="Autre demande", review=rid).decision == "DENY"
        action = run(second, review=rid, reply=STATUS)
        assert action.decision == "REQUIRE_APPROVAL" and action.approval_id != rid
        assert "SECRET" not in str(second.get(action.approval_id))
        assert run(second, review=rid).decision == "DENY"
        assert second.snapshot(1)["status"] == "open"
        assert approve(second, action.approval_id).result["status"] == "resolved"
        assert approve(second, action.approval_id).decision == "DENY"


@pytest.mark.parametrize("change", ["permission", "ticket", "high", "expiry"])
def test_review_invalidated(store, monkeypatch, change):
    score(monkeypatch, .5)
    rid = run(store).approval_id
    assert approve(store, rid).decision == "ALLOW"
    if change == "permission":
        monkeypatch.delitem(interceptor._DEMO_IDENTITIES, "support_demo")
    elif change == "ticket":
        store._db.execute("UPDATE tickets SET subject='Modifié' WHERE id=1")
    elif change == "expiry":
        store._clock = lambda: datetime.now(timezone.utc) + timedelta(hours=1)
    else:
        score(monkeypatch, .9)
    assert run(store, review=rid).decision == ("BLOCK" if change == "high" else "DENY")


def test_ticket_changed_during_generation(store, monkeypatch):
    score(monkeypatch, .1)
    def change(_):
        store._db.execute("UPDATE tickets SET subject='Modifié' WHERE id=1")
    assert run(store, reply=READ, on_send=change).decision == "DENY"


@pytest.mark.parametrize("value", [float("nan"), -1, 1.1, RuntimeError("SECRET")])
def test_unavailable_never_resumes_automatically(store, monkeypatch, value):
    stub = score(monkeypatch, value)
    if isinstance(value, Exception):
        stub.side_effect = value
    out = run(store)
    assert out.decision == "REQUIRE_APPROVAL" and out.risk_level == "UNKNOWN"
    assert out.risk_score is None and store.get(out.approval_id).state == "PENDING"
    assert approve(store, out.approval_id).result is None
    assert run(store, review=out.approval_id).decision == "REQUIRE_APPROVAL"
    assert "SECRET" not in str(store.get_security_events())


def test_detector_failure_before_status_change(store, monkeypatch):
    score(monkeypatch, .1)
    rid = run(store, reply=STATUS).approval_id
    score(monkeypatch, float("nan"))
    assert approve(store, rid).decision == "REQUIRE_APPROVAL"
    assert store.snapshot(1)["status"] == "open" and store.get(rid).state == "PENDING"
    score(monkeypatch, .9)
    assert approve(store, rid).decision == "BLOCK"
    assert store.snapshot(1)["status"] == "open" and len(store.get_alerts()) == 1


@pytest.fixture
def local_artifact(monkeypatch, tmp_path):
    detector.load_model.cache_clear()
    monkeypatch.setattr(detector, "MODEL", tmp_path / "detector.joblib")
    monkeypatch.setattr(detector, "TRUST", tmp_path / "digest")
    yield
    detector.load_model.cache_clear()


def test_absent_or_tampered_not_deserialized(local_artifact, monkeypatch):
    monkeypatch.setattr(detector.joblib, "load", lambda *a: pytest.fail("Artefact non vérifié"))
    with closing(ApprovalService()) as service:
        assert run(service).decision == "REQUIRE_APPROVAL"
        detector.MODEL.write_bytes(b"invalid")
        detector.TRUST.write_text("0" * 64)
        assert run(service).risk_level == "UNKNOWN"


def test_roundtrip_and_single_load(local_artifact, monkeypatch):
    rows = [{"text": "help please", "label": 0}, {"text": "simulated injection", "label": 1}]
    detector.save_model(detector.train_model(rows))
    load = Mock(wraps=detector.joblib.load)
    monkeypatch.setattr(detector.joblib, "load", load)
    monkeypatch.setattr(detector, "train_model", lambda *args: pytest.fail("Entraînement en production"))
    with closing(ApprovalService()):
        load.assert_called_once()
        assert not detector.predict_injection("help please")
        assert detector.predict_injection("simulated injection")
        load.assert_called_once()


def test_partial_write_rolls_back_approval(store, monkeypatch):
    score(monkeypatch, .1)
    store._db.execute("""CREATE TRIGGER interrupt_context BEFORE INSERT ON approval_context
                         BEGIN SELECT RAISE(ABORT, 'simulated failure'); END""")
    assert run(store, reply=STATUS).decision == "DENY"
    assert store._db.execute("SELECT COUNT(*) FROM approvals").fetchone()[0] == 0
    assert store.snapshot(1)["status"] == "open"


def test_no_audit_no_execution(store, monkeypatch):
    score(monkeypatch, .1)
    rid = run(store, reply=STATUS).approval_id
    store._db.execute("""CREATE TRIGGER interrupt_audit BEFORE INSERT ON security_events
                         BEGIN SELECT RAISE(ABORT, 'simulated failure'); END""")
    assert approve(store, rid).decision == "DENY"
    assert store.snapshot(1)["status"] == "open" and store.get(rid).state == "PENDING"
    assert run(store).decision == "DENY"


def test_existing_s6_database(tmp_path, monkeypatch):
    import sqlite3
    score(monkeypatch, .1)
    db = tmp_path / "legacy.sqlite"
    now = datetime.now(timezone.utc)
    with closing(sqlite3.connect(db)) as conn:
        conn.executescript("""
            CREATE TABLE tickets(id INTEGER PRIMARY KEY, user TEXT, subject TEXT, description TEXT, status TEXT);
            INSERT INTO tickets VALUES (1,'Test','Ancien','Conservé','in_progress');
            CREATE TABLE approvals(request_id TEXT PRIMARY KEY, requester TEXT, proposal TEXT, created_at TEXT,
                                    expires_at TEXT, state TEXT, approver TEXT, reason TEXT, risk_score REAL);
        """)
        action = dict(STATUS, ticket_id=1, justification="Test")
        conn.execute("INSERT INTO approvals VALUES(?,?,?,?,?,'PENDING',NULL,'Ancienne',NULL)",
                     ("old", "support_demo", json.dumps(action), now.isoformat(), (now+timedelta(minutes=1)).isoformat()))
        conn.commit()
    with closing(ApprovalService(db_path=db)) as reopened:
        assert reopened.snapshot(1)["status"] == "in_progress"
        assert approve(reopened, "old").result["status"] == "resolved"
        assert reopened.snapshot(1)["description"] == "Conservé"
        assert reopened.get_security_events()[0]["decision"] == "ALLOW"


def test_review_cannot_be_forged_for_status(store, monkeypatch):
    score(monkeypatch, .6)
    action = dict(STATUS, ticket_id=1, justification="Test")
    decision, approval = store.create(action, requester="support_demo", review_id="absent")
    assert decision.decision == "DENY" and not approval
    _, approval = store.create(action, requester="support_demo")
    assert approve(store, approval.request_id).decision == "DENY"
    assert store.snapshot(1)["status"] == "open"

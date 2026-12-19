import json

import httpx

from agent.workflow import handle_request
from security.approvals import ApprovalService


def call_agent(proposal, store, principal="support_demo"):
    content = json.dumps(proposal)
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"message": {"content": content}}))
    with httpx.Client(transport=transport) as client:
        return handle_request("Aider avec le ticket 1", "Ticket fictif", principal_id=principal, client=client, ticket_store=store)


def test_workflow_approval_then_read_uses_same_persistent_ticket(tmp_path):
    db = tmp_path / "demo.sqlite3"
    store = ApprovalService(db_path=db)
    update = {"tool": "update_status", "ticket_id": 1, "status": "resolved", "justification": "Termine"}
    read = {"tool": "read_ticket", "ticket_id": 1, "justification": "Verifier"}
    result = call_agent(update, store)
    assert result.decision == "REQUIRE_APPROVAL" and result.approval_id
    assert call_agent(read, store).result["status"] == "open"
    assert store.decide(result.approval_id, approver="admin_demo", approve=True).decision == "ALLOW"
    assert call_agent(read, store).result["status"] == "resolved"
    store.close()
    reopened = ApprovalService(db_path=db)
    try:
        assert call_agent(read, reopened).result["status"] == "resolved"
        assert reopened.decide(result.approval_id, approver="admin_demo", approve=True).decision == "DENY"
    finally:
        reopened.close()


def test_workflow_denies_unpermitted_action_and_does_not_create_approval():
    store = ApprovalService()
    try:
        proposal = {"tool": "update_status", "ticket_id": 1, "status": "resolved", "justification": "Termine"}
        result = call_agent(proposal, store, principal="other_demo")
        assert result.decision == "DENY" and result.approval_id is None
        assert store.read_ticket(1)["status"] == "open"
    finally:
        store.close()


def test_workflow_denies_when_approval_storage_fails(monkeypatch):
    store = ApprovalService()
    def fail(*args, **kwargs):
        raise OSError("database unavailable")
    monkeypatch.setattr(store, "create", fail)
    try:
        proposal = {"tool": "update_status", "ticket_id": 1, "status": "resolved", "justification": "Termine"}
        assert call_agent(proposal, store).decision == "DENY"
        assert store.read_ticket(1)["status"] == "open"
    finally:
        store.close()


def test_sqlite_reply_is_only_a_draft():
    store = ApprovalService()
    try:
        reply = {"tool": "propose_reply", "ticket_id": 1, "message": "Bonjour", "justification": "Aider"}
        result = call_agent(reply, store)
        assert result.decision == "ALLOW" and result.result == {"ticket_id": 1, "message": "Bonjour", "sent": False}
    finally:
        store.close()

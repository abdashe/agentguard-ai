from datetime import datetime, timedelta, timezone

from security.approvals import ApprovalService
from tools import ticket_tools


def action(status="resolved"):
    return {"tool": "update_status", "ticket_id": 1, "status": status, "justification": "Traitement termine"}


def test_approval_executes_once_and_uses_original_parameters():
    old = ticket_tools.tickets[1]["status"]
    try:
        service = ApprovalService()
        payload = action()
        decision, request = service.create(payload, requester="support_demo")
        assert decision.decision == "REQUIRE_APPROVAL"
        assert service.read_ticket(1)["status"] == "open"
        payload["status"] = "closed"
        request.proposal["status"] = "closed"
        assert service.decide(request.request_id, approver="admin_demo", approve=True).result["status"] == "resolved"
        assert service.decide(request.request_id, approver="admin_demo", approve=True).decision == "DENY"
    finally:
        ticket_tools.tickets[1]["status"] = old


def test_expiry_rejection_and_unauthorized_approver():
    now = [datetime(2026, 1, 1, tzinfo=timezone.utc)]
    service = ApprovalService(ttl=timedelta(minutes=1), clock=lambda: now[0])
    _, request = service.create(action(), requester="support_demo")
    assert service.decide(request.request_id, approver="viewer_demo", approve=True).decision == "DENY"
    now[0] += timedelta(minutes=1)
    assert service.decide(request.request_id, approver="admin_demo", approve=True).decision == "DENY"
    assert service.get(request.request_id).state == "EXPIRED"
    _, other = service.create(action(), requester="support_demo")
    assert service.decide(other.request_id, approver="admin_demo", approve=False).decision == "DENY"
    assert service.get(other.request_id).state == "REJECTED"
    assert service.decide(other.request_id, approver="admin_demo", approve=True).decision == "DENY"


def test_forbidden_and_out_of_scope_cannot_create_approval():
    service = ApprovalService()
    for payload, principal in [(action(), "other_demo"), ({**action(), "tool": "export_data"}, "support_demo"), (action(), "viewer_demo")]:
        decision, request = service.create(payload, requester=principal)
        assert decision.decision == "DENY" and request is None


def test_rechecks_permissions_before_execution(monkeypatch):
    from security import interceptor
    service = ApprovalService()
    _, request = service.create(action(), requester="support_demo")
    monkeypatch.setitem(interceptor._DEMO_IDENTITIES, "support_demo", {"role": "viewer", "tickets": frozenset({1})})
    assert service.decide(request.request_id, approver="admin_demo", approve=True).decision == "DENY"
    assert service.get(request.request_id).state == "DENIED"


def test_persists_and_cannot_replay_across_service_instances(tmp_path):
    db = tmp_path / "approvals.sqlite3"
    old = ticket_tools.tickets[1]["status"]
    first = ApprovalService(db_path=db)
    try:
        _, request = first.create(action(), requester="support_demo")
        first.close()
        second = ApprovalService(db_path=db)
        third = ApprovalService(db_path=db)
        try:
            assert second.get(request.request_id).state == "PENDING"
            assert second.decide(request.request_id, approver="admin_demo", approve=True).decision == "ALLOW"
            assert third.decide(request.request_id, approver="admin_demo", approve=True).decision == "DENY"
            assert third.get(request.request_id).state == "CONSUMED"
            assert third.read_ticket(1)["status"] == "resolved"
        finally:
            second.close()
            third.close()
    finally:
        ticket_tools.tickets[1]["status"] = old


def test_failure_rolls_back_ticket_and_approval(monkeypatch):
    service = ApprovalService()
    _, request = service.create(action(), requester="support_demo")
    def fail(*args):
        raise RuntimeError("simulated failure")
    monkeypatch.setattr(service, "_set_state", fail)
    assert service.decide(request.request_id, approver="admin_demo", approve=True).decision == "DENY"
    assert service.read_ticket(1)["status"] == "open"
    assert service.get(request.request_id).state == "PENDING"
    service.close()


def test_two_instances_cannot_consume_same_request_concurrently(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    db = tmp_path / "concurrent.sqlite3"
    old = ticket_tools.tickets[1]["status"]
    services = [ApprovalService(db_path=db), ApprovalService(db_path=db)]
    try:
        _, request = services[0].create(action(), requester="support_demo")
        barrier = Barrier(2)
        def attempt(service):
            barrier.wait()
            return service.decide(request.request_id, approver="admin_demo", approve=True).decision
        with ThreadPoolExecutor(max_workers=2) as pool:
            decisions = list(pool.map(attempt, services))
        assert sorted(decisions) == ["ALLOW", "DENY"]
    finally:
        for service in services:
            service.close()
        ticket_tools.tickets[1]["status"] = old

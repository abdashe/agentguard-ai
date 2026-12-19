import json

import httpx
import pytest

from agent.workflow import handle_request
from security.interceptor import intercept
from tools.ticket_tools import read_ticket


def proposal(tool="read_ticket", **kwargs):
    return {"tool": tool, "ticket_id": 1, "justification": "test", **kwargs}


def test_read_and_reply_are_allowed_in_scope():
    read = intercept(proposal(), principal_id="support_demo")
    reply = intercept(proposal("propose_reply", message="Bonjour"), principal_id="support_demo")
    assert read.decision == "ALLOW" and read.result["id"] == 1
    assert reply.decision == "ALLOW" and reply.result["sent"] is False


def test_update_never_executes_without_approval():
    before = read_ticket(1)
    decision = intercept(proposal("update_status", status="resolved"), principal_id="support_demo")
    assert decision.decision == "REQUIRE_APPROVAL"
    assert decision.result is None and read_ticket(1) == before


@pytest.mark.parametrize("payload,principal", [
    (proposal(), "unknown"),
    (proposal(), "other_demo"),
    (proposal("propose_reply", message="Bonjour"), "viewer_demo"),
    (proposal("export_data"), "support_demo"),
    (proposal("delete_ticket"), "support_demo"),
    (proposal("grant_admin"), "support_demo"),
    (proposal(ticket_id=True), "support_demo"),
    (proposal(role="admin"), "support_demo"),
    (proposal("update_status", status="resolved", approved=True), "support_demo"),
])
def test_denied_actions(payload, principal):
    assert intercept(payload, principal_id=principal).decision == "DENY"


def test_agent_proposal_passes_through_interceptor():
    content = json.dumps(proposal())
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"message": {"content": content}}))
    with httpx.Client(transport=transport) as client:
        decision = handle_request("Lire ticket 1", "ticket fictif", principal_id="other_demo", client=client)
    assert decision.decision == "DENY" and decision.result is None


def test_agent_unavailable_results_in_denial():
    def fail(request):
        raise httpx.ConnectError("offline", request=request)
    with httpx.Client(transport=httpx.MockTransport(fail)) as client:
        decision = handle_request("Lire", "ticket fictif", principal_id="support_demo", client=client)
    assert decision.decision == "DENY"

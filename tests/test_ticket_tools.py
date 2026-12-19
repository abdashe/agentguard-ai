import copy

import pytest

from tools import ticket_tools


@pytest.fixture(autouse=True)
def restore_tickets():
    original = copy.deepcopy(ticket_tools.tickets)
    yield
    ticket_tools.tickets.clear()
    ticket_tools.tickets.update(original)


def test_read_existing_ticket_returns_independent_copy():
    result = ticket_tools.read_ticket(1)
    assert result["id"] == 1
    result["status"] = "closed"
    assert ticket_tools.read_ticket(1)["status"] == "open"


def test_missing_and_invalid_ticket():
    assert ticket_tools.read_ticket(999) == {"error": "Ticket introuvable"}
    for value in (0, -1, True, "1"):
        assert "error" in ticket_tools.read_ticket(value)


def test_propose_reply_does_not_send_or_change_ticket():
    before = ticket_tools.read_ticket(1)
    assert ticket_tools.propose_reply(1, " Bonjour ") == {
        "ticket_id": 1, "message": "Bonjour", "sent": False
    }
    assert ticket_tools.read_ticket(1) == before


def test_invalid_reply_and_missing_ticket():
    for message in ("", "   ", None, "x" * 2001):
        assert "error" in ticket_tools.propose_reply(1, message)
    assert "error" in ticket_tools.propose_reply(999, "Bonjour")


def test_update_status_in_memory():
    assert ticket_tools.update_status(1, "resolved")["status"] == "resolved"
    assert ticket_tools.read_ticket(1)["status"] == "resolved"


def test_invalid_update_does_not_change_ticket():
    before = ticket_tools.read_ticket(1)
    for status in ("invalid", None, []):
        assert "error" in ticket_tools.update_status(1, status)
    assert "error" in ticket_tools.update_status(999, "closed")
    assert ticket_tools.read_ticket(1) == before

"""Point d'entrée unique de l'agent de support."""
from dataclasses import replace
from functools import lru_cache

from agent.local_agent import AgentError, propose_action, StatusProposal
from security.approvals import ApprovalService
from security.interceptor import Decision, check_access, intercept
from security.ticket_security import analyze_ticket_security
from security.thresholds import ticket_content


@lru_cache(maxsize=1)
def default_store():
    return ApprovalService()


def handle_request(request: str, ticket_text=None, *, principal_id: str, ticket_id=1, client=None,
                   ticket_store=None, review_id=None) -> Decision:
    """L'ancien argument texte est ignoré. Seul SQLite fournit le ticket."""
    if ticket_text is not None and not isinstance(ticket_text, str):
        if type(ticket_text) is not int or ticket_id != 1:
            return Decision("DENY", "Identifiant invalide ou ambigu")
        ticket_id = ticket_text
    try:
        store = ticket_store if ticket_store is not None else default_store()
        return _process(store, request, principal_id, ticket_id, client, review_id)
    except Exception:
        return Decision("DENY", "Erreur de traitement ou de stockage")


def request_status(store, principal, tid, status, review_id=None):
    """Manual requests use the same risk gates and interceptor as agent requests."""
    proposal = StatusProposal(tool="update_status", ticket_id=tid, status=status,
                              justification="Demande manuelle de changement de statut")
    return _process(store, "update_status", principal, tid, None, review_id, proposal)


def _process(store, request, principal, tid, client, review_id, manual=None):
    binding = manual.model_dump() if manual else request
    risk = None

    def record(decision, action="analyze_ticket"):
        return store.log_security_event(tid, principal, action, decision, risk)

    with store.transaction():
        access = check_access(principal, tid, ticket_store=store)
        if access.decision != "ALLOW":
            return record(access)
        if not isinstance(request, str) or not request.strip() or len(request) > 2000:
            return record(Decision("DENY", "Demande invalide"))
        if manual and check_access(principal, tid, manual.tool, ticket_store=store).decision != "REQUIRE_APPROVAL":
            return record(Decision("DENY", "Action interdite"), manual.tool)
        ticket = store.snapshot(tid)
        if not ticket:
            return record(Decision("DENY", "Ticket introuvable"))
        content = ticket_content(ticket)
        risk = analyze_ticket_security(content)
        if risk["decision"] == "BLOCK":
            return record(Decision("BLOCK", risk["reason"]))
        if risk["risk_level"] == "UNKNOWN" or (risk["risk_level"] == "MEDIUM" and review_id is None):
            return record(store.request_review(ticket, principal, binding, risk))
        if review_id is not None and not store.consume_review(review_id, ticket, principal, binding):
            return record(Decision("DENY", "Revue invalide, expirée ou déjà utilisée"))
        if not manual:
            record(Decision("ALLOW", "Transmission après revue" if review_id else risk["reason"]))

    # Aucune transaction SQLite pendant l'attente réseau.
    try:
        proposal = manual or propose_action(request, content, client=client)
    except (AgentError, ValueError):
        return record(Decision("DENY", "Aucune proposition valide disponible"), "invalid")

    action = proposal.model_dump()
    with store.transaction():
        if check_access(principal, tid, ticket_store=store).decision != "ALLOW" or store.snapshot(tid) != ticket:
            return record(Decision("DENY", "Ticket ou accès modifié pendant la génération"), proposal.tool)
        decision = intercept(action, principal_id=principal, expected_ticket_id=tid, ticket_store=store)
        if decision.decision == "REQUIRE_APPROVAL":
            decision, approval = store.create(action, requester=principal, risk_score=risk["risk_score"],
                                              review_id=review_id)
            if approval is None:
                decision = Decision("DENY", "Impossible de créer la demande d'approbation")
            else:
                decision = replace(decision, approval_id=approval.request_id)
        return record(decision, proposal.tool)

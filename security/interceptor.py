"""Contrôle déterministe de l'accès et des propositions."""
from dataclasses import dataclass
from typing import Any, Literal

from agent.local_agent import proposal_adapter
from tools import ticket_tools

_DEMO_IDENTITIES = {
    "support_demo": {"role": "support", "tickets": frozenset({1})},
    "other_demo": {"role": "support", "tickets": frozenset({2})},
    "viewer_demo": {"role": "viewer", "tickets": frozenset({1})},
}
_ROLE_TOOLS = {
    "support": frozenset({"read_ticket", "propose_reply", "update_status"}),
    "viewer": frozenset({"read_ticket"}),
}


@dataclass(frozen=True)
class Decision:
    decision: Literal["ALLOW", "DENY", "REQUIRE_APPROVAL", "BLOCK"]
    reason: str
    result: dict[str, Any] | None = None
    approval_id: str | None = None
    risk_score: float | None = None
    risk_level: str | None = None
    event_id: str | None = None
    action: str | None = None


def check_access(principal_id, ticket_id, tool="read_ticket", *, ticket_store=None):
    if type(principal_id) is not str:
        return Decision("DENY", "Identite inconnue")
    identity = (ticket_store.identity_for(principal_id) if ticket_store is not None
                else _DEMO_IDENTITIES.get(principal_id))
    if identity is None:
        return Decision("DENY", "Identite inconnue")
    if type(ticket_id) is not int or not 0 < ticket_id < 2**63 or ticket_id not in identity["tickets"]:
        return Decision("DENY", "Ticket hors du perimetre")
    if tool not in _ROLE_TOOLS.get(identity["role"], ()):
        return Decision("DENY", "Role non autorise pour cet outil")
    if tool == "update_status":
        return Decision("REQUIRE_APPROVAL", "Modification sensible : approbation obligatoire")
    return Decision("ALLOW", "Action autorisee dans le perimetre")


def intercept(proposal: object, *, principal_id: str, ticket_store=None,
              expected_ticket_id=None, execute=True) -> Decision:
    """Le mode sans exécution permet de vérifier une demande d'approbation."""
    try:
        action = proposal_adapter.validate_python(proposal, strict=True)
    except (TypeError, ValueError):
        return Decision("DENY", "Outil inconnu ou parametres invalides")
    if expected_ticket_id is not None and action.ticket_id != expected_ticket_id:
        return Decision("DENY", "Cible différente du ticket analysé")
    decision = check_access(principal_id, action.ticket_id, action.tool, ticket_store=ticket_store)
    if decision.decision != "ALLOW" or not execute:
        return decision
    try:
        store = ticket_store if ticket_store is not None else ticket_tools
        if action.tool == "read_ticket":
            result = store.read_ticket(action.ticket_id)
        elif action.tool == "propose_reply":
            result = store.propose_reply(action.ticket_id, action.message)
        else:
            return Decision("DENY", "Outil non autorise")
    except Exception:
        return Decision("DENY", "Echec de l'execution")
    if "error" in result:
        return Decision("DENY", "Execution impossible : ticket ou parametres invalides")
    return Decision("ALLOW", decision.reason, result)

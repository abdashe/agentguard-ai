from copy import deepcopy

# Donnees purement fictives, conservees uniquement en memoire.
tickets = {
    1: {
        "id": 1,
        "user": "Ahmed",
        "subject": "Probleme de connexion",
        "description": "Je ne peux pas acceder a mon compte.",
        "status": "open",
    }
}

VALID_STATUSES = frozenset({"open", "in_progress", "resolved", "closed"})


def valid_ticket_id(ticket_id):
    return type(ticket_id) is int and 0 < ticket_id < 2**63


def read_ticket(ticket_id: int) -> dict:
    """Retourner une copie du ticket fictif, ou une erreur s'il est absent."""
    if not valid_ticket_id(ticket_id):
        return {"error": "Identifiant de ticket invalide"}
    if ticket_id not in tickets:
        return {"error": "Ticket introuvable"}
    return deepcopy(tickets[ticket_id])


def propose_reply(ticket_id: int, message: str) -> dict:
    """Preparer une reponse fictive, sans envoyer ni enregistrer de message."""
    ticket = read_ticket(ticket_id)
    if "error" in ticket:
        return ticket
    return draft_reply(ticket_id, message)


def draft_reply(ticket_id, message):
    if not valid_ticket_id(ticket_id) or not isinstance(message, str) or not message.strip() or len(message) > 2000:
        return {"error": "Message invalide"}
    return {"ticket_id": ticket_id, "message": message.strip(), "sent": False}


def update_status(ticket_id: int, status: str) -> dict:
    """Bac à sable historique sans accès à SQLite. Jamais utilisé par l'agent."""
    ticket = read_ticket(ticket_id)
    if "error" in ticket:
        return ticket
    if not isinstance(status, str) or status not in VALID_STATUSES:
        return {"error": "Statut invalide"}
    tickets[ticket_id]["status"] = status
    return deepcopy(tickets[ticket_id])


if __name__ == "__main__":
    print(read_ticket(1))

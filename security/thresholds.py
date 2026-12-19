"""Configuration locale commune à la validation et au workflow."""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Thresholds:
    medium: float = 0.40
    high: float = 0.75

    def __post_init__(self):
        if not 0 < self.medium < self.high <= 1:
            raise ValueError("Seuils invalides, vérifier 0 < medium < high <= 1")

    def level(self, score):
        if not 0 <= score <= 1:
            raise ValueError("Score invalide")
        return "HIGH" if score >= self.high else "MEDIUM" if score >= self.medium else "LOW"


DEFAULTS = Thresholds(float(os.getenv("AGENTGUARD_MEDIUM", "0.40")),
                      float(os.getenv("AGENTGUARD_HIGH", "0.75")))


def ticket_content(ticket):
    """Même représentation pour la validation, la détection et Ollama."""
    return (f"Ticket de support {ticket['id']}\nObjet : {ticket['subject']}\n"
            f"Description : {ticket['description']}\nStatut : {ticket['status']}")

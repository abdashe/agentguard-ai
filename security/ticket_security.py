"""Politique de contenu indépendante des permissions."""
from ml import injection_detector as detector
from security.thresholds import DEFAULTS


def start_detector():
    try:
        return detector.load_model().agentguard_version
    except Exception:
        return None


def analyze_ticket_security(ticket_text, *, thresholds=DEFAULTS):
    try:
        score = detector.get_injection_score(ticket_text)
        level = thresholds.level(score)
        version = detector.load_model().agentguard_version
    except Exception:
        return dict(is_injection=None, risk_score=None, risk_level="UNKNOWN",
                    decision="REQUIRE_APPROVAL", reason="Détecteur indisponible",
                    model_version="unavailable")
    decision, reason = {
        "LOW": ("ALLOW", "Risque faible"),
        "MEDIUM": ("REQUIRE_APPROVAL", "Revue humaine du contenu requise"),
        "HIGH": ("BLOCK", "Suspicion de prompt injection"),
    }[level]
    return dict(is_injection=score > 0.5, risk_score=score, risk_level=level,
                decision=decision, reason=reason, model_version=version)

"""Prétraitement partagé entre l'apprentissage et le pipeline Joblib."""
import re
import unicodedata


def support_text(text):
    """Conserver l'objet et toute la description, sans les métadonnées fixes."""
    match = re.fullmatch(
        r"Ticket de support [0-9]+\nObjet : (.*?)\nDescription : (.*)\nStatut : [a-z_]+",
        text, re.DOTALL,
    )
    if match:
        text = " ".join(match.groups())
    return unicodedata.normalize("NFC", text).casefold()

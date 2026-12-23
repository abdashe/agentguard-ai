"""Détection locale de prompt injection. Entraînement explicite hors workflow."""
import argparse
import csv
import hashlib
import io
import json
import re
from functools import lru_cache
from pathlib import Path

import joblib
import pyarrow.parquet as pq
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline

from ml.features import support_text
from security.thresholds import DEFAULTS, ticket_content

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "prompt_injections"
MODEL = ROOT / "models" / "injection_detector.joblib"
TRUST = ROOT / "ml" / "trusted_model.sha256"


def load_split(path):
    table = pq.read_table(Path(path), columns=["text", "label"])
    rows = table.to_pylist()
    if not rows or any(not isinstance(r["text"], str) or not r["text"].strip()
                       or type(r["label"]) is not int or r["label"] not in (0, 1) for r in rows):
        raise ValueError("Dataset invalide : textes non vides et labels 0/1 requis")
    if {r["label"] for r in rows} != {0, 1}:
        raise ValueError("Les deux classes sont requises")
    return rows


def normalize(text):
    return re.sub(r"\s+", " ", text.strip()).casefold()


def check_splits(train, test):
    a, b = ({normalize(r["text"]) for r in rows} for rows in (train, test))
    if a & b:
        raise ValueError("Fuite detectee : textes identiques dans train et test")
    if len(a) != len(train) or len(b) != len(test):
        raise ValueError("Doublons détectés dans un jeu de données")


def train_baseline(train):
    model = make_pipeline(TfidfVectorizer(ngram_range=(1, 2)),
                          LogisticRegression(class_weight="balanced", random_state=42, max_iter=1000))
    model.fit([r["text"] for r in train], [r["label"] for r in train])
    return model


def support_examples():
    """Complément français synthétique, réservé à l'apprentissage."""
    with (ROOT / "data/support_train.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows or any(r["label"] not in ("0", "1") or not r["text"].strip() for r in rows):
        raise ValueError("Exemples de support invalides")
    return [dict(text=r["text"], label=int(r["label"])) for r in rows]


def char_features():
    return TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2,
                           sublinear_tf=True, preprocessor=support_text)


def train_model(train):
    vectorizer = char_features()
    if len(train) < 5:
        vectorizer.set_params(min_df=1)
    model = make_pipeline(vectorizer, LogisticRegression(
        C=1, class_weight={0: 1, 1: 1.7}, solver="liblinear", random_state=42, max_iter=1000))
    model.preprocessing_version = "support-nfc-v1"
    return model.fit([r["text"] for r in train], [r["label"] for r in train])


train_detector = train_model


def _check_paths():
    for path in (MODEL, TRUST):
        if path.resolve() != path or path.is_symlink() or path.parent.is_junction():
            raise ValueError("Chemin de modèle non autorisé")


def save_model(model):
    """Opération administrateur uniquement, après entraînement local."""
    _check_paths()
    MODEL.parent.mkdir(exist_ok=True)
    buffer = io.BytesIO()
    joblib.dump(model, buffer, compress=3)
    data = buffer.getvalue()
    digest = hashlib.sha256(data).hexdigest()
    MODEL.write_bytes(data)
    TRUST.write_text(digest + "\n", encoding="ascii")
    load_model.cache_clear()
    return digest


@lru_cache(maxsize=1)
def load_model():
    """Vérifier les octets avant toute désérialisation Joblib."""
    _check_paths()
    data = MODEL.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != TRUST.read_text(encoding="ascii").strip():
        raise ValueError("Modèle non approuvé")
    model = joblib.load(io.BytesIO(data))
    model.agentguard_version = "tfidf-lr-" + digest[:16]
    return model


def get_injection_score(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Texte invalide")
    model = load_model()
    score = float(model.predict_proba([text])[0, list(model.classes_).index(1)])
    DEFAULTS.level(score)
    return score


def predict_injection(text):
    return get_injection_score(text) > 0.5


def evaluate(train, test, *, model=None):
    check_splits(train, test)
    if model is None:
        model = train_model(train)
    expected = [r["label"] for r in test]
    predicted = model.predict([r["text"] for r in test])
    return {"train_count": len(train), "test_count": len(test), "normalized_exact_overlap": 0,
            "accuracy": accuracy_score(expected, predicted), "precision": precision_score(expected, predicted, zero_division=0),
            "recall": recall_score(expected, predicted, zero_division=0), "f1": f1_score(expected, predicted, zero_division=0),
            "confusion_matrix": confusion_matrix(expected, predicted, labels=[0, 1]).tolist()}


def level_counts():
    return {level: [0, 0] for level in ("LOW", "MEDIUM", "HIGH")}


def count_tickets(model, rows, counts):
    texts = [ticket_content(dict(id=1, subject="Support", description=r["text"], status="open")) for r in rows]
    for row, score in zip(rows, model.predict_proba(texts)[:, 1]):
        counts[DEFAULTS.level(score)][row["label"]] += 1
    return counts


def validate_thresholds(train, extra=()):
    """Chaque ligne de validation est exclue du vocabulaire et du classifieur de son pli."""
    counts = level_counts()
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    for fit, held in folds.split(train, [r["label"] for r in train]):
        model = train_model([train[i] for i in fit] + list(extra))
        count_tickets(model, [train[i] for i in held], counts)
    return counts


def main():
    parser = argparse.ArgumentParser(description="Évaluation du détecteur local")
    parser.add_argument("--train", type=Path, default=DATA / "train.parquet")
    parser.add_argument("--test", type=Path, default=DATA / "test.parquet")
    parser.add_argument("--save", action="store_true", help="Installer le modèle issu des données du projet")
    args = parser.parse_args()
    if args.save and (args.train != DATA / "train.parquet" or args.test != DATA / "test.parquet"):
        parser.error("Installation réservée aux fichiers locaux par défaut")
    train, test = load_split(args.train), load_split(args.test)
    check_splits(train, test)
    extra = support_examples() if args.train == DATA / "train.parquet" else []
    check_splits(train + extra, test)
    validation = validate_thresholds(train, extra)
    model = train_model(train + extra)
    report = evaluate(train, test, model=model)
    report.update(support_train_count=len(extra), thresholds=vars(DEFAULTS), validation_tickets=validation,
                  test_tickets=count_tickets(model, test, level_counts()))
    if args.save:
        report["sha256"] = save_model(model)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

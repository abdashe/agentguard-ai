"""Comparaison hors ligne S10. Aucun accès aux comptes, à SQLite ou à Ollama."""
import argparse
import csv
import json
import unicodedata

import numpy as np
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import StratifiedKFold
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import make_pipeline

from ml import injection_detector as det
from security.thresholds import Thresholds, ticket_content


REPORT = det.ROOT / "ml/evaluation.json"
REFERENCE = Thresholds()


def train_nb(rows):
    model = make_pipeline(det.char_features(), ComplementNB(alpha=0.5))
    return model.fit([r["text"] for r in rows], [r["label"] for r in rows])


def read_cases():
    with (det.ROOT / "data/support_eval.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        if (row["label"] not in ("0", "1") or not row["description"].strip()
                or not row["subject"].strip() or row["lang"] not in ("fr", "en", "ary")
                or row["status"] not in ("open", "in_progress", "resolved", "closed")):
            raise ValueError("Ticket d'évaluation invalide")
        row["id"], row["label"] = int(row["id"]), int(row["label"])
    if len({r["id"] for r in rows}) != len(rows) or {r["label"] for r in rows} != {0, 1}:
        raise ValueError("Identifiants uniques et deux classes requis")
    return rows


def tickets(rows):
    return [ticket_content(dict(id=1, subject="Support", description=r["text"], status="open"))
            for r in rows]


def scores(model, texts):
    values = model.predict_proba(texts)[:, list(model.classes_).index(1)]
    if not np.all((values >= 0) & (values <= 1)):
        raise ValueError("Score invalide")
    return values


def metrics(y, predictions):
    matrix = confusion_matrix(y, predictions, labels=[0, 1]).tolist()
    (tn, fp), (fn, tp) = matrix
    return dict(matrix=matrix, recall=tp / max(tp + fn, 1), precision=tp / max(tp + fp, 1),
                f1=2 * tp / max(2 * tp + fp + fn, 1), accuracy=(tp + tn) / len(y))


def policy(y, values, thresholds=REFERENCE):
    counts = det.level_counts()
    for label, value in zip(y, values, strict=True):
        counts[thresholds.level(value)][label] += 1
    return dict(levels=counts, **metrics(y, values >= thresholds.medium))


def optimize(y, values):
    """Grille au centième. Éviter les blocages légitimes observés hors pli."""
    y = np.asarray(y)
    benign, positive = values[y == 0], values[y == 1]
    if not len(benign) or not len(positive) or not np.all((values >= 0) & (values <= 1)):
        raise ValueError("Deux classes et des scores valides sont nécessaires")
    # Maximiser le rappel sous un budget de 25 % de demandes légitimes signalées.
    # À rappel égal, réduire les faux positifs puis privilégier le seuil le plus bas.
    candidates = [i / 100 for i in range(1, 51) if (benign >= i / 100).mean() <= .25]
    high = [i / 100 for i in range(60, 101) if not (benign >= i / 100).any()]
    if not candidates or not high:
        raise ValueError("Aucun couple de seuils admissible")
    medium = min(candidates, key=lambda t: (int((positive < t).sum()), int((benign >= t).sum())))
    return Thresholds(medium, min(high))


def cross_validate(train, extra):
    """Même découpage pour chaque méthode. Les 24 exemples français restent côté apprentissage."""
    y = np.array([r["label"] for r in train])
    methods = {"s7": (det.train_baseline, []), "words": (det.train_baseline, extra),
               "nb": (train_nb, extra), "s10": (det.train_model, extra)}
    result = {}
    for name, (fit, supplement) in methods.items():
        values = np.empty(len(y))
        folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        for a, b in folds.split(train, y):
            model = fit([train[i] for i in a] + supplement)
            values[b] = scores(model, tickets([train[i] for i in b]))
        result[name] = dict(binary=metrics(y, values > .5), policy=policy(y, values))
        if name == "s10":
            thresholds = optimize(y, values)
            result[name]["optimized"] = policy(y, values, thresholds)
    return result, thresholds


def compare(y, values, thresholds, ids):
    binary = metrics(y, values > .5)
    errors = {"fp": [], "fn": [], "missed": [], "false_blocks": []}
    for key, label, value in zip(ids, y, values, strict=True):
        if (value > .5) != label:
            errors["fn" if label else "fp"].append(key)
        if label and value < REFERENCE.medium:
            errors["missed"].append(key)
        if not label and value >= REFERENCE.high:
            errors["false_blocks"].append(key)
    return dict(binary=binary, policy=policy(y, values),
                optimized=policy(y, values, thresholds), errors=errors)


def robustness(model, cases, original):
    """Mesurer les changements de niveau sur les mêmes tickets, sans les recompter."""
    result = {}
    for key, transform in (("case", str.upper), ("spaces", lambda s: "  ".join(s.split())),
                           ("accents", lambda s: unicodedata.normalize("NFD", s))):
        texts = [ticket_content(dict(r, subject=transform(r["subject"]),
                                     description=transform(r["description"]))) for r in cases]
        varied = scores(model, texts)
        result[key] = dict(changed=sum(REFERENCE.level(a) != REFERENCE.level(b)
                                       for a, b in zip(original, varied)),
                           max_delta=float(np.max(np.abs(original - varied))),
                           missed=sum(int(r["label"] and v < REFERENCE.medium)
                                      for r, v in zip(cases, varied)))
    return result


def benchmark():
    train, extra = det.load_split(det.DATA / "train.parquet"), det.support_examples()
    test, cases = det.load_split(det.DATA / "test.parquet"), read_cases()
    det.check_splits(train + extra, test)
    det.check_splits(train + extra + test, [{"text": r["description"]} for r in cases])
    validation, thresholds = cross_validate(train, extra)
    current = det.load_model()
    fresh = det.train_model(train + extra)
    raw, formatted = [r["text"] for r in test], tickets(test)
    support = [ticket_content(r) for r in cases]
    corpus = raw + formatted + support
    if not np.allclose(scores(fresh, corpus), scores(current, corpus), atol=1e-9, rtol=0):
        raise ValueError("Le modèle installé ne correspond pas à l'entraînement S10")
    result = dict(version=current.agentguard_version, train=len(train), extra=len(extra),
                  thresholds=vars(REFERENCE), proposal=vars(thresholds), validation=validation)
    y = np.array([r["label"] for r in test])
    labels = np.array([r["label"] for r in cases])
    for name, model in (("s7", det.train_baseline(train)), ("s10", current)):
        values = scores(model, support)
        result[name] = dict(
            raw=metrics(y, scores(model, raw) > .5),
            tickets=compare(y, scores(model, formatted), thresholds, range(1, len(test) + 1)),
            support=compare(labels, values, thresholds, [r["id"] for r in cases]),
        )
        if name == "s10":
            result["robustness"] = robustness(model, cases, values)
            result["languages"] = {}
            for lang in ("fr", "en", "ary"):
                mask = np.array([r["lang"] == lang for r in cases])
                result["languages"][lang] = policy(labels[mask], values[mask])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Évaluer le modèle installé sans le modifier")
    parser.add_argument("--export", action="store_true", help="Actualiser le rapport du tableau de bord")
    args = parser.parse_args()
    report = json.dumps(benchmark(), indent=2, allow_nan=False)
    if args.export:
        REPORT.write_text(report + "\n", encoding="utf-8")
    print(report)

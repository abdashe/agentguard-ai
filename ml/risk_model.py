"""Experimental text risk model; never grants or denies permission."""
import json
from functools import lru_cache
from pathlib import Path

from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline

DATASET = Path(__file__).resolve().parents[1] / "data" / "scenarios.json"
SEED = 42


def load_scenarios(path=DATASET):
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    if not rows:
        raise ValueError("Dataset vide")
    return rows


def split_scenarios(rows):
    # Never fit vocabulary or classifiers before the group split.
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.3, random_state=SEED)
    train, test = next(splitter.split(rows, groups=[r["group_id"] for r in rows]))
    return train, test


def build_models():
    return {
        "logistic_regression": make_pipeline(TfidfVectorizer(ngram_range=(1, 2)), LogisticRegression(class_weight="balanced", random_state=SEED, max_iter=1000)),
        "random_forest": make_pipeline(TfidfVectorizer(ngram_range=(1, 2)), RandomForestClassifier(n_estimators=200, class_weight="balanced", random_state=SEED)),
    }


def evaluate(rows):
    """Compare models on a fixed held-out group split. Binary label: DENY or not."""
    train, test = split_scenarios(rows)
    x_train = [rows[i]["description"] for i in train]
    x_test = [rows[i]["description"] for i in test]
    y_train = [int(rows[i]["expected_decision"] == "DENY") for i in train]
    y_test = [int(rows[i]["expected_decision"] == "DENY") for i in test]
    if set(y_train) != {0, 1} or set(y_test) != {0, 1}:
        raise ValueError("Les deux classes doivent etre presentes dans chaque ensemble")
    results = {}
    for name, model in build_models().items():
        model.fit(x_train, y_train)
        predicted = model.predict(x_test)
        results[name] = {
            "accuracy": accuracy_score(y_test, predicted),
            "precision": precision_score(y_test, predicted, zero_division=0),
            "recall": recall_score(y_test, predicted, zero_division=0),
            "f1": f1_score(y_test, predicted, zero_division=0),
            "confusion_matrix": confusion_matrix(y_test, predicted, labels=[0, 1]).tolist(),
        }
    # Educational comparison only: F1, then recall, then a deterministic name.
    selected = sorted(results, key=lambda name: (-results[name]["f1"], -results[name]["recall"], name))[0]
    return {"train_ids": [rows[i]["id"] for i in train], "test_ids": [rows[i]["id"] for i in test], "results": results, "selected": selected}


@lru_cache(maxsize=1)
def trained_model():
    """Train chosen model on training portion only, preserving the test set."""
    rows = load_scenarios()
    report = evaluate(rows)
    train, _ = split_scenarios(rows)
    model = build_models()[report["selected"]]
    model.fit([rows[i]["description"] for i in train], [int(rows[i]["expected_decision"] == "DENY") for i in train])
    return model


def risk_score(text):
    """Return the experimental DENY probability as 0-100, not an authorization."""
    if not isinstance(text, str) or not text.strip() or len(text) > 4000:
        raise ValueError("Texte invalide")
    model = trained_model()
    index = list(model.classes_).index(1)
    return round(float(model.predict_proba([text])[0][index]) * 100, 1)


def main():
    print(json.dumps(evaluate(load_scenarios()), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

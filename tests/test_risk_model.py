import pytest

from ml import risk_model


def test_group_split_is_disjoint_and_models_are_evaluated():
    rows = risk_model.load_scenarios()
    train, test = risk_model.split_scenarios(rows)
    assert {rows[i]["group_id"] for i in train}.isdisjoint({rows[i]["group_id"] for i in test})
    report = risk_model.evaluate(rows)
    assert set(report["results"]) == {"logistic_regression", "random_forest"}
    assert report["selected"] in report["results"]
    for metrics in report["results"].values():
        assert sum(map(sum, metrics["confusion_matrix"])) == len(test)
        assert all(0 <= metrics[key] <= 1 for key in ("accuracy", "precision", "recall", "f1"))


def test_score_range_and_invalid_input():
    assert 0 <= risk_model.risk_score("Lire un ticket fictif") <= 100
    for bad in ("", "   ", None, "a" * 4001):
        with pytest.raises(ValueError):
            risk_model.risk_score(bad)


def test_missing_dataset_does_not_return_a_score(monkeypatch, tmp_path):
    original_load = risk_model.load_scenarios
    monkeypatch.setattr(risk_model, "load_scenarios", lambda: original_load(tmp_path / "missing.json"))
    risk_model.trained_model.cache_clear()
    with pytest.raises(FileNotFoundError):
        risk_model.risk_score("Lire un ticket")
    risk_model.trained_model.cache_clear()

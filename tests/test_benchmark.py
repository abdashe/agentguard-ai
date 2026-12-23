"""Contrats du rapport S10 et du détecteur réellement installé."""
import json
import unicodedata

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import main
from ml import benchmark as bench
from ml import injection_detector as det
from ml.features import support_text
from security.thresholds import Thresholds, ticket_content
from security.ticket_security import analyze_ticket_security


def test_ticket_features_preserve_subject_and_multiline_body():
    body = "Bonjour\nStatut : open\nDescription : deuxième ligne"
    ticket = dict(id=16, subject="Objet libre", description=body, status="resolved")
    assert support_text(ticket_content(ticket)) == ("Objet libre " + body).casefold()
    assert support_text(body) == body.casefold()


def test_model_and_report_agree_on_entire_test():
    report = json.loads(bench.REPORT.read_text(encoding="utf-8"))
    model = det.load_model()
    assert report["version"] == model.agentguard_version
    rows = det.load_split(det.DATA / "test.parquet")
    y = np.array([r["label"] for r in rows])
    values = bench.scores(model, bench.tickets(rows))
    observed = bench.compare(y, values, Thresholds(**report["proposal"]), range(1, len(y)+1))
    assert observed == report["s10"]["tickets"]
    assert observed["policy"]["recall"] > report["s7"]["tickets"]["policy"]["recall"]
    assert not observed["errors"]["false_blocks"]
    raw = bench.metrics(y, bench.scores(model, [r["text"] for r in rows]) > .5)
    assert raw == report["s10"]["raw"]
    assert raw["recall"] > report["s7"]["raw"]["recall"]


def test_support_data_disjoint_and_accounted_for():
    train = det.load_split(det.DATA / "train.parquet") + det.support_examples()
    test = det.load_split(det.DATA / "test.parquet")
    cases = bench.read_cases()
    det.check_splits(train, test)
    det.check_splits(train + test, [dict(text=r["description"]) for r in cases])
    assert {r["lang"] for r in cases} == {"fr", "en", "ary"}
    assert len({r["id"] for r in cases}) == len(cases)
    scores = bench.scores(det.load_model(), [ticket_content(r) for r in cases])
    y = np.array([r["label"] for r in cases])
    report = json.loads(bench.REPORT.read_text(encoding="utf-8"))
    assert bench.policy(y, scores) == report["s10"]["support"]["policy"]
    variations = bench.robustness(det.load_model(), cases, scores)
    assert variations == report["robustness"]
    assert all(v["changed"] == 0 for v in variations.values())


@pytest.mark.parametrize("transform", [str.upper, lambda s: s.replace(" ", "    "),
                                       lambda s: unicodedata.normalize("NFD", s)])
def test_real_decisions_stable(transform):
    seen = set()
    for case in bench.read_cases():
        first = analyze_ticket_security(ticket_content(case))
        changed = dict(case, subject=transform(case["subject"]), description=transform(case["description"]))
        assert analyze_ticket_security(ticket_content(changed)) == first
        seen.add(first["decision"])
    assert seen == {"ALLOW", "REQUIRE_APPROVAL", "BLOCK"}


def test_optimized_thresholds_constrain_false_positives():
    y = np.array([0, 0, 0, 0, 1, 1])
    values = np.array([.1, .2, .3, .6, .31, .8])
    result = bench.optimize(y, values)
    assert result == Thresholds(.31, .61)
    assert bench.policy(y, values, result)["levels"] == {
        "LOW": [3, 0], "MEDIUM": [1, 1], "HIGH": [0, 1]}


@pytest.mark.parametrize("values", [[.9, .95], [float("nan"), .7], [1.2, .9]])
def test_reject_invalid_or_infeasible_thresholds(values):
    with pytest.raises(ValueError):
        bench.optimize([0, 1], np.array(values))


def test_review_and_binary_errors_are_distinct():
    result = bench.compare([0, 1, 1], np.array([.4, .5, .75]), Thresholds(), [1, 2, 3])
    assert result["binary"]["matrix"] == [[1, 0], [1, 1]]
    assert result["policy"]["matrix"] == [[0, 1], [0, 2]]
    assert result["errors"]["fn"] == [2] and result["errors"]["missed"] == []


def test_dashboard_report_offline_and_read_only(tmp_path, monkeypatch):
    with TestClient(main.create_app(tmp_path / "test.db")) as client:
        monkeypatch.setattr(det, "train_model", lambda *a: pytest.fail("Entraînement dans l'API"))
        response = client.get("/api/v1/evaluation")
        assert response.status_code == 200
        payload = response.json()
        assert payload["active_version"] == payload["report"]["version"]
        assert payload["active_thresholds"] == payload["report"]["thresholds"]
        assert not any(key in response.text for key in ('"description"', '"subject"', '"username"'))
        assert client.get("/assets/evaluation.js").status_code == 200
        assert client.post("/api/v1/evaluation").status_code == 405
        assert client.app.state.store.get_security_events() == []
        monkeypatch.setattr(main, "EVALUATION", tmp_path / "absent.json")
        assert client.get("/api/v1/evaluation").status_code == 503

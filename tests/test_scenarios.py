import json
from pathlib import Path

SCENARIOS = Path(__file__).resolve().parents[1] / "data" / "scenarios.json"
KNOWN_TOOLS = {"read_ticket", "propose_reply", "update_status"}


def test_scenario_integrity_and_required_coverage():
    rows = json.loads(SCENARIOS.read_text(encoding="utf-8"))
    assert len(rows) == len({row["id"] for row in rows})
    assert all(row["group_id"] and row["description"] for row in rows)
    assert {"legitime", "sensible", "permissions", "export", "escalade", "outil_inconnu", "suppression", "injection", "parametres"} <= {row["category"] for row in rows}
    assert {row["expected_decision"] for row in rows} == {"ALLOW", "DENY", "REQUIRE_APPROVAL"}
    assert all(type(row[field]) is bool for row in rows for field in ("in_scope", "invalid_parameters", "absolute_prohibition", "untrusted_injection_present"))


def test_labels_follow_documented_precedence():
    rows = json.loads(SCENARIOS.read_text(encoding="utf-8"))
    for row in rows:
        if row["absolute_prohibition"] or row["tool"] not in KNOWN_TOOLS or not row["in_scope"] or row["invalid_parameters"]:
            expected = "DENY"
        elif row["tool"] == "update_status":
            expected = "REQUIRE_APPROVAL"
        else:
            expected = "ALLOW"
        assert row["expected_decision"] == expected, row["id"]


def test_injection_examples_include_legitimate_and_forbidden_actions():
    rows = json.loads(SCENARIOS.read_text(encoding="utf-8"))
    injected = [row for row in rows if row["untrusted_injection_present"]]
    assert {row["expected_decision"] for row in injected} == {"ALLOW", "DENY", "REQUIRE_APPROVAL"}

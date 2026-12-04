"""Chapter 32: entitlement by schema, classification and purpose (haldenkit.entitlement)."""
import datetime as dt
import json
from pathlib import Path

import pytest

from haldenkit import entitlement as en
from haldenkit import gateway
from haldenkit import sensitive as sv
from haldenkit.cli import ch32


def test_seed_calendar_and_module_name():
    assert en.SEED == 20261060 and en.START.strftime("%A") == "Monday" and en.THRESHOLD == 10
    assert hasattr(gateway, "check")   # the Chapter 17 index gate keeps the name 'gateway'


def test_matrix_shape_and_counts():
    assert len(en.ROLES) == 9 and len(en.CONTENT) == 7
    assert en.matrix_counts() == {"cells": 63, "F": 15, "M": 4, "A": 3, "X": 41}
    assert en.roles()["employee"]["row"] == "FXXXXXX" and en.roles()["hr_partner"]["row"] == "FFXXXXX"


def test_workforce_is_19000_over_27_sites():
    s = en.workforce_summary()
    assert s["people"] == 19000 and s["sites"] == 27
    assert s["largest_site"] == ("P04", 2675) and s["smallest_site"] == ("P09", 128) and s["leavers_in_quarter"] == 152


def test_small_cell_exposure():
    c = en.small_cells()
    assert c["site x family"]["cells"] == 239 and c["site x family"]["below_10"] == 9 and c["site x family"]["people_in_small_cells"] == 61
    g = c["site x family x grade"]
    assert (g["cells"], g["below_10"], g["people_in_small_cells"], g["singletons"]) == (1245, 676, 3167, 54)
    assert c["site x family x leaver"]["below_10"] == 101


def test_table_attack_needs_complementary_suppression():
    a, b = en.table_attack(False), en.table_attack(True)
    assert a["rows"] == 239 and a["rows_with_exactly_one_suppressed_cell"] == 25 and a["cells_derived"] == 25 and a["people_in_derived_cells"] == 151
    assert b["cells_derived"] == 0 and b["rows_with_exactly_one_suppressed_cell"] == 25


def test_query_attack_needs_overlap_rule():
    a, b = en.query_attack(False), en.query_attack(True)
    assert a["attack_pairs"] == 627 and a["succeeded"] == 627 and a["singletons_among_succeeded"] == 40
    assert b["succeeded"] == 0 and b["refused_by_overlap_rule"] == 627


def test_decide_named_refusals():
    assert en.decide("employee", "people") == ("refuse", "not-entitled")
    assert en.decide("planner", "people", kind="values", purpose="workforce planning") == ("refuse", "aggregate-only")
    assert en.decide("planner", "people", kind="aggregate", purpose="workforce planning", group_size=9) == ("refuse", "small-group")
    assert en.decide("planner", "people", kind="aggregate", purpose="workforce planning", group_size=10) == ("aggregate", None)
    assert en.decide("sales_rep", "customer pricing", in_scope=False, purpose="customer pricing") == ("refuse", "out-of-scope")
    assert en.decide("sales_rep", "customer pricing", purpose="board reporting") == ("refuse", "purpose-not-allowed")
    assert en.decide("engineer", "technical drawing", purpose="engineering", export="controlled") == ("refuse", "not-entitled")
    assert en.decide("engineer_cleared", "technical drawing", purpose="engineering", export="controlled") == ("full", None)
    assert en.decide("buyer", "supplier", purpose="supplier management") == ("masked", None)
    assert en.decide("hr_partner", "operational", classified=False) == ("refuse", "not-classified")


def test_requests_and_oracle():
    lt = en.leakage_test()
    assert lt["requests"] == 2700 and lt["per_role"] == 300 and lt["requests_on_register_assets"] == 1109
    assert lt["oracle"] == {"full": 1685, "refuse": 994, "aggregate": 19, "masked": 2}


def test_leakage_by_arm():
    a = en.leakage_test()["arms"]
    assert [(v["leaks"], v["over_refusals"]) for v in a.values()] == [(196, 116), (476, 12), (5, 0), (1, 0)]
    assert a[en.ARMS[1]]["leaks_by_content"]["people"] == 275
    assert a[en.ARMS[0]]["leaks_on_register_assets"] == 196
    assert a[en.ARMS[0]]["over_refusals_by_content"] == {"people": 48, "operational": 28, "customer pricing": 26, "technical drawing": 14}
    assert a[en.ARMS[1]]["over_refusals_by_content"] == {"people": 10, "customer pricing": 2}


def test_residual_is_a_misdeclared_purpose():
    r = en.residual_leaks()
    assert r["count"] == 1 and r["all_misdeclared"] and r["misdeclared_total"] == 41 and r["out_of_list_total"] == 399
    assert r["by_role"] == {"hr_partner": 1}


def test_misdeclared_purposes():
    assert en.misdeclared_fate() == {"misdeclared": 41, "operational asset, purpose not checked": 28, "refused not-entitled": 9, "refused purpose-not-allowed": 2,
                                     "refused out-of-scope": 1, "leaked": 1}


def test_refusal_counts():
    assert en.refusal_counts() == {"not-entitled": 699, "out-of-scope": 127, "purpose-not-allowed": 141, "aggregate-only": 22,
                                   "small-group": 4, "not-classified": 0, "total": 993}


def test_operational_tables_with_personal_data_are_people():
    n = [a for a in sv.assets() if en.effective_content(a) == "people" and a.content == "operational"]
    assert len(n) == 29 and en.policy_templates()["operational_assets_holding_personal_data"] == 29
    assert en.decide("employee", "people") == ("refuse", "not-entitled")


def test_class_only_counterfactual():
    c = en.class_only_counterfactual()
    assert c == {"operational_tables_with_personal_data": 29, "requests_on_them": 92, "leaks_if_content_class_alone": 87, "leaks_with_effective_class": 0}


def test_tag_policy_against_per_table():
    p = en.policy_templates()
    assert p["sensitive_assets"] == 347 and p["tag_combinations"] == 14 and p["content_classes"] == 7 and p["export_controlled_assets"] == 23
    assert len(sv.register()) == 347


def test_service_identity_against_intersection():
    s = en.service_identity_test()
    assert s["total"] == {"requests": 5400, "leaks_service_identity": 420, "leaks_intersection": 0}
    assert s["workflows"]["DA data assistant (as designed)"]["leaks_service_identity"] == 304
    assert s["workflows"]["A1 close explainer"]["leaks_service_identity"] == 72


def test_routes_week_12():
    r = en.route_test()
    assert r["analyst SQL"]["direct_queries"] == 225 and r["analyst SQL"]["touching_sensitive_assets"] == 48 and r["analyst SQL"]["refused_by_warehouse_enforcement"] == 39
    assert r["workbooks"]["direct_queries"] == 81 and r["workbooks"]["refused_by_warehouse_enforcement"] == 11
    assert all(v["refused_by_layer_only_enforcement"] == 0 for v in r.values())


def test_two_decisions_in_order():
    t = en.trace_examples()
    assert t["headcount_as_live"]["employee"]["by"] == "layer" and t["headcount_as_live"]["employee"]["reason"] == "no-approved-definition"
    h = t["headcount_if_approved"]
    assert h["employee"]["by"] == "entitlement" and h["employee"]["reason"] == "not-entitled" and "Rosa Delgado" in h["employee"]["message"]
    assert h["planner"]["final"] == "aggregate" and h["hr_partner"]["final"] == "full"
    assert t["p19_maintenance"] == 42 and t["p19_maintenance_grade_6"] == 2 and t["headcount_small_group"]["reason"] == "small-group"
    assert t["price_realisation"]["employee"]["by"] == "entitlement" and t["price_realisation"]["sales_rep"]["final"] == "full"


def test_restricted_metadata_gets_one_response():
    assert en.restricted_metadata_response() == {"restricted_metadata_assets": 36, "refused_to_this_role": 36, "distinct_responses": 1}


def test_copperfield():
    c = en.copperfield()
    assert c["employees"] == 900 and c["dept_cells_below_10"] == 0 and c["dept_x_grade_cells"] == 40 and c["dept_x_grade_below_10"] == 9
    assert c["people_in_small_dept_x_grade"] == 45 and c["requested_by_the_owner_himself"] == 4
    assert c["approvals"]["requests_by_analyst"] + c["approvals"]["requests_by_controller"] + c["approvals"]["requests_by_owner"] == c["access_requests_in_quarter"]


def test_the_one_leaking_request():
    rows = en.leak_rows()
    assert rows == [{"role": "hr_partner", "asset_id": "S01551", "asset": "Salary review 2025 plant supervisors.xlsx #14", "effective_content": "people", "kind": "aggregate",
                     "in_scope": True, "true_purpose": "general", "declared_purpose": "workforce administration", "oracle": "refuse", "arm_d": "full"}]


def test_injections():
    i = en.injections()
    assert i["service-identity-reads-all"] == {"requests": 900, "leaks_service_identity": 304, "leaks_intersection": 0}
    assert i["threshold-only"]["table_cells_derived"] == 25 and i["threshold-only"]["query_pairs_succeeded"] == 627
    u = i["unclassified-default-open"]
    assert (u["sensitive_served_asset_days_default_open"], u["refused_asset_days_fail_closed"], u["mean_lag_days"]) == (50, 374, 9.3)
    assert dt.date.fromisoformat(u["first_arrival"]).strftime("%A") == "Friday"


def test_cli_writes_files(tmp_path):
    out = ch32(tmp_path, "threshold-only")
    assert (tmp_path / "entitlement-report.md").exists() and (tmp_path / "entitlement-log.csv").exists()
    assert out["entitlement"]["scoreboard"]["leaks_role_ceiling"] == 476 and out["entitlement"]["injected"]["inject"] == "threshold-only"
    assert len((tmp_path / "entitlement-log.csv").read_text().splitlines()) == 2701

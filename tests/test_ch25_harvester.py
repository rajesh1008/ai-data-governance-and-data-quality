import datetime as dt
import json

from haldenkit import gates
from haldenkit import harvester as h
from haldenkit.cli import ch25


def test_dates_fall_on_the_expected_weekdays():
    assert h.FIRST_SUBMITTED.weekday() == 0 and h.FIRST_DECIDED.weekday() == 3
    assert h.RESUBMITTED.weekday() == 0 and h.GATE_SESSION.weekday() == 3
    assert h.TRIAL_START.weekday() == 0 and h.TRIAL_END.weekday() == 4 and h.STEWARD_BACK.weekday() == 0
    assert h.FIRST_DECIDED > gates.SESSION_DAY


def test_gate_passage_reuses_the_evaluator_and_continues_the_register():
    gp = h.gate_passage()
    seqs = [e["seq"] for e in gp["entries"]]
    assert seqs == [13, 14, 15] and gp["register_entries"] == 15
    assert [e["outcome"] for e in gp["entries"]] == ["hold", "pass", "conditions"]
    assert gp["entries"][0]["rules"] == ["I-DEC"] and gp["entries"][2]["conditions"] == 1
    assert gp["chain"]["intact"] and gp["reconstructed"] == 3
    assert all(e["executive"] == gates.EXECUTIVE and e["owner"] == h.OWNER and e["preparer"] == h.PREPARER for e in gp["entries"])


def test_the_owner_may_not_prepare_her_own_pack():
    assert h.preparer_as_owner_check() == {"outcome": "refuse", "rules": ["R7"]}


def test_design_admits_building_not_publishing():
    assert h.gate_passage()["admits"] == "building"
    assert any("publishes nothing" in t for _, t in h.RULES)


def test_batch_is_deterministic_and_refuses_ineligible_tables():
    a, b = h.batch(), h.batch()
    assert a == b and len(a["tables"]) == 24 and len(a["refused"]) == 5 and a["columns"] == 347
    names = {t["table"] for t in a["tables"]}
    assert not names & {r["table"] for r in a["refused"]}


def test_restatement_check():
    assert h.restates_name("plant_code", "Plant code.")
    assert h.restates_name("type_cd", "Type code. Type of the record.")
    assert h.restates_name("value_usd", "Value US dollars.")
    assert not h.restates_name("plant_code", "Plant code. 26 values from P01 to P26, never empty. Joins to ref_plant.")


def test_every_kept_clause_has_a_source_and_unsupported_clauses_are_stripped():
    t = {x["table"]: x for x in h.batch()["tables"]}["rpt_board_inventory"]
    d = h.draft_column(t, "special_stock_ind")
    assert any(s is None for _, s in d["clauses"])
    c = h.check_draft(d)
    assert c["stripped"] == 1 and all(s is not None for _, s in c["clauses"]) and c["state"] == "queued"


def test_sensitive_columns_get_no_profile():
    t = {x["table"]: x for x in h.batch()["tables"]}["fin_manual_adjustment"]
    assert "profile" not in h.evidence_for(t, "employee_id")
    c = h.check_draft(h.draft_column(t, "employee_id"))
    assert c["state"] == "rejected by check" and c["reason"] == "restates the name"


def test_opaque_names_are_referred_not_guessed():
    t = {x["table"]: x for x in h.batch()["tables"]}["ext_P19_onhand"]
    c = h.check_draft(h.draft_column(t, "zz_dt"))
    assert c["state"] == "referred" and c["text"] == ""


def test_dictionary_meaning_of_line_is_wrong_and_rejected_by_the_steward():
    q = h.review_queue()
    lines = [i for i in q["items"] if i["column"] == "line" and i.get("decision") == "rejected by steward"]
    assert lines and all(i["why"] == "wrong meaning" for i in lines)


def test_queue_summary_counts():
    s = h.queue_summary()
    assert (s["columns"], s["drafted"], s["abstained"], s["rejected_by_check"], s["queued"]) == (347, 345, 2, 48, 297)
    assert s["column_approved"] == 236 and s["column_approved_as_drafted"] == 151 and s["column_approved_with_edits"] == 51
    assert s["column_written_by_steward"] == 34 and s["column_deferred"] == 111 and s["clauses_stripped"] == 81
    assert s["tables_approved"] == 19 and s["coverage_assets"] == "14 of 1834"


def test_coverage_counts_only_fully_approved_tables():
    s = h.queue_summary()
    assert len(s["tables_fully_described"]) == 14 < s["tables_approved"]


def test_budgets_are_never_exceeded():
    s = h.queue_summary()
    assert all(s["steward_minutes"][k] <= v for k, v in h.BUDGET.items())


def test_table_order_finishes_more_tables_than_kind_order_for_the_same_minutes():
    t, k = h.queue_summary(), h.queue_summary(order="kind")
    assert abs(t["steward_minutes_total"] - k["steward_minutes_total"]) < 10
    assert len(t["tables_fully_described"]) == 14 and len(k["tables_fully_described"]) == 2
    assert k["column_approved"] > t["column_approved"]


def test_no_draft_is_published_without_a_steward():
    for i in h.review_queue()["items"]:
        if i.get("decision") in ("approved as drafted", "approved with edits", "written by steward"):
            assert i["steward"] in h.BUDGET and i["minutes"] > 0


def test_edges_are_confirmed_only_on_code_or_trace():
    e = h.edge_summary()
    assert e["proposed"] == 57 and e["decisions"] == {"rejected": 20, "confirmed": 20, "awaiting trace": 17}
    for r in e["rows"]:
        if r["decision"] == "confirmed":
            assert "code" in r["evidence"] or "trace" in r["evidence"]
        if r["evidence"] in (["name"], ["name", "values"]):
            assert r["decision"] == "awaiting trace" and r["status"] == "inferred"
    assert e["confirmed_wrong"] == 0 and e["same_name_false"] == 36


def test_similarity_is_symmetric_and_one_for_equal_names():
    assert h.similarity("plant_code", "plant_code") == 1.0
    assert h.similarity("qty", "shortage_qty") == h.similarity("shortage_qty", "qty") < 1.0


def test_injection_restate_name():
    r = h.inject_restate_name()
    assert r["restatements_reaching_the_queue"] == 36 and r["restatements_approved"] == 20
    assert r["column_approved_without_check"] - r["column_approved_with_check"] == 34


def test_injection_publish_on_similarity():
    r = h.inject_publish_on_similarity()
    assert r["published_without_a_steward"] == 110 and r["of_which_wrong_meaning"] == 18 and r["steward_signatures_on_published"] == 0


def test_injection_name_match_edge():
    r = h.inject_name_match_edge()
    assert r["confirmed_on_name"] == 57 and r["confirmed_wrong_on_name"] == 36 and r["confirmed_wrong_with_rule"] == 0


def test_copperfield():
    c = h.copperfield()
    assert (c["lots"], c["restated_lots"], c["columns"], c["approved"], c["rejected_by_check"]) == (380, 14, 18, 18, 4)
    assert c["approvals_per_month"] == 32 and c["months_to_clear_whole_erp"] == 20 and c["minutes_used"] <= c["minutes_budget"]
    assert c["edges_confirmed"] == 4 and c["edges_awaiting"] == 2 and c["production_date_decision"] == "approved with edits"


def test_scoreboard_never_counts_inferred_edges():
    s = h.scoreboard()
    assert s["inferred_in_any_coverage_figure"] == 0 and s["inferred_store_after"] == 186 + 17
    assert s["approved_descriptions_assets"] == "14 of 1834"


def test_cli_writes_the_queue_and_the_design(tmp_path):
    out = ch25(tmp_path, "restate-name")
    assert (tmp_path / "review-queue.csv").read_text().startswith("item,kind,table")
    assert "H5" in (tmp_path / "harvester-design.md").read_text()
    assert out["harvester"]["injected"]["inject"] == "restate-name"
    json.dumps(out, default=str)

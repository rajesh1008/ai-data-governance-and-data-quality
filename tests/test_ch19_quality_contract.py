import json

from haldenkit import quality_contract as q
from haldenkit import readiness as rd
from haldenkit.cli import ch19


def test_dates_are_working_days_in_order():
    ds = [q.EMAILS_SENT, q.GAUGE_ROOM, q.TEMPLATE_SIGNED, q.SESSIONS_FROM, q.LABELLED_ON, q.OWNERS_BY, q.RERUN]
    assert ds == sorted(ds)
    assert all(d.weekday() < 5 for d in ds)
    assert q.EMAILS_SENT > rd.DESIGN_REVIEW and q.OWNERS_BY == rd.JOANNA_BY


def test_seven_dimensions_one_term_each_and_mapped():
    assert q.DIM_ORDER == ("accuracy", "completeness", "validity", "consistency", "timeliness", "uniqueness", "precision")
    assert set(q.MAPPING) == set(q.DIMENSIONS) == set(q.ODCS_DIMENSION)
    odcs = {"accuracy", "completeness", "conformity", "consistency", "coverage", "timeliness", "uniqueness"}
    assert set(q.ODCS_DIMENSION.values()) <= odcs
    assert q.ODCS_DIMENSION["validity"] == "conformity"


def test_manufacturing_names_mapped_only_by_name():
    same = [k for k, v in q.MAPPING.items() if "same name" in v[2]]
    assert sorted(same) == ["accuracy", "completeness", "precision", "timeliness"]
    assert q.UNMAPPED_NAMES == ("conformity", "congruence", "collection", "cohesion")


def test_every_tolerance_is_set_by_the_decision_or_field_owner():
    assert q.tolerance_problems() == []
    assert all(t.owner not in q.TEAM for t in q.tolerances())


def test_asked_and_deferred_split_the_fifty_five():
    a = q.asked()
    assert a["waiting_on_2027_10_20"] == 55 and a["asked"] == 29 and a["deferred_to_redesign"] == 26
    assert a["asked_by_owner"] == {"Joanna Kessler": 9, "Walt Brubaker": 8, "Marcus Odell": 6, "Javier Trevino": 5,
                                   "Owen Brandt": 1}


def test_tolerance_summary():
    s = q.tolerance_summary()
    assert s["entries"] == 35 and s["rows_covered"] == 31
    assert s["results"] == {"within": 31, "breach": 3, "not yet checked": 1}
    assert s["shared_across_uses"] == ["DQS-PL-01"]


def test_quality_column_before_and_after():
    qa = q.quality_before_after()
    assert qa["quality_before"] == {"green": 9, "amber": 55, "red": 1}
    assert qa["quality_after"] == {"green": 36, "amber": 27, "red": 2}
    assert qa["without_red_before"] == 3 and qa["without_red_after"] == 2
    assert qa["newly_red"] == [("A5", "wh_inv_snapshot_daily.last_movement_date")]
    assert qa["all_green_workflows"] == ["A3"]


def test_other_columns_unchanged_by_tolerances():
    for a, b in zip(rd.register(), q.register_after()):
        for c in rd.COLUMNS:
            if c != "quality":
                assert a["cells"][c] == b["cells"][c]


def test_status_is_still_worst_cell():
    for r in q.register_after():
        cs = set(r["cells"].values())
        assert r["status"] == ("red" if "red" in cs else "amber" if "amber" in cs else "green")


def test_confirmed_date_measures_come_from_the_dry_run_and_sample():
    t = {x.tid: x for x in q.tolerances()}
    assert t["DQS-A4-03"].measured == rd.a4_dry_run()["without_confirmed_date_pct"] == 11.0
    assert t["DQS-A4-04"].measured == 5.3
    assert t["DQS-A4-10"].within() is None


def test_a5_conversion_default():
    a = q.a5_last_movement()
    assert a["stock_lines"] == 5835 and a["defaulted_lines"] == 137
    assert a["defaulted_value_pct"] == 2.2 and a["idle_lines_missed"] == 69
    assert a["idle_value_missed_usd"] == 416364.37


def test_same_field_has_tolerance_only_where_a_decision_set_one():
    s = q.same_field_two_decisions()
    assert s["A5"]["quality"] == "green" and s["A2"]["quality"] == "amber" and s["DA"]["quality"] == "amber"


def test_issue_map_covers_four_levels_and_seven_dimensions():
    m = q.issue_map()
    assert m["by_level"] == {"table": 3, "row": 3, "value": 4, "multi": 2}
    assert set(m["by_dimension"]) == set(q.DIMENSIONS)


def test_labelled_sample_and_contract():
    r = q.contract_result()
    assert r["sample"] == 300 and r["defective"] == 71 and r["good"] == 229
    assert r["contract"] == {"tp": 68, "fp": 77, "fn": 3, "tn": 152}
    assert r["missed_by_kind"] == {"re-promised by email": 3}
    assert r["false_positives_by_reason"] == {"nightly plant": 73, "long lead": 4}


def test_each_check_catches_its_own_defect_class():
    per = q.contract_result()["per_check"]
    assert per["C1"]["defects_caught"] == {"missing date": 35} and per["C1"]["fp"] == 0
    assert per["C2"]["defects_caught"] == {"malformed email": 2}
    assert per["C5"]["defects_caught"]["placeholder date"] == 14


def test_contract_by_use_after_joannas_decision():
    u = q.contract_by_use()
    a, d = u["automatic chase (17 plants)"], u["draft for buyer review (9 plants)"]
    assert (a["lines"], a["fp"], a["fn"]) == (196, 4, 3) and a["missed_by_kind"] == {"re-promised by email": 3}
    assert (d["lines"], d["fp"], d["fn"]) == (104, 0, 7)


def test_cost_sweep_minimum_moves_with_the_cost_of_a_miss():
    c = q.cost_sweep()
    assert c["automatic chase"]["best_limit_days"] == q.PLAUSIBILITY_DAYS == 240
    assert c["draft for buyer review"]["best_limit_days"] == q.DRAFT_PLAUSIBILITY_DAYS == 330
    assert c["automatic chase"]["best_minutes_per_1000"] == 120.0


def test_labelled_cases_include_accepted_errors():
    kinds = [c["kind"] for c in q.labelled_cases()]
    assert "false negative, accepted, owner informed" in kinds
    assert kinds.count("false positive, accepted") == 2 and "true negative" in kinds


def test_inject_one_tolerance_passes_the_harm():
    r = q.inject_one_tolerance()
    assert r["passes"] and r["table_score_pct"] == 99.7 and r["idle_lines_missed"] == 69


def test_inject_unlabelled_hides_the_misses():
    r = q.inject_unlabelled()
    assert r["what_the_labels_show"]["false_negatives"] == 3 and r["flag_rate_pct"] == 48.3


def test_inject_team_sets_is_refused():
    r = q.inject_team_sets()
    assert r["refused"] == r["tolerances"] == 35 and r["quality_cells_changed"] == 0


def test_cli_writes_spec_and_contract(tmp_path):
    out = ch19(tmp_path)
    assert (tmp_path / "dqs-HAL-DQS-001.md").read_text().startswith("# HAL-DQS-001")
    y = (tmp_path / "quality-contract-HAL-QC-A4-001.yml").read_text()
    assert "apiVersion: v3.2.0" in y and "dimension: conformity" in y and "mustBeLessOrEqualTo: 2.0" in y
    sb = out["quality_contract"]["scoreboard"]
    assert sb["workflows_without_red_field"] == "2 of 6" and sb["agents_able_to_start"].startswith("2 of 5 (A1, A3;")
    json.dumps(out, default=str)
    for inj in ("one-tolerance", "unlabelled", "team-sets"):
        assert ch19(tmp_path, inj)["quality_contract"]["injected"]["inject"] == inj


def test_cheaper_misses_never_tighten_the_limit():
    rows = q.miss_cost_sensitivity()
    limits = [r["best_limit_days"] for r in rows]          # ordered by rising miss cost
    assert limits == sorted(limits, reverse=True)
    assert {r["miss_minutes"]: r["best_limit_days"] for r in rows}[8] == 330
    assert {r["miss_minutes"]: r["best_limit_days"] for r in rows}[45] == 240

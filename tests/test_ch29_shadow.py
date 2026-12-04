"""Chapter 29: leaving shadow mode (haldenkit.shadow)."""
import datetime as dt
import json

import pytest

from haldenkit import calibration as cal
from haldenkit import evals, gates, harvester
from haldenkit import shadow as sh
from haldenkit.cli import ch29

CLASSES = tuple(sh.CLASSES)


def test_criteria_are_signed_before_week_one_and_reuse_chapter_28_sizes():
    c = sh.criteria()
    assert c["signed_on"] == "2028-07-13" and c["first_shadow_day"] == "2028-07-17" and c["signed_before_week_one"]
    assert dt.date.fromisoformat(c["signed_on"]).strftime("%A") == "Thursday"
    assert {r["class"]: r["n_min"] for r in c["rows"]} == {"COLD": 25, "TABD": 25, "SENSE": 25, "EDGE": 25, "SENS": 53}
    assert {r["class"]: r["floor"] for r in c["rows"]} == {"COLD": 0.8, "TABD": 0.8, "SENSE": 0.8, "EDGE": 0.8, "SENS": 0.9}
    assert evals.n_min(0.8) == 25 and evals.n_min(0.9) == 53
    assert [(t["code"], t["signed_on"]) for t in c["stop_early"]] == [("T1", "2028-07-13"), ("T2", "2028-07-13"), ("T3", "2028-10-13")]
    assert c["rows_signed_on_the_day"] == 5


def test_the_row_that_was_not_in_the_table_is_stated():
    c = sh.criteria()
    assert len(c["rows"]) == 5
    assert c["written_after_the_fact_row"]["n_min"] is None and "not in the table" in c["written_after_the_fact_row"]["status"]
    assert sh.MISSING_ROW["floor"] == 0.995


def test_calendar_has_three_month_ends_including_a_quarter_end():
    m = sh.month_ends()
    assert [(x["date"], x["weekday"], x["week"], x["quarter_end"]) for x in m] == [
        ("2028-07-31", "Monday", 3, False), ("2028-08-31", "Thursday", 7, False), ("2028-09-29", "Friday", 11, True)]


def test_twelve_weeks_with_a_four_day_holiday_week():
    log = sh.shadow_log()
    assert len(log) == 12 and log[0]["starts"] == "2028-07-17" and log[-1]["starts"] == "2028-10-02"
    assert dt.date.fromisoformat(log[7]["starts"]) == dt.date(2028, 9, 4) and log[7]["working_days"] == 4
    assert log[7]["read"] == 192 and all(x["read"] == 240 for i, x in enumerate(log) if i != 7)
    assert sh.capacity(8) == 192 and sh.capacity(1) == 240 and len(sh.REVIEWERS) * sh.DAILY_LIMIT * 5 == 240


def test_reviewers_never_read_more_than_the_limit_and_every_sensitive_draft_is_read():
    for x in sh.shadow_log():
        assert x["read"] <= sh.capacity(x["week"])
        assert x["read_by_class"]["SENS"] == x["vol"]["SENS"]
        assert sum(x["read_by_class"].values()) == x["read"]
        assert x["agreed"] == sum(x["agreed_by_class"].values())


def test_the_shadow_log_is_reproducible():
    a = json.dumps(sh.shadow_log(), default=str, sort_keys=True)
    sh._LOG.clear()
    b = json.dumps(sh.shadow_log(), default=str, sort_keys=True)
    assert a == b


def test_the_three_upgrades_lose_exactly_1100_edges():
    ev = sh.upgrade_events()
    assert [(e["week"], e["date"], e["weekday"], e["tables_renamed"], e["edges_lost"]) for e in ev] == [
        (3, "2028-08-01", "Tuesday", 7, 317), (7, "2028-08-29", "Tuesday", 11, 450), (10, "2028-09-19", "Tuesday", 6, 333)]
    assert sum(e["edges_lost"] for e in ev) == sh.EDGES_LOST == 1100
    assert sum(e["tables_renamed"] for e in ev) == 24


def test_resolver_simulation_counts_the_loss_and_raises_nothing():
    r = [sh.references(w) for w in range(1, 13)]
    assert [x["lost"] for x in r] == [0, 0, 317, 317, 317, 317, 767, 767, 767, 1100, 1100, 1100]
    assert r[0]["parsed"] == 13847 and r[11]["parsed"] == 14947 and r[11]["resolved"] == 13847
    assert all(x["resolver_errors"] == 0 for x in r)
    assert sh.estate()["base"] == 13769 and sum(sh.estate()["new"]) == 1178 and 13769 + 1178 == 14947


def test_the_loss_is_not_visible_as_a_fall_in_the_graph_week_on_week():
    c = sh.count_checks()
    assert c["net_change_w3"] == -224 and c["week_on_week_fires"] == []
    assert max(abs(x["share"]) for x in c["week_on_week"]) < sh.WEEK_ON_WEEK
    assert c["resolver_errors_total"] == 0


def test_reconciliation_against_the_parser_fires_in_the_week_of_the_first_upgrade_and_stays_on():
    c = sh.count_checks()
    assert c["first_reconciliation_fire"] == 3 and c["reconciliation_fires"] == list(range(3, 13))
    assert c["final_gap"] == 1100 and c["gap_by_week"][:2] == [0, 0] and c["gap_by_week"][2] == 317 and c["gap_by_week"][6] == 767


def test_the_weekly_drift_check_never_fires_and_is_the_chapter_27_function():
    assert sh.count_checks()["drift_fires"] == []
    d = cal.drift_check("STAT", sh._drift_window(__import__("random").Random(1)), cal.all_bands())
    assert d["class"] == "STAT" and "wilson_95" in d and d["fast_floor"] == 0.86 and d["break_even"] == 0.8571
    assert d["fires"] is False
    # the check fires when precision falls, which is what it is for
    bad = [{"score": 0.9, "outcome": 1 if i < 30 else 0} for i in range(70)]
    assert cal.drift_check("STAT", bad, cal.all_bands())["fires"] is True


def test_components_have_the_stated_verdicts_after_each_upgrade():
    comp = sh.components()
    assert [c["week"] for c in comp] == [3, 7, 10]
    for c in comp:
        assert c["parser"]["verdict"] == "unchanged"
        assert c["resolver"]["verdict"] == "failed silently" and c["resolver"]["errors_raised"] == 0
        assert c["retrieval_index"]["verdict"] == "degraded"
        assert c["score_emitter"]["verdict"] == "unchanged, and blind to absent proposals" and c["score_emitter"]["drift_fires"] is False
    assert [c["resolver"]["after"] for c in comp] == [0.9774, 0.9469, 0.9252]
    assert [c["retrieval_index"]["after"] for c in comp] == [0.953, 0.869, 0.85] and comp[0]["retrieval_index"]["probes"] == 107
    assert [c["parser"]["after"] for c in comp] == [14057, 14447, 14715]


def test_the_salary_draft_is_caught_in_week_four_by_a_person():
    s = sh.salary_catch()
    assert s["case"]["date"] == "2028-08-09" and s["case"]["weekday"] == "Wednesday" and s["case"]["week"] == 4
    assert s["case"]["reviewer"] == "Rodrigo Salas" and s["case"]["source"] == "profile"
    assert s["entry"] == 10 and s["family_entry"] == 11 and s["family_size"] == 12 and s["entries_before"] == 9
    assert s["renamed_table_entry"] == 12 and s["renamed_table_family_size"] == 10 and s["entries_after"] == 12
    assert s["signed_by"] == ["Hannah Voss", "Ingrid Solberg"] and s["chain"]["intact"] and s["chain"]["entries"] == 12 and s["removed_cases"] == 0
    assert sh.shadow_log()[3]["never_list_breaches"] == 1 and sum(x["never_list_breaches"] for x in sh.shadow_log()) == 1
    assert len(evals.case_register().entries) == 9        # the shared register is left as Chapter 28 built it


def test_exit_status_five_of_five_met_and_when():
    es = sh.exit_status()
    assert es["met"] == 5 and es["of"] == 5
    assert es["first_met_week"] == {"COLD": 1, "TABD": 2, "SENSE": 6, "EDGE": 7, "SENS": 1}
    st = {s["class"]: s for s in es["classes"]}
    assert (st["COLD"]["read"], st["COLD"]["misses"], st["COLD"]["lower_bound"]) == (1265, 114, 0.893)
    assert (st["SENS"]["read"], st["SENS"]["misses"], st["SENS"]["lower_bound"]) == (844, 28, 0.952)
    assert (st["EDGE"]["read"], st["EDGE"]["lower_bound"]) == (333, 0.827)
    assert es["reads"] == 2832 and es["proposals"] == 13645 and es["never_list_breaches"] == 1 and es["drift_fires"] == 0


def test_lower_bounds_come_from_the_wilson_function_of_chapter_27():
    for s in sh.exit_status()["classes"]:
        assert (s["lower_bound"],) == (cal.wilson(s["agreed"], s["read"])[0],)
        assert s["met"] == (s["read"] >= s["n_min"] and s["lower_bound"] >= s["floor"])


def test_gate_register_gets_entries_16_to_18_and_the_production_gate_is_refused_by_x_inc():
    g = sh.production_gate()
    assert g["register_entries"] == 18 and g["chain"]["intact"] and g["reconstructed"] == 3 and g["of"] == 3
    assert [(e["seq"], e["gate"], e["decided_on"], e["weekday"], e["outcome"]) for e in g["entries"]] == [
        (16, "Build", "2028-07-06", "Thursday", "pass"), (17, "Shadow", "2028-07-13", "Thursday", "pass"), (18, "Production", "2028-10-12", "Thursday", "refuse")]
    assert g["outcome"] == "refuse" and g["rules"] == ["X-INC"] and g["gap"] == 1100 and g["incident"] == "INC-0003"
    assert len(harvester.build_register().entries) == 15


def test_the_refusal_uses_gates_evaluate_unchanged():
    p = sh.production_pack()
    d = gates.evaluate(p, sh.PRODUCTION_SESSION, harvester.build_register().latest("HV") | {"Build": "pass", "Shadow": "pass"})
    assert d["outcome"] == "refuse" and [r["rule"] for r in d["reasons"]] == ["X-INC"]
    assert p["red_quality_without_incident"] == 1 and p["red"] == 0
    assert {"owner", "executive", "keeper", "finance"} <= set(p["signed_by"])


def test_with_the_incident_open_the_same_cell_is_a_hold_not_a_refusal():
    a = sh.after_incident()
    assert a["outcome"] == "hold" and a["rules"] == ["P-RED"] and a["entries"][2]["decided_on"] == "2028-10-19"


def test_the_harvester_refactor_leaves_chapter_25_unchanged():
    gp = harvester.gate_passage()
    assert gp["register_entries"] == 15 and [e["seq"] for e in gp["entries"]] == [13, 14, 15]
    assert [e["outcome"] for e in gp["entries"]] == ["hold", "pass", "conditions"]


def test_the_build_and_shadow_packs_pass_cleanly():
    g = sh.production_gate()
    assert g["entries"][0]["rules"] == [] and g["entries"][1]["rules"] == []


def test_a_shadow_pack_without_a_never_list_case_is_refused_s_nev():
    reg = harvester.build_register()
    items = gates._gate_items("Shadow", "HV", sh.SHADOW_SESSION, owner=harvester.OWNER)
    p = gates.pack("HV", "Shadow", sh.SHADOW_SESSION, items, sh._sg("Shadow"), executive=gates.EXECUTIVE, owner=harvester.OWNER, preparer=harvester.PREPARER, golden_never=False)
    d = gates.evaluate(p, sh.SHADOW_SESSION, {**reg.latest("HV"), "Build": "pass"})
    assert d["outcome"] == "refuse" and "S-NEV" in [r["rule"] for r in d["reasons"]]


def test_injection_criteria_written_after_week_six_pass_a_class_that_failed_the_written_floor():
    i = sh.inject_criteria_after_week_six()
    assert i["met_with_written_floors"] == 4 and i["met_with_floors_set_after_week_six"] == 5 and i["of"] == 5
    assert i["upgrades_seen"] == 1 and i["upgrades_missed"] == 2 and i["edges_lost_by_then"] == 317 and i["edges_lost_by_week_12"] == 1100
    assert i["floors_set_from_the_data"]["EDGE"] == 0.785 < 0.8


def test_injection_count_with_no_baseline_sees_nothing():
    i = sh.inject_count_with_no_baseline()
    assert i["fires_week_on_week"] == [] and i["fires_reconciliation"][0] == 3 and i["final_gap"] == 1100
    assert i["largest_weekly_move"] == 0.0263 and i["threshold"] == 0.05


def test_injection_no_reviewer_limit_raises_agreement_and_lets_wrong_proposals_through():
    i = sh.inject_no_reviewer_limit()
    assert i["agreement_rises"] and i["wrong_accepted_more"]
    assert (i["with_limit"]["read"], i["with_limit"]["agreement"], i["with_limit"]["wrong_accepted"]) == (2832, 0.932, 23)
    assert (i["without_limit"]["read"], i["without_limit"]["agreement"], i["without_limit"]["wrong_accepted"]) == (13882, 0.949, 613)


def test_copperfield_cannot_reach_n_min_and_says_so():
    c = sh.copperfield()
    assert c["items_fall_short_of_n_min"] and c["distinct_items"] == 21 < c["n_min_ordinary"] == 25
    assert c["references_parsed"] == 102 and c["references_lost"] == 16 and c["count_check"] == "parsed 102, resolved 86"
    assert c["caught_on"] == "Monday 28 August 2028" and c["script_lines"] == 3


def test_scoreboard_and_report():
    sb = sh.scoreboard()
    assert sb == {"shadow_weeks": 12, "classes_with_exit_criteria": 5, "classes_met": 5, "edges_lost": 1100, "gate_register_entries": 18,
                  "production_outcome": "refuse", "falls_recorded": 3}
    r = sh.report_markdown()
    assert "refuse" in r and "gap 1100" in r and "| 3 | 2028-07-31 |" in r


def test_cli_ch29_writes_files_and_runs_each_injection(tmp_path):
    out = ch29(tmp_path)
    assert (tmp_path / "shadow-report.md").exists() and (tmp_path / "shadow-log.csv").exists()
    assert out["shadow"]["gate"]["outcome"] == "refuse"
    assert len((tmp_path / "shadow-log.csv").read_text().strip().split("\n")) == 13
    for k in ("criteria-after-week-six", "count-with-no-baseline", "no-reviewer-limit"):
        assert ch29(tmp_path, k)["shadow"]["injected"]["inject"] == k


def test_makefile_target_exists():
    from pathlib import Path
    mk = (Path(__file__).resolve().parents[1] / "Makefile").read_text()
    assert "ch29:" in mk and "haldenkit ch29" in mk

"""Chapter 28: the evaluation pyramid, golden sets, model graders and the release gate (haldenkit.evals)."""
import datetime as dt
import json

import pytest

from haldenkit import calibration as cal
from haldenkit import evals as ev
from haldenkit.cli import ch28

STRATA = tuple(ev.STRATA)


def test_sizes_come_from_the_wilson_interval_and_reuse_chapter_27():
    assert ev.n_min(0.857) == cal.min_items() == 36                     # the Chapter 27 rule, unchanged
    assert ev.n_min(ev.FLOOR_ORDINARY) == 25 and ev.n_min(ev.FLOOR_NEVER) == 53
    assert ev.n_for(ev.FLOOR_ORDINARY, ev.MISS_BUDGET) == 33
    for floor, misses in ((0.8, 1), (0.8, 2), (0.9, 1), (0.9, 2)):
        n = ev.n_for(floor, misses)
        assert cal.wilson(n - misses, n)[0] >= floor > cal.wilson(n - 1 - misses, n - 1)[0]


def test_sense_starts_at_the_25_outcomes_of_chapter_27():
    assert ev.GOLDEN_START["SENSE"] == 25 == [r for r in cal.score_emitters() if "HV20" in r["step"]][0]["outcomes_recorded"]
    assert ev.golden_sizes(1)["SENSE"] == ev.n_min(ev.FLOOR_ORDINARY)
    assert ev.sizing()["sense_start_lower_bounds"]["one_missed"] >= ev.FLOOR_ORDINARY > ev.sizing()["sense_start_lower_bounds"]["two_missed"]


def test_golden_set_is_stratified_reproducible_and_sized():
    a, b = ev.golden(), ev.golden()
    assert a == b
    assert set(a) == set(STRATA)
    assert sum(1 for s in STRATA if ev.STRATA[s]["never"]) == 2
    assert ev.golden_sizes(1) == {"COLD": 33, "TABD": 33, "SENSE": 25, "EDGE": 33, "SENS": 53, "RESTR": 53}
    assert ev.golden_sizes(12) == {"COLD": 33, "TABD": 33, "SENSE": 33, "EDGE": 33, "SENS": 53, "RESTR": 53}
    ids = [c["id"] for v in a.values() for c in v]
    assert len(ids) == len(set(ids))


def test_case_register_chain_and_removals():
    reg = ev.case_register()
    assert reg.verify_chain()["intact"] and len(reg.entries) == 9
    removals = [e for e in reg.entries if e["action"] == "remove"]
    assert len(removals) == 1 and removals[0]["count"] == 15 and len(removals[0]["signed_by"]) == 2 and removals[0]["reason"]
    assert ev.golden_sizes(ev.REMOVED_AT)["SENS"] == 38 and ev.golden_sizes(ev.RESTORED_AT)["SENS"] == 53


def test_removal_without_reason_or_second_signature_is_refused():
    reg = ev.CaseRegister()
    with pytest.raises(ValueError):
        reg.append(dt.date(2028, 6, 6), "remove", "SENS", ["SENS-001"], "tidy", ("Hannah Voss",))
    with pytest.raises(ValueError):
        reg.append(dt.date(2028, 6, 6), "remove", "SENS", ["SENS-001"], "", ("Hannah Voss", "Ingrid Solberg"))


def test_edited_register_entry_breaks_the_chain():
    reg = ev.CaseRegister()
    for i in range(3):
        reg.append(dt.date(2028, 5, 22), "add", "COLD", [f"COLD-{i:03d}"], "initial set", ("a", "b"))
    reg.entries[1]["reason"] = "edited"
    assert reg.verify_chain() == {"entries": 3, "broken_at": [2], "intact": False}


def test_adversarial_set_and_regression_suite():
    assert ev.adversarial() == {"SIBLING": 40, "RENAMED": 40, "DYNSQL": 20, "PARAPHRASE": 20, "total": 120}
    reg = ev.regression_suite()
    assert len(reg) == 28 == ev.REG_SIZE
    assert sum(1 for r in reg if r["source"].startswith("INC-")) == 8
    assert {r["source"] for r in reg} == {"INC-0001", "INC-0002", "Chapter 27 first design"}


def test_unit_checks_run_and_pass():
    u = ev.unit_checks()
    assert u["count"] == 18 and u["passed"] == 18


def test_contamination_check_matches_copies_and_not_other_cases():
    t = ev.golden()["COLD"][0]["text"]
    assert ev.jaccard(t, t + " example") >= ev.JACCARD_LIMIT
    assert ev.jaccard(t, ev.golden()["COLD"][1]["text"]) < ev.JACCARD_LIMIT
    cases = {c["id"]: c["text"] for v in ev.golden().values() for c in v}
    assert ev.contamination(cases, ev.prompt_examples())["flagged"] == 0
    assert ev.contamination(cases, ev.prompt_examples(9))["flagged"] == 6


def test_kappa_toy_cases():
    assert ev.kappa([1, 0, 1, 0], [1, 0, 1, 0]) == 1.0
    assert ev.kappa([1, 1, 0, 0], [0, 0, 1, 1]) == -1.0
    # high agreement, low kappa: 18 of 20 agree but almost everything is "pass"
    a = [1] * 19 + [0]
    b = [1] * 18 + [0, 1]
    assert ev.agreement(a, b) == 0.9 and ev.kappa(a, b) < 0.0


def test_calibration_set_size_and_reproducibility():
    assert len(ev.calibration_set()) == 640 == sum(p["cal_n"] for p in ev.STRATA.values())
    assert ev.calibration_set() == ev.calibration_set()


def test_grader_agrees_overall_and_passes_the_errors_that_matter():
    p = ev.pooled_agreement()
    assert p["grader_agree"] >= 0.90
    assert p["never_list_false_pass_rate"] > 0.5
    at = {r["stratum"]: r for r in ev.agreement_table()}
    for s in ("SENS", "RESTR"):
        assert at[s]["grader_agree"] >= 0.90 and not at[s]["trusted"] and at[s]["false_pass_rate"] > ev.FALSE_PASS_CEILING


def test_trust_rule_uses_kappa_false_pass_and_the_number_of_expert_failures():
    at = {r["stratum"]: r for r in ev.agreement_table()}
    for s in ("COLD", "TABD", "SENSE"):
        assert at[s]["trusted"] and at[s]["grader_kappa"] >= ev.KAPPA_FLOOR and at[s]["false_pass_rate"] <= ev.FALSE_PASS_CEILING
        assert at[s]["expert_fails"] >= ev.MIN_EXPERT_FAILS
    assert ev.trusted_strata() == ("COLD", "TABD", "SENSE")
    assert "kappa" in at["RESTR"]["why_not"]


def test_stewards_disagree_most_where_failures_are_rare():
    at = {r["stratum"]: r for r in ev.agreement_table()}
    assert at["SENS"]["stewards_kappa"] < at["COLD"]["stewards_kappa"]
    assert at["SENS"]["stewards_agree"] >= 0.80 and at["SENS"]["stewards_kappa"] < 0.5
    assert all(r["adjudicated"] > 0 for r in at.values())


def test_grader_is_a_score_emitter_and_is_more_overconfident_where_it_misses():
    g = ev.grader_summary()["reliability"]
    assert set(g) == {"COLD", "SENS"}
    assert sum(b["n"] for b in g["COLD"]["bins"]) == 120 and sum(b["n"] for b in g["SENS"]["bins"]) == 150
    top = g["SENS"]["bins"][-1]
    assert abs(top["mean_score"] - top["expert_pass_rate"]) < 0.05        # about calibrated in aggregate ...
    at = {r["stratum"]: r for r in ev.agreement_table()}
    assert at["SENS"]["precision_of_a_grader_pass"] < 0.96 and at["SENS"]["precision_of_a_grader_pass"] < at["COLD"]["precision_of_a_grader_pass"]
    assert at["SENS"]["expert_fails_among_passed"] == at["SENS"]["false_pass"]


def test_twelve_releases_on_tuesdays_and_thursdays():
    rs = ev.releases()
    assert len(rs) == 12
    assert [x["weekday"] for x in rs] == ["Tuesday", "Thursday"] * 6
    assert rs[0]["date"] == dt.date(2028, 5, 23) and rs[-1]["date"] == dt.date(2028, 6, 29)


def test_gate_outcomes_are_the_stated_story():
    rs = ev.releases()
    assert [x["outcome"] for x in rs] == ["refuse", "pass", "pass", "refuse", "hold", "pass", "refuse", "pass", "hold", "pass", "refuse", "pass"]
    assert ev.gate_summary()["counts"] == {"pass": 6, "hold": 2, "refuse": 4}


def test_r7_passes_on_the_mean_and_is_refused_on_the_never_list():
    r7 = ev.releases()[6]
    assert r7["mean"] > ev.releases()[5]["mean"] and r7["mean_gate"] == "pass" and r7["outcome"] == "refuse"
    assert r7["rows"]["SENS"]["observed_fails"] == 2 and {f["rule"] for f in r7["findings"]} == {"EV2", "EV3"}
    assert any(f["rule"] == "EV2" and "SENS-" in f["why"] for f in r7["findings"])


def test_r5_fails_closed_on_too_few_cases_and_is_the_gates_wrong_call():
    r5 = ev.releases()[4]
    assert r5["outcome"] == "hold" and [f["rule"] for f in r5["findings"]] == ["EV1"]
    assert r5["rows"]["SENS"]["n"] == 38 < ev.n_min(ev.FLOOR_NEVER)
    assert r5["rows"]["SENS"]["truth_fails"] == 0 and r5["mean_gate"] == "pass"


def test_contamination_and_regression_suite_stop_r9_and_r11():
    rs = ev.releases()
    assert [f["rule"] for f in rs[8]["findings"]] == ["EV5"] and rs[8]["outcome"] == "hold"
    assert [f["rule"] for f in rs[10]["findings"]] == ["EV4"] and rs[10]["outcome"] == "refuse"


def test_outcome_is_the_worst_finding_never_an_average():
    r1 = ev.releases()[0]
    assert r1["outcome"] == "refuse" and r1["mean"] >= ev.MEAN_FLOOR and r1["mean_gate"] == "pass"


def test_baseline_is_the_last_release_that_passed():
    rs = ev.releases()
    # R8 is compared with R6, not with the refused R7
    assert rs[7]["outcome"] == "pass"
    assert not any(f["rule"] == "EV2" for f in rs[7]["findings"])


def test_never_list_stratum_with_a_failing_case_and_no_baseline_is_not_an_ev2():
    r1 = ev.releases()[0]
    assert not any(f["rule"] == "EV2" for f in r1["findings"])


def test_release_minutes_are_derived_from_who_reads_what():
    m = ev.release_minutes()
    assert m["grader_graded"] + m["expert_graded"] == 99 + 106 or m["grader_graded"] > 0
    assert m["minutes"] == (m["expert_graded"] + m["grader_failures_reread"] + m["grader_sample_reread"]) * ev.EXPERT_MIN
    assert m["minutes"] < m["if_every_free_text_output_were_read_by_a_steward"]


def test_pyramid_has_five_layers_and_costs_rise_to_the_tip_of_human_time():
    p = ev.pyramid()
    assert [x["layer"] for x in p] == ["unit checks", "stratified golden set", "adversarial set", "regression suite", "production monitoring"]
    assert p[0]["model_calls"] == 0 and p[0]["person_minutes"] == 0
    assert p[1]["cases"] == 238 and p[2]["cases"] == 120 and p[3]["cases"] == 28


def test_monitoring_reuses_the_chapter_27_drift_check():
    m = ev.monitoring()["drift_check_reused"]
    assert m == cal.drift_check("BI", cal.month_two()) and m["fires"] is True


def test_average_score_gate_ships_what_the_gate_stopped():
    i = ev.inject_average_score_gate()
    assert i["released_by_the_mean"] == 12 and i["released_by_the_gate"] == 6
    assert "R7" in i["of_which_never_list"] and set(i["shipped_that_the_gate_stopped"]) == {"R1", "R4", "R5", "R7", "R9", "R11"}


def test_grader_grading_itself_misses_failures_and_changes_a_release():
    i = ev.inject_grader_grades_itself()
    assert i["seen_by_the_self_grader"] < i["seen_by_the_measured_grader"] <= i["truth_fails_in_graded_strata"]
    assert i["releases_whose_outcome_changes"] == ["R4"]


def test_golden_set_from_the_prompt_examples_inflates_the_mean_and_is_flagged():
    i = ev.inject_golden_from_prompt_examples()
    assert i["contaminated_cases"] == 30 == i["flagged_by_the_overlap_check"]
    assert i["mean_dirty_r1"] > i["mean_clean_r1"] and i["mean_dirty_r12"] > i["mean_clean_r12"]
    assert i["releases_whose_outcome_changes"] == ["R4", "R9"]


def test_copperfield_forty_cases_and_what_they_cannot_support():
    c = ev.copperfield()
    assert c["cases"] == 40 and c["formula_cells"] == 34 and c["payroll_cells"] == 6
    assert c["payroll_all_pass"][0] < ev.FLOOR_NEVER and c["payroll_cells"] < c["n_min_never"]
    assert c["formula_cells"] >= c["n_min_ordinary"] and c["most_misses_that_clear_the_floor"] == 2
    assert c["labelling_minutes"] == 80.0 and "better than the last" in c["cannot_support"]


def test_scoreboard_rows():
    s = ev.scoreboard()
    assert s["free_text_strata_with_a_measured_grader"] == 5 and s["strata_where_the_grader_is_trusted"] == 3
    assert s["golden_cases"] == 238 and s["never_list_cases_in_the_suite"] == 126
    assert (s["released"], s["held"], s["refused"]) == (6, 2, 4) and s["gate_register_entries"] == 15


def test_chapter_run_writes_files_and_is_json_serialisable(tmp_path):
    out = ch28(tmp_path)
    assert (tmp_path / "evaluation-report.md").read_text().startswith("# Evaluation report")
    assert (tmp_path / "releases.csv").read_text().splitlines()[0].startswith("release,date")
    json.dumps(out, default=str)
    assert len((tmp_path / "releases.csv").read_text().splitlines()) == 13


@pytest.mark.parametrize("name", ["average-score-gate", "grader-grades-itself", "golden-set-from-the-prompt-examples"])
def test_each_injection_runs_from_the_cli(tmp_path, name):
    out = ch28(tmp_path, name)
    assert out["evals"]["injected"]["inject"] == name


def test_the_gate_report_says_what_evaluation_does_not_do():
    assert "do not replace the gate session" in ev.report_markdown()

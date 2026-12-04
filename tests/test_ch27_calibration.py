"""Chapter 27: calibration, routing bands, selective abstention, the fail-closed rule (haldenkit.calibration)."""
import datetime as dt

import pytest

from haldenkit import calibration as cal
from haldenkit.cli import ch27

CLASSES = ("DSQL", "STAT", "BI")


def test_items_reproduce_and_sizes_are_stated():
    a, b = cal.items(), cal.items()
    assert a == b
    assert len(a) == 1200
    assert {c: len(cal.items(c)) for c in CLASSES} == {"DSQL": 480, "STAT": 420, "BI": 300}
    ids = [i["id"] for i in a]
    assert len(ids) == len(set(ids))
    assert all(0.30 <= i["score"] <= 0.99 and i["outcome"] in (0, 1) for i in a)


def test_dynamic_sql_class_is_the_chapter_13_procedures_at_seven_and_a_half_instances():
    assert cal.SUBCLASS_SIZES == {"CONFIG": 300, "PARAM": 180}
    assert 40 * 7.5 == cal.SUBCLASS_SIZES["CONFIG"] and 24 * 7.5 == cal.SUBCLASS_SIZES["PARAM"]
    assert sum(1 for i in cal.items("DSQL") if i["sub"] == "CONFIG") == 300


@pytest.mark.parametrize("c", [None, *CLASSES])
def test_reliability_bins_sum_to_the_item_count(c):
    assert sum(b["n"] for b in cal.curve(c)) == len(cal.items(c))


def test_ece_is_computed_and_reproducible():
    its = cal.items("BI")
    direct = cal.expected_calibration_error([i["score"] for i in its], [i["outcome"] for i in its])
    assert cal.ece("BI") == round(direct, 4) == cal.ece("BI")
    assert 0 < cal.ece("BI") < cal.ece("DSQL")


def test_ece_on_perfectly_calibrated_toy_data_is_zero():
    assert cal.expected_calibration_error([0.5, 0.5, 1.0, 1.0], [1, 0, 1, 1]) == 0.0
    with pytest.raises(ValueError):
        cal.reliability([0.5], [1, 0])


def test_overstatement_above_085_appears_for_dynamic_sql_only():
    o = {c: cal.overstatement(c) for c in CLASSES}
    assert o["DSQL"]["overstated"] and o["DSQL"]["mean_score"] > o["DSQL"]["wilson_95"][1]
    assert not o["STAT"]["overstated"] and not o["BI"]["overstated"]
    assert o["DSQL"]["observed"] < 0.65


def test_pooling_the_classes_hides_where_the_overstatement_is():
    assert cal.overstatement(None)["overstated"]
    assert cal.overstatement(None)["observed"] > cal.overstatement("DSQL")["observed"] > 0


def test_overstatement_below_085_is_not_there_for_dynamic_sql():
    below = [i for i in cal.items("DSQL") if i["score"] < 0.85]
    mean = sum(i["score"] for i in below) / len(below)
    obs = sum(i["outcome"] for i in below) / len(below)
    assert abs(mean - obs) < 0.05


def test_the_configuration_table_cases_carry_the_overstatement():
    s = cal.subclass_overstatement()
    assert s["CONFIG"]["observed"] < s["PARAM"]["observed"]
    assert s["CONFIG"]["wilson_95"][1] < s["CONFIG"]["mean_score"]


def test_break_even_precisions_follow_from_the_stated_costs():
    assert cal.breakeven_precision() == round((30.0 - 3.0) / ((30.0 - 3.0) + (5.0 - 0.5)), 4) == 0.8571
    assert cal.review_precision() == 0.5
    assert cal.min_items_perfect() == 24 and cal.min_items() == 36
    assert cal.wilson(cal.min_items() - 1, cal.min_items())[0] >= cal.breakeven_precision()
    assert cal.wilson(cal.min_items() - 2, cal.min_items() - 1)[0] < cal.breakeven_precision()


def test_band_cut_offs_are_derived_from_the_curve():
    b = cal.all_bands()
    assert b["DSQL"]["fast"] is None
    assert b["STAT"]["fast"]["floor"] == 0.86 and b["BI"]["fast"]["floor"] == 0.8
    for c in ("STAT", "BI"):
        f = b[c]["fast"]
        assert f["wilson_95"][0] >= cal.breakeven_precision() and f["n"] >= cal.min_items()
        below = [i for i in cal.items(c) if i["score"] < f["floor"] - 0.005 and i["score"] >= f["floor"] - 0.01]
        assert below  # the next step down was tried and failed the rule
    assert b["DSQL"]["review_floor"] == 0.5 and b["STAT"]["review_floor"] == 0.6


def test_bands_partition_every_class():
    for c, b in cal.all_bands().items():
        assert b["in_fast"] + b["in_review"] + b["abstain"] == b["items"]
        assert sum(1 for i in cal.items(c) if cal.band_of(i["score"], c) == "abstain") == b["abstain"]


def test_a_class_with_no_fast_floor_never_reaches_the_fast_band():
    assert all(cal.band_of(i["score"], "DSQL") != "fast" for i in cal.items("DSQL"))
    assert cal.band_of(0.99, "DSQL") == "review"


def test_wrong_edges_in_the_fast_band_are_few_and_counted():
    b = cal.all_bands()
    assert b["STAT"]["wrong_in_fast"] == 4 and b["BI"]["wrong_in_fast"] == 14


def test_abstention_trade_off_is_monotone_in_coverage():
    for c in CLASSES:
        pts = [cal.coverage_at(t, c) for t in (0.3, 0.5, 0.7, 0.85, 0.95)]
        assert pts == sorted(pts, reverse=True)
    for c in ("STAT", "BI"):
        rc = cal.risk_coverage(c)
        assert rc[0]["coverage"] == 1.0 and rc[-1]["risk"] < rc[0]["risk"]
        assert [r["coverage"] for r in rc] == sorted((r["coverage"] for r in rc), reverse=True)


def test_for_dynamic_sql_the_score_does_not_buy_risk():
    rc = cal.risk_coverage("DSQL")
    assert rc[-1]["risk"] >= rc[0]["risk"] - 0.05


def test_declining_the_configuration_cases_by_class_cuts_the_risk():
    a = cal.abstain_by_class()
    assert a["declined"] == 300 and a["answered"] == 180
    assert a["risk_after"] < a["risk_before"] and a["top_band_risk_after"] < a["top_band_risk_before"]
    assert a["share_of_all_proposals_declined"] == 0.25


@pytest.mark.parametrize("score,cls,age,why", [(None, "BI", 0, "missing"), (float("nan"), "BI", 0, "missing"),
                                               (1.2, "BI", 0, "out of range"), (-0.1, "BI", 0, "out of range"),
                                               (87, "BI", 0, "out of range"), ("0.9", "BI", 0, "out of range"),
                                               (0.95, "BI", 40, "stale calibration"), (0.95, "ETLB", 0, "unmeasured class")])
def test_unreadable_scores_route_to_review_never_fast(score, cls, age, why):
    assert cal.route_item(score, cls, age_days=age) == ("review", why)


def test_a_readable_score_is_routed_by_its_band():
    assert cal.route_item(0.95, "BI") == ("fast", "ok")
    assert cal.route_item(0.95, "DSQL") == ("review", "ok")
    assert cal.route_item(0.3, "STAT") == ("abstain", "ok")
    assert cal.route_item(0.95, "BI", age_days=cal.MAX_AGE_DAYS) == ("fast", "ok")


def test_fail_closed_on_the_whole_defect_feed():
    s = cal.fail_closed_summary()
    assert s["rows"] == 120 and not s["any_fast"]
    assert {k: v["n"] for k, v in s["by_defect"].items()} == {"missing": 30, "out of range": 20, "stale calibration": 30, "unmeasured class": 40}
    assert all(v["review"] == v["n"] and v["reason_matches"] == v["n"] for v in s["by_defect"].values())


def test_no_inferred_edge_is_counted_or_published_by_a_band():
    assert all(i["status"] == "inferred" for i in cal.items())
    sb = cal.scoreboard()
    assert sb["inferred_edges_counted"] == 0 and sb["edges_published_by_a_band"] == 0
    assert set(cal.route_item(0.9, "BI")) <= {"fast", "review", "abstain", "ok"}


def test_drift_check_fires_on_a_shifted_month_and_not_on_the_measured_one():
    d = cal.drift_check("BI", cal.month_two())
    assert d["fires"] and d["wilson_95"][1] < d["break_even"]
    assert not cal.drift_check("BI", cal.items("BI"))["fires"]
    assert not cal.drift_check("DSQL", cal.month_two())["fires"]


def test_copperfield_has_too_few_items_for_any_cut_off():
    c = cal.copperfield()
    assert c["items"] == 31 < c["n_min"] == 36
    assert not c["cut_off_possible"] and c["cut_off_found"] is None
    assert c["routes"] == {"review": 31} and c["review_minutes"] == 155.0
    assert c["wilson_95"][0] < c["break_even"] < c["wilson_95"][1]


def test_only_the_edge_proposer_has_enough_outcomes_for_bands():
    rows = {r["step"]: r for r in cal.score_emitters()}
    assert [r["bands_may_be_set"] for r in rows.values()] == [True, False, False, False]
    assert rows["data assistant's answer choice"]["scores_emitted"] is False


def test_dates_are_the_weekdays_the_text_says():
    assert cal.MEASURED_ON.strftime("%a") == "Tue" and cal.WITHDRAWN_ON.strftime("%a") == "Thu"
    assert cal.WITHDRAWN_ON > cal.MEASURED_ON and isinstance(cal.MEASURED_ON, dt.date)


def test_scoreboard_fall_is_derived_not_typed():
    sb = cal.scoreboard()["inferred_edges_eligible_for_the_fast_band"]
    assert sb["first_design"] == sum(1 for i in cal.items() if i["score"] >= 0.85) == 437
    assert sb["after_calibration"] == sum(b["in_fast"] for b in cal.all_bands().values()) == 246
    assert sb["after_calibration"] < sb["first_design"]


def test_injection_trust_the_score_puts_wrong_edges_in_front_of_a_batch_click():
    x = cal.inject_trust_the_score()
    assert x["DSQL"]["pre_ticked"] == 208 and x["DSQL"]["wrong"] == 86
    assert x["total"]["wrong"] == 105 > x["total"]["calibrated_wrong"] == 18
    assert x["DSQL"]["calibrated_pre_ticked"] == 0


def test_injection_one_curve_for_all_classes_costs_the_classes_that_earned_a_band():
    x = cal.inject_one_curve_for_all()
    assert x["pooled_floor"] is None and x["pooled_overstatement_at_085"]["overstated"]
    assert x["classes_that_lose_a_deserved_band"] == ["STAT", "BI"] and x["fast_items_lost"] == 246


def test_injection_fail_open_on_missing_sends_unreadable_scores_to_the_fast_band():
    x = cal.inject_fail_open_on_missing()
    assert x["rows"] == x["reach_fast"] == 120 and x["wrong"] == 32
    assert sum(v["wrong"] for v in x["by_defect"].values()) == 32


def test_cli_writes_the_two_files(tmp_path):
    out = ch27(tmp_path)
    assert (tmp_path / "calibration-report.md").read_text().startswith("# Calibration report")
    rows = (tmp_path / "routing-bands.csv").read_text().strip().splitlines()
    assert len(rows) == 4 and rows[1].startswith("DSQL,480,0.8571,none")
    assert out["calibration"]["scoreboard"]["edges_published_by_a_band"] == 0


@pytest.mark.parametrize("inj", ["trust-the-score", "one-curve-for-all-classes", "fail-open-on-missing"])
def test_cli_injections_run(tmp_path, inj):
    assert ch27(tmp_path, inj)["calibration"]["injected"]["inject"] == inj


def test_band_totals_and_design_minutes_follow_from_the_items():
    t = cal.band_totals()
    assert t["items"] == 1200 and t["fast"] + t["review"] + t["abstain"] == 1200
    assert (t["fast"], t["review"], t["abstain"]) == (246, 849, 105) and t["wrong_in_fast"] == 18
    m = cal.design_minutes()
    assert (m["review_all"], m["first_design"], m["calibrated"]) == (5338.0, 6679.0, 4771.0)
    assert m["first_design"] > m["review_all"] > m["calibrated"]
    assert m["calibrated_saves_vs_review_all"] == 567.0 and m["first_design_costs_vs_review_all"] == 1341.0


def test_dynamic_sql_gets_no_fast_band_at_any_cost_and_the_sensitivity_is_monotone():
    rows = cal.sensitivity()
    assert all(r["floors"]["DSQL"] is None for r in rows)
    assert [r["wrong_in_batch_min"] for r in rows] == [15.0, 30.0, 60.0, 120.0]
    assert [r["break_even"] for r in rows] == sorted(r["break_even"] for r in rows)
    assert [r["in_fast"] for r in rows] == [718, 246, 0, 0]
    assert rows[1]["break_even"] == cal.breakeven_precision()


def test_best_lower_bound_for_dynamic_sql_is_far_below_the_break_even():
    b = cal.best_lower_bound("DSQL")
    assert b["wilson_low"] < 0.7 < cal.breakeven_precision() and b["n"] >= cal.min_items()
    assert cal.best_lower_bound("BI")["wilson_low"] > b["wilson_low"]


def test_exercise_values_in_the_chapter_text():
    assert cal.breakeven_precision(45.0) == 0.9032 and cal.min_items_perfect(45.0) == 36 and cal.min_items(45.0) == 55
    assert cal.wilson(31, 40) == (0.625, 0.877)
    assert cal.wilson(35, 36)[0] == 0.858 and cal.wilson(29, 36)[0] == 0.65
    assert cal.route_item(0.55, "STAT") == ("abstain", "ok") and cal.route_item(0.93, "STAT", age_days=33) == ("review", "stale calibration")

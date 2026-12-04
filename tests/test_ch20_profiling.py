import json

from haldenkit import profiling as p
from haldenkit import quality_contract as q
from haldenkit.cli import ch20


def test_dates_are_working_days_in_order():
    ds = [p.PROPOSED, p.LAB_BUILT, p.BENCH_RUN, p.REVIEW, p.STANDARD_SIGNED, p.SWITCHED_ON]
    assert ds == sorted(ds) and all(d.weekday() < 5 for d in ds)
    assert p.PROPOSED > q.RERUN


def test_twelve_issue_types_match_the_chapter_19_taxonomy():
    assert [(c, t) for c, t, _ in p.INJECTORS] == [(a, b) for a, b, _, _ in q.ISSUE_TYPES]
    assert sorted(set(p.CLASS_OF.values())) == sorted(p.CLASSES)


def test_design_is_balanced():
    b = p.benchmark()
    assert b["loads"] == 192 and b["injected"] == 96 and b["clean"] == 96 and b["trials_per_type"] == 8
    assert b["history_loads"] == 40
    assert all(sum(1 for L in p.trial_loads() if L["issue"] == t) == 8 for _, t, _ in p.INJECTORS)


def test_replica_is_deterministic():
    a = [len(L["rows"]) for L in p.history_loads()]
    p.history_loads.cache_clear()
    assert [len(L["rows"]) for L in p.history_loads()] == a


def test_history_has_seasonality():
    b = p.benchmark()["baseline"]["row_count_by_day_type"]
    assert b["month-end"][0] > b["Monday"][0] > b["other"][0]


def test_injected_records_are_marked():
    for L in p.trial_loads():
        n = sum(r["_inj"] for r in L["rows"])
        if L["issue"] in ("incomplete rows", "duplicate rows", "temporal inconsistency", "missing values",
                          "incorrect values", "invalid values", "relational failures"):
            assert n > 0
        if L["issue"] is None:
            assert n == 0


def test_deterministic_as_written():
    f = p.benchmark()["families"]["deterministic"]
    assert f["detected"] == 72 and f["false_alarms"] == 2
    assert f["by_type"]["untraceable change"] == 0 and f["by_type"]["imprecise values"] == 0
    assert f["by_type"]["incorrect values"] == 0


def test_after_the_benchmark_only_incorrect_values_escape():
    f = p.benchmark()["families"]["deterministic_after"]
    assert f["detected"] == 88
    assert [t for t, n in f["by_type"].items() if n < 8] == ["incorrect values"]


def test_seasonal_baseline_removes_month_end_alarms():
    s = p.seasonality()["by_day_type"]
    assert s["month-end"]["row_count_alarms_naive"] == 2 and s["month-end"]["row_count_alarms_seasonal"] == 0
    fam = p.benchmark()["families"]
    assert fam["statistical_naive"]["false_alarms"] == 4 and fam["statistical_seasonal"]["false_alarms"] == 2


def test_metric_monitors_miss_what_metrics_do_not_measure():
    f = p.benchmark()["families"]["statistical_seasonal"]
    for t in ("duplicate rows", "invalid values", "relational failures", "inconsistent sources", "untraceable change"):
        assert f["by_type"][t] == 0
    assert f["by_type"]["late arrival"] == 8 and f["by_type"]["schema change"] == 8


def test_forest_lists_the_feet_but_rarely_alarms():
    c = p.correlated_columns()
    assert c["rows_changed"] == 49 and c["forest_rows_caught"] == 48 and c["forest_detected_loads"] == 3
    assert c["mean_ln_qty_alarms"] == 0 and c["deterministic_detected_loads"] == 0 and c["line_value_changed"] == 0


def test_suggestions_as_proposed_alarm_on_clean_loads():
    fam = p.benchmark()["families"]
    assert fam["suggested_as_proposed"]["false_alarms"] == 17 and fam["suggested_reviewed"]["false_alarms"] == 0
    assert fam["suggested_as_proposed"]["by_type"]["imprecise values"] == 8


def test_owner_review_of_suggestions():
    d = {s["rule"]: s["owner_decision"] for s in p.suggested_rules()}
    assert d["SR-08"] == "rejected" and d["SR-10"] == "edited" and d["SR-02"] == "accepted"
    assert sum(v == "accepted" for v in d.values()) == 5


def test_updated_in_place_is_invisible_without_fingerprints():
    u = p.updated_in_place()
    assert u["deterministic_after"] == 8
    assert all(u[k] == 0 for k in ("deterministic", "statistical_seasonal", "unsupervised", "suggested_as_proposed"))


def test_combined_and_deterministic_share():
    b = p.benchmark()
    before, after = b["combined_before"], b["combined"]
    assert before["detected"] == 75 and before["deterministic_share_pct"] == 96.0
    assert before["found_only_by"] == {"imprecise values: unsupervised": 3}
    assert after["detected"] == 88 and after["types_missed"] == ["incorrect values"]
    assert after["deterministic_share_pct"] == 100.0


def test_uncovered_table_leans_on_monitors():
    u = p.benchmark()["uncovered_table"]
    assert u["detected"] == 61 and u["found_only_by_monitors_or_model"] == 21
    assert u["types_missed"] == ["incorrect values", "invalid values", "relational failures"]


def test_p22_p25_learned_baseline_absorbs_the_default():
    s = p.p22_p25_series()
    assert s["alerts"][0]["week"] == "2027-03-08"
    assert all(a["z"] < 0 for a in s["alerts"][1:])           # later alerts are falls, not the default
    assert abs(s["monitor_on_rerun_day"]["z"]) < p.Z_LIMIT
    assert "breach" in s["deterministic_on_rerun_day"]


def test_inject_gate_on_anomaly():
    g = p.inject_gate_on_anomaly()
    assert g["statistical_seasonal"]["ran_on_loads_with_an_issue"] == 62
    assert g["deterministic_after"]["ran_on_loads_with_an_issue"] == 8


def test_inject_learn_from_dirty():
    r = p.inject_learn_from_dirty()
    assert r["most_common_date"] == q.CONVERSION_DEFAULT.isoformat() and r["lines_on_it"] == 137
    assert r["defaulted_lines_flagged_by_suggestions"] == 0


def test_inject_one_number_hides_ten_blind_types():
    r = p.inject_one_number()
    assert r["accuracy_pct"] > 50 and r["types_never_detected_count"] == 10


def test_standard_has_seven_clauses():
    s = p.monitoring_standard()
    assert s["id"] == "HAL-MON-001" and len(s["clauses"]) == 7 and s["signed"] == "2027-11-19"


def test_requirements_cover_four_families():
    r = p.requirements()
    assert set(r) == {"deterministic_after", "statistical_seasonal", "unsupervised", "suggested_reviewed"}


def test_cli_writes_benchmark_and_standard(tmp_path):
    out = ch20(tmp_path)
    assert (tmp_path / "profiling-benchmark.csv").read_text().startswith("family,kind,late arrival")
    assert (tmp_path / "monitoring-standard-HAL-MON-001.md").read_text().startswith("# HAL-MON-001")
    sb = out["profiling"]["scoreboard"]
    assert sb["agents_able_to_start"].startswith("2 of 5") and "88 of 96" in sb["detectors_benchmarked"]
    json.dumps(out, default=str)
    for inj in ("gate-on-anomaly", "learn-from-dirty", "one-number"):
        assert ch20(tmp_path, inj)["profiling"]["injected"]["inject"] == inj


def test_correlated_columns_rules_that_saw_the_smaller_unit():
    c = p.correlated_columns()
    assert c["suggested_as_proposed_rules_fired"]["SR-08"] == 8
    assert c["d13_detected_loads"] == 8
    fa = p.benchmark()["families"]["suggested_as_proposed"]["false_alarms_by_check"]
    assert fa["SR-08"] == 11 and p.benchmark()["families"]["deterministic"]["false_alarms_by_check"] == {"D3": 2}

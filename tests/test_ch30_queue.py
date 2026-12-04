"""Chapter 30: the steward review queue (haldenkit.review_queue)."""
import csv
import datetime as dt
import io
import json

from haldenkit import review_queue as q
from haldenkit import shadow as sh
from haldenkit.cli import ch30


def test_seed_and_limits_reuse_earlier_chapters():
    assert q.SEED == 20261058 and q.LIMIT == 60 and sh.DAILY_LIMIT == 12 and q.LIMIT == 5 * sh.DAILY_LIMIT
    assert q.STEWARDS == sh.REVIEWERS and len(q.STEWARDS) == 4
    assert q.ASSUMED_WITHIN == 0.10 and q.ASSUMED_OVER == 0.45


def test_position_curve_first_and_last_ten():
    pc = q.position_curve()
    assert pc["steward_days"] == 200 and pc["items"] == 24000
    assert (pc["first_ten"]["accepted"], pc["first_ten"]["n"], pc["first_ten"]["acceptance"]) == (1591, 2000, 0.795)
    assert (pc["last_ten"]["accepted"], pc["last_ten"]["n"], pc["last_ten"]["acceptance"]) == (1706, 2000, 0.853)
    assert pc["gap_acceptance"] == 0.058
    assert (pc["first_ten"]["wrong_accepted"], pc["first_ten"]["wrong_items"], pc["first_ten"]["wrong_accept_rate"]) == (16, 193, 0.083)
    assert (pc["last_ten"]["wrong_accepted"], pc["last_ten"]["wrong_items"], pc["last_ten"]["wrong_accept_rate"]) == (80, 203, 0.394)
    assert pc["first_ten"]["median_seconds"] == 104.4 and pc["last_ten"]["median_seconds"] == 43.3


def test_acceptance_rises_and_attention_falls_down_the_queue():
    bands = q.position_curve()["by_ten"]
    assert len(bands) == 12
    assert bands[0]["acceptance"] < bands[-1]["acceptance"]
    secs = [b["median_seconds"] for b in bands]
    assert secs == sorted(secs, reverse=True)
    wa = [b["wrong_accept_rate"] for b in bands]
    assert wa[-1] > 4 * wa[0]
    assert q.attention_mean(1) == 110.0 and round(q.attention_mean(60), 1) == round(110 * 2.718281828 ** (-59 / 120), 1)


def test_chapter_29_assumption_holds_inside_and_not_over():
    t = q.chapter29_test()
    assert (t["measured_within"], t["measured_over"]) == (0.113, 0.293)
    assert t["holds_within"] and not t["holds_over"]
    assert t["measured_at_last_ten"] == 0.394 < q.ASSUMED_OVER
    assert (t["positions_1_to_60_wrong_share_of_accepted"], t["positions_61_to_120_wrong_share_of_accepted"]) == (0.0133, 0.0337)


def test_exposure_order_puts_never_list_first_and_keeps_stable_age_within_tier():
    ex = q.priority_example()
    assert [t for _, _, t in ex["queue_order"]] == sorted(t for _, _, t in ex["queue_order"])
    assert ex["queue_order"][0] == (6, "SENS", 0)
    assert round(q.P_TIER1, 4) == 0.1892 and round(q.P_TIER2, 4) == 0.3846
    assert q.TIERS[0].startswith("Never-List")


def test_replay_uses_all_13645_proposals_and_never_exceeds_sixty():
    rs = q.replay_summary()
    assert rs["proposals"] == rs["decided"] == 13645 == sum(x["proposals"] for x in sh.shadow_log())
    assert rs["max_position"] == 60 and rs["carried_at_end"] == 0
    assert (rs["days"], rs["days_over_limit"], rs["max_per_steward_arrivals"]) == (59, 19, 78.8)
    assert (rs["accepted"], rs["acceptance"]) == (11166, 0.818)
    assert (rs["wrong_items"], rs["wrong_accepted"], rs["wrong_accept_rate"], rs["wrong_share_of_accepted"]) == (1283, 205, 0.16, 0.0184)
    assert (rs["never_list_decided"], rs["never_list_wrong_accepted"], rs["tier01_decided"], rs["tier01_wrong_accepted"]) == (844, 1, 3294, 31)
    assert rs["tier01_max_wait_days"] == 0 and rs["tier3_max_wait_days"] == 4
    assert rs["minutes_per_steward_day"] == 80.7


def test_every_monday_is_over_the_limit_and_the_holiday_week_shifts_load():
    days = q.day_table()
    mon = [d for d in days if d["weekday"] == "Mon"]
    assert len(mon) == 11 and all(d["over_limit"] for d in mon)
    assert all(dt.date.fromisoformat(d["date"]).strftime("%a") == d["weekday"] for d in days)
    wk8 = [(d["weekday"], d["per_steward"]) for d in days if d["week"] == 8]
    assert wk8 == [("Tue", 78.8), ("Wed", 75.0), ("Thu", 67.5), ("Fri", 64.0)]
    worst = max(days, key=lambda d: d["carried"])
    assert (worst["date"], worst["weekday"], worst["arrivals"], worst["carried"]) == ("2028-09-11", "Mon", 267, 208)


def test_fatigue_monitor_fires_only_f2_and_in_week_seven():
    mo = q.monitor()
    assert q.first_fire(mo) == {"F1": None, "F2": 7, "F3": None}
    assert [x["unopened_share"] for x in mo][:2] == [0.059, 0.08] and mo[6]["unopened_share"] == 0.109
    assert mo[8]["unopened_share"] == 0.152 and mo[-1]["unopened_share"] == 0.13
    assert mo[0]["median_seconds"] == 88.8 and mo[-1]["median_seconds"] == 61.4
    assert max(x["audit_trailing4"] for x in mo) == 0.033 and all(x["audit_n"] == 60 for x in mo)
    assert q.F2_RATIO * (0.059 + 0.08) / 2 < 0.109


def test_decision_record_rules():
    ex = q.record_examples()
    assert ex["good"]["errors"] == [] and ex["no_evidence"]["errors"] == ["D1"] and ex["reject_without_reason"]["errors"] == ["D2"]
    assert len(q.WRITERS) == 13 and list(q.RULES) == ["D1", "D2", "D3", "D4", "D5"]
    nl = q.DecisionRecord("x", 1, "SENS", 0, 1, 60, "accept", "Teresa Lund", ["a"], 95.0)
    assert q.validate(nl) == ["D3"]
    nl.second_signature = "Kofi Mensah"
    assert q.validate(nl) == []
    g = q.DecisionRecord("y", 2, "COLD", 3, 5, 60, "edit", "Kofi Mensah", ["a"], 40.0, "wrong grain", "x", changes_golden_set=True)
    assert q.validate(g) == ["D5"]


def test_record_audit_counts_what_d1_would_bounce():
    a = q.record_audit()
    assert (a["decisions"], a["invalid_records"], a["invalid_accepts"], a["wrong_among_invalid_accepts"]) == (13645, 1256, 1202, 128)
    assert a["invalid_by_tier"] == {1: 151, 2: 302, 3: 803} and 0 not in a["invalid_by_tier"]
    assert a["median_position_of_invalid"] == 40


def test_injection_queue_sorted_by_age():
    i = q.inject_queue_sorted_by_age()
    assert i["tier01_wrong_accepted_more"]
    assert (i["exposure_order"]["tier01_wrong_accepted"], i["age_order"]["tier01_wrong_accepted"]) == (31, 45)
    assert (i["exposure_order"]["tier01_median_position"], i["age_order"]["tier01_median_position"]) == (7, 29)
    assert (i["exposure_order"]["tier01_max_wait_days"], i["age_order"]["tier01_max_wait_days"]) == (0, 3)


def test_injection_record_without_evidence_blinds_f2_and_changes_no_decision():
    i = q.inject_record_without_evidence()
    assert i["f2_fires_with_evidence"] == 7 and i["f2_fires_without_evidence"] is None
    assert i["unopened_share_week12_without"] is None and i["wrong_accepted_changes"] is False


def test_injection_limit_raised_at_quarter_end():
    i = q.inject_limit_raised_at_quarter_end()
    assert dt.date.fromisoformat(i["starts"]).strftime("%A") == "Monday" and i["week"] == 11
    assert (i["limit_60"]["week_arrivals"], i["limit_60"]["week_decisions"], i["limit_60"]["carried_end_of_week"]) == (1499, 1200, 335)
    assert (i["limit_90"]["week_decisions"], i["limit_90"]["max_position"], i["limit_90"]["carried_end_of_week"]) == (1535, 90, 0)
    assert (i["limit_60"]["week_wrong_accepted"], i["limit_90"]["week_wrong_accepted"]) == (25, 37) and i["more_wrong_accepted_at_90"]


def test_copperfield_ten_a_day():
    c = q.copperfield()
    assert (c["days"], c["per_day"], c["decisions"], c["accepted"], c["wrong_items"], c["wrong_accepted"], c["skimmed"]) == (20, 10, 200, 159, 17, 1, 5)
    assert c["minutes_per_day"] == 14.5 and c["if_sixty_a_day"]["skimmed_share"] == 0.072


def test_conditions_carry_chapter_29_items_without_deciding_the_gate():
    assert [c[0] for c in q.CONDITIONS] == ["C1", "C2", "C3"]
    assert "graph-completeness" in q.CONDITIONS[0][1] and "skipped count" in q.CONDITIONS[1][1] and "60" in q.CONDITIONS[2][1]
    assert "hold" in q.scoreboard()["production_gate"]


def test_deterministic_and_cli_writes_files(tmp_path):
    out = ch30(tmp_path)
    assert (tmp_path / "queue-report.md").read_text().startswith("# Queue report")
    rows = list(csv.DictReader(io.StringIO((tmp_path / "queue-log.csv").read_text())))
    assert len(rows) == 59 and rows[0]["date"] == "2028-07-17" and rows[0]["weekday"] == "Mon" and rows[0]["arrivals"] == "264"
    assert out["queue"]["replay"] == q.replay_summary()
    assert json.dumps(q.run_chapter(), default=str) == json.dumps(q.run_chapter(), default=str)
    assert "injected" in ch30(tmp_path, "queue-sorted-by-age")["queue"]


def test_carried_example_is_an_edge_item_of_monday_11_september():
    c = q.carried_example()
    assert (c["day"], c["weekday"], c["arrivals"], c["reviewed"], c["carried"]) == ("2028-09-11", "Monday", 267, 240, 208)
    assert (c["item_id"], c["cls"], c["tier"], c["decided"], c["decided_weekday"], c["wait_days"], c["position"]) == (9052, "EDGE", 3, "2028-09-12", "Tuesday", 1, 51)
    assert (c["steward"], c["action"], c["seconds"], c["evidence_opened"], c["wrong"]) == ("Kofi Mensah", "accept", 132.5, True, False)

import datetime as dt

import pytest

from haldenkit import freshness as f
from haldenkit.cli import ch23

D = dt.date


def test_dates_follow_the_contract_release_and_fall_on_the_expected_weekdays():
    assert f.GO_LIVE.weekday() == 1 and f.RETIRED.weekday() == 1 and f.STANDARD_SIGNED.weekday() == 4
    assert f.MONTH_END.month == 2 and (f.MONTH_END + dt.timedelta(days=1)).month == 3     # 2028 is a leap year
    assert f.STANDARD_SIGNED > f.ct.STANDARD_SIGNED and f.WINDOW_START.date() == f.GO_LIVE
    assert f.WINDOW_START + dt.timedelta(hours=f.WINDOW_HOURS) == dt.datetime(2028, 3, 7)


def test_the_stream_is_deterministic_and_has_26_plants_with_three_incidents():
    a = f.simulate()["events"]
    assert len(a) == len(f.simulate()["events"]) > 50000
    assert len({e[0] for e in a}) == 26 and len(f.INCIDENTS) == 3
    assert {i["plant"] for i in f.INCIDENTS} <= set(f.NIGHTLY_NINE) and len(f.NIGHTLY_NINE) == 9


def test_no_event_loads_before_it_happens_and_outside_incidents_stays_inside_the_sla():
    bad = 0
    for p, et, lt, _ in f.simulate()["events"]:
        assert lt >= et
        hit = any(i["plant"] == p and i["start"] <= et < i["end"] for i in f.INCIDENTS)
        if not hit and (lt - et).total_seconds() > f.SLA_HOURS * 3600:
            bad += 1
    assert bad == 0


def test_the_shutdown_has_no_events_and_the_backlog_lands_after_the_outage():
    s2, s3 = f.BY_INC["S2"], f.BY_INC["S3"]
    ev = f.simulate()["events"]
    assert not [e for e in ev if e[0] == s2["plant"] and s2["start"] <= e[1] < s2["end"]]
    back = [e for e in ev if e[0] == s3["plant"] and s3["start"] <= e[1] < s3["end"]]
    assert back and all(e[2] >= s3["end"] for e in back)


def test_clock_check_flags_a_processing_time_standing_in_for_an_event_time():
    loads = [D(2028, 3, 1)] * 10
    r = f.clock_check("receipt_ts", loads, loads)
    assert r["verdict"] == "processing time suspected" and r["share_equal_to_load_date"] == 1.0
    ok = f.clock_check("receipt_ts", [D(2028, 2, d) for d in range(1, 11)], loads)
    assert ok["verdict"] == "consistent with the declared clock"
    assert f.clock_check("loaded_at", loads, loads)["verdict"] == "consistent with the declared clock"


def test_conversion_default_of_inc_0001_is_detected_as_a_constant_date():
    vals = [D(2027, 3, 6)] * 137 + [D(2027, 1, 1) + dt.timedelta(days=i) for i in range(500)]
    r = f.clock_check("last_movement_date", vals, [D(2027, 12, 1)] * len(vals), share_limit=0.15)
    assert r["most_common_value"] == "2027-03-06" and r["verdict"] == "processing time suspected"


def test_every_clock_in_the_table_is_one_of_the_four():
    assert {c for _, c, _ in f.FIELD_CLOCKS} <= set(f.CLOCKS) and set(f.CLOCKS) == {"event", "valid", "record", "processing"}
    assert f.CLOCK_OF["confirmed_date"] == "valid" and f.CLOCK_OF["loaded_at"] == "processing"


def test_heartbeat_watermark_sees_every_incident_within_two_hours_and_raises_no_false_alarm():
    h = next(x for x in f.regimes()["rows"] if x["series"] == "r3")
    assert h["incidents_seen"] == 2 and h["true_stale_hours_missed"] == 0 and h["false_alarm_hours"] == 0
    assert all(v <= 2.5 for v in h["first_flag_hours_after_start"].values())


def test_table_clock_is_blind_or_noisy_but_never_right():
    rows = {x["regime"]: x for x in f.regimes()["rows"]}
    noisy = rows["table clock at the 2 h SLA"]
    tuned = next(v for k, v in rows.items() if k.startswith("table clock tuned"))
    assert noisy["false_alarm_hours"] > 10 * f.regimes()["true_stale_hours"] / 10 and noisy["true_stale_hours_missed"] > 0
    assert tuned["incidents_seen"] == 0 and tuned["false_alarm_hours"] == 0 and tuned["true_stale_hours_missed"] == f.regimes()["true_stale_hours"]


def test_idleness_hides_the_outage_it_was_meant_to_tolerate():
    r = next(x for x in f.regimes()["rows"] if x["series"] == "r2_idle")
    assert r["false_alarm_hours"] == 0 and r["true_stale_hours_missed"] > 0 and r["first_flag_hours_after_start"]["S3"] is None


def test_a4_reads_refuse_on_the_four_mornings_a_plant_was_outside_the_limit():
    r = f.a4_morning_reads()
    assert r["mornings"] == 20 and r["breach_mornings"] == 4
    assert [x["date"] for x in r["reads"] if x["breach"]] == ["2028-02-15", "2028-02-16", "2028-02-29", "2028-03-01"]
    assert r["wrong_chases_if_served"] == sum(x["receipts_not_yet_visible"] for x in r["reads"] if x["breach"]) > 0


def test_freshness_field_carries_the_limiting_plant_and_age():
    k = int((dt.datetime(2028, 2, 16, 8) - f.WINDOW_START).total_seconds() // 3600) - 1
    fr = f.freshness_field(f.PLANTS, k)
    assert fr["limiting_plant"] == "P19" and fr["age_h"] > 6.5 and set(fr) == {"as_of", "checked_at", "age_h", "limiting_plant"}
    assert f.freshness_field(("P01",), k)["age_h"] < 1.0


def test_serve_refuses_by_scope_with_a_reason_and_caveat_still_serves():
    k = int((dt.datetime(2028, 2, 16, 8) - f.WINDOW_START).total_seconds() // 3600) - 1
    r = f.serve("A4", f.PLANTS, k, "refuse by scope")
    assert r["status"] == "refused" and "P19" in r["reason"] and "limit of 2 h" in r["reason"]
    assert f.serve("A4", ("P01",), k, "refuse by scope")["status"] == "served"
    assert f.serve("A4", f.PLANTS, k, "caveat")["status"] == "served with caveat"
    assert f.serve("A4", f.PLANTS, k, "serve")["status"] == "served"
    with pytest.raises(ValueError):
        f.serve("A4", f.PLANTS, k, "ignore")


def test_scope_refusal_refuses_only_what_is_stale_and_table_refusal_refuses_innocent_requests():
    pr = f.policy_replay()
    assert pr["refuse by scope"]["served_on_stale_scope"] == 0 and pr["refuse by scope"]["refused_with_fresh_scope"] == 0
    assert pr["refuse by table"]["refused_with_fresh_scope"] > 100 and pr["refuse by table"]["served_on_stale_scope"] == 0
    assert pr["caveat"]["served_on_stale_scope"] == pr["serve"]["served_on_stale_scope"] == pr["refuse by scope"]["refused"]


def test_month_end_by_load_time_moves_p14_receipts_into_march():
    m = f.month_end_cutoff()
    assert set(m["by_plant"]) == {"P14"} and m["lines_dated_into_march_by_load"] == m["february_receipts_by_event_time"] - m["february_receipts_by_load_time"]
    assert m["value_moved_usd"] == pytest.approx(m["value_by_event_usd"] - m["value_by_load_usd"], abs=0.01)


def test_bitemporal_store_answers_what_was_believed_then_and_what_is_believed_now():
    s = f.BiStore()
    s.add(1, D(2028, 3, 1), D(2028, 2, 10), D(2028, 2, 10))
    s.add(1, D(2028, 3, 8), D(2028, 2, 10), D(2028, 2, 17), "correction")      # the record was wrong from the start
    s.add(1, D(2028, 3, 15), D(2028, 2, 20), D(2028, 2, 20), "slip")           # the world changed on the 20th
    assert s.as_of(D(2028, 2, 15), D(2028, 2, 12))[1] == D(2028, 3, 1)
    assert s.as_of(D(2028, 2, 15), D(2028, 2, 18))[1] == D(2028, 3, 8)
    assert s.as_of(D(2028, 2, 25), D(2028, 2, 25))[1] == D(2028, 3, 15)
    assert s.as_of(D(2028, 2, 25), D(2028, 2, 19))[1] == D(2028, 3, 8)
    assert 1 not in s.as_of(D(2028, 2, 5), D(2028, 2, 25))


def test_overwrite_store_cannot_reproduce_a_published_figure():
    c = f.corrections()
    assert c["weeks_reproduced_bitemporal"] == 3 and c["weeks_reproduced_overwrite"] == 0
    assert all(w["restatement"] > 0 for w in c["weeks"]) and c["corrections"] > 50 and c["slips"] > c["corrections"]


def test_published_figures_are_restated_by_more_than_the_tolerance():
    c = f.corrections()
    assert max(abs(w["restatement"]) / w["as_published"] for w in c["weeks"]) > 0.03


def test_lineage_as_of_queries_answer_for_the_day_asked():
    e = f.temporal_edges()
    assert f.upstream_as_of(e, "fct_po_line.contact_email", D(2028, 2, 3), D(2028, 2, 3))
    assert not f.upstream_as_of(e, "fct_po_line.contact_email", D(2028, 3, 1), D(2028, 3, 1))
    assert f.upstream_as_of(e, "fct_po_line_v2.email_address", D(2028, 3, 1), D(2028, 3, 1))
    assert not f.upstream_as_of(e, "fct_po_line_v2.email_address", D(2028, 2, 3), D(2028, 3, 1))     # not valid yet, though known now
    assert not f.upstream_as_of(e, "fct_po_line_v2.email_address", D(2028, 3, 1), D(2028, 2, 3))    # valid, but not known then


def test_the_graph_recorded_before_the_upgrade_is_wrong_about_the_a4_path_on_1_march():
    v = f.lineage_view()
    assert v["believed_but_no_longer_true_on_1_march"] == v["believed_before_upgrade"] == v["recorded_before_upgrade"]
    assert v["true_but_unknown_to_the_old_store"] == v["true_on_1_march"] > 0
    assert v["contact_email_path_on_1_march"] == 0 and v["email_address_path_on_1_march"] == 1


def test_no_edge_is_deleted_only_closed():
    e = f.temporal_edges()
    assert all(x["valid_to"] > x["valid_from"] for x in e)
    assert sum(1 for x in e if x["valid_to"] != f.FAR) == f.lineage_view()["recorded_before_upgrade"]


def test_status_series_clears_within_a_day_of_each_reparse():
    s = f.edge_status_series()
    assert s["peak_awaiting"] > 0 and s["rows"][-1]["awaiting"] == 0 and s["days_with_any_awaiting"] <= 5
    assert s["rows"][-1]["verified"] + s["rows"][-1]["closed"] == len(f.temporal_edges())


def test_nightly_detection_beats_weekly_beats_waiting_for_a_failure():
    n = f.nightly()
    r = {x["mode"]: x for x in n["regimes"]}
    assert r["nightly"]["never_found_in_window"] == 0 and r["nightly"]["max_days_to_find"] == 1
    assert r["weekly"]["mean_days_to_find"] > 3 * r["nightly"]["mean_days_to_find"]
    assert r["on failure"]["found"] < n["changes"] / 2 and r["on failure"]["unfiled_found"] < n["unfiled"]


def test_unfiled_changes_are_counted_and_the_oldest_still_open_is_reported():
    n = f.nightly()
    assert n["unfiled"] == n["unfiled_retro_filed_in_window"] + n["unfiled_still_open_at_end"] and n["unfiled_still_open_at_end"] > 0
    assert n["filed"] + n["unfiled"] == n["changes"] and 0 < n["oldest_unfiled_age_days_at_end"] <= 27


def test_copperfield_certificate_is_a_point_in_time_figure_with_a_record_time():
    c = f.copperfield()
    assert c["eligible_as_known_on_day_5"] == c["eligible_as_known_on_day_6"] > c["eligible_as_known_on_day_3"]
    assert c["restatement_usd"] == pytest.approx(c["eligible_as_known_on_day_6"] - c["eligible_as_known_on_day_3"], abs=0.01)
    assert max(c["lot_dates_corrected_by_day"]) <= f.FINAL_DAY < f.BANK_DAY and c["eligible_at_60_day_limit"] < c["eligible_as_known_on_day_6"]


def test_injections_show_their_damage():
    i = f.injections()
    assert i["table_max"]["incidents_seen_of_3"] == 0 and i["table_max"]["a4_field_age_on_29_feb_h"] > 18
    assert i["load_time_as_event_time"]["lines_dated_into_march"] > 100 and i["load_time_as_event_time"]["clock_check"]["verdict"] == "processing time suspected"
    assert i["caveat_only"]["served_on_stale_scope"] > 0 and i["caveat_only"]["against_refuse_by_scope_served_on_stale"] == 0


def test_standard_has_seven_clauses_and_four_signatories():
    md = f.standard_markdown()
    assert [k for k, _ in f.CLAUSES] == [f"T{i}" for i in range(1, 8)] and "Seun Adeyemi" in md and "Friday 2028-03-10" in md


def test_scoreboard_moves_a4_freshness_from_red_to_amber_and_leaves_the_confirmed_date_red():
    s = f.scoreboard()
    assert s["a4_readiness_before"] == "6/4/4" and s["a4_readiness_after"] == "6/7/1" and s["a4_freshness_cells_red_after"] == 0
    assert s["tables_with_a_checked_freshness_sla"] == 2 and s["a4_mornings_in_breach"] == 4


def test_cli_writes_three_files_and_runs_each_injection(tmp_path):
    out = ch23(tmp_path)
    assert (tmp_path / "clocks.csv").exists() and (tmp_path / "temporal-edges.csv").exists()
    assert (tmp_path / "temporal-standard-HAL-TMP-001.md").exists() and out["freshness"]["regimes"]["checks"] == 672
    for name in ("table-max", "load-time-as-event-time", "caveat-only"):
        assert ch23(tmp_path, name)["freshness"]["injected"]["inject"] == name

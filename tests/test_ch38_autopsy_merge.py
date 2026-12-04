"""Chapter 38: autopsy of 340 supplier links approved in bulk (haldenkit.autopsy_merge)."""
import json

from haldenkit import autopsy_layer as al
from haldenkit import autopsy_merge as am
from haldenkit import entity as en
from haldenkit.cli import ch38


def test_seed_dates_and_no_name_clash():
    assert am.SEED == 20261066 and al.SEED == 20261063 and en.SEED == 20261065     # Chapter 35's module keeps its name
    days = [d.strftime("%a") for d in (am.OPS_REVIEW, am.RELEASE, am.APPROVAL, *am.PAY_RUNS, am.DETECTED, am.REVERSAL, am.DRILL,
                                       am.NOTICES, am.SESSION, am.GATE, am.RECOVERED, am.PACK)]
    assert days == ["Mon", "Tue", "Thu", "Fri", "Tue", "Fri", "Mon", "Tue", "Wed", "Thu", "Tue", "Thu", "Fri", "Thu"]
    assert (am.DETECTED - am.APPROVAL).days == 11


def test_filter_and_clicks():
    f = am.filter_summary()
    assert (f["unseen_pairs"], f["rows_matching_filter"], f["pairs_approved"]) == (6649, 4118, 340)
    assert (f["first_click"], f["last_click"], f["seconds"], f["seconds_per_pair"]) == ("16:52:04", "16:57:13", 309, 0.91)
    assert (f["tax_ids_agree"], f["tax_id_missing"]) == (197, 143)
    assert f["spend_12m_of_pairs"] == 55512850.46


def test_action_layer_accepted_every_action():
    r = am.action_layer_replay()
    assert r["outcomes"] == {"accepted": 340}


def test_outcome():
    o = am.outcome()
    assert (o["wrong_links"], o["wrong_are_sister_companies"], o["wrong_with_tax_id_missing"]) == (11, 11, 11)
    assert (o["same_instance_links"], o["of_which_wrong"], o["cross_instance_wrong"]) == (7, 6, 5)


def test_payments_and_orders():
    p = am.payments()
    assert (p["open_invoices_moved"], p["value_moved"]) == (37, 103992.63)
    assert (p["misrouted_payments"], p["misrouted_value"]) == (3, 9217.37)
    assert (p["misrouted_to_another_companys_account"], p["value_to_another_companys_account"]) == (1, 2928.79)
    assert (p["paid_into_shared_family_account_wrong_tax_identity"], p["value_shared_account"]) == (2, 6288.58)
    assert p["misrouted_by_run"] == {"2030-01-11": 1, "2030-01-15": 2, "2030-01-18": 0}
    assert am.orders_blocked() == {"orders_refused": 6, "orders_refused_for_a_different_company": 4}


def test_worked_pair():
    w = am.worked_pair()
    assert w["mp"] == "MP-02673" and w["page"] == 14 and w["clicked"] == "16:56:20"
    assert w["survivor"]["name"] == "Laredo Continental Castings Services SA de CV" and w["loser"]["record"] == "HAL-ERP-33:134254"
    assert (w["match_weight"], w["same_account"], w["invoices_moved"], w["value_moved"], w["value"]) == (13.15, False, 6, 18991.2, 2928.79)


def test_reversal_through_trail():
    r = am.reversal()
    assert (r["actions_reversed"], r["erp_unblocks"], r["open_items_moved_back"], r["paid_items_not_reversible"]) == (340, 7, 34, 3)
    assert (r["version_conflicts"], r["conflict_minutes"]) == (26, 65.0)


def test_markings_drill():
    m = am.markings_drill()
    assert (m["links_with_marked_record"], m["links_joining_different_markings"], m["keys_over_restricted_during_link"]) == (53, 53, 29)
    c = m["copilot_profile"]
    assert (c["profiles_missing_a_marking"], c["personal_missing"], c["export_missing"], c["stale_profiles_after_split"]) == (27, 15, 13, 53)
    assert m["chase_exports"]["marked_keys_with_open_lines"] == 32 and m["spend_cube"]["markings_missing"] == 0


def test_second_approver_curve():
    t = {r["threshold"]: r for r in am.second_approver_curve()}
    assert (t[250000.0]["pairs_needing_second"], t[250000.0]["second_approver_days_at_sixty"]) == (348, 5.8)
    assert (t[50000.0]["pairs_needing_second"], t[50000.0]["share_of_queue"]) == (3840, 0.5775)
    assert t[250000.0]["wrong_pairs_in_queue"] == 1474


def test_controls_replay():
    c = {r["control"]: r for r in am.controls_replay()}
    s = c["Second approver only (E-second)"]
    assert (s["links_needing_second"], s["wrong_links"], s["wrong_links_not_covered_by_threshold"], s["misrouted_payments"]) == (7, 6, 5, 0)
    assert c["Chapter 37 per-pair rule"]["links_written"] == 191 and c["Pace rule only (E-pace)"]["links_written"] == 0


def test_requeue():
    r = am.requeue_decided()
    assert (r["linked"], r["wrong"], r["rejected"], r["sent_for_certificate"], r["steward_minutes"]) == (191, 0, 6, 143, 850.0)


def test_new_refusals_and_injections():
    assert list(am.REFUSALS)[-2:] == ["E-pace", "E-second"] and len(am.REFUSALS) == 9
    ip = am.inject_page_approve()
    assert (ip["links_accepted"], ip["refused_for_time"], ip["refused_for_count"], ip["longest_evidence_seconds_per_pair"]) == (0, 340, 340, 1.3)
    assert am.inject_vendor_merge_side_effect()["misrouted_payments"] == 3
    assert am.inject_survivor_markings()["profiles_missing_a_marking"] == 27


def test_scoreboard_and_timeline():
    s = am.scoreboard()
    assert (s["falls_recorded"], s["gate_register_entries"], s["links_reversed"], s["misrouted_payments"]) == (5, 23, 340, 3)
    assert len(am.timeline()) == 16 and am.timeline()[0]["weekday"] == "Fri"


def test_log_and_cli(tmp_path):
    lines = am.log_csv().strip().split("\n")
    assert len(lines) == 341 and lines[1].startswith("MP-02401,")
    out = ch38(tmp_path, "survivor-markings")
    assert out["autopsy_merge"]["injected"]["effect"]["drill"] == "fails"
    assert (tmp_path / "autopsy-merge-log.csv").exists() and (tmp_path / "autopsy-merge-report.md").read_text().startswith("# Autopsy")
    json.dumps(out, default=str)

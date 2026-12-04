"""Chapter 37: supplier master data across forty instances (haldenkit.entity)."""
import json

from haldenkit import entity as en
from haldenkit import quality_agent as qa
from haldenkit.cli import ch37


def test_seed_dates_and_no_name_clash():
    assert en.SEED == 20261065 and en.N_RECORDS == 61000 and len(en.INSTANCES) == 40
    days = [d.strftime("%a") for d in (en.SNAPSHOT, en.LABELLING_START, en.LABELLING_END, en.SURVIVORSHIP_SESSION, en.REVIEW_START, en.GATE, en.REVIEW_END)]
    assert days == ["Mon", "Tue", "Fri", "Tue", "Mon", "Thu", "Fri"]
    assert qa.SEED == 20261064 and hasattr(qa, "ACTION_TYPES")          # Chapter 36's module keeps its name


def test_census_against_chapter3():
    c = en.census()
    assert (c["supplier_records"], c["real_suppliers"], c["duplicate_records"]) == (61000, 56532, 4468)
    assert c["duplicate_share"] == 0.0732 and c["measured_inside_chapter3_interval"] is True
    assert c["chapter3_wilson_95"] == [0.0343, 0.1375]
    assert (c["chapter3_value_at_7pct"], c["value_at_measured_share"]) == (362950.0, 379780.0)
    assert c["largest_instance"] == ["HAL-ERP-01", 6083]


def test_golden_table_nobody_owns():
    g = en.golden_table()
    assert g["owner"] is None and g["golden_rows"] == 55665
    assert (g["records_merged_into_another"], g["records_merged_into_the_wrong_supplier"], g["duplicates_left_apart"]) == (5335, 2245, 1378)
    assert g["clusters_whose_survivor_contact_is_older_than_a_member"] == 1209


def test_blocking():
    b = en.blocking_summary()
    assert (b["candidate_pairs_scored"], b["true_duplicate_pairs"], b["true_pairs_among_candidates"]) == (26794, 7286, 7198)
    assert b["blocking_recall"] == 0.9879 and b["all_possible_pairs"] == 1860469500


def test_threshold_curve():
    t = {r["threshold"]: r for r in en.threshold_curve()}
    assert (t[4.0]["proposed"], t[4.0]["true"], t[4.0]["precision"], t[4.0]["recall"]) == (9049, 7040, 0.778, 0.9662)
    assert (t[12.0]["false"], t[12.0]["precision"], t[12.0]["recall"]) == (403, 0.9391, 0.8525)
    assert (t[20.0]["false"], t[20.0]["missed"]) == (178, 2574)


def test_false_merges_at_high_weight_are_sister_companies():
    assert en.false_merges_by_kind(20.0) == {"threshold": 20.0, "different_supplier_pairs": 178, "by_kind": {"sister companies": 178}}
    assert en.false_merges_by_kind(12.0)["by_kind"] == {"sister companies": 403}


def test_cost_of_false_merges_against_missed_matches():
    r = en.cost_ratio_threshold()
    assert (r["cost_ratio"], r["match_weight_needed_above_prior"], r["cheapest_auto_threshold"], r["cheapest_total"]) == (22.35, 4.48, 20.0, 556990.0)
    c = {x["threshold"]: x for x in en.cost_curve()}
    assert c[12.0]["cost_false"] == 765700.0 and c[12.0]["cost_missed_a_year"] == 91375.0


def test_disagreement_evaluation_set():
    s = en.evaluation_set()["summary"]
    assert (s["pairs"], s["labellers_disagreed"], s["agreement_rate"], s["same_after_adjudication"]) == (500, 70, 0.86, 236)
    assert (s["golden_rule_right"], s["matcher_at_lower_right"]) == (222, 360)
    assert s["disagreements_by_class"]["sister companies"] == 13 and s["by_class"]["sister companies"] == 44


def test_review_capacity():
    r = en.review_capacity()
    assert (r["review_band_pairs"], r["working_days"], r["capacity"], r["steward_days_for_whole_queue"]) == (9049, 20, 2400, 151)
    assert (r["share_of_queue"], r["share_of_queue_spend"]) == (0.2652, 0.7345)


def test_four_ways_to_decide():
    a = {x["arm"]: x for x in en.decision_arms()}
    assert (a["auto_above_upper"]["accepted"], a["auto_above_upper"]["wrong_merges"], a["auto_above_upper"]["wrong_merges_moving_bank_account"]) == (1758, 110, 11)
    assert (a["bulk"]["wrong_merges"], a["bulk"]["wrong_merges_moving_bank_account"]) == (535, 129)
    assert (a["per_pair_no_evidence"]["wrong_merges"], a["per_pair_no_evidence"]["wrong_merges_moving_bank_account"]) == (303, 75)
    e = a["per_pair_with_evidence"]
    assert (e["accepted"], e["wrong_merges"], e["sent_for_tax_certificate"], e["right_rejected"]) == (993, 1, 1301, 20)


def test_review_window_and_callbacks():
    w = en.review_window()
    assert (w["pairs_decided"], w["links_approved"], w["of_which_wrong"], w["rejected"]) == (1099, 993, 1, 106)
    assert (w["true_pairs_with_bank_conflict_sent_to_ap"], w["same_instance_duplicates_to_block"], w["wrong_pairs_put_to_the_steward"]) == (157, 9, 87)
    assert w["expected_wrong_links_at_stated_catch_rates"] == 0.9 and w["steward_minutes"] == 6000.0
    b = en.bank_callbacks()
    assert (b["callback_confirmed_one_account"], b["both_accounts_live_kept_as_sites"]) == (132, 25)


def test_survivorship_owners():
    s = en.SURVIVORSHIP
    assert list(s) == ["legal_name", "tax_id", "remit_to_bank", "address", "contact_email", "payment_terms"]
    assert s["remit_to_bank"]["owner"] == "Alma Reyes" and s["remit_to_bank"]["auto"] is False and s["tax_id"]["auto"] is False


def test_action_layer():
    x = en.action_layer_examples()
    assert x == {"one_pair_by_steward": "accepted", "340_pairs_in_one_decision": ["E-bulk"], "matcher_credential": ["E-signer"],
                 "bank_set_by_steward_without_callback": ["E-owner", "E-callback"]}
    assert en.action_layer_check({"pairs": [("a", "b")], "submitted_by": "Denise Okafor", "evidence_opened": True}) == ["E-purpose"]


def test_example_pair_weights_add_up():
    e = en.example_pair()
    assert e["match_weight"] == 12.27 and round(sum(e["weights"].values()), 2) == 12.27
    assert e["weights"]["tax_id"] == 11.17 and e["levels"]["bank"] == "disagree"


def test_injections():
    i = en.injections()
    assert (i["bulk-merge"]["wrong_merges"], i["bulk-merge"]["wrong_merges_moving_bank_account"]) == (535, 129)
    assert (i["bank-by-recency"]["keys_whose_account_would_change"], i["bank-by-recency"]["twelve_month_payments_rerouted"]) == (277, 15019946.61)
    assert i["overwrite-local"]["local_payment_terms_overwritten"] == 1374


def test_copperfield_and_scoreboard():
    c = en.copperfield()
    assert (c["supplier_records"], c["candidate_pairs_reviewed"], c["duplicates_linked"], c["rejected"], c["minutes"]) == (412, 11, 9, 2, 34)
    s = en.scoreboard()
    assert (s["falls_recorded"], s["gate_register_entries"], s["links_approved_per_pair"], s["wrong_links_approved"]) == (4, 22, 993, 1)


def test_log_and_report(tmp_path):
    log = en.log_csv().strip().split("\n")
    assert len(log) == 2401 and log[0].startswith("pair_id,record_a")
    dec = [l.split(",")[9] for l in log[1:]]
    assert (dec.count("link"), dec.count("reject"), dec.count("tax_certificate_requested")) == (993, 106, 1301)
    assert log[-1].split(",")[8] == "2029-12-21"
    r = en.report_markdown()
    assert "4,468 (7.32%)" in r and "993 links approved" in r


def test_cli_writes_files(tmp_path):
    out = ch37(tmp_path, "bank-by-recency")
    assert (tmp_path / "entity-report.md").exists() and (tmp_path / "entity-log.csv").exists()
    assert out["entity"]["injected"]["effect"]["keys_whose_account_would_change"] == 277
    json.dumps(out, default=str)

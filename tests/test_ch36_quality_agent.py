"""Chapter 36: a quality agent with stewards in the loop (haldenkit.quality_agent)."""
import json

from haldenkit import autopsy_layer as al
from haldenkit import quality_agent as qa
from haldenkit import review_queue as rq
from haldenkit.cli import ch36


def test_seed_dates_and_no_name_clash():
    assert qa.SEED == 20261064 and qa.N_LINES == 6400 and qa.N_SUPPLIERS == 612
    days = [d.strftime("%a") for d in (qa.SNAPSHOT, qa.RULE_SESSION, qa.DETECT, qa.BULK_ASK, qa.OUTCOME_CHECK, qa.GATE)]
    assert days == ["Mon", "Tue", "Mon", "Tue", "Mon", "Thu"]
    assert hasattr(al, "semantic_diff") and hasattr(rq, "__name__")     # earlier modules keep their names


def test_profile():
    p = qa.profile()
    assert (p["lines"], p["suppliers"], p["plants"], p["acknowledged"]) == (6400, 612, 26, 5971)
    assert p["lead_days_p99"] == 351 and p["ack_documents"] == 5108


def test_labelled_defects():
    d = qa.defects()
    assert d["defective_lines"] == 317
    assert d["by_kind"] == {"year_typo": 70, "missing_confirmed": 132, "placeholder_email": 100, "day_month_swap": 14, "unit_mismatch": 1}


def test_rule_session():
    r = qa.rule_session()
    assert (r["proposed_by_the_stand_in"], r["confirmed"], r["edited"], r["rejected"], r["added_by_steward"]) == (11, 6, 2, 3, 1)
    assert (r["rejected_rules_would_have_flagged"], r["of_which_defective"]) == (5939, 301)
    by = {x["rule"]: x for x in qa.rule_proposals()}
    assert (by["QR-01"]["would_flag"], by["QR-01"]["of_which_defective"]) == (561, 137)
    assert by["QR-04"]["proposed_text"].endswith("(profile p99)") and by["QR-12"]["proposed_text"] is None


def test_detection():
    d = qa.detection()
    assert (d["findings"], d["true_findings"], d["false_findings"], d["missed"]) == (349, 309, 40, 8)
    assert d["missed_by_kind"]["day_month_swap"] == 8 and sum(d["missed_by_kind"].values()) == 8


def test_proposals_and_evidence():
    s = qa.proposal_summary()
    assert (s["proposals"], s["cannot_decide"], s["dismissed_by_evidence"], s["wrong_proposals"]) == (294, 24, 31, 41)
    assert s["proposals"] + s["cannot_decide"] + s["dismissed_by_evidence"] == s["findings"]
    assert s["by_action_type"] == {"correct_confirmed_date": 193, "correct_contact_email": 100, "correct_order_unit": 1}
    assert s["by_evidence"] == {"weak": 32, "strong": 262} and s["wrong_by_evidence"] == {"strong": 17, "weak": 24}
    assert s["wrong_by_cause"] == {"supplier contact changed since the master was verified": 24, "first of two acknowledgements used": 17}
    assert s["wrong_on_records_with_no_defect"] == 2


def test_example_proposal_is_a_typed_action():
    e = qa.example_proposal()
    assert (e["proposal"], e["line"], e["before"], e["after"], e["evidence"]["ref"]) == ("QP-0009", "POL-00217", "2030-09-14", "2029-09-14", "ACK-00217-1")
    assert e["action_type"] in qa.ACTION_TYPES and e["owner"] == "Joanna Kessler"


def test_three_ways_to_approve():
    a = {x["arm"]: x for x in qa.approval_arms()}
    assert (a["bulk"]["accepted"], a["bulk"]["wrong_accepted"], a["bulk"]["minutes"]) == (294, 41, 4.0)
    assert (a["per_record_no_evidence"]["accepted"], a["per_record_no_evidence"]["wrong_accepted"], a["per_record_no_evidence"]["right_rejected"]) == (267, 22, 8)
    assert (a["per_record_with_evidence"]["accepted"], a["per_record_with_evidence"]["wrong_accepted"], a["per_record_with_evidence"]["right_rejected"]) == (252, 3, 4)
    assert a["per_record_with_evidence"]["minutes"] == 411.6 and a["bulk"]["wrong_accepted_value"] == 2600887.24


def test_review_calendar_respects_the_limit():
    c = qa.review_calendar()
    assert (c["working_days"], c["first_day"], c["last_day"], c["last_day_count"]) == (5, "Tue 2029-10-09", "Mon 2029-10-15", 54)


def test_write_back_and_outcome_check():
    w = qa.write_back()
    assert w["approved"] == 252
    assert w["results"] == {"accepted: pending buyer release": 56, "refused: line closed": 2, "refused: record version changed (re-proposed)": 5, "written": 189}
    o = qa.outcome_check()
    assert (o["agent_log_says_done"], o["re_read_shows_new_value"], o["pending_buyer_release"]) == (245, 189, 56)


def test_direct_table_write_loses_controls():
    d = qa.direct_write_comparison()["direct_table"]
    assert d == {"overwrote a buyer's newer change": 5, "written without change document": 245, "wrote to a closed line": 2}


def test_action_layer_refusals():
    ex = qa.action_layer_examples()
    assert list(ex.values())[0] == []
    assert ex["294 proposals in one decision"] == ["E-bulk: one decision covers more than one record"]
    assert ex["approved as the agent's credential"] == ["E-signer: a service credential is not a signature"]
    assert ex["buyer changed the line after the proposal"] == ["E-version: record changed since the proposal; re-propose"]


def test_injections():
    i = qa.injections()
    assert (i["bulk-approve"]["wrong_corrections_written"], i["bulk-approve"]["per_record_with_evidence_wrong_accepted"]) == (41, 3)
    assert (i["service-credential-signs"]["refused"], i["service-credential-signs"]["accepted_by_the_action_layer"]) == (252, 0)
    r = i["rules-unreviewed"]
    assert (r["findings"], r["false_findings"], r["missed"], r["placeholder_emails_missed"]) == (5935, 5625, 7, 7)


def test_copperfield():
    c = qa.copperfield()
    assert (c["lots"], c["proposals"], c["wrong_proposals"], c["approved"], c["minutes"]) == (380, 13, 2, 11, 9.8)


def test_scoreboard():
    s = qa.scoreboard()
    assert (s["falls_recorded"], s["gate_register_entries"], s["corrections_written_per_record"], s["wrong_corrections_written_per_record"]) == (4, 21, 189, 3)
    assert s["copilot"] == "no decision recorded"


def test_cli_writes_report_and_log(tmp_path):
    out = ch36(tmp_path, inject="service-credential-signs")
    assert out["quality_agent"]["injected"]["effect"]["refused"] == 252
    log = (tmp_path / "quality-agent-log.csv").read_text().splitlines()
    assert len(log) == 295 and log[0].startswith("proposal,line,action_type")
    assert "Findings 349" in (tmp_path / "quality-agent-report.md").read_text()
    json.dumps(out, default=str)


def test_edited_rules_flag_counts():
    from haldenkit import quality_agent as qa
    s = qa.rule_session()
    assert s["edited_rules_flag"] == {"QR-01": 132, "QR-04": 84}
    assert s["added_rule_flags"] == 100

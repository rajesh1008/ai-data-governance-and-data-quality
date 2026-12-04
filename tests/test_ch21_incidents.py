import datetime as dt
import json

import pytest

from haldenkit import incidents as i
from haldenkit import profiling as pf
from haldenkit import quality_contract as qc
from haldenkit.cli import ch21


def _fresh():
    inc = i.Incident("INC-T", "test", i.STAMP(i.QUARANTINE_DAY, 9, 0), "test")
    inc.move("triaged", i.STAMP(i.QUARANTINE_DAY, 9, 5), "t", reader="Tomás Ortega")
    inc.move("routed", i.STAMP(i.QUARANTINE_DAY, 9, 6), "t", owner="Walt Brubaker", consumers=["c1", "c2"])
    return inc


def test_dates_are_working_days_in_order():
    ds = [i.FINDING_RAISED, i.MONITORS_ON, i.WALKTHROUGH, i.PROCEDURE_DRAFTED, i.QUARANTINE_DAY, i.SECOND_REPAIR, i.CLOSED, i.STANDARD_SIGNED]
    assert ds == sorted(ds) and all(d.weekday() < 5 for d in ds)
    assert i.MONITORS_ON == pf.SWITCHED_ON and i.FINDING_RAISED == qc.RERUN


def test_state_machine_shape():
    m = i.legal_paths()
    assert m["unreachable"] == [] and m["moves"] == 14
    assert "rolled_back" in i.TRANSITIONS["repaired"] and i.TRANSITIONS["dismissed"] == ()
    assert i.TRANSITIONS["rolled_back"] == ("proposed",)


def test_illegal_move_refused():
    inc = i.Incident("X", "s", i.STAMP(i.QUARANTINE_DAY, 9, 0), "t")
    with pytest.raises(i.IncidentError):
        inc.move("repaired", i.STAMP(i.QUARANTINE_DAY, 9, 1), "t", before_image={})


def test_triage_and_routing_need_names():
    inc = i.Incident("X", "s", i.STAMP(i.QUARANTINE_DAY, 9, 0), "t")
    with pytest.raises(i.IncidentError):
        inc.move("triaged", i.STAMP(i.QUARANTINE_DAY, 9, 1), "t")
    inc.move("triaged", i.STAMP(i.QUARANTINE_DAY, 9, 1), "t", reader="r")
    with pytest.raises(i.IncidentError):
        inc.move("routed", i.STAMP(i.QUARANTINE_DAY, 9, 2), "t", owner="o", consumers=[])


def test_dismissal_needs_a_reason():
    inc = i.Incident("X", "s", i.STAMP(i.QUARANTINE_DAY, 9, 0), "t")
    inc.move("triaged", i.STAMP(i.QUARANTINE_DAY, 9, 1), "t", reader="r")
    with pytest.raises(i.IncidentError):
        inc.move("dismissed", i.STAMP(i.QUARANTINE_DAY, 9, 2), "t")
    inc.move("dismissed", i.STAMP(i.QUARANTINE_DAY, 9, 3), "t", reason="month-end volume")
    assert inc.state == "dismissed"


def test_approval_binds_to_the_exact_proposal():
    inc = _fresh()
    p = {"L1": {"hash": "aaa"}, "L2": {"hash": "bbb"}}
    inc.move("quarantined", i.STAMP(i.QUARANTINE_DAY, 9, 7), "t", hold=["L1", "L2"])
    inc.move("proposed", i.STAMP(i.QUARANTINE_DAY, 9, 8), "t", proposals=p)
    stale = {"L1": {"by": "Teresa Lund", "proposal_hash": "aaa"}, "L2": {"by": "Teresa Lund", "proposal_hash": "OLD"}}
    with pytest.raises(i.IncidentError):
        inc.move("approved", i.STAMP(i.QUARANTINE_DAY, 9, 9), "t", approvals=stale)
    nameless = {"L1": {"by": "", "proposal_hash": "aaa"}, "L2": {"by": "x", "proposal_hash": "bbb"}}
    with pytest.raises(i.IncidentError):
        inc.move("approved", i.STAMP(i.QUARANTINE_DAY, 9, 9), "t", approvals=nameless)


def test_repair_needs_a_before_image_and_verification_a_matching_total():
    inc = _fresh()
    p = {"L1": {"hash": "aaa"}}
    inc.move("quarantined", i.STAMP(i.QUARANTINE_DAY, 9, 7), "t", hold=["L1"])
    inc.move("proposed", i.STAMP(i.QUARANTINE_DAY, 9, 8), "t", proposals=p)
    inc.move("approved", i.STAMP(i.QUARANTINE_DAY, 9, 9), "t", approvals={"L1": {"by": "T", "proposal_hash": "aaa"}})
    with pytest.raises(i.IncidentError):
        inc.move("repaired", i.STAMP(i.QUARANTINE_DAY, 9, 10), "t", before_image=None)
    inc.move("repaired", i.STAMP(i.QUARANTINE_DAY, 9, 10), "t", before_image={"L1": "2027-03-06"})
    with pytest.raises(i.IncidentError):
        inc.move("verified", i.STAMP(i.QUARANTINE_DAY, 9, 11), "t", verification={"independent_total_matches": False})
    with pytest.raises(i.IncidentError):
        inc.move("rolled_back", i.STAMP(i.QUARANTINE_DAY, 9, 12), "t", restored_hash="not the hash")


def test_close_needs_every_consumer_told_and_the_hold_released():
    r = i.repair_case()
    assert r["final_state"] == "closed" and r["hold_after_close"] == 0
    inc = _fresh()
    inc.move("quarantined", i.STAMP(i.QUARANTINE_DAY, 9, 7), "t", hold=["L1"])
    inc.state = "verified"
    with pytest.raises(i.IncidentError):
        inc.move("closed", i.STAMP(i.CLOSED, 10, 0), "t", notified=["c1"], released=True)
    with pytest.raises(i.IncidentError):
        inc.move("closed", i.STAMP(i.CLOSED, 10, 0), "t", notified=["c1", "c2"], released=False)


def test_the_repair_candidates_are_the_chapter_19_lines():
    a = qc.a5_last_movement()
    r = i.repair_case()
    assert r["candidate_lines"] == a["defaulted_lines"] == 137
    assert r["value_usd"] == a["defaulted_value_usd"]
    assert r["plants"] == {"P22": 59, "P25": 78}
    assert r["before"]["defaulted"]["value_pct"] == a["defaulted_value_pct"]
    assert r["before"]["independent"]["idle_lines"] == a["idle_lines_truly"] == 991
    assert r["before"]["idle"]["idle_lines"] == 991 - a["idle_lines_missed"]


def test_first_attempt_fails_the_independent_total_and_is_rolled_back():
    r = i.repair_case()
    f = r["first_attempt"]
    assert f["approvals"] == 137 and f["lines_wrong"] == 12 and f["idle_after"] == 987 and f["idle_expected"] == 991
    assert f["verification"]["left_at_default"] == 0 and not f["verification"]["independent_total_matches"]
    assert r["rollback"]["hash_matches"] and r["rollback"]["table_equals_pre_repair"]
    assert "rolled_back" in r["states_visited"]


def test_second_attempt_matches_and_only_changed_proposals_are_reapproved():
    r = i.repair_case()
    s = r["second_attempt"]
    assert s["reapproved"] == 12 and s["approvals_carried_over"] == 125
    assert s["verification"]["independent_total_matches"] and s["verification"]["sample_matches"] == 30
    assert r["after"]["defaulted"] == {"lines": 0, "value_pct": 0.0}
    assert r["after"]["idle"] == r["before"]["independent"]


def test_most_of_the_elapsed_time_was_waiting():
    d = i.repair_case()["days"]
    assert d == {"raised_to_triaged": 28, "triaged_to_closed": 3, "raised_to_closed": 31}


def test_blast_radius_from_lineage_and_register(kit):
    from haldenkit import lineage
    from tests.conftest import PIPES
    g, _ = lineage.parse_directory(PIPES)
    b = i.blast_radius(g)
    assert b["parsed_column_edges_carrying_the_field"] == 0 and b["register_readers"] == ["A5"]
    assert "rpt_board_inventory" in b["downstream_tables"] and len(b["downstream_tables"]) == 4


def test_alert_stream_is_deterministic_and_has_four_causes():
    s = i.alert_stream()
    assert len(s["alerts"]) == 960
    assert set(a["cause"] for a in s["alerts"]) == {"fault", "downstream", "planned", "noise"}
    i.alert_stream.cache_clear()
    assert len(i.alert_stream()["alerts"]) == 960


def test_each_control_reduces_the_count_in_order():
    rows = i.stages()["stages"]
    n = [r["notifications"] for r in rows]
    assert n == sorted(n, reverse=True) and n[0] == 960 and n[-1] == 72
    assert [r["stage"] for r in rows[1:]] == list(i.CONTROL_ORDER)


def test_reader_queue_before_and_after():
    st = i.stages()
    assert st["before"]["per_reader_day"] > st["after"]["per_reader_day"] * 10
    assert st["before"]["ignored_pct"] > 80 and st["after"]["ignored_pct"] == 0.0
    assert st["before"]["days_over_limit"] == 5 and st["after"]["days_over_limit"] == 0
    assert st["after"]["busiest_day"] <= 9 < i.READER_LIMIT_PER_DAY


def test_ordering_can_hide_a_second_fault_until_the_first_clears():
    b = i.blind_spot()
    assert b["second_fault_hidden_on_day_0"] and b["second_fault_visible_from_day"] == 1
    assert i.missed_by_ordering()["root_faults"] == 21


def test_repeat_incidents_are_counted():
    r = i.repeat_incidents()
    assert r["root_faults"] == 21 and r["repeat_incidents"] == 4


def test_inject_no_before_image_is_refused_and_hits_other_plants():
    x = i.inject_no_before_image()
    assert x["lines_selected_by_date"] == 145 and x["at_other_plants"] == 8 and x["written_empty"] == 8
    assert x["state_machine"].startswith("refused")


def test_inject_humans_only_notice_lets_a5_run_on_wrong_dates():
    x = i.inject_humans_only_notice()
    assert x["without_status_field"]["ran"] and x["without_status_field"]["idle_lines_seen"] == 987
    assert x["with_status_field"]["ran"] is False and x["consumers"] == 4


def test_inject_no_ordering_keeps_more_notices():
    x = i.inject_no_ordering()
    assert x["without_lineage_ordering"]["notifications"] == 208 and x["with_lineage_ordering"]["notifications"] == 72


def test_scoreboard_moves_a5_and_the_tolerances():
    s = i.scoreboard()
    assert "32 within, 2 breach, 1 not yet checked" in s["quality_tolerances"]
    assert s["agents_able_to_start"].startswith("3 of 5") and s["workflows_without_red_field"] == "3 of 6"
    assert "INC-0001" in s["quality_incidents"]


def test_standard_has_seven_clauses_and_the_cli_writes_files(tmp_path):
    assert [c["id"] for c in i.standard()["clauses"]] == [f"I{n}" for n in range(1, 8)]
    out = ch21(tmp_path)
    assert (tmp_path / "incident-states.csv").exists() and (tmp_path / "incident-standard-HAL-INC-001.md").exists()
    assert out["incidents"]["repair"]["final_state"] == "closed"
    json.dumps(out, default=str)


def test_copperfield_alert_budget():
    c = i.copperfield()
    assert c["raw_per_day"] > 40 and c["per_day"] < 5 and c["busiest_day"] <= 5

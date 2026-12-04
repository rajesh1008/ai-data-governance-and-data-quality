"""Chapter 41: retention lineage, legal holds and deletion verification (haldenkit.retention)."""
import json

from haldenkit import documents as dc
from haldenkit import retention as rt
from haldenkit.cli import ch41


def test_seed_dates_and_no_name_clash():
    assert rt.SEED == 20261069 and dc.SEED == 20261068
    days = [d.strftime("%a") for d in (rt.APPROVED, rt.HOLD, rt.CENSUS, rt.PROBE, rt.DISPOSAL, rt.RESTORE, rt.COPPERFIELD,
                                        rt.SIGNED, rt.GATE, rt.PLANNER_ANSWER)]
    assert days == ["Tue", "Mon", "Wed", "Tue", "Sat", "Thu", "Fri", "Thu", "Thu", "Tue"]
    assert rt.GATE > dc.GATE and rt.PLANNER_ANSWER == dc.OVERSHARE.date()


def test_lineage_census():
    c = rt.lineage_census()
    assert (c["batch"], c["stores"], c["objects_outside_backups"]) == (1137, 12, 23600)
    assert (c["reached_by_the_2029_job"], c["not_reached_outside_backups"], c["stores_reached"]) == (11187, 12413, 3)
    v = c["by_store"]["VS-EXIT vector index"]
    assert (v["objects"], v["people"], v["old_job_reaches"]) == (3874, 690, False)


def test_hold_resolution():
    h = rt.hold_resolution()
    assert (h["batch_people_in_scope"], h["batch_objects_in_scope_outside_backups"]) == (12, 307)
    assert (h["transcripts_in_scope"], h["transcripts_due_to_auto_delete_before_the_gate"]) == (214, 108)
    assert h["planner_answer_of_7_may_due_to_delete"] == "2030-08-05" and h["planner_answer_weekday"] == "Mon"
    assert (h["custodians_named"], h["people_who_asked_in_scope"], h["transcripts_of_custodians"], h["transcripts_of_others"]) == (9, 60, 34, 180)


def test_vector_probe():
    v = rt.vector_probe()
    assert (v["batch_chunks_not_held"], v["with_source_id"], v["without_source_id"]) == (3827, 2383, 1444)
    assert (v["found_by_probe"], v["missed_by_probe"], v["other_people_chunks_above_threshold"]) == (1376, 68, 50)
    assert v["held_chunks_exported_to_the_hold_store"] == 47 and v["after_retirement_chunks"] == 0


def test_disposal_run_keeps_logs_and_holds():
    d = rt.disposal_run()
    assert (d["people_disposed"], d["people_held"], d["objects_deleted"]) == (1125, 12, 18487)
    assert d["kept_under_their_own_class"] == {"MCP server logs (id only)": 1006, "Gateway query logs": 3800}
    assert d["objects_deleted"] + d["kept_under_their_own_class_total"] + d["held_objects_kept"] == d["objects_in_batch_outside_backups"]


def test_backups_and_restore_drill():
    b = rt.backups()
    assert b["snapshots"] == 54 and b["by_kind"]["daily"]["last_holding_the_batch_expires"] == "2030-08-24"
    assert (b["people_back_without_the_ledger"], b["people_back_with_the_ledger"]) == (1125, 0)


def test_purge_before_verification_before_gate():
    p = rt.purge_schedule()
    assert p["last_purge"] == "2030-08-04" and p["verification_runs"] == "2030-08-05" and p["before_the_gate"]


def test_state_machine_certifies_only_after_verify():
    sm = rt.state_machine()
    into_cert = [a for a, b in sm["transitions"] if b == "certified"]
    assert into_cert == ["verified"] and ("held", "hold checked") in sm["transitions"]
    assert set(a for t in sm["transitions"] for a in t) == set(sm["states"])


def test_gate_states_and_log():
    g = rt.gate_states()
    assert g["states"] == {"certified": 1119, "held": 12, "verification failed, then certified": 6}
    rows = rt.log_csv().strip().split("\n")[1:]
    assert len(rows) == 1137
    assert sum(r.endswith(",held") for r in rows) == 12 and all("E1" not in r for r in rows)


def test_injections():
    i = rt.injections()
    assert i["delete-ignores-hold"]["held_people_deleted"] == 12
    assert i["embedding-as-anonymous"]["batch_chunks_kept"] == 3827
    assert i["restore-without-ledger"]["people_resurrected"] == 1125


def test_scoreboard_and_copperfield():
    s = rt.scoreboard()
    assert s["gate_register_entries"] == 26 and s["falls_recorded"] == 5 and s["disposal_batch_certified"] == "1125 of 1137"
    g = rt.gate()
    assert (g["weekday"], g["sample"], g["checks_passed"], g["scheduled_weekday"]) == ("Thu", 20, 3, "Sat")
    c = rt.copperfield()
    assert c["weekday"] == "Fri" and len(c["places"]) == 7 and c["with_a_deletion_method"] == 5


def test_cli_writes_files(tmp_path):
    out = ch41(tmp_path, "restore-without-ledger")
    assert out["retention"]["injected"]["effect"]["people_resurrected"] == 1125
    assert (tmp_path / "retention-report.md").exists() and (tmp_path / "retention-log.csv").exists()
    json.dumps(out, default=str)

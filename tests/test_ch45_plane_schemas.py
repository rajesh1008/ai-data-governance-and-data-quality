"""Chapter 45: the architecture of the governance plane (haldenkit.plane_schemas)."""
import json
import subprocess
import sys

from haldenkit import never_list as nl
from haldenkit import plane_schemas as ps
from haldenkit.cli import ch45


def test_seed_dates_and_no_name_clash():
    assert ps.SEED == 20261073 and nl.SEED == 20261072
    days = [d.strftime("%a") for d in (ps.DRAWINGS_ASKED, ps.DRAWINGS_COUNTED, ps.WORKSHOP, ps.FIRST_VIEWS, ps.LLD_REVIEW,
                                       ps.DRILL, ps.GATE_DATE, ps.COPPERFIELD, ps.SIGNED)]
    assert days == ["Tue", "Fri", "Tue", "Thu", "Tue", "Fri", "Thu", "Fri", "Fri"]
    assert ps.DRAWINGS_ASKED > nl.GATE and ps.DRAWINGS_ASKED.isoformat() == "2031-04-22" and ps.OL_SPEC == "2-0-2"


def test_every_enforcement_point_is_on_the_plane_with_an_owner():
    assert list(ps.PEP) == list(nl.ENFORCEMENT) or set(ps.PEP) == set(nl.ENFORCEMENT)
    for p, c in ps.PEP.items():
        assert ps.C[c][2], p
    assert sorted(ps.BUNDLE_FED) == sorted(["GW", "LAYER", "ACTION", "REG", "SIGN", "MDM", "LIN"])
    assert sorted(ps.ADAPTER_FED) == ["ENV", "IDP", "WH"]


def test_drawings_census_no_diagram_shows_all_ten():
    d = ps.drawings_census()
    assert (d["diagrams"], d["places"], d["diagrams_with_all_ten"], d["most_points_on_one"]) == (31, 9, 0, 4)
    assert (d["point_pairs_total"], d["point_pairs_ever_together"], d["point_pairs_never_together"]) == (45, 15, 30)
    assert d["points_never_drawn"] == []


def test_model_is_consistent_and_hand_edits_are_found():
    assert (len(ps.C), len(ps.EDGES)) == (23, 53)
    assert ps.check_views()["findings"] == 0
    assert len(ps.FIRST_FINDINGS) == 7
    r = ps.inject_view_drift()
    assert r["findings"] == 3 and {x[0] for x in r["detail"]} == {"C1", "C2"}


def test_every_path_has_a_route_of_edges():
    for pid in nl.PATHS:
        chain = ps.route(pid)
        for a, b in zip(chain, chain[1:]):
            assert (a, b) in ps.EDGES, (pid, a, b)
    br = ps.blast_radius()
    assert br["GW"] == br["IDP"] == br["REG"] == 34 and br["SIGN"] == 16


def test_zone_loss_before_and_after_the_plan():
    assert ps.zone_loss("ca", False)["paths_unavailable"] == 40
    assert ps.zone_loss("ca", True)["path_ids"] == ["P04", "P08", "P11", "P33"]
    assert ps.zone_loss("dc", True)["paths_unavailable"] == 5


def test_latency_and_control_share():
    r, w = ps.latency("read"), ps.latency("write")
    assert r["control_hops"] == 6 and w["control_hops"] == 4
    assert r["within_budget"] and w["within_budget"]
    assert r["total_ms"]["p50"] == 482.7 and r["control_share_of_median"] == 0.109


def test_state_machines_and_guards():
    s = ps.states_summary()
    assert all(v["unreachable"] == [] for v in s.values())
    assert ps.transition_ok("definition", "proposed", "signed") and not ps.transition_ok("definition", "draft", "in force")
    assert not ps.transition_ok("delivery", "failed", "delivered")


def test_recovery_drill_misses_target_from_snapshot_and_meets_it_with_a_replica():
    d = ps.recovery_drill()
    assert d["events_lost_with_bus"] == 0 and d["decisions_without_receipt_after"] == 0
    assert d["rto_minutes_measured"] == 74.4 and d["rto_target"] == 60 and not d["rto_met_from_snapshot"]
    assert d["rto_with_replica_minutes"] == 18.1 and d["duplicates_without_ids"] == 164 and d["stored_with_event_ids"] == 4100


def test_identifiers_check_character():
    s = ps.id_check_stats()
    assert s["collisions"] == 0 and s["single_caught"] == s["single_character_errors"] == 136400
    assert s["swaps_caught"] == 3890 and s["adjacent_swaps"] == 3899
    assert ps.id_valid("DEC-" + "0123456789" + ps.check_char("0123456789")) and not ps.id_valid("XXX-0123456789A")


def test_event_versions_and_permissions():
    old = ps.SCHEMAS["request.decided"][1]
    new = dict(old); new["note"] = str
    assert ps.version_bump(old, new, "1.3.0") == "1.4.0"
    assert ps.version_bump(old, {("verdict" if k == "decision" else k): v for k, v in old.items()}, "1.3.0") == "2.0.0"
    p = ps.permission_audit()
    assert p["violations"] == [] and p["auditor_writes"] == 0 and (p["roles"], p["entities"], p["cells"]) == (6, 6, 36)


def test_idempotency_retries_receipts_reconciliation():
    a, b = ps.idempotency(True), ps.idempotency(False)
    assert a["duplicate_writes"] == 0 and b["duplicate_writes"] == b["retries"] == 210
    r = [ps.retry_storm(False), ps.retry_storm(True), ps.retry_storm(True, True)]
    assert r[2]["peak_multiple_of_baseline"] < r[0]["peak_multiple_of_baseline"] and r[2]["attempts"] < r[0]["attempts"]
    assert ps.receipts_demo()["chain_ok"] and ps.receipts_demo(tamper_at=1337)["first_bad"] == 1337
    c = ps.reconcile()
    assert c["decisions_without_receipt"] == 43 and c["after_replay"]["decisions_without_receipt"] == 0


def test_capacity_and_gate_and_scoreboard():
    cap, g, s = ps.capacity(), ps.gate(), ps.scoreboard()
    assert cap["events_per_day"] == 21926 and cap["annual_cost_total_usd"] == 58833
    assert g["entry"] == 30 and g["checks_passed"] == 3 and g["result"] == "pass with one condition" and g["weekday"] == "Thu"
    assert s["gate_register_entries"] == 30 and s["falls_recorded"] == 5 and s["findings_now"] == 0


def test_cli_writes_report_and_log(tmp_path):
    out = ch45(tmp_path, "retry-without-idempotency")
    assert out["plane"]["injected"]["effect"]["duplicate_writes_without_keys"] == 210
    assert len((tmp_path / "plane-log.csv").read_text().strip().split("\n")) == 24
    r = subprocess.run([sys.executable, "-m", "haldenkit", "ch45", "--workdir", str(tmp_path), "--inject", "breaking-event-change"],
                       capture_output=True, text=True, check=True)
    assert json.loads(r.stdout)["plane"]["injected"]["effect"]["counted_by_the_monthly_line"] == 0


def test_three_injections_fail_the_gate():
    inj = ps.injections()
    assert set(inj) == {"view-drift", "retry-without-idempotency", "breaking-event-change"}
    assert all(v["gate_check"].startswith("fails") for v in inj.values())
    assert inj["breaking-event-change"]["version_bump_required"] == "2.0.0" and inj["breaking-event-change"]["rejected_by_consumers"] == 6200

import dataclasses

from haldenkit import cli, governance as g, lineage, value as v, workflow_scoring as w
from conftest import PIPES


def _run(kit):
    graph, _ = lineage.parse_directory(PIPES)
    names, reg = g.registry_after_naming()
    return w.run_week_one(kit.db, graph, names, reg)


def test_registry_accepts_people_not_teams_or_roles():
    assert w.is_person("Walt Brubaker") and w.is_person("Teresa Lund")
    for bad in ("group finance systems", "senior analyst, Manufacturing Finance", "the P19 plant controller",
                "Operations nominee (placeholder)", "Data Platform Engineering (Ravi Sundaram)", "Walt", None, ""):
        assert not w.is_person(bad)


def test_week_one_names_three_owners_and_refuses_the_team(kit):
    r = _run(kit)
    assert r["naming"]["tables"] == 15 and r["naming"]["conversations"] == 16
    assert r["naming"]["final"] == {"accepted": 3, "declined": 2, "team offered": 0, "pending": 9, "no candidate": 1}
    assert r["naming"]["team_offers_refused"] == ["stg_inventory_q_end"]
    assert len(r["role_strings_before"]) == 2 and r["role_strings_after"] == []


def test_names_move_signable_datasets_and_agents(kit):
    r = _run(kit)
    assert r["signable_before"]["count"] == 5 and r["signable_after"]["count"] == 8
    assert r["authority_before"]["tables_without_owner"] == ["stg_inventory_q_end", "wh_inv_snapshot_daily"]
    assert r["authority_after"]["tables_without_owner"] == [] and r["authority_after"]["role_gaps"] == 4
    assert r["readiness_before"]["can_start"] == 0
    assert r["readiness_after"]["can_start"] == 2 and r["readiness_after"]["claimed_usd_startable"] == 4_200_000
    assert r["readiness_after"]["agents"]["A1"] == [] and r["readiness_after"]["agents"]["A5"] == []


def test_no_candidate_passes_before_the_names_and_three_after(kit):
    r = _run(kit)
    assert r["eligible_before"] == []
    assert r["eligible_after"] == ["C01", "C10", "C02"]
    top = r["grid_after"][0]
    assert top["cid"] == "C01" and top["total"] == 11 and top["scores"]["owned"] == 2


def test_carls_favourite_fails_three_tests_and_a_high_total_cannot_rescue_a_failed_test(kit):
    r = _run(kit)
    assert r["carl_favourite"]["failed"] == ["measurable", "bounded", "owned"]
    c05 = next(x for x in r["grid_after"] if x["cid"] == "C05")
    assert c05["total"] == 9 and not c05["eligible"] and c05["failed"] == ["frequent"]


def test_seasonality_flags_october_and_not_the_quarter_ends():
    rows = w.monthly(w.tickets())
    flagged = [s["month"] for s in w.seasonality(rows) if s["atypical"]]
    assert flagged == ["2026-10"]
    assert w.phase_effect(rows)["ratio"] > 1.4


def test_baseline_sheet_october_overstates_the_year():
    s = w.baseline_sheet(w.tickets())
    assert s["excluded_months"] == ["2026-10"]
    assert s["ordinary_month"]["engineer_hours"] == 265.8 and s["quarter_end_month"]["engineer_hours"] == 415.9
    assert s["annual_hours_like_for_like"] == 3790.0 and s["naive_annualised_hours"] == 8766.0


def test_injection_leaves_other_months_unchanged_and_is_detected():
    base, inj = w.monthly(w.tickets()), w.monthly(w.tickets(inject=("2026-05", 0.45)))
    assert [r for r in base if r["month"] != "2026-05"] == [r for r in inj if r["month"] != "2026-05"]
    assert "2026-05" in [s["month"] for s in w.seasonality(inj) if s["atypical"]]


def test_mechanism_check_passes_arc_one_and_returns_the_others():
    s, f = w.baseline_sheet(w.tickets()), w.queue_facts(w.tickets())
    probs = [w.mechanism_check(m) for m in w.mechanisms(s, f)]
    assert probs[0] == []
    assert "missing: owner" in probs[2]
    assert set(probs[3]) == {"owner is not a named person", "baseline has no number", "target has no date"}


def test_cli_ch05_runs(tmp_path):
    out = cli.ch05(tmp_path)["week_one"]
    assert out["scoreboard"]["agents_able_to_start"] == "2 of 5"
    assert out["scoreboard"]["datasets_signable"] == "8 of 20"

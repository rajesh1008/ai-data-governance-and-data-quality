"""Chapter 53: the workforce after the tools (haldenkit.skills_map)."""
import json
import subprocess
import sys

from haldenkit import skills_map as sm
from haldenkit import surface_brain as sb
from haldenkit import sector_cards as sc
from haldenkit.cli import ch53


def test_seed_dates_and_continuity_with_chapter_52():
    assert sm.SEED == 20261081 and sc.SEED == 20261080
    days = [d.strftime("%a") for d in (sm.OWEN_ASKED, sm.CENSUS_START, sm.CENSUS_DONE, sm.MAP_REVIEW, sm.JD_DEADLINE,
                                       sm.COPPERFIELD_BUILD_START, sm.COPPERFIELD_BUILD_DONE, sm.PANEL, sm.MAP_ADOPTED)]
    assert days == ["Thu", "Mon", "Fri", "Thu", "Fri", "Tue", "Fri", "Tue", "Tue"]
    assert sm.OWEN_ASKED == sc.WALKTHROUGH and sm.CENSUS_START > sc.SCHEDULE_ADOPTED
    assert sm.AS_OF.isoformat() == "2026-12-11"
    n = sm.narrative()
    assert n["census_working_days"] == n["census_working_days_check"] == 15 and n["window_days_check"] == 90


def test_every_duty_has_exactly_one_accountable_role():
    d = sm.duty_map()
    assert d["duties"] == 30 and d["one_accountable_each"] and d["accountable_total"] == 30
    assert d["kinds"] == {"owner": 10, "steward": 6, "custodian": 14}
    for k, v in sm.DUTIES.items():
        assert v[4] in sm.HOLDERS or v[4] in (sm.SP, sm.SK)
        assert v[4] not in v[5] or v[4] in (sm.ST, sm.DAE, sm.GE, sm.AE, sm.CE, sm.SP)   # a role may run what it is accountable for


def test_roles_map_to_owner_steward_custodian():
    rows = {r["role"]: r for r in sm.role_mapping()}
    assert len(rows) == 8 and set(sm.NEW_ROLES) == {"SP", "SK"}
    assert rows["SP"]["maps_to"] == "owner" and rows["SP"]["accountable"] == 2 and rows["SP"]["kinds"] == {"owner": 2}
    assert rows["SK"]["maps_to"] == "steward" and rows["SK"]["kinds"] == {"steward": 2, "custodian": 2}
    assert rows["AE"]["accountable"] == 1 and rows["AE"]["responsible"] == 4
    for r in ("ST", "GE", "DAE", "CE", "DPO"):
        assert rows[r]["duties_by_kind_match"] is True


def test_census_finds_orphans_and_single_doers():
    c = sm.census()
    assert c["window_days"] == 90 and c["with_a_doer"] == 27
    assert c["orphans"] == ["D22", "D30"] and c["event_driven_without_doer"] == ["D19"]
    assert len(c["single_doer"]) == 10 and c["doer_not_in_a_role_of_the_duty"] == []
    assert c["agent_duties"] == 9 and c["agent_duties_orphaned"] == ["D22", "D30"] and c["older_duties_orphaned"] == []
    assert c["most_duties"][0] == ("Priya Raman", 9)
    assert c["title_names_a_role_held"] == 5 and c["title_names_no_role"] == 6


def test_sponsor_plane_is_read_from_chapter_46():
    p = sm.sponsor_plane()
    assert p["active_identities"] == 14 == sb.run_chapter()["identity_plane"]["after"]["active"]
    assert p["sponsors"] == 10 and sum(p["sponsor_load"].values()) == 14
    assert p["attestations_a_year"] == 28 and p["hours_a_year_all_sponsors"] == 9.3 and p["most_loaded_sponsor_minutes_a_year"] == 120
    assert p["technical_owner_load"] == {"Hannah Voss": 7, "Ravi Sundaram": 5, "Tomás Ortega": 2} and p["technical_owner_top2_share_pct"] == 85.7
    assert p["overdue"] == ["CI", "PLT", "U4"] and len(p["attested_in_window"]) == 11


def test_tool_plane_matches_the_gateway_register():
    t = sm.tool_plane()
    assert t["tools"] == 38 and t["tools_without_owner_refused"] == 9 and t["owners"] == 5
    assert sum(t["tools_by_owner"].values()) == 29 and t["tools_by_owner"]["Joanna Kessler"] == 8


def test_skills_map_shape_and_gaps():
    m = sm.skills_map()
    assert m["skills"] == 14 and m["roles"] == 8 and m["cells"] == 112
    assert all(len(v) == 8 for v in sm.REQUIRED.values()) and all(0 <= x <= 3 for v in sm.REQUIRED.values() for x in v)
    assert m["skills_with_nobody_at_2_or_more"] == [] and m["skills_with_one_person_at_2_or_more"] == ["S08"]
    assert (m["cells_at_2_or_more"], m["cells_at_3"]) == (54, 23) and m["new_roles_skills_at_3"] == {"SP": ["S06"], "SK": ["S04", "S07", "S13"]}
    ce = next(r for r in m["roles_table"] if r["role"] == "CE")
    assert ce["assessed_holders"] == 2 and ce["skills_with_two_or_more_holders"] == 1


def test_market_facts_and_title_map():
    k = sm.market()
    assert k["dice_manager_growth_times"] == 9.9 and k["dice_engineer_growth_times"] == 6.4 and k["governance_over_tech_points"] == 26
    assert k["ai_share_2024_2025_2026"] == [5, 8, 16]
    assert k["analytics_engineer_listed_skills"] == 15 and k["analytics_engineer_listed_governance_skills"] == 0
    assert k["roles_with_no_market_title"] == ["SP", "SK"] and k["title_duties_exist"]
    assert k["iapp_types_carried_by_a_role_in_the_map"] == ["governance", "technical", "product"] and len(k["iapp_types_held_elsewhere"]) == 5
    assert all(m["mention"] <= m["postings"] for m in k["role_mentions"])
    assert [m for m in k["role_mentions"] if m["title"] == "Data Steward"][0]["share_pct"] == 68.2


def test_disputed_metric_reconciles_and_never_picks():
    d = sm.disputed_metric()
    assert d["lines"] == 480 and d["reconciles"] and d["categories_sum"] == 480
    assert (d["plant"]["on_time"], d["plant"]["of"]) == (389, 448) and d["plant"]["pct"] == 86.8
    assert (d["board"]["on_time"], d["board"]["of"], d["board"]["pct"]) == (346, 480, 72.1)
    assert (d["customer_service"]["on_time"], d["customer_service"]["pct"]) == (321, 66.9)
    assert d["plant"]["pct"] > d["board"]["pct"] > d["customer_service"]["pct"]
    assert d["held_at_customer_request"] == 32 and d["gap_plant_to_board_points"] == 14.7
    assert d["board_excluding_held"] == {"on_time": 346, "of": 448, "pct": 77.2}
    assert (d["transit_effect_points"], d["held_effect_points"], d["on_time_but_short_lines"]) == (9.6, 5.1, 25)
    assert d["board_excluding_held"]["of"] == d["plant"]["of"] and d["on_time_but_short_lines"] == d["board"]["on_time"] - d["customer_service"]["on_time"]


def test_panel_scores_and_agreement():
    p = sm.panel()
    assert p["criteria"] == 8 and p["max_per_rater"] == 16 and p["scores_compared"] == 24
    assert (p["exact_agreement"], p["exact_agreement_pct"], p["kappa"]) == (21, 87.5, 0.8) and p["within_one_point"] == 24
    assert p["rank_by_case"] == ["C", "B", "A"] and p["rank_by_keywords"] == ["A", "C", "B"] and not p["rank_agrees"]
    assert p["hired_on_case"] == ["C"]


def test_copperfield_second_reader_moves_lq6():
    before, after = sm.copperfield_roles(False), sm.copperfield_roles(True)
    assert before["duties"] == after["duties"] == 7 and before["duties_with_one_runner"] == 7 and after["duties_with_one_runner"] == 6
    assert before["lq6_runs_the_figure_when_the_builder_is_away"] == "partly" and after["lq6_runs_the_figure_when_the_builder_is_away"] == "evidenced"
    assert sm.scoreboard()["lender_questions_copperfield_evidenced"] == 6


def test_injections():
    a = sm.inject_title_assigns_duty()
    assert (a["named_by_title"], a["orphaned"], a["census_orphans"]) == (8, 22, 2) and len(a["orphaned_agent_duties"]) == 9
    b = sm.inject_key_person_leaves()
    assert b["single_doer_duties_lost"] == ["D09", "D10", "D21"] and (b["orphans_before"], b["orphans_after"]) == (2, 5)
    c = sm.inject_keywords_instead_of_case()
    assert c["hired_on_keywords"] == "A" and c["hired_on_case"] == ["C"] and c["candidate_hired_on_keywords_picks_a_winner"]


def test_timeline_sorted_and_scoreboard():
    tl = sm.timeline()
    assert [r["date"] for r in tl] == sorted(r["date"] for r in tl) and len(tl) == 10
    s = sm.scoreboard()
    assert (s["falls_recorded"], s["gate_register_entries"], s["governed_products"]) == (6, 37, 35)
    assert s["duties_in_the_map"] == 30 and s["duties_orphaned"] == 2 and s["attestations_overdue"] == 3


def test_report_and_log(tmp_path):
    out = ch53(tmp_path)
    assert (tmp_path / "skills-report.md").exists() and (tmp_path / "skills-log.csv").exists()
    lines = (tmp_path / "skills-log.csv").read_text().strip().split("\n")
    assert len(lines) == 1 + 30
    assert out["skills_map"]["scoreboard"]["roles_mapped"] == 8


def test_cli_runs_with_injection(tmp_path):
    r = subprocess.run([sys.executable, "-m", "haldenkit", "ch53", "--workdir", str(tmp_path), "--inject", "key-person-leaves"],
                       capture_output=True, text=True, check=True)
    out = json.loads(r.stdout)
    assert out["skills_map"]["injected"]["effect"]["orphans_after"] == 5


def test_plan_and_standard():
    p = sm.plan()
    assert p["to_fix"] == 12 == p["planned"] and p["all_covered"] and p["doer_not_in_a_role_of_the_duty"] == []
    assert p["single_after"] == 0 and p["orphans_after"] == 0 and p["by_first_date"] == ["D09", "D10", "D21"]
    assert p["busiest_before"] == ("Priya Raman", 9) and p["busiest_after"] == ("Priya Raman", 9)
    assert [r[0] for r in sm.STANDARD] == [f"R{i}" for i in range(1, 9)]
    assert sm.PLAN_FIRST.strftime("%a") == "Fri" and sm.PLAN_LAST.strftime("%a") == "Fri"

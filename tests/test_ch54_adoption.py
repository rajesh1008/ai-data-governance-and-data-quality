"""Chapter 54: change without theatre, adoption measured, not announced (haldenkit.adoption)."""
import json
import subprocess
import sys
from pathlib import Path

from haldenkit import adoption as ad
from haldenkit import skills_map as sm
from haldenkit.cli import ch54


def test_seed_dates_and_continuity_with_chapter_53():
    assert ad.SEED == 20261082 and sm.SEED == 20261081
    days = [d.strftime("%a") for d in (ad.WEEK1, ad.ASKED, ad.READ_DONE, ad.CHAMPIONS_READ, ad.STEERING, ad.COPPERFIELD_READ,
                                       ad.OTD_CS_PUBLISHED, ad.NEXT_READ, ad.CS_STOP, ad.SKILL_HOOK)]
    assert days == ["Mon", "Mon", "Fri", "Thu", "Thu", "Fri", "Fri", "Fri", "Fri", "Mon"]
    assert [d.strftime("%a") for d in (ad.ASKED, ad.READ_DONE, ad.CHAMPIONS_READ, ad.STEERING)] == ["Mon", "Fri", "Thu", "Thu"]
    assert ad.NEXT_READ.isoformat() == sm.NARRATIVE["next_census_read"]
    assert ad.ASKED > sm.MAP_ADOPTED and ad.AS_OF.isoformat() == "2026-12-11"
    n = ad.narrative()
    assert n["read_working_days"] == n["read_working_days_check"] == 10 and n["year_days_check"] == 364


def test_every_event_is_on_its_stated_weekday_and_inside_the_year():
    for k, (d, _) in ad.ANNOUNCEMENTS.items():
        assert 1 <= ad.week_of(d) <= ad.WEEKS
    for k, (d, _, _, _) in ad.CHANGES.items():
        assert d.strftime("%a") == "Mon" and 1 <= ad.week_of(d) <= ad.WEEKS
    assert ad.ANNOUNCEMENTS["N1"][0].strftime("%a") == "Thu"


def test_teams_and_enabled():
    assert len(ad.TEAMS) == 7 and sum(v[2] for v in ad.TEAMS.values()) == 288
    y = ad.year_measures()
    assert y["enabled"] == 288 and y["teams_with_zero_use"] == ["CS"]
    assert y["tried_in_the_year"] == 188 and y["regular_last_week"] == 140


def test_quarterly_and_the_weakest_team_becomes_the_strongest():
    q = {r["team"]: r for r in ad.quarterly()}
    assert q["MF"]["q1_regular_pct"] == 2.6 and q["MF"]["q4_regular_pct"] == 84.1
    m = ad.mf_story()
    assert m["weakest_in_q2_of_five_using_teams"] == "MF" and m["q4_rank_of_six"] == 1
    assert m["override_before_fix_pct"] == 42.2 and m["override_q4_pct"] == 9.2
    assert q["CS"]["q4_calls"] == 0 and q["CS"]["q4_override_pct"] is None


def test_announcements_bring_triers_not_regular_users():
    a = {x["id"]: x for x in ad.announcements()}
    assert (a["N1"]["tried_only_that_week"], a["N1"]["triers_regular_four_weeks_later"], a["N1"]["change"]) == (66, 3, -4)
    assert (a["N2"]["tried_only_that_week"], a["N2"]["triers_regular_four_weeks_later"], a["N2"]["change"]) == (68, 3, 2)
    assert a["N4"]["also_in_window"] == ["R1"] and a["N4"]["change"] == 25
    for x in a.values():
        assert x["triers_regular_four_weeks_later"] < x["tried_only_that_week"] / 3


def test_changes_move_regular_users():
    c = {x["id"]: x for x in ad.changes()}
    assert [c[k]["change"] for k in ("C1", "C2", "C3", "R1")] == [22, 30, 28, 23]
    assert c["R1"]["also_in_window"] == [] and c["R1"]["teams"] == ["MF"]


def test_sentiment_came_only_from_users():
    s = ad.sentiment()
    assert s["ratings"] == 1020 and s["mean"] == 4.12 and s["raters"] == 106 and s["ratings_from_customer_service"] == 0
    assert round(s["mean"], 1) == 4.1 and ad.NARRATIVE["steering_sentiment_line"] == "4.1 of 5"


def test_resistance_log_classified():
    r = ad.resistance()
    assert r["entries"] == 42 and sum(r["by_cause"].values()) == 42
    assert r["by_cause"]["readiness"] == 12 and r["by_cause"]["training"] == 4 and r["objections"] == 8
    assert len(r["mf_readiness_entries"]) == 9 and r["logged_as_training_before_week_35"] == 8
    assert r["led_to_a_change"] == ["C1", "C2", "C3", "R1"]
    assert [x[0] for x in ad.RESISTANCE] == [f"RL{i:02d}" for i in range(1, 43)]
    assert [x[1] for x in ad.RESISTANCE] == sorted(x[1] for x in ad.RESISTANCE)


def test_part_c_objections_are_answered_with_a_measure():
    o = ad.objections()
    assert [x["cause"] for x in o] == ["rebranding", "ownership", "direct-sql"]
    assert [len(x["entries"]) for x in o] == [2, 3, 3]
    assert o[2]["value"] == "0; 9 refused" and o[0]["value"] == "61 of 61"
    for x in o:
        assert x["answer"].startswith("Agree.")


def test_tutorials_against_comparison_group():
    t = ad.tutorials()
    assert (t["attendees"], t["attendees_regular"], t["comparison_group"], t["comparison_regular"]) == (58, 36, 57, 5)
    assert t["attendees_regular_pct"] == 62.1 and t["comparison_regular_pct"] == 8.8


def test_concepts_sum_to_q4_calls():
    q = {r["team"]: r for r in ad.quarterly()}
    for row in ad.concepts():
        assert sum(c["calls"] for c in row["concepts"]) == row["q4_calls"] == q[row["team"]]["q4_calls"]


def test_steward_queue_skill_files_and_copperfield():
    s = ad.steward_queue()
    assert s["stewards"] == 14 and s["regular_week_52"] == 11 and s["edited_or_rejected_pct"] == 31.8
    k = ad.skill_files()
    assert (k["changes"], k["through_review"], k["direct_edits"], k["direct_edits_after_hook"]) == (44, 38, 6, 0)
    c = ad.copperfield()
    assert c["certificates"] == 4 and c["built_by_second_reader"] == 3 and c["built_by_marta"] == ["December 2032"]


def test_injections():
    a = ad.inject_script_user()
    assert a["rank_by_calls_q4"][0] == "PROC" and a["flagged"] and a["top_person"] == ad.SCRIPT_USER
    assert a["top_person_share_of_team_calls_pct"] == 78.8 and a["q4_regular_pct_after"] - a["q4_regular_pct_before"] < 5
    b = ad.inject_tried_as_adopted()
    assert (b["tried_pct"], b["regular_last_week_pct"], b["gap_points"]) == (65.3, 48.6, 16.7)
    c = ad.inject_resistance_as_training()
    assert c["entries_routed_to_training"] == 42 and c["readiness_entries_unaddressed"] == 12 and not c["mf_fix_found"]
    assert (c["mf_regular_before_fix"], c["mf_regular_week_52_with_fix"]) == (13, 34)


def test_timeline_sorted_and_scoreboard():
    tl = ad.timeline()
    assert [r["date"] for r in tl] == sorted(r["date"] for r in tl) and len(tl) == 17
    s = ad.scoreboard()
    assert (s["falls_recorded"], s["gate_register_entries"], s["governed_products"]) == (6, 37, 35)
    assert s["regular_users_week_52"] == 140 and s["teams_with_zero_use"] == 1 and s["resistance_entries_classified"] == 42
    assert s["sentiment_line_in_steering_pack"] == "removed"


def test_report_and_log(tmp_path):
    out = ch54(tmp_path)
    assert (tmp_path / "adoption-report.md").exists() and (tmp_path / "adoption-log.csv").exists()
    lines = (tmp_path / "adoption-log.csv").read_text().strip().split("\n")
    assert len(lines) == 1 + 7 * 52
    assert out["adoption"]["scoreboard"]["enabled"] == 288


def test_cli_runs_with_injection_and_makefile_target(tmp_path):
    r = subprocess.run([sys.executable, "-m", "haldenkit", "ch54", "--workdir", str(tmp_path), "--inject", "script-user"],
                       capture_output=True, text=True, check=True)
    out = json.loads(r.stdout)
    assert out["adoption"]["injected"]["effect"]["flagged"] is True
    mk = (Path(__file__).resolve().parents[1] / "Makefile").read_text()
    assert "ch54:" in mk and "haldenkit ch54" in mk

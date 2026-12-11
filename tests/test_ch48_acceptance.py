"""Chapter 48: sprints with vendors and IT, ready, done and accepted (haldenkit.acceptance)."""
import json
import subprocess
import sys

from haldenkit import acceptance as ac
from haldenkit import vendor_eval as ve
from haldenkit.cli import ch48


def test_seed_dates_and_no_name_clash():
    assert ac.SEED == 20261076 and ve.SEED == 20261075
    days = [d.strftime("%a") for d in (ac.SPRINT19[0], ac.SPRINT19[1], ac.SPRINT_PLAN, ac.SESSION, ac.REVIEW19, ac.DEPLOY19, ac.FOUND,
                                       ac.GATE33, ac.DOD_REWRITTEN, ac.REVIEW_DONE, ac.SIGNED, ac.GATE34, ac.CP2[0], ac.CP2[1],
                                       ac.COPPERFIELD, ac.ACCEPTED_CP2, ac.GATE35, ac.BOARD, ac.CONDITION_EXPIRES, ac.LW_CONTRACT_ENDS)]
    assert days == ["Mon", "Fri", "Mon", "Wed", "Fri", "Mon", "Wed", "Thu", "Tue", "Wed", "Thu", "Fri", "Mon", "Thu", "Fri", "Thu",
                    "Fri", "Thu", "Fri", "Wed"]
    assert ac.SPRINT_PLAN == ve.SPRINT_PLAN and ac.GATE35 == ve.DIRECT_LINE_ENDS
    assert (ac.GATE35 - ac.SPRINT_PLAN).days == 32


def test_three_definitions_have_the_shape_the_chapter_states():
    assert (len(ac.READY), len(ac.DONE), len(ac.ACCEPTED), len(ac.LATTICEWORK_DOD)) == (6, 9, 4, 5)
    assert "Skills and instruction files" in ac.DONE["D6"] and "previous version" in ac.DONE["D6"]
    assert "not approved" in ac.ACCEPTED["A4"] and ac.LATTICEWORK_DOD[-1] == "Deployed to production"
    assert "copy" in ac.DONE["D9"]


def test_sprint19_eleven_stories_three_not_done():
    s = ac.sprint19_check()
    assert (s["stories"], s["done_under_latticework_dod"], s["done_under_hal_dod"]) == (11, 11, 8)
    assert s["not_done"] == ["LW-19-06", "LW-19-07", "LW-19-09"] and s["missing_lines_total"] == 8
    assert ac.check_story("LW-19-07")["missing"] == ["D3", "D4", "D5", "D6", "D7", "D8"]


def test_the_fall():
    f = ac.fall()
    assert f["corrections_written"] == 1236 == 702 + 534
    assert (f["review"]["approved"], f["review"]["reversed"], f["review"]["per_steward_day"]) == (1209, 27, 61.8)
    assert f["per_record_receipts"] == 0 and f["approvals_recorded"] == 1 and f["share_wrong_pct"] == 2.2
    assert [r["weekday"] for r in f["runs"]] == ["Mon", "Tue"]


def test_skill_against_previous_version_not_only_a_bar():
    s = ac.skill_ci()
    assert (s["v1.3"]["right"], s["v1.4"]["right"]) == (57, 51)
    assert s["v1.4_passes_absolute_bar"] is True and s["broken_by_v1.4"] == 9 and s["fixed_by_v1.4"] == 3
    assert s["v1.3"]["right"] - s["v1.4"]["right"] == s["broken_by_v1.4"] - s["fixed_by_v1.4"]


def test_ready_check_and_acceptance_records():
    r = ac.ready_check_cp1()
    assert (r["proposed"], r["ready"]) == (9, 7) and r["not_ready"] == {"CP-08": ["R3"], "CP-09": ["R1"]}
    recs = ac.acceptance_records()
    assert sum(x["accepted"] for x in recs) == ac.scoreboard()["stories_accepted_on_a_record_after"] == 20
    assert [x["stories"] for x in recs] == [7, 9, 8] and set(recs[0]["returned"]) == {"CP-04", "CP-06"}


def test_record_example_has_every_done_line_and_a_digest():
    rec = ac.acceptance_record_example()
    assert all(d in rec for d in ac.DONE) and len(rec["digest"]) == 16
    assert rec["acceptor_named_at_ready"].startswith("Teresa Lund") and "entry 35" in rec["not_decided_here"]
    assert "186 of 200" in rec["D2"]


def test_gap_and_gates():
    g = ac.gap()
    assert g["hours_from_accepted_to_gate"] == 23 and len(g["the_gate_asked_what_acceptance_does_not"]) == 5
    gs = ac.gates()
    assert [x["entry"] for x in gs] == [33, 34, 35] and [x["weekday"] for x in gs] == ["Thu", "Fri", "Fri"]
    assert gs[2]["condition_expires"] == "2031-11-28"


def test_scoreboard_and_timeline():
    s = ac.scoreboard()
    assert (s["falls_recorded"], s["gate_register_entries"], s["coral_lines"]) == (6, 35, 0)
    t = ac.timeline()
    assert len(t) == 17 and t[0]["date"] == "2031-09-22" and t[-1]["date"] == "2031-11-20"
    assert [x["date"] for x in t] == sorted(x["date"] for x in t)


def test_injections():
    i = ac.injections()
    assert i["done-without-never-list-test"]["hal_dod"] == "Not Done" and i["done-without-never-list-test"]["latticework_lines_met"] == "5 of 5"
    assert i["demo-as-acceptance"]["result"] == "refused" and len(i["demo-as-acceptance"]["fails"]) == 3
    k = i["skill-bump-without-baseline"]
    assert k["absolute_bar_only"]["result"] == "pass" and k["against_v1.3"]["regressions"] == 9


def test_copperfield():
    c = ac.copperfield()
    assert c["weekday"] == "Fri" and c["minutes"] == 40 and len(c["three_lines"]) == 3 and c["signed_by"] == "Paul Brenner"


def test_cli_writes_report_and_log(tmp_path):
    out = ch48(tmp_path)
    assert out["acceptance"]["seed"] == 20261076
    log = (tmp_path / "acceptance-log.csv").read_text().splitlines()
    assert len(log) == 12 and log[7].startswith("LW-19-07,Done,Not Done,D3 D4 D5 D6 D7 D8")
    assert "Sprint 19: 11 stories" in (tmp_path / "acceptance-report.md").read_text()


def test_cli_injection_via_subprocess(tmp_path):
    r = subprocess.run([sys.executable, "-m", "haldenkit", "ch48", "--workdir", str(tmp_path), "--inject", "skill-bump-without-baseline"],
                       capture_output=True, text=True, check=True)
    j = json.loads(r.stdout)
    assert j["acceptance"]["injected"]["effect"]["against_v1.3"]["fixed"] == 3


def test_deterministic():
    assert json.dumps(ac.run_chapter(), default=str) == json.dumps(ac.run_chapter(), default=str)

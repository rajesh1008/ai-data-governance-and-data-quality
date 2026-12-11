"""Chapter 57: the twelve-month roadmap (haldenkit.roadmap)."""
import json
import subprocess
import sys

from haldenkit import board_pack as bp
from haldenkit import roadmap as rm
from haldenkit.cli import ch57


def test_seed_and_continuity():
    assert rm.SEED == 20261085 and bp.SEED == 20261084 and rm.AS_OF.isoformat() == "2026-12-12"
    assert rm.BOARD_MAY == bp.BOARD and rm.BOARDS[:2] == [bp.BOARD_AUG, bp.BOARD_NOV] and rm.REGISTER_NOW == 39


def test_calendar_weekdays():
    assert rm.START.strftime("%a") == "Mon" and rm.DAY30.strftime("%a") == "Tue" and (rm.DAY30 - rm.START).days == 29
    assert [b.strftime("%a") for b in rm.BOARDS] == ["Thu"] * 4 and rm.END.isoformat() == "2034-05-18"
    for x in rm.items():
        assert x["start"].weekday() < 5 and x["due"].weekday() < 5


def test_packs_match_chapter_56_schedule():
    due = {r["id"]: r["due"] for r in bp.schedule()["rows"]}
    titles = {x["title"]: x["due"].isoformat() for x in rm.items()}
    for b, d in due.items():
        assert any(b in t and v == d for t, v in titles.items()), b


def test_clean_plan_passes_checker():
    assert rm.check() == []


def test_summary_counts():
    s = rm.summary()
    assert (s["items"], s["gates"], s["builder_days"]) == (24, 5, 35.0)
    assert (s["first30_items"], s["first30_days"], s["first30_gates"]) == (9, 12.5, 1)
    assert (s["register_now"], s["register_projected"]) == (39, 44)


def test_register_projection_sequential():
    r = rm.register_projection()
    assert [x["entry"] for x in r] == [40, 41, 42, 43, 44]
    assert all(x["stops"] for x in r)


def test_first30_detail():
    f = rm.first30()
    assert [x["id"] for x in f] == [f"R0{i}" for i in range(1, 10)]
    assert f[-1]["day"] == 30 and f[-1]["weekday"] == "Tue"


def test_slack_tightest():
    s = rm.slack()
    assert s["R08"] == 0 and s["R09"] == 2 and s["R06"] == 3


def test_dependents():
    assert rm.dependents("R05") == ["R06", "R09", "R14", "R15", "R21", "R22", "R23", "R24"]
    assert rm.dependents("R03") == ["R07", "R08", "R09"]


def test_load_under_capacity():
    l = rm.load()
    assert l["2033-06"] == 8.46 and max(l.values()) <= rm.CAPACITY == 8.5
    assert abs(sum(l.values()) - 35.0) < 0.05


def test_conditions_open_by_board():
    assert [c["open"] for c in rm.conditions_open()] == [11, 5, 0, 0, 0]


def test_owner_must_be_person():
    its = rm.items(); its[0]["owner"] = "Data Office"
    assert any("not a named person" in e for e in rm.check(its))


def test_inject_dependency_after():
    e = rm.inject_dependency_after()
    assert e["refused"] and e["slack_R07"] == -5 and e["dependents"] == ["R07", "R08", "R09"]


def test_inject_no_stop_rule():
    e = rm.inject_no_stop_rule()
    assert e["refused"] == ["R06: gate 40 has no rule for what stops if it fails"] and len(e["dependents"]) == 7


def test_inject_capacity_blind():
    e = rm.inject_capacity_blind()
    assert (e["june_before"], e["june_after"]) == (8.46, 8.86) and e["refused"]


def test_cli_and_determinism(tmp_path):
    a = ch57(tmp_path, "no-stop-rule"); b = ch57(tmp_path)
    assert a["roadmap"]["injected"]["inject"] == "no-stop-rule"
    assert json.dumps(b["roadmap"], default=str) == json.dumps(rm.run_chapter(), default=str)
    assert (tmp_path / "roadmap.csv").read_text().count("\n") == 25
    p = subprocess.run([sys.executable, "-m", "haldenkit", "ch57", "--workdir", str(tmp_path), "--inject", "capacity-blind"], capture_output=True, text=True)
    assert p.returncode == 0 and "capacity" in p.stdout

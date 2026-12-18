"""Chapter 58 (draft kit): the outcome ledger beside the roadmap (haldenkit.outcome_ledger)."""
import json
import subprocess
import sys

from haldenkit import outcome_ledger as ol
from haldenkit import roadmap as rm
from haldenkit.cli import ch58


def test_seed_and_continuity():
    assert ol.SEED == 20261086 and rm.SEED == 20261085 and ol.AS_OF.isoformat() == "2026-12-12"
    assert ol.SIGNED == rm.SIGNED and ol.REVIEW.isoformat() == "2034-05-18" and ol.REVIEW.strftime("%a") == "Thu"


def test_one_row_per_roadmap_item():
    rows = ol.ledger()
    assert [r["id"] for r in rows] == [x["id"] for x in rm.items()] and len(rows) == 24


def test_plan_column_is_signed_plan():
    pd = {x["id"]: x["due"] for x in rm.items()}
    assert all(r["planned"] == pd[r["id"]] for r in ol.ledger())


def test_clean_ledger_passes_checker():
    assert ol.check(ol.ledger()) == []


def test_actuals_are_weekdays_and_not_before_plan():
    for r in ol.ledger():
        if r["actual"] is not None:
            assert r["actual"].weekday() < 5 and r["actual"] >= r["planned"] and r["actual"] <= ol.REVIEW


def test_no_delivery_before_a_dependency():
    by = {r["id"]: r for r in ol.ledger()}
    for x in rm.items():
        a = by[x["id"]]["actual"]
        for d in x["depends"]:
            assert a is None or (by[d]["actual"] is not None and by[d]["actual"] <= a), (x["id"], d)


def test_slip_is_working_days():
    for r in ol.ledger():
        if r["actual"] is not None:
            assert r["slip"] == rm.workdays(r["planned"], r["actual"]) and 0 <= r["slip"] <= ol.MAX_SLIP


def test_signature_on_planned_day():
    r = ol.ledger()[0]
    assert r["id"] == "R01" and r["actual"] == rm.SIGNED and r["slip"] == 0


def test_add_workdays_skips_weekend():
    fri = rm.START + __import__("datetime").timedelta(days=4)
    assert fri.strftime("%a") == "Fri" and ol.add_workdays(fri, 1).strftime("%a") == "Mon"


def test_quarter_labels():
    assert ol.quarter(rm.START) == "2033-Q2" and ol.quarter(ol.REVIEW) == "2034-Q2"


def test_summary_adds_up():
    s = ol.summary()
    assert s["items"] == 24 and s["delivered"] + s["open"] == 24 and s["on_time"] + s["late"] == s["delivered"]
    assert s["errors"] == 0


def test_by_quarter_adds_up():
    q = ol.by_quarter()
    assert sum(v["planned"] for v in q.values()) == 24
    for v in q.values():
        assert v["on_time"] + v["late"] + v["open"] == v["planned"]


def test_gates_and_register():
    g = ol.gates_run()
    assert g["planned"] == [40, 41, 42, 43, 44] and set(g["run"]) <= set(g["planned"])
    assert g["register_at_review"] == rm.REGISTER_NOW + len(g["run"])


def test_injection_silent_drop():
    e = ol.inject_silent_drop()
    assert e == [f"O1 {r['id']}: planned item has no ledger row" for r in ol.ledger() if r["actual"] is None]
    assert len(e) == ol.summary()["open"]


def test_injection_hindsight_replan():
    e = ol.inject_hindsight_replan()
    assert len(e) == ol.summary()["late"] and all(x.startswith("O2 ") for x in e)


def test_injection_benefit_before_delivery():
    e = ol.inject_benefit_before_delivery()
    assert e and all(x.startswith("O3 ") for x in e)


def test_cli_and_determinism(tmp_path):
    a = ch58(tmp_path, "silent-drop"); b = ch58(tmp_path)
    assert a["inject"] == "silent-drop" and "inject" not in b
    assert json.dumps(b, default=str) == json.dumps(ol.run_chapter(), default=str)
    assert (tmp_path / "outcome-ledger.csv").read_text().count("\n") == 25
    p = subprocess.run([sys.executable, "-m", "haldenkit", "ch58", "--workdir", str(tmp_path), "--inject", "hindsight-replan"], capture_output=True, text=True)
    assert p.returncode == 0 and "HAL-OUT-001" in p.stdout and "O2 " in p.stdout
    assert '"ch01"' not in p.stdout and "consign" not in p.stdout.lower()


# run70: story span and gate history
def test_story_span_is_thirty_one_quarters():
    from haldenkit import outcome_ledger as ol
    assert ol.quarters_spanned() == 31
    assert ol.quarter(ol.STORY_START) == "2026-Q4" and ol.quarter(ol.STORY_END) == "2034-Q2"


def test_gate_history_ordered_and_complete():
    from haldenkit import outcome_ledger as ol
    assert ol.check_gate_history() == []
    gates = [g for _, g, _, _ in ol.GATE_HISTORY]
    assert gates == sorted(gates) and gates[-1] == 39
    assert {c for c, *_ in ol.GATE_HISTORY} >= set(range(32, 52))


def test_gate_history_check_catches_shrink():
    from haldenkit import outcome_ledger as ol
    bad = list(ol.GATE_HISTORY)
    bad[5] = (bad[5][0], 10, bad[5][2], bad[5][3])
    assert any("shrank" in e for e in ol.check_gate_history(bad))

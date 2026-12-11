"""Chapter 49: after the vendor leaves, managed service or hand-over (haldenkit.handover)."""
import datetime as dt
import json
import subprocess
import sys

from haldenkit import acceptance as ac
from haldenkit import handover as ho
from haldenkit.cli import ch49


def test_seed_dates_and_continuity_with_chapter_48():
    assert ho.SEED == 20261077 and ac.SEED == 20261076
    assert ho.BOARD == ac.BOARD and ho.LW_ENDS == ac.LW_CONTRACT_ENDS
    assert (ho.LW_ENDS - ho.BOARD).days == 41
    days = [d.strftime("%a") for d in (ho.BOARD, ho.DECISION, ho.DAY1, ho.ADDENDUM, ho.INVENTORY_DONE, ho.NEXT_BOARD, ho.LW_ENDS,
                                       ho.INC0007, ho.DAY90, ho.GATE36, ho.FIRST_LIVE_REFRESH)]
    assert days == ["Thu", "Fri", "Mon", "Fri", "Wed", "Thu", "Wed", "Mon", "Sat", "Fri", "Tue"]
    assert ho.day_no(ho.DAY1) == 1 and ho.day_no(ho.LW_ENDS) == 31 and ho.day_no(ho.DAY90) == 90 and ho.day_no(ho.FIRST_LIVE_REFRESH) == 107
    assert ho.on_day(90) == ho.DAY90 and (ho.DAY90 - ho.DAY1).days == 89


def test_board_has_fourteen_items_and_five_proofs():
    assert len(ho.ITEMS) == 14 and len(ho.PROOFS) == 5 and len(ho.STATES) == 5
    assert list(ho.ITEMS) == [f"H{n:02d}" for n in range(1, 15)]
    for i, v in ho.ITEMS.items():
        assert v[6] and v[7] and v[8], i                       # an owner, an operator and a second for every item


def test_board_on_days_0_30_60_90():
    s = {b["day"]: b for b in ho.snapshots()}
    assert s[0]["counts"]["V"] == 14 and len(s[0]["open"]) == 14
    assert s[30]["counts"] == {"V": 1, "W": 0, "J": 2, "H": 10, "M": 1} and s[30]["open"] == ["H05", "H12", "H13"]
    assert s[60]["counts"] == {"V": 1, "W": 0, "J": 1, "H": 11, "M": 1} and s[60]["open"] == ["H05", "H12"]
    assert s[90]["counts"] == {"V": 0, "W": 0, "J": 1, "H": 12, "M": 1} and s[90]["open"] == ["H12"]


def test_a_state_can_go_backwards():
    assert ho.state("H02", 30) == "H" and ho.state("H02", 36) == "J" and ho.state("H02", 43) == "H"
    assert [(r["item"], r["proof"], r["day"]) for r in ho.regressions()] == [("H14", "T3", 22), ("H02", "T3", 36)]
    assert ho.state("H14", 22) == "J" and ho.state("H14", 26) == "J" and ho.state("H14", 30) == "H"


def test_h05_is_held_back_by_t1_however_many_later_proofs_pass():
    assert ho.proofs_at("H05", 45)["T2"] is True and ho.state("H05", 45) == "V"
    assert ho.blocked(45)[0]["item"] == "H05" and ho.blocked(45)[0]["held_back_by"] == "T1"
    assert ho.state("H05", 61) == "J" and ho.state("H05", 82) == "H"
    assert ho.on_day(61) == dt.date(2032, 1, 30)


def test_h12_stays_open_until_a_live_run():
    assert ho.state("H12", 90) == "J" and ho.proofs_at("H12", 90)["T3"] is False
    assert ho.state("H12", 107) == "H" and ho.on_day(107) == ho.FIRST_LIVE_REFRESH


def test_the_rule_for_managed_service_or_ownership():
    d = {x["item"]: x["mode"] for x in ho.decisions()}
    assert d["H06"] == "managed service" and sum(1 for m in d.values() if m == "managed service") == 1
    assert sum(1 for m in d.values() if m == "ownership") == 13
    assert ho.decide("H06", holds_switch=False)["mode"] == "neither"
    assert "switch" in ho.decide("H06", holds_switch=False)["reason"]
    assert ho.decide("H01", holds_evidence=False)["mode"] == "neither"


def test_tickets_duties_and_assets():
    t = ho.ticket_history()
    assert (t["tickets"], t["out_of_hours"], t["paged_by_rule"], t["waited_until_morning"], t["vendor_only"], t["vendor_only_pct"]) == (214, 19, 10, 9, 47, 22.0)
    d = ho.duty_scan()
    assert (d["duties_found"], d["in_a_runbook"], len(d["not_in_any_runbook"])) == (10, 5, 5)
    assert d["in_the_vendors_name"] == ["A01", "A02", "A03", "A04"] and d["assets"] == 9
    assert ho.DUTIES_DUE["D07"].strftime("%a") == "Fri" and ho.DUTIES_DUE["D09"] == ho.DAY90


def test_rota_arithmetic_follows_the_25_percent_rule():
    r = ho.rota()
    assert r["share_of_time_on_call_pct"] == 25.0 and r["within_25_pct_rule"] and r["events_per_person_a_year"] == 2.5
    assert ho.rota(people=8, secondary=True)["within_25_pct_rule"] and not ho.rota(people=4, secondary=True)["within_25_pct_rule"]
    assert ho.rota(people=3)["within_25_pct_rule"] is False


def test_runbook_cold_reads_and_procedures():
    r = ho.runbook_check()
    a, b = r["cold_reads"]
    assert (a["steps"], a["ran_as_written"], a["fixed"], a["needed_the_vendor"], a["pass"]) == (94, 71, 15, 8, False)
    assert (b["steps"], b["ran_as_written"], b["fixed"], b["needed_the_vendor"], b["pass"]) == (103, 98, 5, 0, True)
    assert (a["ran_as_written_pct"], b["ran_as_written_pct"]) == (75.5, 95.1) and b["steps"] - a["steps"] == 9
    assert (r["sections"], r["vendor_only_procedures"], r["written_by_day_30"], r["written_by_day_60"], r["unwritten_at_inc0007"]) == (10, 12, 9, 12, 3)


def test_inc0007_times_hold_together():
    i = ho.inc0007()
    assert i["weekday"] == "Mon" and i["alert"] == "03:12" and i["finished"] == "04:09"
    start = dt.datetime(2032, 1, 5, 1, 0)
    assert start + dt.timedelta(minutes=132) == dt.datetime(2032, 1, 5, 3, 12)
    assert dt.datetime(2032, 1, 5, 3, 28) + dt.timedelta(minutes=41) == dt.datetime(2032, 1, 5, 4, 9)
    assert ho.day_no(ho.INC0007) == 36


def test_refresh_calendar_avoids_close_windows_and_holidays():
    rows = ho.refresh_calendar()
    assert len(rows) == 7 and not any(r["in_close_window"] or r["on_holiday"] for r in rows)
    assert {r["artefact"]: r["first_2032"] for r in rows}["Duplicate-supplier threshold review"] == "2032-03-16"
    assert ho.in_close_window(dt.date(2032, 1, 5)) and not ho.in_close_window(dt.date(2032, 1, 13))
    assert ho.nth_weekday(2031, 12, 1, 3) == dt.date(2031, 12, 16)


def test_clauses_gate_and_scoreboard():
    c = ho.clause_status()
    assert (c["clauses"], c["before_present"], c["before_partial"], c["after_present"], c["declined"], c["day"]) == (8, 0, 1, 7, ["H8"], 5)
    g = ho.gate36()
    assert g["entry"] == 36 and g["weekday"] == "Fri" and g["plan_day"] == 89 and "one condition" in g["result"]
    s = ho.scoreboard()
    assert (s["falls_recorded"], s["gate_register_entries"], s["open_handover_items_before"], s["open_handover_items_day_90"]) == (6, 36, 14, 1)
    assert (s["vendor_in_a_name_not_halden"], s["after"]) == (4, 0)
    assert s["days_from_board_to_last_open_item"] == 117 and s["managed_service_term_months"] == 12
    assert [d.strftime("%a") for d in (ho.STANDARD_DRAFTED, ho.RUNBOOK_DRAFT, ho.TICKET_READ[0], ho.TICKET_READ[1])] == ["Mon", "Thu", "Mon", "Fri"]
    assert ho.day_no(ho.RUNBOOK_DRAFT) == 11


def test_timeline_in_order_and_copperfield():
    t = ho.timeline()
    assert [x["date"] for x in t] == sorted(x["date"] for x in t) and t[0]["date"] == "2031-11-20" and t[-1]["date"] == "2032-03-16"
    c = ho.copperfield()
    assert c["weekday"] == "Fri" and c["minutes_total"] == 60 and c["in_the_consultants_name_or_head"] == 3


def test_injections():
    i = ho.injections()
    assert i["feature-code-in-vendor-repository"]["state_on_that_day"] == "V" and i["feature-code-in-vendor-repository"]["closed_on_day"] == 61
    assert len(i["duty-not-in-runbook"]["not_in_any_runbook"]) == 5
    o = i["one-name-three-items"]
    assert o["over_the_limit"] == {"Priya Raman": ["H02", "H05", "H07", "H11", "H12"]} and o["max_after"] == 3


def test_cli_writes_report_and_log(tmp_path):
    out = ch49(tmp_path)
    assert out["handover"]["seed"] == 20261077
    log = (tmp_path / "handover-log.csv").read_text().splitlines()
    assert len(log) == 15 and log[6].startswith('H06,"MDM hub connector adaptation",V,M,M,M')
    assert "Hand-Over Board: 14 items" in (tmp_path / "handover-report.md").read_text()


def test_cli_injection_via_subprocess(tmp_path):
    r = subprocess.run([sys.executable, "-m", "haldenkit", "ch49", "--workdir", str(tmp_path), "--inject", "one-name-three-items"],
                       capture_output=True, text=True, check=True)
    assert json.loads(r.stdout)["handover"]["injected"]["effect"]["max_after"] == 3


def test_deterministic():
    assert json.dumps(ho.run_chapter(), default=str) == json.dumps(ho.run_chapter(), default=str)

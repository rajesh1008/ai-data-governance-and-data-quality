"""Chapter 56: the board pack (haldenkit.board_pack)."""
import json
import subprocess
import sys

from haldenkit import adoption as ad
from haldenkit import assurance_pack as ap
from haldenkit import board_pack as bp
from haldenkit import costing as co
from haldenkit.cli import ch56


def test_seed_dates_weekdays_and_continuity():
    assert bp.SEED == 20261084 and ap.SEED == 20261083 and bp.AS_OF.isoformat() == "2026-12-12"
    days = [d.strftime("%a") for d in (bp.FEB_PACK_SENT, bp.FEB_BOARD, bp.DOROTHY_ASKED, bp.AUDIT_START, bp.AUDIT_DONE, bp.AUDIT_REPORTED, bp.DESIGN,
                                       bp.STANDARD_SIGNED, bp.FROZEN, bp.READ_DAY, bp.PACK_SENT, bp.BOARD, bp.BOARD_AUG, bp.BOARD_NOV)]
    assert days == ["Thu", "Thu", "Thu", "Mon", "Wed", "Thu", "Mon", "Fri", "Tue", "Wed", "Thu", "Thu", "Thu", "Thu"]
    assert bp.DOROTHY_ASKED == ap.COMMITTEE and bp.DOROTHY_ASKED > bp.FEB_BOARD
    for e in bp.timeline():
        assert e["date"] >= bp.FEB_PACK_SENT.isoformat()


def test_the_february_paper_audit():
    f = bp.feb_audit()
    assert (f["pages"], f["numbers"]) == (19, 83) and sum(f["by_page"]) == 83
    assert (f["owner"], f["baseline"], f["status"], f["gate"], f["all_four"]) == (29, 24, 8, 3, 0)
    assert (f["carried"], f["merged"], f["cut"]) == (30, 24, 29) and f["carried"] + f["merged"] + f["cut"] == 83
    assert f["cut_reasons"] == {"no owner could be named": 14, "no baseline could be found": 9, "decoration or duplicate in another unit": 6}
    assert (f["repeated"], f["reworded"], f["baseline_moved"]) == (34, 6, 9)
    assert bp.feb_paper() == bp.feb_paper()


def test_cut_lines_lack_what_the_reason_says():
    for r in bp.feb_paper():
        if r["reason"] == "no owner could be named":
            assert not r["owner"]
        if r["reason"] == "no baseline could be found":
            assert not r["baseline"]


def test_register_every_line_has_all_four_fields():
    assert len(bp.LINES) == 30 and sum(1 for l in bp.LINES if l["board"]) == 12
    for l in bp.LINES:
        assert bp.check_line(l) == [], l["id"]
    assert len({l["id"] for l in bp.LINES}) == 30
    assert {l["page"] for l in bp.LINES} == {1, 2, 3, 4, 5, 6} and all(l["page"] == 1 for l in bp.LINES if l["board"])


def test_builder_prints_and_the_layout_is_six_pages():
    b = bp.build()
    assert b["printed"] and b["refused"] == [] and b["layout"]["pages"] == 6 and b["layout"]["fits"]
    assert all(v <= 46 for v in b["layout"]["lines_used"].values())


def test_statuses_and_gates_counted():
    s = bp.board_summary()
    assert (s["records"], s["claims"]) == (7, 5)
    assert s["board_status"]["Claimed"] == 2 and s["board_status"]["Measured in production"] == 2 and s["board_status"]["Tested on our metadata and lineage"] == 1
    assert s["all_status"]["Claimed"] == 4 and s["gates"]["board_open"] == 11 and s["gates"]["pack_complete"] == 5
    assert bp.scoreboard()["gate_register_entries"] == 39


def test_derived_lines_take_the_weakest_input():
    b05 = next(l for l in bp.LINES if l["id"] == "B05")
    assert bp._weakest(b05["inputs"]) == "Claimed" == b05["status"]
    assert bp._weakest(["Record", "Record"]) == "Record"
    m = bp.money()
    assert m["surplus"] == round(m["value_base"] - m["run_cost"], 2) == 623_163.37


def test_money_ties_to_the_costing_module():
    t = co.ledger_totals()
    m = bp.money()
    assert (m["run_cost"], m["range_low"], m["range_high"]) == (t["base"], t["low"], t["high"])
    assert m["model_calls"] == co.latticework_compare()["halden"]["M1"] and m["saving"] == co.latticework_compare()["saving_a_year"]
    assert m["value_base"] == co.worth_it()["value_total_base"] and next(l for l in bp.LINES if l["id"] == "S03")["num"] == co.allocate()["unallocated_shared"]
    assert next(l for l in bp.LINES if l["id"] == "B11")["num"] == co.cost_per_outcome()[0]["per_outcome_base"]
    assert m["under_budget_pct"] == 6.0 and m["under_high_pct"] == 10.8


def test_continuity_numbers_tie_to_earlier_chapters():
    inv = next(l for l in bp.LINES if l["id"] == "B01")
    assert inv["num"] == ap.figure()["value_usd"] and next(l for l in bp.LINES if l["id"] == "S05")["num"] == ap.figure()["eo_reserve_usd"]
    assert next(l for l in bp.LINES if l["id"] == "B12")["num"] == ap.reproduction()["committee_seconds"]
    o = ap.owasp_map()
    assert next(l for l in bp.LINES if l["id"] == "B10")["num"] == o["covered"] and next(l for l in bp.LINES if l["id"] == "S13")["num"] == o["passed"]
    assert ad.SEED == 20261082


def test_open_conditions_match_the_schedule():
    s = bp.schedule()
    assert len(s["rows"]) == 11 and s["open_at_may"] == 11 and s["august"] == 6 and s["november"] == 5 and s["open_at_august"] == 5 and s["open_at_november"] == 0
    assert all(r["weekday"] == "Fri" for r in s["rows"]) and s["total_days"] == 13.5
    assert {r["id"] for r in s["rows"]} == {l["id"] for l in bp.LINES if l["board"] and l["gate"] == "PO"}
    assert max(r["due"] for r in s["rows"]) < bp.BOARD_NOV.isoformat()
    assert s["all_within_limit"] and s["limit"] == "2033-10-21" and s["last_due"] == s["limit"] and bp.CONDITION_LIMIT.strftime("%a") == "Fri"
    assert next(l for l in bp.LINES if l["id"] == "S15")["num"] == 11


def test_reading_time():
    r = bp.reading()
    assert r["first"] == "36 min 00 s" and r["second"] == "26 min 40 s" and r["lines"] == 30


def test_injections():
    d = bp.inject_derived_best()
    assert (d["claimed_before"], d["claimed_after"]) == (4, 2) and len(d["refused"]) == 2 and d["derived_lines"] == ["B05", "S04"]
    m = bp.inject_moved_baseline()
    assert (m["under_baseline_printed_pct"], m["under_baseline_true_pct"]) == (10.8, 6.0) and len(m["refused"]) == 1
    g = bp.inject_blank_is_green()
    assert (g["blank_cells"], g["passed_before"], g["passed_if_blank_is_green"]) == (3, 7, 10) and len(g["refused"]) == 3


def test_builder_refuses_an_adjective_a_team_and_a_blank_owner():
    l = dict(bp.LINES[0]); l["status"] = "strong"
    assert any("not one of the five words" in e for e in bp.check_line(l))
    l = dict(bp.LINES[0]); l["owner"] = "Finance team"
    assert any("not a named person" in e for e in bp.check_line(l))
    l = dict(bp.LINES[0]); l["owner"] = ""
    assert any("blank owner" in e for e in bp.check_line(l))


def test_cli_writes_report_and_register(tmp_path):
    out = ch56(tmp_path)
    assert out["board_pack"]["build"]["printed"] and out["board_pack"]["summary"]["lines"] == 30
    log = (tmp_path / "board-pack-register.csv").read_text().splitlines()
    assert len(log) == 31 and log[0].startswith("id,page,board")
    assert "Board pack" in (tmp_path / "board-pack-report.md").read_text()
    inj = ch56(tmp_path, "moved-baseline")
    assert inj["board_pack"]["injected"]["inject"] == "moved-baseline"


def test_cli_subprocess(tmp_path):
    r = subprocess.run([sys.executable, "-m", "haldenkit", "ch56", "--workdir", str(tmp_path), "--inject", "blank-gate-is-green"],
                       capture_output=True, text=True, check=True)
    assert json.loads(r.stdout)["board_pack"]["injected"]["effect"]["blank_cells"] == 3


def test_a_supporting_line_follows_its_parents_gate():
    ls = [dict(l) for l in bp.LINES]
    next(l for l in ls if l["id"] == "S12")["gate"] = "PG"
    r = bp.build(ls)
    assert any("S12: gate class PG differs from its parent B10" in e for e in r["refused"])
    assert sum(1 for l in bp.LINES if l["parent"]) == 12

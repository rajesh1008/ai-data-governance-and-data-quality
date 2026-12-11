"""Chapter 51: Copperfield Dairy's one ERP, the method at a smaller scale (haldenkit.copperfield)."""
import datetime as dt
import json
import subprocess
import sys

from haldenkit import copperfield as cf
from haldenkit import costing as co
from haldenkit import evals as ev
from haldenkit import gates as ga
from haldenkit.cli import ch51


def test_seed_dates_and_continuity_with_chapter_50():
    assert cf.SEED == 20261079 and co.SEED == 20261078
    assert cf.COMMITTEE == co.COMMITTEE
    days = [d.strftime("%a") for d in (cf.COMMITTEE, cf.PAUL_ASKS, cf.REGISTER_START, cf.REGISTER_DONE, cf.HALDEN_REGISTER_READ,
                                       cf.GOLDEN_FIFTY, cf.STANDARD_SIGNED, cf.FIRST_QUARTERLY_READ)]
    assert days == ["Thu", "Mon", "Tue", "Fri", "Fri", "Fri", "Fri", "Fri"]
    assert (cf.YEAR[1] - cf.YEAR[0]).days + 1 == 366   # May 2031 to April 2032 includes 29 Feb 2032


def test_method_register_counts():
    m = cf.method_register()
    assert m["methods"] == 28 and m["counts"] == {"same": 7, "smaller": 18, "left out": 3}
    assert m["kept"] == 25 and m["left_out"] == ["M17", "M27", "M28"]
    assert m["upkeep_min_a_month_recorded"] == 215 and m["upkeep_hours_a_month"] < cf.SPARE_HOURS_A_MONTH


def test_signed_pages():
    s = cf.signed_pages()
    assert s["pages"] == 14 and s["timed"] == 11 and s["minutes_timed"] == 440 and s["halden_gate_entries"] == 37
    for r in s["rows"]:
        if r["weekday"]:
            assert r["weekday"] in ("Mon", "Fri")
    assert [r["date"] for r in s["rows"]] == sorted(r["date"] for r in s["rows"])


def test_packs_at_two_scales_use_halden_items():
    p = cf.packs_at_two_scales()
    assert p["items"] == sum(len(ga.SPEC[g]["items"]) for g in ga.GATES) == 25
    assert set(cf.PACK_AT_COPPERFIELD) == {c for g in ga.GATES for c, _ in ga.SPEC[g]["items"]}
    assert p["packs_adopted"] == ["Intent", "Shadow", "Production"] and p["folded"] == ["Design", "Build"]
    assert p["totals"] == {"keep": 17, "fold into the switch page": 7, "drop": 1}


def test_readiness_arc1_and_arc4():
    r1 = cf.readiness_arc1()
    assert r1["cells"] == 30 and r1["counts"] == {"green": 27, "amber": 3, "red": 0} and r1["possible"]
    r4 = cf.readiness_arc4()
    assert not r4["possible"] and r4["decision"].startswith("not ready")


def test_golden_set_of_fifty():
    g = cf.golden_set()
    assert g["cases"] == 50 and g["formula_cells"] == ev.CF_FORMULA + 10
    assert g["formula_all_pass"][0] == 0.92 and g["most_misses_that_clear_0_80"] == 3
    assert g["payroll_all_pass"][0] == 0.61 and g["labelling_minutes"] == 100
    assert ev.copperfield()["most_misses_that_clear_the_floor"] == 2      # Chapter 28's forty


def test_cost_and_benefit_and_decisions():
    c = cf.cost_and_benefit()
    assert c["cost"] == co.copperfield()["total"] == 25568.0
    assert c["measured_value"] == 17310.0 and c["value_to_cost"] == 0.68
    assert list(c["decisions"].values()) == ["keep: obligation", "keep: obligation", "keep"]
    assert all(b["grade"] in (3, 4) for b in c["beside_not_in"])


def test_comparison_is_honest():
    k = cf.comparison()
    assert k["halden_value_to_cost"] > 1 > k["copperfield_value_to_cost"]
    falls = next(r for r in k["rows"] if r["measure"].startswith("Falls"))
    assert falls["copperfield"] == "not counted"


def test_better_and_not():
    b = cf.better_and_not()
    assert len(b["better"]) == 5 and len(b["should_not_try"]) == 7


def test_separation_check():
    assert cf.separation_check()["passes"]


def test_injection_no_entitlement_source():
    i = cf.inject_no_entitlement_source()
    assert i["arc1"]["possible"] and i["arc1"]["counts"]["amber"] == 8
    assert not i["arc4"]["possible"] and i["arc4"]["entitlement_red"] == 7 and i["arc4"]["decision"].startswith("not possible")


def test_injection_one_person_runs_and_decides():
    i = cf.inject_one_person_runs_and_decides()
    assert not i["check"]["passes"] and i["check"]["runs_and_decides"] == ["Bill-and-hold register", "Exceptions to a tolerance"]


def test_injection_golden_set_of_twenty():
    i = cf.inject_golden_set_of_twenty()
    assert not i["passes_one_miss_rule"] and i["golden"]["formula_one_miss"][0] < 0.80 <= i["golden"]["formula_all_pass"][0]
    assert i["golden"]["labelling_minutes"] == 40


def test_scoreboard_and_timeline():
    s = cf.scoreboard()
    assert s["falls_recorded"] == 6 and s["gate_register_entries"] == 37 and s["second_site_packs_adopted"] == 3
    t = cf.timeline()
    assert [x["date"] for x in t] == sorted(x["date"] for x in t)


def test_narrative_figures_trace():
    n = cf.narrative()
    assert n["register_working_days"] == n["register_working_days_check"] == 9
    assert len(cf.standard()) == n["standard_lines"] == 6
    assert n["golden_added_check"] == n["golden_added"] == cf.CF_FORMULA_2032 - ev.CF_FORMULA


def test_cli_writes_report_and_log(tmp_path):
    out = ch51(tmp_path, inject="no-entitlement-source")
    assert out["copperfield"]["injected"]["inject"] == "no-entitlement-source"
    log = (tmp_path / "copperfield-log.csv").read_text().strip().splitlines()
    assert len(log) == 29 and log[0].startswith("id,")
    assert "CF-STD-001" in (tmp_path / "copperfield-report.md").read_text()


def test_cli_entry_point(tmp_path):
    r = subprocess.run([sys.executable, "-m", "haldenkit", "ch51", "--workdir", str(tmp_path), "--inject", "golden-set-of-twenty"],
                       capture_output=True, text=True, check=True)
    d = json.loads(r.stdout)
    assert d["copperfield"]["injected"]["effect"]["passes_one_miss_rule"] is False

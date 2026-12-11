"""Chapter 50: build, buy and the cost of running it (haldenkit.costing)."""
import datetime as dt
import json
import subprocess
import sys

from haldenkit import costing as co
from haldenkit import handover as ho
from haldenkit.cli import ch50


def test_seed_dates_and_continuity_with_chapter_49():
    assert co.SEED == 20261078 and ho.SEED == 20261077
    assert co.GATE36 == ho.GATE36
    days = [d.strftime("%a") for d in (co.GATE36, co.WORK_STARTS, co.STANDARD_SIGNED, co.LEDGER_V1, co.BAKEOFF_START, co.BAKEOFF_END,
                                       co.RESULTS, co.GATE37, co.COMMITTEE, co.FIRST_FA_REVIEW, co.SKILL_CHANGE, co.ROLLBACK, co.INVOICE)]
    assert days == ["Fri", "Mon", "Fri", "Fri", "Mon", "Fri", "Tue", "Fri", "Thu", "Tue", "Tue", "Thu", "Mon"]
    assert (co.YEAR[1] - co.YEAR[0]).days + 1 == 365 and (co.BAKEOFF_END - co.BAKEOFF_START).days == 25


def test_ledger_lines_and_totals():
    v1, v2 = co.ledger_totals(1), co.ledger_totals(2)
    assert v1["lines"] == 12 and v2["lines"] == 14
    assert round(v2["base"] - v1["base"], 2) == 168000 + 36000 + co.fte(0.4, "engineer")
    assert v2["low"] < v2["base"] < v2["high"]
    assert v2["model_calls_share_pct"] < 4 and v2["capped_lines"] == ["M1"]
    assert all(r["grade"] in (1, 2) for r in co.ledger()) and all(r["owner"] for r in co.ledger())


def test_rates_are_chapter_three_rates():
    assert co.DAY_RATE["analyst"] == 640 and co.HOUR_RATE_STEWARD == 80
    assert co.fte(1, "engineer") == 220 * 880


def test_forecast_and_cost_per_outcome():
    f = co.model_forecast()
    assert f["year_low"] < f["year_base"] < f["year_high"] and abs(f["base_a_day"] - 255.53) < 0.01
    for r in co.cost_per_outcome():
        lo, hi = r["per_outcome_range"]
        assert lo <= r["per_outcome_base"] <= hi and r["per_outcome_base"] > r["cost_a_call"]


def test_january_with_the_account_cap():
    r = co.replay_account_cap()
    assert r["cap"] == 8875.0 and r["alert_day"] == "2032-01-25" and r["alert_weekday"] == "Sun" and r["alert_read"] == "2032-01-26"
    assert r["cap_reached"] == "2032-01-29" and r["stopped_at_the_cap"] == ["W1", "W2", "W3", "W4"]
    assert r["january_invoice"] == 9505.27 and r["over_the_cap"] == 630.27


def test_tokens_rule_and_workflow_caps():
    t = co.tokens_rule()
    assert t["alert_on"] == "2032-01-20" and t["threshold"] == 9000 and t["days_earlier_than_the_account_alert"] == 5
    w = co.replay_workflow_caps()
    assert w["caps_reached"] == {} and not w["copilot_affected"] and w["january_total"] < co.ACCOUNT_CAP
    assert co.cap_check(co.workflow_caps())["passes"]


def test_allocation_by_driver_keeps_shared_costs_apart():
    a = co.allocate()
    assert a["products"] == 38 and a["unallocated_shared"] == 465000.0
    assert round(a["allocated"] + a["unallocated_shared"], 2) == co.ledger_totals()["base"]
    assert a["max_product"] == "G04" and a["min"] < a["median"] < a["max"]
    e = co.allocate("even")
    assert e["min"] == e["max"] == e["mean_fully_loaded"]


def test_worth_it_test():
    w = co.worth_it()
    assert (w["keep"], w["keep_obligation"], w["demote"]) == (31, 4, 3)
    assert w["demoted"] == ["G17", "G22", "G27"]
    g01 = next(r for r in w["rows"] if r["id"] == "G01")
    assert g01["decision"] == "keep: obligation" and g01["cost"] > g01["value_base"]
    assert co.worth_it("even")["demote"] == 14


def test_prevention_against_detection():
    p = co.prevention_vs_detection()
    assert p["trace_after_use"] == 5760 and p["fix_before_use"] == 80 and p["ratio"] == 72.0
    assert p["detection_regime"]["total"] == 224640 and p["saving"] > 0
    assert p["rebuild_saving"] == 115200 and p["checks_less_rebuild_saving"] < 0
    assert co.prevention_cost(10, 0.9, 1000) == round(1000 + 9 * 80 + 1 * 5760, 2)


def test_latticework_comparison():
    l = co.latticework_compare()
    assert l["latticework_total"] == 1597200.0 and l["halden_total"] < l["latticework_total"]
    assert l["one_off_total"] == 138704.0 and 2 < l["payback_months"] < 3


def test_bakeoff_rules_and_choice():
    b = co.bakeoff()
    assert b["issues_total"] == 60 and b["tables"] == 212 and b["valid"]
    r = {x["candidate"]: x for x in b["rows"]}
    assert r["B"]["failed_on"] == ["table floor"] and r["R"]["failed_on"] == ["row floor"]
    assert "B2 no rows leave Halden's estate" in r["P"]["failed_on"] and "false alerts" in r["P"]["failed_on"]
    assert not all(r["P"]["metadata_only"]["floors_met"].values())
    assert b["passers"] == ["Q"] and b["choice"] == "Q" and b["cheapest_three_year"] == "P"


def test_gate37_copperfield_scoreboard():
    g = co.gate37()
    assert g["gate"] == 37 and g["weekday"] == "Fri" and g["choice"] == "Q"
    c = co.copperfield()
    assert 95 < c["ratio_to_halden"] < 115 and len(c["products"]) == 3
    s = co.scoreboard()
    assert s["falls_recorded"] == 6 and s["gate_register_entries"] == 37 and s["governed_products_after"] == 35


def test_injection_analogue_in_headline():
    i = co.inject_analogue_in_headline()
    assert not i["check"]["passes"] and i["check"]["rejected"] == ["V3", "V4"]


def test_injection_bakeoff_on_vendor_data():
    i = co.inject_bakeoff_on_vendor_data()
    assert not i["valid"] and i["choice"] is None and i["p_on_its_demo_data_total"] == 60


def test_injection_account_cap_only():
    i = co.inject_account_cap_only()
    assert not i["check"]["passes"] and i["replay"]["cap_reached"] == "2032-01-29"
    assert not i["fail_open_variant"]["passes"] and i["fail_open_variant"]["fail_open"] == ["W1", "W2", "W3", "W4"]
    assert not i["with_workflow_caps"]["copilot_affected"]


def test_timeline_sorted_and_vendor_table_dated():
    t = co.timeline()
    assert [x["date"] for x in t] == sorted(x["date"] for x in t)
    assert len(co.VENDOR_TABLE) == 7 and all(r[3].startswith("R") for r in co.VENDOR_TABLE)
    assert len(co.BUYER_QUESTIONS) == 8 and len(co.DEPLOYMENT_MODELS) == 4


def test_cli_writes_report_and_log(tmp_path):
    out = ch50(tmp_path, inject="account-cap-only")
    assert out["costing"]["injected"]["inject"] == "account-cap-only"
    log = (tmp_path / "cost-log.csv").read_text().strip().splitlines()
    assert len(log) == 39 and log[0].startswith("product,")
    assert "HAL-COST-001" in (tmp_path / "cost-report.md").read_text()


def test_cli_entry_point(tmp_path):
    r = subprocess.run([sys.executable, "-m", "haldenkit", "ch50", "--workdir", str(tmp_path), "--inject", "bakeoff-on-vendor-data"],
                       capture_output=True, text=True, check=True)
    d = json.loads(r.stdout)
    assert d["costing"]["injected"]["effect"]["choice"] is None


def test_narrative_figures_trace():
    n = co.narrative()
    assert n["ledger_v1_lines"] == 12 == len(co.ledger(1))
    assert n["bad_days"][2] == 10
    assert n["account_cap_check"] == co.ACCOUNT_CAP
    assert co.NARRATIVE["account_cap_set"].strftime("%a") == "Fri"
    assert co.NARRATIVE["forecast_written_week_of"].strftime("%a") == "Mon"
    assert co.NARRATIVE["demotions_decided_week_of"].strftime("%a") == "Mon"

"""Chapter 31: the semantic layer for twenty concepts (haldenkit.semantic_layer)."""
import datetime as dt
import json

import pytest

from haldenkit import semantic_layer as sl
from haldenkit import conflicts as cf
from haldenkit.cli import ch31


def test_seed_calendar_and_register_order():
    assert sl.SEED == 20261059 and sl.START.strftime("%A") == "Monday" and sl.SESSION_CAPACITY == 2
    assert [p.strftime("%A") for p in sl.PACKS] == ["Thursday"] * 4
    reg = sl.concept_rows()
    assert len(reg) == 20 and reg[0]["id"] == "CNF-001" and reg[0]["concept"] == "on-time delivery"
    for rk, row in enumerate(reg, 1):
        assert sl._RAW[rk][0] == row["concept"]


def test_six_attributes_present_on_every_final_record():
    for rk in sl.timeline()["live"]:
        rec = sl.approved_record(rk)
        assert sl.validate_record(rec) == []
        assert all(getattr(rec, a) for a in sl.SIX)


def test_timeline_decisions_by_week():
    t = sl.timeline()
    assert [w["live_after"] for w in t["weekly"]] == [3, 5, 7, 9, 11, 12, 14, 16, 17, 17, 17, 17]
    assert t["weekly"][0]["session"] == "2028-11-14" and dt.date.fromisoformat(t["weekly"][0]["session"]).strftime("%A") == "Tuesday"
    assert t["weekly"][0]["decided"] == [3, 4] and t["weekly"][8]["decided"] == [20]
    assert all(len(w["decided"]) <= 2 for w in t["weekly"])
    assert len(t["live"]) == 17 and set(range(1, 21)) - set(t["live"]) == set(sl.UNNAMED) == {8, 11, 19}


def test_validator_returns_four_drafts():
    t = sl.timeline()
    assert t["returned"] == {5: ["V2 attribute calendar is empty"], 9: ["V2 attribute unit is empty"],
                             13: ["V6 lineage has unresolved references"], 17: ["V4 no freshness limit"]}
    assert sl.validate_record(sl.draft_record(8, 12)) == ["V1 owner is not a named person"]


def test_interface_resolves_and_refuses():
    L = sl.Layer()
    assert L.resolve("on-time delivery")["concept"] == 1 and L.resolve("on time delivery")["via"] == "variant"
    assert L.resolve("DSO")["concept"] == 7 and L.resolve("DSO")["owner"] == "Steven Kaminski"
    assert L.resolve("headcount") == {"outcome": "refused", "reason": "no-approved-definition", "concept": 11}
    assert L.resolve("OTD")["reason"] == "ambiguous" and L.resolve("OTD")["candidates"] == [1, "CNF-023"]
    assert L.resolve("OTD %")["reason"] == "retired-name"
    assert L.resolve("machine downtime")["reason"] == "related-only"
    assert L.resolve("supplier on-time delivery (inbound)")["reason"] == "no-approved-definition"
    assert sl.Layer(week=1).resolve("scrap rate")["reason"] == "no-approved-definition"


def test_resolver_test_totals():
    r = sl.resolver_test()
    assert r["questions"] == 240 and r["kinds"] == {"variant": 80, "unapproved": 40, "preferred": 60, "ambiguous": 30, "related": 30}
    assert r["exact_name"]["total"] == {"correct": 160, "wrong-refusal": 80}
    assert r["thesaurus_nearest_fail_open"]["total"] == {"wrong-resolution": 112, "correct": 128}
    assert r["thesaurus_nearest_fail_open"]["by_kind"]["preferred"] == {"wrong-resolution": 12, "correct": 48}
    assert r["thesaurus_and_layer"]["total"] == {"correct": 240}


def test_leak_by_week_and_route():
    w = sl.leak_by_week()
    assert [x["live"] for x in w] == [3, 5, 7, 9, 11, 12, 14, 16, 17, 17, 17, 17]
    assert (w[0]["layer"], w[0]["direct_on_live"], w[0]["leak"]) == (29, 1101, 0.974)
    assert (w[-1]["layer"], w[-1]["direct_on_live"], w[-1]["leak"]) == (1743, 228, 0.116)
    assert w[5]["leak"] == 0.294 and w[8]["leak"] == 0.219
    r = sl.leak_by_route()
    assert r["copilot"]["leak"] == 0.0 and r["agents"]["leak"] == 0.0
    assert (r["analyst SQL"]["direct_on_live"], r["analyst SQL"]["leak"]) == (169, 0.302)
    assert (r["workbooks"]["direct_on_live"], r["workbooks"]["leak"]) == (59, 0.216)


def test_refusals_name_the_missing_owners():
    rb = sl.refused_by_concept()
    assert rb["window_weeks"] == [9, 12] and rb["refusals"] == 475
    assert set(rb["by_concept"]) == {"recordable incident rate", "headcount", "warranty claims"}
    assert sum(rb["by_concept"].values()) == 475


def test_board_coverage():
    b = sl.board_coverage()
    assert [x["served_appearances"] for x in b] == [7, 26, 33, 33]
    assert all(x["of_twenty"] == 38 and x["of_all_board"] == 49 for x in b)
    assert (b[0]["share_of_all_board"], b[1]["share_of_all_board"], b[3]["share_of_all_board"]) == (0.143, 0.531, 0.673)
    assert b[3]["share_of_twenty"] == 0.868


def test_seven_to_one():
    s = sl.seven_to_one()
    assert s["names_served"] == 4 and s["served_for_bare_name"] == ["OTD-GRP"]
    was = {r["rule"]: r["was"] for r in s["rows"]}
    now = {r["rule"]: r["now"] for r in s["rows"]}
    assert was == {"OTD-PLT": 93.5, "OTD-ETL": 93.8, "OTD-ERP": 87.0, "OTD-BRD": 81.7, "OTD-SLS": 82.0, "OTD-CS": 59.9, "OTD-CON": 86.8}
    assert now["OTD-BRD"] == 83.3 and now["OTD-CON"] == 84.7 and now["OTD-ETL"] is None and now["OTD-SLS"] is None
    assert sl.direct_otd_spread()["spread_points"] == 33.9


def test_definition_change_record():
    c = sl.change_example()
    assert c["class"] == "semantic: filters" and c["description_only"] == "description"
    assert c["good_errors"] == []
    assert c["bad_errors"] == ["L1 diff not shown or dwell under 120 s", "L3 owner has not signed apart from the steward", "L4 no figures-moved statement"]


def test_injections():
    i = sl.injections()
    assert i["direct-queries-open"] == {"leak_agents_with_block": 0.0, "leak_agents_open": 0.477, "weeks_to_zero_agent_leak_with_block": 6,
                                        "overall_leak_week12_block": 0.116, "overall_leak_week12_open": 0.296}
    assert i["thesaurus-as-definition"]["resolved_wrongly"] == 30 and i["thesaurus-as-definition"]["refused_in_the_layer"] == 30
    assert i["fail-open-on-missing"] == {"questions": 70, "answered_with_no_approved_definition": 67, "layer_refuses": 70}


def test_copperfield():
    c = sl.copperfield()
    assert (c["concepts"], c["workbooks"], c["formulas"], c["direct_refs"], c["direct_share"]) == (6, 9, 240, 44, 0.183)


def test_scoreboard_and_cli(tmp_path):
    assert sl.scoreboard() == {"concepts_in_conflict": 212, "approved_before": 1, "approved_after": 17, "no_approved_definition": 195,
                               "of_the_twenty_live": 17, "of_the_twenty_waiting_for_an_owner": 3, "drafts_returned_by_validator": 4,
                               "board_coverage_last_pack": 0.673}
    out = ch31(tmp_path)
    assert (tmp_path / "semantic-report.md").exists() and (tmp_path / "semantic-log.csv").read_text().count("\n") == 49
    assert out["layer"]["scoreboard"]["approved_after"] == 17
    assert ch31(tmp_path, "fail-open-on-missing")["layer"]["injected"]["effect"]["layer_refuses"] == 70


def test_deterministic():
    assert json.dumps(sl.run_chapter(), default=str) == json.dumps(sl.run_chapter(), default=str)


def test_freshness_at_serve_time():
    f = sl.freshness_examples()
    assert [x["outcome"] for x in f] == ["serve", "serve with caveat", "refuse", "refuse"]
    assert f[2]["limit_h"] == 26 and f[2]["caveat"] == "source loaded 31 hours ago against a limit of 26"
    assert sl.freshness_decision(7, 26.0, True)["outcome"] == "serve" and sl.freshness_decision(7, 26.01, True)["outcome"] == "refuse"

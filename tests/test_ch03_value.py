import dataclasses

import pytest

from haldenkit import cli, governance as g, lineage, value as v
from conftest import PIPES


def test_gap_by_cause_has_no_error_in_a_datum_and_sums_to_the_gap(kit):
    r = v.gap_by_cause(kit.db)
    assert r["gap_usd"] == 55533473.46 and r["unexplained_usd"] == 0.0 and r["errors_in_a_datum"] == 0
    assert round(sum(c["usd"] for c in r["causes"]), 2) == r["gap_usd"]
    assert r["causes"][0]["cause"] == "reporting basis" and r["causes"][0]["usd"] == 37094488.22
    assert round(sum(c["share_of_absolute"] for c in r["causes"]), 2) == 1.0


def test_consignment_exposure_matches_chapter_two(kit):
    e = v.consignment_exposure(kit.db, "2026-10-05")
    assert e["plants"]["P19"] == {"rows": 40, "usd": 2109857.77}
    assert len(e["plants"]) == 26


def test_cfo_test_rejects_missing_pieces_and_ungraded_money():
    ok = v.ValueItem("X", "x", "labour", 1, 2, 3, 2, "because", "Walt", "a time log")
    assert v.cfo_test(ok) == []
    assert "no mechanism sentence" in v.cfo_test(dataclasses.replace(ok, mechanism=""))
    assert any("owner" in w for w in v.cfo_test(dataclasses.replace(ok, owner=None)))
    assert "no baseline" in v.cfo_test(dataclasses.replace(ok, baseline=""))
    assert any("grade 4" in w for w in v.cfo_test(dataclasses.replace(ok, grade=4)))
    assert any("ordered" in w for w in v.cfo_test(dataclasses.replace(ok, low_usd=5)))


def test_headline_counts_an_overlap_group_once_and_never_adds_grade_three_or_four():
    a = v.ValueItem("A", "a", "labour", 10, 20, 30, 2, "m", "o", "b", "same")
    b = v.ValueItem("B", "b", "labour", 5, 8, 9, 2, "m", "o", "b", "same")
    c = v.ValueItem("C", "c", "labour", 0, 100, 100, 4, "m", "o", "b")
    h = v.headline([a, b, c])
    assert h["base_usd"] == 20 and h["dropped_as_overlap"] == ["B"] and "C" in h["rejected"]
    assert v.headline([b, a])["base_usd"] == 20   # order does not matter


def test_first_map_is_rejected_whole_and_second_map_survives_in_part(kit):
    h1 = v.headline(v.first_map())
    assert h1["items_accepted"] == 0 and h1["offered_base_usd"] == 47_559_000
    assert h1["offered_by_grade_usd"][4] == 45_300_000
    m2 = v.second_map(kit.db)
    h2 = v.headline(m2)
    assert h2["items_accepted"] == 3 and set(h2["rejected"]) == {"M4", "M5"}
    assert h2["low_usd"] < h2["base_usd"] < h2["high_usd"]
    assert h2["base_usd"] == round(sum(i.base_usd for i in m2 if i.item_id in {"M1", "M2", "M3"}), 2)


def test_wilson_interval_for_seven_in_a_hundred():
    assert v.wilson(7, 100) == (0.07, 0.0343, 0.1375)
    p, lo, hi = v.wilson(0, 50)
    assert p == 0 and lo == 0 and 0 < hi < 0.1


def test_case_summary_uses_only_inventory_record_errors():
    s = v.case_summary()
    assert (s["inventory_record_errors"], s["min_usd"], s["max_usd"]) == (4, 836_000, 5_000_000)


@pytest.fixture()
def ready(kit):
    graph, _ = lineage.parse_directory(PIPES)
    names, reg = g.registry_after_naming()
    return graph, names, reg


def test_no_agent_can_start_today(ready):
    graph, names, reg = ready
    r = v.readiness(v.AGENTS, names, reg, g.ASSETS, graph)
    assert r["can_start"] == 0 and r["total"] == 5 and r["claimed_usd"] == 11_500_000
    by = {a["agent"]: a["blockers"] for a in r["agents"]}
    assert by["A1"] == ["owner:stg_inventory_q_end", "owner:wh_inv_snapshot_daily"]
    assert "lineage:ext_P19_onhand" in by["A3"]
    assert by["A4"] == ["concept:on-time delivery (unknown)"]


def test_one_owner_for_one_table_starts_one_agent_and_blocks_three(ready):
    graph, names, reg = ready
    r = v.readiness(v.AGENTS, names, reg, g.ASSETS, graph)
    assert v.blocker_counts(r["agents"])["owner:wh_inv_snapshot_daily"] == 3
    assets = dict(g.ASSETS)
    assets["wh_inv_snapshot_daily"] = dataclasses.replace(assets["wh_inv_snapshot_daily"], owner="Walt Brubaker")
    r1 = v.readiness(v.AGENTS, names, reg, assets, graph)
    assert [a["agent"] for a in r1["agents"] if a["can_start"]] == ["A5"]


def test_unblock_plan_enables_every_agent_in_seven_steps(ready):
    graph, names, reg = ready
    rows = v.readiness(v.AGENTS, names, reg, g.ASSETS, graph)["agents"]
    plan = v.unblock_plan(rows)
    assert len(plan) == 7 and plan[0]["action"] == "owner:wh_inv_snapshot_daily"
    assert sorted(a for p in plan for a in p["agents_enabled"]) == ["A1", "A2", "A3", "A4", "A5"]
    assert plan == v.unblock_plan(rows)
    assert plan[-1]["cumulative_claimed_usd"] == 11_500_000 and plan[0]["cumulative_claimed_usd"] == 3_000_000



def test_ch03_injection_owner_leaves(tmp_path):
    r = cli.ch03(tmp_path)
    assert r["after_owner_of_snapshot_table"] == {"A1": False, "A2": False, "A3": False, "A4": False, "A5": True}
    assert r["after_both_tables_owned"]["A1"] is True and r["after_both_tables_owned"]["A5"] is True
    after = r["after_finance_definition_owner_leaves"]
    assert after["A1"] is False and after["A5"] is False
    assert r["after_owner_leaves_blockers"]["A1"][0].startswith("concept:inventory, net, quarter-end (refused)")

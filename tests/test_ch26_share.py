"""Chapter 26: step classification, deterministic share, routing, cost, kill switch (haldenkit.share)."""
from pathlib import Path

import pytest

from haldenkit import harvester as hv
from haldenkit import share as sh
from haldenkit.cli import ch26


def test_taxonomy_is_closed_and_every_step_has_one_kind():
    assert sh.KINDS == ("lookup", "rule", "retrieval", "extraction", "judgement")
    for arc, steps in sh.STEPS.items():
        for s in steps:
            assert s["kind"] in sh.KINDS
            assert s["id"].startswith(arc)
    ids = [s["id"] for steps in sh.STEPS.values() for s in steps]
    assert len(ids) == len(set(ids))


def test_kind_of_first_yes_decides_and_four_noes_are_judgement():
    assert sh.kind_of(True, True, False, False) == "lookup"
    assert sh.kind_of(False, True, True, False) == "rule"
    assert sh.kind_of(False, False, True, True) == "retrieval"
    assert sh.kind_of(False, False, False, True) == "extraction"
    assert sh.kind_of(False, False, False, False) == "judgement"


@pytest.mark.parametrize("arc,pct,steps", [("HV", 66, 29), ("SL", 88, 25), ("QA", 59, 22), ("DA", 35, 20)])
def test_shares_reproduce_the_signature_from_step_lists(arc, pct, steps):
    s = sh.share(arc)
    assert s["steps"] == steps
    assert s["share_pct"] == pct == sh.SIGNATURE[arc]
    assert s["deterministic"] == sum(1 for x in sh.STEPS[arc] if x["kind"] in ("lookup", "rule"))


def test_model_steps_are_only_extraction_or_judgement():
    for steps in sh.STEPS.values():
        for s in steps:
            if s["model"]:
                assert s["kind"] in ("extraction", "judgement")
            if s["kind"] in ("extraction", "judgement"):
                assert s["model"]


def test_retrieval_needs_no_model_call_so_the_switch_has_a_clean_edge():
    assert all(not s["model"] for steps in sh.STEPS.values() for s in steps if s["kind"] == "retrieval")


def test_harvester_steps_name_real_harvester_functions_or_constants():
    for s in sh.STEPS["HV"]:
        assert hasattr(hv, s["impl"]), s


def test_harvester_drafter_role_counted_as_model_steps():
    drafter = [s for s in sh.STEPS["HV"] if s["impl"] in ("draft_column", "DICT_MEANING")]
    assert len(drafter) == 4
    assert all(s["kind"] in ("judgement", "extraction") and s["model"] for s in drafter)


def test_every_step_on_a_path_exists_and_every_harvester_step_is_used():
    used = set()
    for arc in sh.ARCS:
        for it in sh.ITEMS[arc]():
            for p in it["path"]:
                assert p.rstrip("!") in sh.STEP
                used.add(p.rstrip("!"))
    assert {s["id"] for s in sh.STEPS["HV"]} <= used


@pytest.mark.parametrize("arc", ["HV", "SL", "QA", "DA"])
def test_routing_sums_to_item_count(arc):
    r = sh.routing(arc)
    assert sum(r["by_route"].values()) == r["items"]
    assert set(r["by_route"]) == set(sh.ROUTES)


def test_harvester_items_reconcile_to_chapter_25():
    items = sh.harvester_items()
    s = hv.queue_summary()
    assert sum(1 for i in items if i["kind"] == "column") == s["columns"] == 347
    assert sum(1 for i in items if i["kind"] == "table") == s["tables_in_batch"] + s["tables_refused_at_enrichment"] == 29
    assert sum(1 for i in items if i["kind"] == "edge") == 57
    r = sh.routing("HV")
    assert r["items"] == 433 and r["by_route"] == {"deterministic": 223, "retrieval plus template": 60, "model with review": 80, "refused": 70}


def test_refused_columns_are_the_check_and_referral_columns():
    items = [i for i in sh.harvester_items() if i["kind"] == "column" and sh.route_of(i["path"]) == "refused"]
    s = hv.queue_summary()
    assert len(items) == s["rejected_by_check"] + s["abstained"] == 50


def test_step_share_and_item_share_differ():
    # the share of steps is a design property; the share of items handled without a model is what an item costs
    assert sh.share("DA")["share_pct"] == 35 and sh.routing("DA")["by_route"]["deterministic"] == 0
    assert sh.routing("HV")["pct"]["deterministic"] < sh.share("HV")["share_pct"]


@pytest.mark.parametrize("arc", ["HV", "SL", "QA", "DA"])
def test_kill_switch_leaves_non_model_routes_untouched(arc):
    k = sh.kill_switch(arc)
    assert k["non_model_routes_unchanged"]
    assert k["model_calls_after"] == 0
    for r in ("deterministic", "retrieval plus template", "refused"):
        assert k["after"].get(r, 0) == k["before"][r]


def test_kill_switch_queues_or_refuses_model_routes():
    for arc, expect in (("HV", "queued for a person"), ("QA", "queued for a person"), ("SL", "refused by the switch"), ("DA", "refused by the switch")):
        k = sh.kill_switch(arc)
        assert k["after"][expect] == k["items_affected"] == sh.routing(arc)["items_touching_a_model"]


def test_cost_is_minutes_and_calls_not_prices():
    for arc in sh.ARCS:
        c = sh.cost(arc)
        assert c["model_calls"] == sum(v["model_calls"] for v in c["by_route"].values())
        assert c["by_route"]["deterministic"]["model_calls"] == 0
        assert c["by_route"]["retrieval plus template"]["model_calls"] == 0
        assert not any("usd" in k or "price" in k for k in c)


def test_blunt_switch_stops_work_that_needed_no_model():
    b = sh.inject_blunt_switch()["arcs"]
    assert b["SL"]["stopped_that_needed_no_model"] == 1566
    assert all(v["stopped"] == v["items"] for v in b.values())


def test_count_the_stand_in_inflates_the_share():
    x = sh.inject_count_the_stand_in()
    assert x["share_true"] == 66 and x["share_injected"] == 79 and x["steps_moved"] == 4


def test_retrieval_as_rule_inflates_every_share():
    x = sh.inject_retrieval_as_rule()
    assert all(v["injected"] > v["true"] for v in x["shares"].values())
    assert x["shares"]["DA"]["injected"] == 55
    assert x["harvester_edges_that_would_count_as_settled"] == 17


def test_copperfield_cut_no_arc_worth_a_model():
    c = sh.copperfield()
    assert c["columns"] == 18 and c["template"] + c["model_role"] + c["written_by_marta"] == 18
    assert c["arcs_worth_a_model"] == 0
    hvrow = next(a for a in c["arcs"] if a["arc"] == "HV")
    assert hvrow["items_per_month"] == 32 and hvrow["minutes_saved"] < c["upkeep_minutes"]


def test_scoreboard_moves_no_readiness_or_agent_count():
    s = sh.scoreboard()
    assert s["deterministic_share"] == {"HV": "66%", "SL": "88%", "QA": "59%", "DA": "35%"}
    assert "3 of 5" in s["unchanged"] and "15 entries" in s["unchanged"]


def test_cli_writes_files(tmp_path: Path):
    out = ch26(tmp_path)
    assert (tmp_path / "step-classification.csv").read_text().count("\n") == 1 + 29 + 25 + 22 + 20
    assert "66%" in (tmp_path / "share-summary.md").read_text()
    assert out["share"]["seed"] == 20261054

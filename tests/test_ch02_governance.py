import dataclasses

import pytest

from haldenkit import definitions as defs, governance as g, lineage
from conftest import PIPES


def test_universe_is_a_panel_of_13520_entities_over_two_dates(kit):
    u = g.describe_universe(kit.db, "wh_inv_snapshot_daily", ("plant_id", "material_id"), "snapshot_date")
    assert (u["rows"], u["universe_entities"], u["periods"], u["shape"]) == (27040, 13520, 2, "panel")
    assert u["data_elements"] == 8 and u["data_points"] == 27040 * 8


def test_annotated_row_has_four_kinds_and_flags_missing_owner(kit):
    r = g.annotate_row(kit.db, "2026-09-30", "P19", "M00000")
    assert r["data"]["stor_loc"] == "CNSG" and r["data"]["qty"] == 893.0
    assert set(r) == {"data", "technical", "business", "operational", "administrative"}
    assert r["administrative"]["owner"] is None and r["operational"]["is_latest"] is False


def test_authority_audit_finds_unowned_tables():
    graph, _ = lineage.parse_directory(PIPES)
    a = g.authority_audit(graph, "rpt_board_inventory")
    assert a["tables"] == 7 and set(a["tables_without_owner"]) == {"stg_inventory_q_end", "wh_inv_snapshot_daily"}
    assert a["role_gaps"] == 7


def test_audit_clean_when_every_role_filled():
    graph, _ = lineage.parse_directory(PIPES)
    full = {k: dataclasses.replace(v, owner="O", steward="S", custodian="C") for k, v in g.ASSETS.items()}
    assert g.authority_audit(graph, "rpt_board_inventory", full)["role_gaps"] == 0


def test_raci_rules():
    assert g.raci_problems("approve definition", {"CFO": "A", "steward": "R", "analyst": "C"}) == []
    assert len(g.raci_problems("approve definition", {"CFO": "A", "COO": "A", "steward": "R"})) == 1
    assert "group" in g.raci_problems("x", {"data council": "A", "steward": "R"})[0]
    assert "nobody responsible" in g.raci_problems("x", {"CFO": "A"})[0]


def test_prov_n_counts_and_shape():
    graph, _ = lineage.parse_directory(PIPES)
    p = g.to_prov_n(graph, "rpt_board_inventory")
    assert (p["entities"], p["activities"], p["derivations"]) == (7, 4, 7)
    assert p["text"].startswith("document") and p["text"].endswith("endDocument")
    assert p["text"].count("wasDerivedFrom(") == p["derivations"]
    assert p["text"].count("wasAttributedTo(") == 5  # the two unowned tables are not attributed


def test_resolver_fails_closed():
    names, reg = g.registry_end_of_chapter_1()
    assert g.resolve("inventory", names, reg).outcome == "ambiguous"
    names, reg = g.registry_after_naming()
    assert g.resolve("Inventory, net, quarter-end", names, reg).outcome == "resolved"
    assert g.resolve("inventory, gross, latest snapshot", names, reg).outcome == "refused"
    assert g.resolve("on-time delivery", names, reg).outcome == "unknown"


def test_owner_leaving_makes_resolution_refuse():
    names, reg = g.registry_after_naming()
    reg["INV-FIN-Q"] = dataclasses.replace(reg["INV-FIN-Q"], owner=None)
    assert g.resolve("inventory, net, quarter-end", names, reg).outcome == "refused"


def test_one_table_three_uses_three_verdicts(kit):
    board = g.fitness(kit.db, g.UseSpec("board", "2026-10-22", required_snapshot="2026-09-30"))
    plan = g.fitness(kit.db, g.UseSpec("plan", "2026-10-08", max_age_days=1, plant="P19", owned_stock_only=True))
    fresh = g.fitness(kit.db, g.UseSpec("plan fresh", "2026-10-06", max_age_days=1, plant="P19", owned_stock_only=True))
    assert board["fit"] and not plan["fit"] and not fresh["fit"]
    assert len(plan["reasons"]) == 2 and len(fresh["reasons"]) == 1
    assert fresh["vendor_owned_rows"] == 40 and fresh["vendor_owned_value_usd"] == 2109857.77


def test_correction_is_per_record_with_named_approver():
    f = g.Finding("F1", "wh_inv_snapshot_daily", "negative quantity", "rule")
    assert g.approve_correction(f, "2026-09-30|P19|M00000", "-5", "5", "Walt Brubaker").approved_by == "Walt Brubaker"
    for bad in ({"approver": None}, {"approver": "  "}, {"record_key": "*"}, {"record_key": "a,b"}):
        kw = dict(record_key="k", old="1", new="2", approver="x") | bad
        with pytest.raises(ValueError):
            g.approve_correction(f, **kw)


def test_ch02_cli_runs_end_to_end(tmp_path):
    from haldenkit import cli
    out = cli.ch02(tmp_path)
    assert out["universe"]["shape"] == "panel" and out["authority"]["role_gaps"] == 7
    assert out["prov"]["text"].count("entity(") == 7
    assert out["raci"]["as_found"] and not out["raci"]["repaired"]


def test_table_2_4_decision_rights_pass_the_rule():
    rows = {
        "propose": {"owner": "C", "steward": "A/R", "custodian": "I", "consumer": "C", "audit": "I"},
        "approve": {"owner": "A", "steward": "R", "custodian": "I", "consumer": "I", "audit": "I"},
        "publish": {"owner": "C", "steward": "A", "custodian": "R", "consumer": "I", "audit": "I"},
        "record": {"owner": "I", "steward": "A", "custodian": "R", "consumer": "I", "audit": "C"},
        "review": {"owner": "A", "steward": "R", "custodian": "C", "consumer": "I", "audit": "I"},
    }
    for name, roles in rows.items():
        assert g.raci_problems(name, roles) == [], name

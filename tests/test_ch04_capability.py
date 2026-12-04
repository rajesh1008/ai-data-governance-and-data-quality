import dataclasses

import pytest

from haldenkit import capability as c, cli, governance as g, lineage
from conftest import PIPES


def _demo(kit):
    graph, _ = lineage.parse_directory(PIPES)
    names, reg = g.registry_after_naming()
    return c.run_demo(kit.db, graph, names, reg)


def test_twenty_datasets_and_the_fixture_columns_match(kit):
    assert len(c.DATASETS) == 20 and len({d.name for d in c.DATASETS}) == 20
    assert all(c.fixture_columns_match(kit.db).values()) and len(c.fixture_columns_match(kit.db)) == 6
    assert sum(len(d.columns) for d in c.DATASETS) == 84


def test_literal_drafter_is_right_on_self_evident_and_never_on_domain_dependent():
    m = c.matrix()
    assert m["literal"]["by_kind"]["self-evident"]["accurate"] == 53
    assert m["literal"]["by_kind"]["domain-dependent"]["accurate"] == 0
    assert m["literal"]["by_kind"]["ambiguity-prone"]["accurate"] == 0


def test_sampled_drafter_adds_only_supported_claims():
    m = c.matrix()
    assert m["sampled"]["all"]["unsupported claim"] == 0 and m["sampled"]["all"]["wrong"] == 0
    assert m["sampled"]["by_kind"]["context-aided"]["accurate"] == 3


def test_elaborating_drafter_is_flagged_for_unsupported_and_wrong_claims():
    m = c.matrix()["elaborating"]["all"]
    assert m["unsupported claim"] > 0 and m["wrong"] == 5 and sum(m[o] for o in c.OUTCOMES) == m["fields"]


def test_abstaining_on_opaque_names_is_right_to_refer():
    m = c.matrix(abstain=True)["literal"]
    assert m["all"]["abstained"] == 4 and m["abstentions_right_to_refer"] == 4


def test_the_checker_grades_any_draft_not_only_ours():
    ds = next(d for d in c.DATASETS if d.name == "wh_inv_snapshot_daily")
    col = next(x for x in ds.columns if x.name == "stor_loc")
    good = c.FieldDraft("stor_loc", (c.Clause("Storage location; CNSG marks vendor-owned consignment stock at P19.", "name"),))
    bad = c.FieldDraft("stor_loc", (c.Clause("CNSG means consolidated shipping group.", "name"),))
    assert c.check_field(col, good)["outcome"] == "accurate"
    assert c.check_field(col, bad)["outcome"] == "wrong"


def test_stale_comment_is_contradicted_by_the_data(kit):
    r = c.stale_comment(kit.db)
    assert r["comment_is_true"] is False and r["consignment_usd"] == 53715930.92 and r["plants_with_consignment"] == 26


def test_a_model_cannot_sign_and_bulk_is_refused(kit):
    r = c.sign_attempts()
    assert r["model_signs"]["approved"] == 0
    assert r["owner_signs_in_bulk"]["approved"] == 0
    assert r["owner_reviews_every_field"]["approved"] == 5
    assert set(r["owner_reviews_every_field"]["approved_tables"]) == set(c.approvable_today()["datasets"])


def test_sign_gate_requires_the_owner_or_steward_of_that_table():
    ds = next(d for d in c.DATASETS if d.name == "rpt_board_inventory")
    drafts = c.draft_dataset(ds, "sampled")
    with pytest.raises(ValueError):
        c.sign_gate(ds, drafts, "Elena Vasquez", 1)
    assert c.sign_gate(ds, drafts, "Walt Brubaker", 1).status == "approved"
    other = next(d for d in c.DATASETS if d.name == "dim_supplier")
    with pytest.raises(ValueError):
        c.sign_gate(other, c.draft_dataset(other, "sampled"), "Walt Brubaker", len(other.columns))


def test_scoreboard_cells(kit):
    r = _demo(kit)
    s = r["scoreboard"]
    assert s["descriptions_drafted_datasets"] == 20 and s["descriptions_approved_datasets"] == 0
    assert s["agents_able_to_start"] == 0 and s["agents_total"] == 5
    assert s["board_figure_tables_without_owner"] == ["stg_inventory_q_end", "wh_inv_snapshot_daily"]
    assert r["authority"] == {"tables": 7, "tables_with_gaps": 5, "role_gaps": 7,
                              "tables_without_owner": ["stg_inventory_q_end", "wh_inv_snapshot_daily"]}
    assert r["approvable_today"]["count"] == 5


def test_naming_an_owner_moves_a_cell_and_drafting_does_not(kit):
    graph, _ = lineage.parse_directory(PIPES)
    names, reg = g.registry_after_naming()
    before = c.run_demo(kit.db, graph, names, reg)
    assets = dict(g.ASSETS)
    assets["wh_inv_snapshot_daily"] = dataclasses.replace(assets["wh_inv_snapshot_daily"], owner="Walt Brubaker")
    after = c.run_demo(kit.db, graph, names, reg, assets)
    assert after["approvable_today"]["count"] == before["approvable_today"]["count"] + 1
    assert after["authority"]["tables_without_owner"] == ["stg_inventory_q_end"]


def test_cli_ch04_runs(tmp_path):
    out = cli.ch04(tmp_path)
    assert out["capability"]["datasets"] == 20 and out["capability"]["scoreboard"]["agents_able_to_start"] == 0


def test_intervals_come_from_the_wilson_function(kit):
    r = _demo(kit)["intervals_wilson_95"]
    assert r["sampled_accurate_56_of_84"][0] == round(56 / 84, 4)
    assert r["self_evident_accurate_53_of_53"][2] == 1.0 and r["self_evident_accurate_53_of_53"][1] < 0.95


def test_a_model_proposed_edge_stays_inferred_and_does_not_unblock_an_agent(kit):
    r = _demo(kit)["lineage_case"]
    assert r["proposed"]["status"] == "inferred" and r["proposed"]["confidence"] == 0.8
    assert r["status_counts_with_inferred"] == {"parsed": 26, "inferred": 1, "verified": 0}
    assert r["a3_blockers_inferred"] == ["lineage:ext_P19_onhand"] and r["a3_blockers_verified"] == []
    assert r["inferred_clears_blocker"] is False and r["verified_clears_blocker"] is True


def test_an_inferred_edge_must_carry_a_confidence():
    import pytest
    from haldenkit.lineage import Edge
    with pytest.raises(ValueError):
        Edge("a", "b", "table", "inferred", "x")


def test_proposed_rules_two_pass_one_is_a_belief_the_data_breaks_one_is_a_tolerance(kit):
    r = {x["rule"]: x for x in c.rule_trials(kit.db)}
    assert r["QR1"]["violations"] == 0 and r["QR2"]["violations"] == 0 and r["QR3"]["violations"] == 0
    assert r["QR4"]["violations"] == c.stale_comment(kit.db)["consignment_rows"] == 788
    assert r["QR5"]["violations"] == 4269 and r["QR5"]["rows"] == 13520


def test_naming_the_snapshot_owner_lets_one_more_dataset_be_signed_and_the_eo_reviewer_start(kit):
    r = _demo(kit)["after_snapshot_owner_named"]
    assert r == {"approvable_today": 6, "agents_able_to_start": 1, "agents_that_start": ["A5"]}

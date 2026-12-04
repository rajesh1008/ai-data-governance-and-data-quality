import dataclasses

from haldenkit import cli, evidence_grades as eg, value as v


def _run(kit):
    return eg.run_chapter(kit.db)


def test_nothing_external_can_reach_a_headline_grade(kit):
    rows = eg.grade_sheet()
    assert len(rows) == 10
    assert all(r["grade"] in (3, 4) for r in rows)
    s = eg.sheet_summary(rows)
    assert s["can_enter_a_headline"] == 0 and s["by_grade"] == {1: 0, 2: 0, 3: 1, 4: 9}


def test_strongest_design_is_still_grade_four_for_halden():
    e = eg.SOURCE_BY_ID["E9"]
    assert eg.strength(e) == 4
    g, why = eg.external_grade(e)
    assert g == 4 and why == ["transfer fails on same_sector and same_unit"]


def test_a_filed_case_in_the_same_kind_of_business_is_an_analogue():
    assert eg.external_grade(eg.SOURCE_BY_ID["E10"]) == (3, [])


def test_commissioned_and_predicted_claims_are_asserted():
    for eid in ("E4", "E5", "E6"):
        assert eg.external_grade(eg.SOURCE_BY_ID[eid])[0] == 4
    assert eg.sheet_summary(eg.grade_sheet())["strength_zero"] == ["E1", "E4", "E5"]


def test_changing_one_answer_changes_the_grade():
    e = eg.SOURCE_BY_ID["E6"]
    assert eg.external_grade(e)[0] == 4
    better = dataclasses.replace(e, answers={**e.answers, "measured": True})
    assert eg.external_grade(better)[0] == 3


def test_cost_of_bad_data_chain_breaks_in_three_places():
    p = eg.chain_problems(eg.CHAIN_COST_OF_BAD_DATA)
    assert len(p) == 3
    assert any("figure changes from 15 to 12.9" in x for x in p)
    assert any("'believe' to 'at least'" in x for x in p)
    assert any("without an open method" in x for x in p)


def test_genai_divide_chain_changes_population_and_measure():
    p = eg.chain_problems(eg.CHAIN_MIT)
    assert sum("population changes" in x for x in p) == 2
    assert sum("measure changes" in x for x in p) == 2
    assert not any("figure changes" in x for x in p)


def test_a_clean_chain_has_only_the_open_method_problem():
    h = eg.Hop("a", 10.0, "organisations", "cost", "", True)
    assert eg.chain_problems((h, dataclasses.replace(h, where="b"))) == []


def test_commissioned_composite_recomputes_from_its_printed_lines():
    t = eg.tei_check()
    assert t["lines_match_total"] and t["npv_recomputed"] == 16_216_027
    assert t["roi_recomputed_pct"] == 384.8
    assert t["capacity_share_pct"] == 80.1
    assert t["roi_if_no_capacity_counts_pct"] == -3.7
    assert t["break_even_capacity_share_pct"] == 0.95


def test_deck_lines_and_total_are_derived_from_stated_parameters():
    lines = {i.item_id: i.base_usd for i in eg.deck_lines()}
    assert lines["D1"] == 400 * 48 * 40 / 60 * 95 == 1_216_000.0
    assert lines["D2"] == 8_766.0 * 0.5 * 95 == 416_385.0
    assert eg.deck_total() == 1_995_335.0


def test_deck_as_stated_is_rejected_whole_by_the_cfo_test(kit):
    r = _run(kit)
    assert r["deck"]["accepted_as_stated_usd"] == 0
    assert all(r["deck"]["rejected_by_cfo_test"][k] for k in ("D1", "D2", "D3"))
    assert "no named owner for the measurement or assumption" in r["deck"]["rejected_by_cfo_test"]["D3"]


def test_restoring_owner_and_range_lets_only_the_supplier_line_in(kit):
    r = _run(kit)
    assert r["deck"]["after_restoring_d3"] == {"accepted_base_usd": 362950.0, "low_usd": 177845.5, "high_usd": 712937.5}


def test_the_bridge_from_deck_to_accepted_map_balances(kit):
    r = _run(kit)
    assert r["bridge"][-1]["balances"] and r["bridge"][-1]["running"] == 489036.16
    assert [b["running"] for b in r["bridge"][:4]] == [1995335.0, 779335.0, 362950.0, 489036.16]
    assert r["deck_to_map_ratio"] == 4.08


def test_prize_four_ways_and_the_spread(kit):
    s = _run(kit)["sizing_summary"]
    assert s["base_usd"]["Top-down share of revenue"] == 102_400_000.0
    assert s["multiple_of_accepted"] == {"Top-down share of revenue": 209.4,
                                          "Published composite scaled by revenue": 21.5,
                                          "The deck, bottom-up": 4.1}
    assert s["grades"]["The accepted map"] == 2


def test_like_for_like_hours_reuse_chapter_five(kit):
    lf = _run(kit)["like_for_like"]
    assert lf["half_of_like_for_like_hours"] == 1895.0 and lf["elena_quarter_hours"] == 947.5
    assert lf["elena_quarter_usd"] == 90012.5 and lf["assistant_hours_a_year"] == 12800.0


def test_cli_ch06_runs(kit, tmp_path):
    out = cli.ch06(tmp_path)
    assert out["evidence"]["scoreboard"]["external_figures_graded"] == 10


def test_without_the_infrastructure_line_break_even_moves_to_a_quarter_of_capacity():
    c = eg.tei_without("reduced infrastructure cost")
    assert c["roi_recomputed_pct"] == 291.1
    assert c["break_even_capacity_share_pct"] == 25.06
    assert c["roi_if_no_capacity_counts_pct"] == -97.4

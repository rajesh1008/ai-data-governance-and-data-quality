import csv
import datetime as dt
import io

from haldenkit import conflicts as cf
from haldenkit import definitions as defs
from haldenkit.cli import ch15


def test_discovery_window_and_dates():
    assert cf.DISCOVERY[0] == dt.date(2027, 6, 28) and cf.DISCOVERY[0].weekday() == 0
    assert cf.DISCOVERY[1].weekday() == 4 and cf.HANDED_TO_WALT.weekday() == 4
    assert cf.FIRST_RESOLUTION.weekday() == 1 and cf.JUNETEENTH_OBSERVED.weekday() == 4


def test_seven_definitions_are_all_distinct():
    d = cf.differences()
    assert len(cf.OTD) == 7 and d["distinct_by_all_attributes"] == 7


def test_one_pair_differs_only_in_calendar_and_formula_only_misses_it():
    d = cf.differences()
    assert d["pairs_differing_only_in_calendar"] == ["OTD-PLT|OTD-ETL"]
    assert d["distinct_by_formula_only"] == 6
    inj = cf.inject_formula_only()
    assert inj["on_time_definitions_seen"] == 6 and inj["in_conflict_formula_only"] < inj["in_conflict_all_attributes"]


def test_shipments_are_deterministic():
    a = [(x.order_id, x.line_no, x.shipments) for x in cf.shipments()]
    cf.shipments.cache_clear()
    b = [(x.order_id, x.line_no, x.shipments) for x in cf.shipments()]
    assert a == b


def test_calendars():
    sat = dt.date(2027, 6, 19)
    assert cf.working(sat, "plant", "P19") and not cf.working(sat, "plant", "P01")
    assert not cf.working(cf.JUNETEENTH_OBSERVED, "group", "P19")
    assert cf.working(cf.JUNETEENTH_OBSERVED, "plant", "P01")
    assert cf.roll(cf.JUNETEENTH_OBSERVED, "group", "P19") == dt.date(2027, 6, 21)
    assert cf.add_working(dt.date(2027, 6, 23), 2, "customer", "P19") == dt.date(2027, 6, 25)


def test_side_by_side_scores_the_same_lines_seven_ways():
    sb = cf.side_by_side()
    pcts = {x["rule"]: x["pct"] for x in sb["rows"]}
    assert len(pcts) == 7 and sb["spread_points"] == round(max(pcts.values()) - min(pcts.values()), 1)
    assert pcts["OTD-CS"] == sb["lowest"] and sb["board_figure"] == pcts["OTD-BRD"]
    assert next(x for x in sb["rows"] if x["rule"] == "OTD-CS")["unit"] == "orders"


def test_order_grain_is_stricter_than_its_lines():
    cs = cf.RULES["OTD-CS"]
    line_level = cf.Rule(**{**cs.__dict__, "rule_id": "X", "grain": "line"})
    assert cf.score(cs)["pct"] <= cf.score(line_level)["pct"]


def test_grace_window_only_helps():
    con = cf.RULES["OTD-CON"]
    no_grace = cf.Rule(**{**con.__dict__, "rule_id": "Y", "grace": 0})
    assert cf.score(con)["on_time"] >= cf.score(no_grace)["on_time"]


def test_timeline_line_splits_the_definitions():
    t = cf.timeline()
    assert t["plant"] == "P19" and t["key_account"]
    assert t["verdicts"]["OTD-PLT"]["on_time"] != t["verdicts"]["OTD-ETL"]["on_time"]
    assert 0 < t["on_time_count"] < 7 and t["on_time_count"] + t["late_count"] == 7


def test_detector_finds_212_in_conflict_and_31_in_the_board_pack():
    det = cf.detect()
    assert det["in_conflict"] == 212
    s = cf.register_summary()
    assert s["in_conflict"] == 212 and s["in_board_pack"] == 31


def test_november_list_same_count_different_list():
    n = cf.november()
    assert n["november_candidates"] == 212 and n["november_board"] == 31
    assert n["confirmed"] + n["not_conflicts"] == 212 and n["confirmed"] + n["new"] == 212
    assert n["new_board"] == ["order backlog, month-end"] and n["board_now"] == 31


def test_synonyms_are_not_conflicts():
    found = cf.detect()["conflicts"]
    for a, b, _ in cf.SYNONYM_PAIRS:
        assert a not in found and b not in found


def test_register_ranked_by_exposure_not_usage():
    rows = cf.register()
    ex = [x["exposure"] for x in rows]
    assert ex == sorted(ex, reverse=True)
    assert rows[0]["concept"] == "on-time delivery" and rows[0]["id"] == "CNF-001"
    usage = cf.inject_rank_by_usage()
    assert usage["order_backlog_rank_by_usage"] > 10
    assert all(x["exposure"] == round(x["board_appearances"] * x["money_usd"] / 1e6, 2) for x in rows)


def test_on_time_row_names_owner_and_decider():
    r = cf.register()[0]
    assert r["owner"] == "Marcus Odell" and r["decides"] == "Marcus Odell" and r["definitions"] == 7
    assert r["board_appearances"] == 7 and r["money_usd"] == round(cf.credits()["annualised_usd"] + cf.BONUS_POOL_USD, 2)


def test_no_owner_means_the_executive_decides():
    rows = [x for x in cf.register() if x["board_appearances"] and not x["owner"]]
    assert rows and all(x["decides"] == "the executive who names an owner" for x in rows)


def test_a4_moves_from_unknown_to_ambiguous_and_still_cannot_start():
    a4 = cf.a4_after_discovery()
    assert a4["before"].endswith("(unknown)") and a4["after"].endswith("(ambiguous)")
    assert len(a4["candidates"]) == 7 and a4["can_start"] is False


def test_copilot_never_said_which_definition():
    c = cf.copilot_sample()
    assert sum(c["by_route"].values()) == c["on_time_questions"] == 41 and c["said_which_definition"] == 0


def test_resolve_by_majority_moves_the_board_figure():
    m = cf.inject_resolve_by_majority()
    assert m["winner"] == "OTD-ETL" and m["board_figure_would_move_points"] > 0


def test_plant_targets_depend_on_the_definition():
    p = cf.plant_targets()["by_rule"]
    assert p["OTD-PLT"]["plants_at_target"] > p["OTD-BRD"]["plants_at_target"]


def test_definition_objects_reuse_the_chapter_1_detector():
    rec = defs.conflict_record([r.definition() for r in cf.OTD])
    assert rec is not None and "calendar" in rec.differing_attributes


def test_cli_writes_register_files(tmp_path):
    out = ch15(tmp_path)
    rows = list(csv.DictReader(io.StringIO((tmp_path / "conflict-register.csv").read_text())))
    assert len(rows) == 212 and rows[0]["concept"] == "on-time delivery"
    assert "ranked by board exposure" in (tmp_path / "conflict-register.md").read_text()
    sb = out["conflicts"]["scoreboard"]
    assert sb["agents_able_to_start"] == "3 of 5" and sb["definitions_in_conflict"].startswith("212")
    inj = ch15(tmp_path, "formula-only")["conflicts"]["injected"]
    assert inj["effect"]["on_time_definitions_seen"] == 6


def test_lineage_handover_counts_writers_of_on_time_tables():
    h = cf.lineage_handover()
    assert h["tables_written"] > h["figure_tables"] > 0 and h["writer_files"] > 0
    assert sum(h["figure_tables_by_definition"].values()) == h["figure_tables"]

import csv
import io

import pytest

from haldenkit import estate as es
from haldenkit import lineage
from haldenkit.cli import ch13


def test_census_finds_2431_files_and_keeps_2400_in_scope():
    c = es.census()
    assert c["found"] == 2431 and c["exact_duplicates"] == 19 and c["empty_or_comment_only"] == 12
    assert c["in_scope"] == 2400 == sum(c["by_kind"].values())
    assert c["by_kind"]["sql"] == 1870
    assert c["data_moving"] + c["orchestration_or_config"] == 2400


def test_estate_is_deterministic_and_paths_are_unique():
    a = [(f.path, f.text) for f in es.in_scope()]
    es._build.cache_clear()
    b = [(f.path, f.text) for f in es.in_scope()]
    assert a == b
    assert len({p for p, _ in a}) == 2400


def test_the_five_chapter_1_files_are_inside_the_estate_unchanged():
    real = {f.path.split("/")[-1]: f.text for f in es.in_scope() if f.path.startswith("sql/inventory/0")}
    assert set(real) == {p.name for p in es.REAL_PIPES.glob("*.sql")}
    for p in es.REAL_PIPES.glob("*.sql"):
        assert real[p.name] == p.read_text()


def test_pass_a_is_the_chapter_1_parser_and_reads_only_sql_files():
    rs = es.run_pass("A")
    assert sum(r.status == "not read" for r in rs) == 530
    assert all(r.kind == "sql" for r in rs if r.status != "not read")
    f = next(f for f in es.in_scope() if f.path == "sql/inventory/01_stg_inventory_q_end.sql")
    direct = lineage.parse_sql(f.text, file=f.path)
    r = next(r for r in rs if r.path == f.path)
    assert r.tables == {(e.source, e.target) for e in direct.edges if e.level == "table"}


def test_silent_files_are_counted_as_failures_not_successes():
    s = es.silent_files("A")
    assert s["files"] == 243
    assert s["by_construct"] == {"merge": 19, "report": 56, "templated": 56, "tsql": 112}
    assert es.coverage(name="A")["total"]["no_lineage_found"] == 243


def test_each_pass_reaches_further_and_d_is_the_reported_pass():
    p = {x["pass"]: x for x in es.passes_summary()}
    assert p["A"]["table_level"] < p["B"]["table_level"] <= p["C"]["table_level"] < p["D"]["table_level"]
    assert p["B"]["column_level"] < p["C"]["column_level"] < p["D"]["column_level"]
    t = es.coverage()["total"]
    assert (t["table_level"], t["column_level"], t["orchestration"], t["unresolved"]) == (2144, 2077, 103, 153)
    assert t["table_level"] + t["unresolved"] == t["data_moving"] == 2297


def test_every_parsed_edge_is_parsed_and_nothing_unresolved_carries_an_edge():
    for r in es.run_pass("D"):
        if r.status == "unresolved":
            assert not r.tables and not r.columns and r.constructs
    assert all(e.status == "parsed" for e in es.graph().edges)


def test_unresolved_list_names_a_route_and_guesses_nothing():
    u = es.unresolved_constructs()
    assert all(x["guessed"] == 0 and x["route"] != "review by the custodian" for x in u)
    table_level = {x["construct"]: x["files"] for x in u if x["level"] == "table"}
    assert sum(table_level.values()) == 153
    assert table_level["proprietary binary job format (ETL tool B repository)"] == 36


def test_insert_column_lists_map_by_position_not_by_name():
    r = es.FileResult("x.sql", "sql", "resolved")
    es._sql_text("INSERT INTO t (a_v, b) SELECT s.a, s.b FROM s", "x.sql", es.PASSES["D"], {"s": {"a": "v", "b": "v"}},
                 {}, None, r)
    assert r.columns == {("s.a", "t.a_v"), ("s.b", "t.b")}
    w = es.wrong_by_construct("A")
    assert w["column"]["insert_cols"] == 548


def test_temporary_tables_are_collapsed_only_in_pass_d():
    sql = "SELECT [a].[x] INTO #stage FROM dbo.s AS [a]; INSERT INTO [dbo].[t] SELECT [t].[x] AS [x] FROM #stage AS [t];"
    f = es.PFile("sql/y.sql", "sql", "temp", sql, True, {("s", "t")}, {("s.x", "t.x")})
    b, d = es.parse_file(f, es.PASSES["B"]), es.parse_file(f, es.PASSES["D"])
    assert ("#stage", "dbo.t") in b.tables and "temporary table taken as a dataset" in b.constructs
    assert d.tables == {("s", "t")} and d.columns == {("s.x", "t.x")}


def test_dynamic_sql_is_bound_only_from_literal_call_sites():
    bc = es.board_chain()
    sp = bc["sp_refresh_plant_extract"]
    assert sp["status"] == "resolved" and sp["bound_from_call_sites"]
    assert sp["targets"] == ["ext_p14_onhand", "ext_p19_onhand", "ext_p20_onhand", "ext_p24_onhand"]
    assert es.call_sites()["sp_refresh_plant_extract"] == ["P14", "P19", "P20", "P24"]
    assert es._eval_concat("'INSERT INTO ext_' + @p + '_x'", {"@p": "P19"}) == "INSERT INTO ext_P19_x"
    assert es._eval_concat("'INSERT INTO ' + @tgt", {"@p": "P19"}) is None


def test_board_chain_matches_chapter_1():
    bc = es.board_chain()
    assert bc["table_edges"] == 7 and bc["column_edges"] == 19


def test_accuracy_whole_estate_and_keyed_sample():
    a = es.accuracy()
    assert a["table"]["wrong"] == 4 and a["column"]["wrong"] == 17
    assert all(s.startswith("syn_") for s, _ in a["table"]["wrong_examples"])
    k = es.accuracy(paths=set(es.keyed_sample()))
    assert len(es.keyed_sample()) == 120
    assert k["table"]["precision_pct"] == 100.0 and k["table"]["recall_pct"] < 100.0


def test_names_fragment_without_normalisation():
    b, d = es.fragmentation("B"), es.fragmentation("D")
    assert b["names_seen"] > b["physical_tables"]
    assert b["files_with_a_temporary_table_as_a_dataset"] == 75 and d["files_with_a_temporary_table_as_a_dataset"] == 0
    assert d["synonyms_as_nodes"] == 4 == es.N_SYNONYM_FILES - es.N_SYNONYMS_EXPORTED


def test_ext_p19_onhand_has_two_writers():
    w = es.writers()
    assert w["ext_p19_onhand"] == ["jobs/load_p19_monday_count.py", "sql/inventory/05_sp_refresh_plant_extract.sql"]
    assert "ext_p19_onhand" in w["multi_writer_tables"]


def test_guessing_inside_dynamic_sql_raises_coverage_and_lowers_precision():
    g = es.inject_guess_dynamic()
    d = es.coverage()["total"]
    assert g["table_level"] > d["table_level"]
    assert g["table_precision_pct"] < es.accuracy()["table"]["precision_pct"]
    assert any(s == "etl_job_config" for s, _ in g["wrong_examples"])


def test_no_schema_and_single_dialect_injections():
    n = es.inject_no_schema()
    assert n["table_level"] == 2144 and n["column_level"] < 2077
    s = es.inject_single_dialect()
    assert s["unresolved"] > 153


def test_copperfield_parses_39_objects_and_draws_two_by_hand():
    c = es.copperfield()
    assert c["objects"] == 41 and c["parsed_objects"] == 39
    assert all(e["status"] == "verified" for e in c["hand_drawn"]) and len(c["hand_drawn"]) == 2


def test_cli_writes_the_two_deliverables(tmp_path):
    out = ch13(tmp_path)
    rep = (tmp_path / "parser-coverage-report.md").read_text()
    assert "| Total | 2400 | 2297 | 103 | 2144 | 2077 | 30 | 153 |" in rep
    rows = list(csv.DictReader(io.StringIO((tmp_path / "unresolved-constructs.csv").read_text())))
    assert sum(1 for r in {(x["path"], x["level"]) for x in rows} if r[1] == "table") == 153
    sb = out["estate"]["scoreboard"]
    assert sb["agents_able_to_start"] == "2 of 5" and sb["pipeline_files_table_level"] == "2144 of 2297 data-moving files"


def test_read_never_written_finds_the_four_synonyms():
    r = es.read_never_written()
    assert len(r["synonyms"]) == 4
    assert all(n.split("_")[1][3:5] in ("38", "39", "40") for n in r["linked_server_sources"])
    wrong = {s for s, _ in es.accuracy()["table"]["wrong_examples"]}
    assert wrong <= set(r["synonyms"])


def test_a_non_literal_call_site_blocks_binding(monkeypatch):
    monkeypatch.setattr(es, "_call_sites", lambda: (("sp_x", ("P1", None)), ("sp_y", ("P2",))))
    assert es.call_sites() == {"sp_y": ["P2"]}


def test_file_handoffs_start_outside_the_estate():
    fb = es.file_boundary()
    assert fb["file_datasets_read"] == sum(fb["loading_files_by_kind"].values())
    assert fb["written_inside_the_estate"] == 0

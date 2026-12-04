"""Chapter 13: the lineage behaviours the chapter's text depends on (added in heartbeat-run16).

These pin the Chapter 1 parser's known INSERT-list defect (the Try It Yourself exercise relies on it),
the naming rule, the silent-file repair, template substitution, the bound statement for P19 and the
arithmetic of Ravi's tally. No language model is called.
"""
from haldenkit import estate as es
from haldenkit import lineage


def _file(path):
    return next(f for f in es.in_scope() if f.path == path)


def test_chapter_1_parser_still_maps_an_insert_column_list_by_name():
    r = lineage.parse_sql("INSERT INTO t (a_v, b) SELECT s.a, s.b FROM s")
    assert {(e.source, e.target) for e in r.edges if e.level == "column"} == {("s.a", "t.a"), ("s.b", "t.b")}
    assert all(e.status == "parsed" for e in r.edges)


def test_canonical_names_drop_database_schema_brackets_and_case():
    for n in ("[halden_dw].[dbo].[WH_INV_SNAPSHOT_DAILY]", "dbo.wh_inv_snapshot_daily", "wh_inv_snapshot_daily"):
        assert es.canon(n) == "wh_inv_snapshot_daily"
    assert es.canon("#stage") == "#stage"          # temporary tables are the parser's job, not the evaluator's


def test_a_silent_tsql_file_in_pass_a_resolves_in_its_own_dialect():
    a = {r.path: r for r in es.run_pass("A")}
    legacy = sorted(p for p, r in a.items() if r.status == "no lineage found" and p.startswith("sql/legacy/"))
    assert len(legacy) == 112 == es.silent_files("A")["by_construct"]["tsql"]
    b = es.parse_file(_file(legacy[0]), es.PASSES["B"])
    assert b.status == "resolved" and b.tables


def test_templates_are_substituted_from_the_scheduler_env_only_in_pass_d():
    a = es.run_pass("A")
    path = next(r.path for r in a if r.status == "no lineage found" and _file(r.path).construct == "templated")
    f = _file(path)
    for p in "BC":
        r = es.parse_file(f, es.PASSES[p])
        assert r.status == "unresolved" and not r.tables
        assert any("template variable" in c for c in r.constructs)
    d = es.parse_file(f, es.PASSES["D"])
    assert d.status == "resolved" and d.tables


def test_the_bound_statement_for_p19_is_the_one_printed_in_the_chapter():
    f = _file("sql/inventory/05_sp_refresh_plant_extract.sql")
    sql = es._eval_concat(es.BIND_DECL.search(f.text).group(1), {"@plant": "P19"})
    assert sql == "INSERT INTO ext_P19_onhand SELECT * FROM wh_inv_snapshot_daily WHERE plant_id = 'P19'"


def test_ravis_tally_adds_up():
    c, cov = es.census(), es.coverage()["total"]
    assert c["found"] - c["exact_duplicates"] - c["empty_or_comment_only"] == c["in_scope"] == 2400
    assert c["in_scope"] - c["orchestration_or_config"] == cov["data_moving"] == 2297
    rows = es.unresolved_constructs()
    table_rows = sum(r["files"] for r in rows if r["level"] == "table")
    column_rows = sum(r["files"] for r in rows if r["level"] == "column")
    assert cov["data_moving"] - table_rows == cov["table_level"] == 2144
    assert cov["table_level"] - column_rows == cov["column_level"] == 2077
    assert round(100 * cov["table_level"] / cov["data_moving"], 1) == cov["table_level_pct_of_data_moving"] == 93.3
    assert all(r["guessed"] == 0 for r in rows)

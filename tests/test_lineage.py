import pytest

from haldenkit.lineage import Edge, LineageGraph, parse_sql, parse_directory
from conftest import PIPES


def test_parsed_edges_for_board_figure():
    graph, unresolved = parse_directory(PIPES)
    ups = {(e.source, e.target) for e in graph.upstream("rpt_board_inventory")}
    assert ("mart_inventory_net_by_plant", "rpt_board_inventory") in ups
    assert ("wh_inv_snapshot_daily", "stg_inventory_q_end") in ups
    assert ("wh_inv_reserve", "mart_inventory_net_by_plant") in ups
    assert all(e.status == "parsed" for e in graph.edges)
    assert len(unresolved) == 1 and "dynamic SQL" in unresolved[0]


def test_column_lineage_through_alias():
    r = parse_sql("CREATE TABLE t AS SELECT s.qty * s.cost AS v FROM src AS s", file="x.sql")
    cols = {(e.source, e.target) for e in r.edges if e.level == "column"}
    assert cols == {("src.qty", "t.v"), ("src.cost", "t.v")}


def test_cte_names_are_not_sources():
    sql = "CREATE TABLE t AS WITH c AS (SELECT a FROM base) SELECT c.a AS a FROM c"
    r = parse_sql(sql, file="cte.sql")
    assert {e.source for e in r.edges if e.level == "table"} == {"base"}
    # known limitation (v0.1): column lineage through a CTE is reported as unresolved, never guessed
    assert r.unresolved == ["cte.sql: ambiguous column c.a in t.a"]


def test_edge_status_invariants():
    with pytest.raises(ValueError):
        Edge("a", "b", "table", "inferred", "model")  # inferred needs confidence
    with pytest.raises(ValueError):
        Edge("a", "b", "table", "parsed", "parser", confidence=0.9)
    with pytest.raises(ValueError):
        Edge("a", "b", "table", "guessed", "x")
    g = LineageGraph([Edge("a", "b", "table", "inferred", "model", 0.7), Edge("b", "c", "table", "verified", "trace")])
    assert g.status_counts() == {"parsed": 0, "inferred": 1, "verified": 1}
    assert "dashed" in g.to_dot()

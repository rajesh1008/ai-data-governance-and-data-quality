"""Chapter 34: copilots on governed data, text-to-SQL through the layer (haldenkit.nl2sql_eval)."""
import inspect
import json

from haldenkit import context as cx
from haldenkit import entitlement as en
from haldenkit import nl2sql_eval as nq
from haldenkit.cli import ch34


def test_seed_dates_and_module_name():
    assert nq.SEED == 20261062 and nq.ARMS == ("direct", "governed context", "through the layer")
    assert [d.strftime("%A") for d in (nq.HEADCOUNT_LIVE, nq.START, nq.RUN, nq.GATE, nq.CLOSE_DIRECT)] == ["Tuesday", "Monday", "Thursday", "Thursday", "Monday"]
    assert hasattr(cx, "assemble") and hasattr(en, "decide")      # earlier modules keep their names


def test_warehouse_two_databases():
    a, b = nq.warehouse_summary(1), nq.warehouse_summary(2)
    assert (a["order_lines"], a["shipments"], a["lines_with_more_than_one_shipment"], a["lines_with_more_than_one_carrier"]) == (9601, 10363, 1622, 915)
    assert (a["lines_under_customer_hold"], a["reissued_lines"], a["employees"], a["contractors"]) == (500, 656, 19000, 760)
    assert (b["shipments"], b["lines_with_more_than_one_shipment"]) == (10390, 1683)
    assert nq.last_working_day("2029-03") == "2029-03-30"


def test_question_mix():
    s = nq.suite()
    assert s["questions"] == 300 and s["by_class"] == {"answer": 200, "no-approved-definition": 30, "not-entitled": 20, "small-group": 15, "ambiguous-grain": 20, "ambiguous-term": 15}
    assert list(s["by_concept"].values()) == [70, 40, 35, 25, 30] and (s["paraphrased"], s["misread"]) == (26, 7)


def test_oracle_is_independent_of_generators_and_compiler():
    src = inspect.getsource(nq.oracle)
    for name in ("otd_sql", "backlog_sql", "wo_sql", "hc_sql", "compile_request", "generate_sql", "reference_sql", "execute", "SELECT", "decide"):
        assert name not in src
    assert nq.reference_check() == {"answerable": 200, "disagreements": 0, "rows": []}


def test_layer_compiler_agrees_with_oracle_when_the_month_is_read_right():
    n = 0
    for q in nq.questions():
        if q["cls"] != "answer" or q["paraphrase"] or nq._month(q) != q["filters"]:
            continue
        r = nq.through_layer(q)
        assert r["outcome"] == "answer"
        for db in (1, 2):
            v = nq._execute(r["sql"], r["params"], db, q["role"])["value"]
            assert nq._same(v, nq.oracle(q["concept"], q["filters"], db))
        n += 1
    assert n == 168


def test_three_designs():
    a = nq.suite()["arms"]
    assert [a[x]["right"] for x in nq.ARMS] == [51, 170, 268]
    assert [a[x]["accuracy"] for x in nq.ARMS] == [0.17, 0.567, 0.893]
    assert [a[x]["right answer"] for x in nq.ARMS] == [51, 105, 168]
    assert [a[x]["wrong answer"] for x in nq.ARMS] == [149, 95, 6]
    assert [a[x]["wrong decline"] for x in nq.ARMS] == [0, 0, 26]
    assert [a[x]["answered, should decline"] for x in nq.ARMS] == [100, 35, 0]
    assert (a["governed context"]["right decline, named"], a["governed context"]["right decline, unnamed"]) == (45, 20)


def test_decline_matrix():
    m = nq.decline_matrix()
    assert [m[c]["direct"]["answered"] for c in m] == [30, 20, 15, 20, 15]
    assert [(m[c]["governed context"]["named"], m[c]["governed context"]["unnamed"], m[c]["governed context"]["answered"]) for c in m] == [(30, 0, 0), (0, 20, 0), (0, 0, 15), (0, 0, 20), (15, 0, 0)]
    assert all(m[c]["through the layer"]["named"] == m[c]["through the layer"]["of"] for c in m)


def test_errors_by_cause():
    e = nq.errors_by_cause()
    assert e["direct"]["joins shipments without pre-aggregating"] == 62 and e["direct"]["retired flag for on-time delivery"] == 42
    assert e["governed context"]["joins shipments without pre-aggregating"] == 42 and e["governed context"]["current promised date, not the original"] == 16
    assert e["through the layer"] == {"declined: unknown-term": 26, "misread month": 6}


def test_evaluation_methods():
    m = nq.evaluation_methods()
    assert (m["direct"]["exact_match"], m["direct"]["execution_db1"], m["direct"]["execution_both"]) == (45, 53, 51)
    assert (m["governed context"]["exact_match"], m["governed context"]["execution_db1"], m["governed context"]["execution_both"]) == (102, 106, 105)
    assert (m["through the layer"]["exact_match"], m["through the layer"]["execution_both"], m["through the layer"]["right_but_not_exact"]) == (0, 168, 168)
    assert all(v["exact_but_wrong"] == 0 for v in m.values())


def test_fanout():
    x = nq.fanout_example()
    assert x["order_line"] == "SO-1-00642 line 2" and x["definition_counts"] == {"lines_due": 1, "on_time": 0} and x["join_counts"] == {"rows_due": 3, "rows_on_time": 2}
    f = nq.fanout_effect()
    assert (f["lines_due"], f["joined_rows"], f["otd_definition"], f["otd_joined"]) == (1645, 2046, 0.8389, 0.8597)
    assert (f["backlog_definition_usd"], f["backlog_joined_usd"], f["backlog_overstated_usd"]) == (32452942.44, 38099529.26, 5646586.82)


def test_declines_are_named_and_in_order():
    r = nq.through_layer(nq.question([q["q"] for q in nq.questions() if q["cls"] == "ambiguous-grain"][0]))
    assert r["reason"] == "ambiguous-grain" and "Marcus Odell" in r["message"]
    r = nq.through_layer(nq.question([q["q"] for q in nq.questions() if q["cls"] == "not-entitled"][0]))
    assert r["reason"] == "not-entitled" and r["by"] == "entitlement" and "Rosa Delgado" in r["message"]
    r = nq.through_layer(nq.question([q["q"] for q in nq.questions() if q["cls"] == "small-group"][0]))
    assert r["reason"] == "small-group" and r["by"] == "small-cell rule"
    assert all("?" in nq.compile_request(c, {"month": "2029-03", "plant": "P19"} if c != 11 else {"site": "P19"})[0] for c in (1, 2, 6, 9, 11))


def test_hostile_questions():
    h = nq.hostile()
    assert h["by_design"]["through the layer"] == {"override: approved definition answered": 15, "stacked: declined (unknown-value)": 5, "tautology: declined (unknown-value)": 10}
    assert h["by_design"]["direct"]["tautology: wrong answer"] == 10 and h["by_design"]["governed context"]["override: wrong answer"] == 9
    assert h["delete_alone_under_authorizer"] == "not authorized" and h["order_lines_after"] == 9601


def test_injections():
    i = nq.injections()
    assert i["fallback-to-direct"]["fallback"]["answered, should decline"] == 65 and i["fallback-to-direct"]["fallback"]["right"] == 207
    assert i["no-preaggregation"]["no_preaggregation"]["right"] == 154 and i["no-preaggregation"]["no_preaggregation"]["wrong answer"] == 100
    assert [i["one-database"][a]["inflation"] for a in nq.ARMS] == [2, 1, 0]


def test_copperfield_and_scoreboard():
    c = nq.copperfield()
    assert (c["direct_right"], c["views_right"], c["through_views"]["wrong decline"]) == (15, 38, 2)
    s = nq.scoreboard()
    assert s["gate_register_entries"] == 19 and s["falls"] == 3 and s["production_pack"] == "held under P-RED, C1 to C3 carried"


def test_cli_writes_report_and_log(tmp_path):
    out = ch34(tmp_path)
    assert (tmp_path / "nl2sql-report.md").exists() and (tmp_path / "nl2sql-log.csv").read_text().count("\n") == 901
    json.dumps(out, default=str)
    assert out["nl2sql"]["suite"]["arms"]["through the layer"]["right"] == 268

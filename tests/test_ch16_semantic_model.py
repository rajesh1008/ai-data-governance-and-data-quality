import datetime as dt

import yaml

from haldenkit import conflicts as cf
from haldenkit import semantic_model as sm
from haldenkit.cli import ch16


def test_dates():
    assert sm.SESSION == cf.FIRST_RESOLUTION and sm.SESSION.weekday() == 1
    assert sm.PROPOSAL.weekday() == 4 and sm.COPILOT_FLAG_OFF.weekday() == 0
    assert sm.APPROVED.weekday() == 2 and sm.MODEL_V02.weekday() == 1
    assert sm.PROPOSAL < sm.COPILOT_FLAG_OFF < sm.APPROVED < sm.MODEL_V02


def test_every_ch15_rule_is_one_setting_of_the_time_logic():
    for rid, x in sm.reexpress().items():
        assert x["pct_ch15"] == x["pct_model"], rid
        assert x["population_match"] and x["every_line_same_verdict"], rid


def test_line_facts_deterministic_and_holds_only_on_late_lines():
    a = dict(sm.line_facts())
    sm.line_facts.cache_clear()
    assert a == sm.line_facts()
    brd = cf.RULES["OTD-BRD"]
    for x in cf.shipments():
        f = sm.line_facts()[(x.order_id, x.line_no)]
        if f["customer_hold"]:
            assert not cf.line_on_time(x, brd)
        assert (f["reissue_by"] is None) == (x.original_requested is None)


def test_board_bridge_is_cumulative_and_ends_at_the_group_measure():
    b = sm.board_bridge()
    assert b["steps"][0]["pct"] == 81.7
    assert b["steps"][-1]["pct"] == sm.score(sm.GROUP_TL)["pct"] == b["after"]
    total = sum(s["change_points"] for s in b["steps"][1:])
    assert abs(total - b["change_points"]) < 0.15


def test_calendar_by_event():
    assert sm.TimeLogic(event="ship", calendar="by_event").cal() == "plant"
    assert sm.TimeLogic(event="delivery", calendar="by_event").cal() == "customer"


def test_approved_model_passes_and_draft_fails():
    assert sm.validate(sm.model()) == []
    checks = {f["check"] for f in sm.validate(sm.draft_v01())}
    assert {"one served measure per name", "a person owns every served measure", "grain declared as an entity",
            "calendars are data", "decision record cited", "no fan-out"} <= checks


def test_one_served_measure_per_name_and_retired_not_served():
    m = sm.model()
    assert all(len(ids) == 1 for ids in m["names"].values())
    for x in sm.MEASURES:
        if x.status in ("retired", "local"):
            assert not x.served
        if x.served:
            assert x.owner and x.decision == "DR-CNF-001"


def test_plant_measure_unchanged_in_2027():
    pv = sm.plant_view()
    assert pv["plant_measure_june"] == cf.score(cf.RULES["OTD-PLT"])["pct"]
    assert pv["plants_at_92"] == cf.plant_targets()["by_rule"]["OTD-PLT"]["plants_at_target"]
    assert pv["private_adjustment"]["P14"]["lines_left_out"] > 0


def test_contract_measure_counts_key_account_lines_and_matches_credits():
    s = sm.measure_score(sm.MEASURE["OTD-CON"])
    c = cf.credits()
    assert s["population"] == c["key_account_lines"]
    assert s["population"] - s["on_time"] == c["late_under_contract"]


def test_calendar_rows_and_bitemporal_reading():
    rows = sm.calendar_table()
    plant, day = sm.stocktake()
    known = sm.as_recorded(rows, sm.BOARD_CUTOFF_JULY)
    now = sm.as_recorded(rows, sm.MODEL_V02)
    assert known[(f"plant:{plant}", day)] is True and now[(f"plant:{plant}", day)] is False
    shipped = {s[0] for x in cf.shipments() if x.plant == plant for s in x.shipments}
    assert day not in shipped


def test_restatement_reproduces_the_published_figure():
    r = sm.restatement()
    assert r["matches_ch15_plant_score"]
    assert r["on_time_as_corrected"] >= r["on_time_as_published"]


def test_resolver_after_decision():
    a = sm.resolver_answers()
    assert a["on-time delivery"] == {"outcome": "resolved", "definition": "OTD-GRP"}
    assert a["fct_ship_line.on_time_flag"]["outcome"] != "resolved"
    assert a["customer OTIF (order)"]["definition"] == "OTD-CS"


def test_a4_still_blocked_on_the_inbound_concept():
    a = sm.a4_after_decision()
    assert a["resolutions"]["on-time delivery"]["outcome"] == "resolved"
    assert a["blockers"] == ["concept:supplier on-time delivery (inbound) (ambiguous)"]
    assert a["can_start"] is False


def test_trace_of_the_saltillo_line():
    t = sm.trace_line()
    assert t["measures"]["OTD-GRP"]["on_time"] is False and t["measures"]["OTD-CON"]["on_time"] is True
    assert t["measures"]["OTD-PLT"]["due"] == "2027-06-18"


def test_routes_add_up():
    r = sm.routes()
    assert r["places"] == r["places_changing"] + r["places_unchanged"]
    assert r["places"] == sum(sum(v.values()) for v in cf.where_each_lives().values())


def test_inject_bare_name():
    x = sm.inject_bare_name()
    assert x["resolver"] == "ambiguous" and len(x["findings"]) == 1


def test_inject_grain_fanout():
    x = sm.inject_grain_fanout()
    assert x["fanned_rows"] > x["right_population"] and x["fanned_pct"] != x["right_pct"]
    assert any(f["check"] == "no fan-out" for f in x["check"])


def test_inject_calendar_in_code_moves_the_group_figure():
    x = sm.inject_calendar_in_code()
    assert x["group_wrong"] != x["group_right"]
    assert any(a != b for a, b in x["mexican_plants_plant_measure"].values())


def test_decision_record_shape():
    d = sm.decision_record()
    for k in ("context", "options", "decision", "consequences", "confirmation", "not_decided", "review"):
        assert d[k]
    assert [s for s, _ in d["status"]] == ["proposed", "accepted"]
    md = sm.decision_markdown()
    assert md.startswith("# DR-CNF-001") and "## Considered options" in md


def test_model_yaml_round_trips():
    doc = yaml.safe_load(sm.model_yaml())["semantic_model"]
    assert doc["version"] == "0.2" and len(doc["measures"]) == 7
    assert sum(1 for m in doc["measures"] if m["served"]) == 4


def test_scoreboard_cells():
    s = sm.scoreboard()
    assert s["semantic_model_checks"].endswith("v0.2 0")
    assert s["a4_blockers"] == ["concept:supplier on-time delivery (inbound) (ambiguous)"]


def test_cli_writes_files(tmp_path):
    out = ch16(tmp_path)
    assert (tmp_path / "semantic-model.yml").exists() and (tmp_path / "decision-record-DR-CNF-001.md").exists()
    assert out["semantic_model"]["scoreboard"]["agents_able_to_start"]

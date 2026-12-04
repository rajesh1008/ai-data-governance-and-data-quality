import datetime as dt
import math

from haldenkit import opmodel as o


def test_placement_rule_order_and_counts():
    m = o.matrix()
    assert m["counts"] == {"central": 8, "federated": 5, "embedded": 4}
    assert len(m["rows"]) == 17
    # independence wins over reach and over code
    a = o.Activity("X", "x", "team", "code", True, "someone")
    assert o.place(a)[0] == "central"
    assert o.place(o.Activity("Y", "y", "division", "code", False, "someone"))[0] == "embedded"
    assert o.place(o.Activity("Z", "z", "division", "process", False, "someone"))[0] == "federated"


def test_data_office_holds_no_decision_about_meaning():
    assert o.matrix()["decisions_held_by_data_office"] == []
    for s in o.PUBLISHED:
        assert "data office" not in s.decides.lower()


def test_published_catalogue_is_clean_and_has_five_core_services():
    assert o.catalogue_problems(o.PUBLISHED) == []
    assert {s.name for s in o.PUBLISHED} >= {"Definitions", "Access", "Exceptions", "Quality", "Lineage"}
    s1 = next(s for s in o.PUBLISHED if s.sid == "S1")
    assert {lv.stage: lv.working_days for lv in s1.levels} == {"acknowledge": 1, "route": 2, "decide": 10, "publish": 2}


def test_draft_had_seven_problems_found_by_audit():
    probs = o.catalogue_problems(o.DRAFT)
    assert len(probs) == 7
    assert any("pauses for 'owner unavailable'" in p for p in probs)
    assert any("S4: service owner 'Data Office quality team' is not a person" == p for p in probs)


def test_injections_are_caught():
    assert len([p for p in o.catalogue_problems(o.inject_team_decider()) if p.startswith("S1")]) == 2
    assert [p for p in o.catalogue_problems(o.inject_paused_clock()) if p.startswith("S1")] == [
        "S1: stage 'decide' clock pauses for 'owner unavailable'; it may pause only for the requester"]


def test_working_days():
    assert o.wd_between(dt.date(2027, 2, 5), dt.date(2027, 2, 8)) == 1      # Friday to Monday
    assert o.add_wd(dt.date(2027, 2, 5), 1) == dt.date(2027, 2, 8)
    assert len(o.working_days()) == 20


def test_requests_are_deterministic_and_respect_the_cutoff():
    a, b = o.requests(), o.requests()
    assert [(r.rid, r.received, r.decided) for r in a] == [(r.rid, r.received, r.decided) for r in b]
    assert len(a) == 141
    for r in a:
        for f in ("acknowledged", "routed", "decided", "published"):
            d = getattr(r, f)
            assert d is None or d <= o.CUTOFF
        assert o.START <= r.received <= o.CUTOFF


def test_notable_requests():
    rs = {r.rid: r for r in o.requests()}
    assert rs["DEF-001"].outcome == "to conflict process" and not rs["DEF-001"].owner_known
    assert o.wd_between(rs["DEF-001"].received, rs["DEF-001"].decided) == 19
    assert rs["ACC-001"].decided == dt.date(2027, 2, 12)
    assert rs["INV-003"].subject.startswith("owner for the supplier master")


def test_service_report_where_time_goes():
    rep = o.service_report()
    t = rep["totals"]
    assert t["requests"] == 141 and t["no_owner_at_receipt"] == 33
    assert t["by_stage_all_services"]["route"]["met_pct"] == 71.1
    assert t["by_stage_all_services"]["acknowledge"]["met_pct"] == 96.5
    s1 = rep["services"]["S1"]
    assert s1["requests"] == 37 and s1["no_owner_at_receipt"] == 15
    assert s1["stages"]["route"]["met_pct"] == 55.9 and s1["stages"]["decide"]["met_pct"] == 94.1
    assert t["definitions_received_to_decision_median_wd"] == {"owner_known": 6.0, "no_owner": 10}


def test_weekly_open_rises():
    w = o.weekly_open()
    assert [x["open"] for x in w] == [13, 16, 15, 18]


def test_erlang_c_known_values():
    # one server: P(wait) equals utilisation
    assert math.isclose(o.erlang_c(1, 0.5), 0.5)
    # two servers, offered load 1: textbook value 1/3
    assert math.isclose(o.erlang_c(2, 1.0), 1 / 3)
    assert o.mmc_time_in_system(5, 1, 3) == math.inf


def test_pooling_model():
    p = o.pooling()
    assert p["requests_4_weeks"] == 37 and p["utilisation"] == 0.845
    assert p["federated_as_found_mean_wd"] == "unbounded"
    assert p["federated_saturates_above_share"] == 0.395
    assert p["central_k1_wd"] == 3.49 and p["federated_proportional_mean_wd"] == 8.82
    assert p["break_even_k_vs_proportional"] == 1.111 and p["saturation_k"] == 1.184
    assert p["central_k1_3_at_70pct_wd"] == 6.04 and p["federated_proportional_at_70pct_mean_wd"] == 3.78


def test_raci_one_accountable_person_per_decision():
    s = o.raci_summary()
    assert s["rows"] == 42 and s["products_with_a_person_accountable_everywhere"] == 6
    assert s["products_clean"] == ["P1", "P5"]
    assert s["products_without_steward"] == ["P2", "P3", "P4", "P6"]
    p5 = o.raci(o.PRODUCTS_FEB[4])
    assert p5["define meaning"]["Hannah Voss"] == "AR"


def test_team_owner_fails_raci():
    bad = o.Product("PX", "x", ("t",), "Operations", "Teresa Lund", "Data Platform Engineering")
    c = o.raci_check(bad)
    assert not c["accountable_person_on_every_decision"]
    assert any("is not a named person" in p for p in c["problems"])


def test_scoreboard_names_move_signable_not_agents():
    s = o.scoreboard()
    assert s["datasets_signable_before"] == "8 of 20" and s["datasets_signable_after"] == "11 of 20"
    assert s["newly_signable"] == ["dim_supplier", "fct_ship_line", "ref_plant"]
    assert s["claims_total"] == 19 and s["claims_by_status"]["Claimed"] == 17


def test_copperfield_segregation():
    c = o.copperfield()
    assert c["draft_problems"] == ["C3: the person who runs the service also takes the decision"]
    assert c["after_fix"] == []


def test_custodian_team_as_decider_is_refused():
    from haldenkit import opmodel as om
    cat = om._replace(om.PUBLISHED, "S2", decides="Data Platform Engineering")
    probs = om.catalogue_problems(cat)
    assert probs == ["S2: the decision is taken by 'Data Platform Engineering', a group; the service would become the gatekeeper"]


def test_pooling_break_even_at_70pct():
    from haldenkit import opmodel as om
    p = om.pooling()
    assert p["break_even_k_vs_proportional_at_70pct"] == 1.224
    assert p["break_even_k_vs_proportional"] < p["break_even_k_vs_proportional_at_70pct"]

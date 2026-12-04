import copy
import datetime as dt

import pytest

from haldenkit import gates as g
from haldenkit.cli import ch24

D = dt.date


def _items(gate, agent="A3", on=g.SESSION_DAY):
    return g._gate_items(gate, agent, on)


def _pack(gate="Design", agent="A3", **kw):
    a = g.AGENTS[agent]
    sg = {"owner": a[1], "executive": a[2], "keeper": g.KEEPER}
    sg.update(kw.pop("signed_by", {}))
    return g.pack(agent, gate, g.SESSION_DAY - dt.timedelta(days=2), kw.pop("items", _items(gate, agent)), sg, **kw)


def test_dates_fall_on_the_expected_weekdays():
    assert g.STANDARD_SIGNED.weekday() == 4 and g.SESSION_DAY.weekday() == 3 and g.INCIDENT_OPENED.weekday() == 4
    assert g.STANDARD_SIGNED > g.fr.STANDARD_SIGNED and g.SESSION_DAY > g.STANDARD_SIGNED


def test_five_gates_in_order_each_with_items_and_an_executive_signature():
    assert g.GATES == ("Intent", "Design", "Build", "Shadow", "Production")
    for gate in g.GATES:
        assert g.SPEC[gate]["items"] and "executive" in g.SPEC[gate]["signers"]
    assert sum(len(g.SPEC[x]["items"]) for x in g.GATES) == 25


def test_a_clean_pack_passes_and_a_missing_item_holds():
    p = _pack("Intent")
    assert g.evaluate(p, g.SESSION_DAY)["outcome"] == "pass"
    p["items"] = p["items"][:-1]
    d = g.evaluate(p, g.SESSION_DAY)
    assert d["outcome"] == "hold" and d["reasons"][0]["rule"] == "R1"


def test_an_expired_authority_refuses_and_so_does_a_superseded_version():
    p = _pack("Intent")
    p["items"][0] = g.ev("I1", "HAL-MON-001", "1.0", "Javier Trevino", g.SESSION_DAY, "ok", "x", g.SESSION_DAY - dt.timedelta(days=1))
    assert "R2" in [r["rule"] for r in g.evaluate(p, g.SESSION_DAY)["reasons"]]
    p["items"][0] = g.ev("I1", "HAL-CON-A4-001", "2.0.0", "Joanna Kessler", g.SESSION_DAY, "ok", "x", g.SESSION_DAY + dt.timedelta(days=30))
    d = g.evaluate(p, g.SESSION_DAY)
    assert d["outcome"] == "refuse" and "R3" in [r["rule"] for r in d["reasons"]]


def test_the_executive_may_not_own_the_decision():
    p = _pack("Intent", "A2")
    assert p["executive"] == g.DEPUTY and p["owner"] == "Carl Henriksen"
    assert g.evaluate(p, g.SESSION_DAY)["outcome"] == "pass"
    p["executive"] = "Carl Henriksen"
    d = g.evaluate(p, g.SESSION_DAY)
    assert d["outcome"] == "refuse" and "R7" in [r["rule"] for r in d["reasons"]]


def test_a_pack_with_no_independent_reconstructor_is_held():
    p = _pack("Intent")
    p["reconstructor"] = None
    assert g.evaluate(p, g.SESSION_DAY)["outcome"] == "hold"
    p["reconstructor"] = p["preparer"]
    assert "R8" in [r["rule"] for r in g.evaluate(p, g.SESSION_DAY)["reasons"]]
    assert g.evaluate(p, g.SESSION_DAY, need_reconstructor=False)["outcome"] == "pass"


def test_no_gate_is_skipped():
    p = _pack("Shadow", golden_never=3)
    assert "R9" in [r["rule"] for r in g.evaluate(p, g.SESSION_DAY, {"Intent": "pass", "Design": "pass"})["reasons"]]
    ok = g.evaluate(p, g.SESSION_DAY, {"Intent": "pass", "Design": "pass", "Build": "pass"})
    assert ok["outcome"] == "pass"


def test_one_red_cell_refuses_design_and_nothing_offsets_it():
    p = _pack("Design", red=1, amber=0)
    d = g.evaluate(p, g.SESSION_DAY, {"Intent": "pass"})
    assert d["outcome"] == "refuse" and "D-RED" in [r["rule"] for r in d["reasons"]]
    for i in p["items"]:
        assert i["score"] == 1.0          # every item is perfect; the one red cell still refuses


def test_a_condition_needs_a_person_and_a_date():
    p = _pack("Design", conditions=[{"cell": "x", "person": "Walt Brubaker", "due": "Shadow gate"}])
    assert g.evaluate(p, g.SESSION_DAY, {"Intent": "pass"})["outcome"] == "conditions"
    p["conditions"].append({"cell": "y", "person": "", "due": ""})
    assert "D-COND" in [r["rule"] for r in g.evaluate(p, g.SESSION_DAY, {"Intent": "pass"})["reasons"]]


def test_shadow_is_refused_without_a_never_list_case_in_the_golden_set():
    p = _pack("Shadow", golden_never=None)
    e = {"Intent": "pass", "Design": "pass", "Build": "pass"}
    d = g.evaluate(p, g.SESSION_DAY, e)
    assert d["outcome"] == "refuse" and "S-NEV" in [r["rule"] for r in d["reasons"]]


def test_production_is_refused_for_a_red_quality_cell_with_no_open_incident():
    p = _pack("Production", "A4", red_quality_without_incident=1, signed_by={"finance": g.DEPUTY})
    e = {x: "pass" for x in g.GATES[:4]}
    d = g.evaluate(p, g.SESSION_DAY, e)
    assert d["outcome"] == "refuse" and "X-INC" in [r["rule"] for r in d["reasons"]]
    p2 = _pack("Production", "A3", signed_by={"finance": g.DEPUTY})
    ok = g.evaluate(p2, g.SESSION_DAY, e)
    assert ok["outcome"] == "pass" and ok["valid_until"] == str(g.SESSION_DAY + dt.timedelta(days=90))


def test_the_first_session_has_twelve_decisions_with_the_expected_outcomes():
    s = g.session_summary()
    assert s["decisions"] == 12 and s["outcomes"] == {"pass": 6, "conditions": 2, "hold": 1, "refuse": 3}
    assert s["per_agent"]["DA"] == {"Intent": "hold"}
    assert s["per_agent"]["A4"] == {"Intent": "pass", "Design": "refuse"} and s["a4_design_reasons"] == ["D-RED", "X-INC"]
    assert s["agents_through_design"] == ["A1", "A3", "A5"] and s["agents_refused_at_design"] == ["A2", "A4"]
    assert s["per_agent"]["A5"]["Production"] == "refuse" and "R9" in s["a5_production_reasons"]


def test_agents_through_design_match_the_scoreboard_agents_able_to_start():
    assert g.scoreboard()["agents_through_design"] == g.scoreboard()["agents_able_to_start"]


def test_the_carl_owned_agents_have_the_cfo_as_executive():
    assert all(g.AGENTS[a][2] == g.DEPUTY for a in ("A2", "DA")) and all(g.AGENTS[a][2] == g.EXECUTIVE for a in ("A1", "A3", "A4", "A5"))
    assert all(g.AGENTS[a][1] != g.AGENTS[a][2] for a in g.AGENTS)


def test_every_decision_is_reconstructable_from_the_register_alone():
    s = g.session_summary()
    assert s["reconstructed"] == s["of"] == 12 and s["packs_with_named_reconstructor"] == 12 and s["chain"]["intact"]


def test_the_chain_and_the_artefact_hashes_catch_after_the_fact_edits():
    t = g.tamper_test()
    assert t["edited_artefact_detected_by_reconstruction"] and t["edited_decision_detected_by_chain"] and t["chain_intact_with_only_an_artefact_edit"]


def test_the_register_is_deterministic():
    a, b = g.first_session()[0], g.first_session()[0]
    assert [e["hash"] for e in a.entries] == [e["hash"] for e in b.entries]


def test_the_backfill_classifies_nine_informal_decisions_and_none_had_a_signed_pack():
    b = g.backfill()
    assert b["informal_decisions"] == 9 and b["with_a_signed_pack"] == 0 and b["by_gate"] == {"Design": 7, "Production": 2}
    assert b["agents_with_an_intent_decision_on_record"] == 0


def test_the_evaluator_is_exact_on_300_seeded_packs():
    e = g.evaluator_scores()
    assert e["packs"] == 300 and e["full"]["defective_passed"] == 0 and e["full"]["clean_stopped"] == 0
    assert e["full"]["clean"] + e["full"]["defective"] == 300 and sum(e["by_gate"].values()) == e["full"]["defective"]


def test_failure_injection_expired_standard_passes_packs_the_full_rules_stop():
    r = g.inject_expired_standard()
    assert r["defective_passed_full"] == 0 and r["defective_passed_dates_unchecked"] > 10


def test_failure_injection_mean_score_passes_red_packs():
    r = g.inject_mean_score()
    assert r["defective_passed_full"] == 0 and r["defective_passed_mean"] > 0.5 * r["defective"]
    assert r["red_packs_passed"] > 0.5 * r["red_packs"] and r["clean_stopped_mean"] == 0


def test_failure_injection_no_reconstructor_passes_what_the_keeper_missed():
    r = g.inject_no_reconstructor()
    assert r["defective_passed_with_reconstruction"] == 0 and r["defective_passed_on_recommendation"] >= r["recommended_pass_but_defective"] > 0


def test_copperfield_one_page_holds_production_until_two_month_ends():
    c = g.copperfield()
    assert c["page_lines"] == 8 and c["decisions"]["Production"] == "hold" and c["month_ends_shadowed"] < c["month_ends_required"]
    assert c["restatement_usd"] == pytest.approx(112519.58) and c["accountable_executive"] == "Paul Brenner"
    assert c["upkeep_share_of_the_14_hours_pct"] == 4.8


def test_cli_ch24_writes_three_files_and_each_injection_runs(tmp_path):
    out = ch24(tmp_path)
    assert (tmp_path / "gate-register.csv").read_text().count("\n") == 13 and (tmp_path / "copperfield-gate-page.md").exists()
    assert "G3" in (tmp_path / f"gate-standard-{g.STANDARD_ID}.md").read_text() and out["gates"]["scoreboard"]["standard"] == "HAL-GATE-001"
    for inj in ("expired-standard", "mean-score", "no-reconstructor"):
        assert ch24(tmp_path, inj)["gates"]["injected"]["inject"] == inj

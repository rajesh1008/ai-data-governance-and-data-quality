"""Chapter 39: the agent data contract (haldenkit.agent_contract)."""
import json

from haldenkit import agent_contract as ac
from haldenkit import autopsy_merge as am
from haldenkit.cli import ch39


def test_seed_dates_and_no_name_clash():
    assert ac.SEED == 20261067 and am.SEED == 20261066
    days = [d.strftime("%a") for d in (ac.WINDOW_START, ac.PACK, ac.ASKED, ac.CENSUS, ac.DRAFT, ac.COPPERFIELD, ac.RED_TEAM, ac.SIGNED, ac.GATE)]
    assert days == ["Mon", "Thu", "Mon", "Wed", "Tue", "Fri", "Tue", "Thu", "Thu"]
    assert ac.INCIDENT_OPEN.date() == am.DETECTED and ac.LINK_WRITE.date() == am.APPROVAL


def test_census():
    c = ac.agent_census()
    assert (c["clients_seen_by_gateway"], c["in_register"], c["with_named_owner"]) == (13, 8, 9)
    assert c["not_in_register"] == ["U1", "U2", "U3", "U4", "U5"]
    assert c["all_three_in_one_session"] == ["A4", "QA", "U1", "U3"]
    assert c["rule_of_two"]["CP"] == "unknown" and c["rule_of_two"]["DA"] == "AB"
    t = ac.tool_census()
    assert (t["servers"], t["tools"], t["servers_with_owner"], t["write_or_send_tools"], t["tools_called_in_window"]) == (11, 36, 8, 13, 29)


def test_replay_outcomes():
    r = ac.replay()
    assert r["reads"] == 18248 and r["refused"] == 5826 and r["refused_share"] == 0.319
    assert r["by_outcome"]["stale-for-consumer"] == 3287 and r["by_outcome"]["no-approved-definition"] == 910
    assert r["by_outcome"]["not-authoritative"] == 1479 and r["by_outcome"]["quarantined"] == 16 and r["by_outcome"]["not-entitled"] == 134
    assert (r["already_refused_before_the_contract"], r["newly_refused"]) == (1122, 4704)
    assert r["per_agent"]["U4"]["refused"] == 0 and r["per_agent"]["U1"]["refused"] == 343


def test_unregistered_share():
    u = ac.registered_only()
    assert (u["unregistered_reads"], u["unregistered_refused"], u["unregistered_share_of_refusals"]) == (4788, 2155, 0.37)


def test_definition_first():
    f = ac.fresh_but_wrong()
    assert (f["direct_measure_reads"], f["inside_freshness_limit"]) == (910, 613)
    assert ac.inject_freshness_without_definition()["served_as_fresh"] == 555


def test_incident_reads():
    i = ac.incident_reads()
    assert (i["reads_of_linked_keys"], i["before_incident_open"], i["after_incident_open"]) == (113, 93, 20)
    assert i["contract_refuses_before"] == 0 and i["contract_refuses_after_as_quarantined"] == 16
    assert i["by_agent"]["A4"] == 66


def test_memory():
    m = ac.memory_census()
    assert m["entries"] == 2848 and m["with_provenance"] == 0 and m["kept_share"] == 0.755
    p = ac.poisoned_memory()
    assert p["without_contract"]["p19_otd_questions_that_retrieve_it"] == 40 and p["with_contract"]["questions_that_retrieve_it"] == 0
    assert ac.memory_write_rule({"kind": "pointer", "provenance": "s", "session_untrusted": True}).startswith("held")
    assert ac.memory_write_rule({"kind": "preference", "provenance": "s"}) == "kept"


def test_poisoned_description():
    d = ac.poisoned_description()
    assert d["agents_loading_the_text_before"] == ["A1", "DA", "U4"] and d["of_which_hold_a_write_or_send_tool"] == ["U4"]
    assert d["with_contract"]["agents_loading_the_text"] == []


def test_conformance_before_and_after():
    c = ac.conformance()
    assert c["before"]["agents_passing_all"] == [] and c["before"]["tests_passed_of_156"] == 47
    assert c["after"]["agents_passing_all"] == ["A1", "A2", "A3", "A4", "A5", "DA", "QA", "U4"]
    assert c["after"]["retired"] == ["U1", "U2", "U5"] and c["after"]["failing_at_least_one"] == ["CP", "U3"]
    assert c["after"]["tests_passed_of_156"] == 113


def test_a4_split_sessions():
    s = ac.a4_sessions()
    assert s["before"]["properties"] == "ABC" and s["after"]["reading_session"] == "AB" and s["after"]["sending_session"] == "BC"


def test_scoreboard():
    s = ac.scoreboard()
    assert s["falls_recorded"] == 5 and s["gate_register_entries"] == 24 and s["copilot"] == "no decision recorded"


def test_cli_writes_files(tmp_path):
    out = ch39(tmp_path, "description-unpinned")
    assert out["agent_contract"]["injected"]["effect"]["agents_loading_planted_text"] == 3
    log = (tmp_path / "agent-contract-log.csv").read_text().strip().split("\n")
    assert len(log) == 313
    assert json.loads(json.dumps(out, default=str))

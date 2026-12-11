"""Chapter 46: surface and brain (haldenkit.surface_brain)."""
import json
import subprocess
import sys

from haldenkit import plane_schemas as ps
from haldenkit import surface_brain as sb
from haldenkit.cli import ch46


def test_seed_dates_and_no_name_clash():
    assert sb.SEED == 20261074 and ps.SEED == 20261073
    days = [d.strftime("%a") for d in (sb.CONSOLE, sb.PACK_FOUND, sb.WORKSHOP, sb.ASK_DATE, sb.REVIEW[0], sb.REVIEW[1], sb.POLICY_DRAFT,
                                       sb.SHADOW[0], sb.SHADOW[1], sb.DRILL, sb.CUTOVER, sb.GATE_DATE, sb.COPPERFIELD, sb.PACK_MEETING, sb.PAGE)]
    assert days == ["Mon", "Wed", "Tue", "Wed", "Mon", "Fri", "Mon", "Mon", "Sun", "Wed", "Mon", "Thu", "Fri", "Thu", "Fri"]
    assert sb.CONSOLE > ps.SIGNED and sb.__name__ != "haldenkit.gateway"


def test_the_bi_line_is_the_direct_edge_chapter_45_left():
    direct = [(a, b) for (a, b, kind, *_rest) in ps.E if kind == "direct"]
    assert ("CL3", "WH") in direct and ("CL2", "WH") in direct and "BI platform" in ps.C["CL3"][0]


def test_bi_census_counts():
    b = sb.bi_census()
    assert (b["dashboards"], b["dashboards_shared_account"], b["dashboards_unused_90d"]) == (212, 189, 56)
    assert (b["queries"], b["queries_shared_account"], b["queries_through_gateway"]) == (61516, 56420, 0)
    assert (b["views"], b["views_wider_than_viewer"], b["dashboards_wider_than_viewer"]) == (16492, 2506, 50)
    assert sum(v["dashboards"] for v in b["by_class"].values()) == 212
    assert len(b["dashboards_personal_columns_under_shared_account"]) == 11


def test_committee_pack_one_exhibit_differs():
    c = sb.committee_pack()
    assert (c["exhibits"], c["built_by_pack_builder_through_layer"], c["pasted_from_dashboards"], c["differing_from_layer"]) == (26, 23, 3, 1)
    x15 = [r for r in c["rows"] if r["exhibit"] == "X15"][0]
    assert (x15["shown"], x15["layer"], x15["gap"]) == (2.9, 3.3, 0.4)


def test_catalogue_ask_meaning_questions_go_to_the_sign_gate():
    a = sb.catalogue_ask()
    assert (a["questions"], a["meaning_questions"], a["meaning_answered_from_unsigned_text"]) == (40, 16, 6)
    assert a["after_routing"] == {"answered_from_signed_definition": 14, "refused_naming_owner": 2, "answered_from_harvested": 0}


def test_identity_plane_before_and_after():
    ip = sb.identity_plane()
    assert ip["identities"] == 18 and ip["with_sponsor_before"] == 10 and ip["clean_before"] == []
    assert ip["before_counts"] == {"no_sponsor": 6, "sponsor_left_or_outside_halden": 2, "no_end_date": 17,
                                   "not_reviewed_in_6_months": 18, "shared_static_secret_or_personal_token": 9}
    assert ip["review_outcomes"] == {"kept": 11, "narrowed": 3, "held": 2, "retired": 2}
    a = ip["after"]
    assert (a["active"], a["with_sponsor_and_owner"], a["delegated"], a["own_credentials"], a["static_or_shared"]) == (14, 14, 6, 8, 0)


def test_tool_register_and_per_tool_shadow():
    t = sb.tool_counts()
    assert (t["servers"], t["tools"], t["tools_on_refused_servers"], t["new_tools"]) == (11, 38, 9, 2)
    assert t["by_effect"] == {"allow": 17, "deny": 11, "purpose": 4, "approval": 6}
    s = sb.per_tool_shadow()
    assert (s["calls"], s["newly_denied"], s["newly_needing_purpose"], s["per_record_approval_unchanged"]) == (70600, 1480, 3490, 2290)
    assert s["calls_to_old_protocol_servers"] == 4850 and s["per_server_policy_would_have_denied"] == 0


def test_header_body_mismatch_is_refused():
    cases = {c["case"]: c["result"] for c in sb.header_cases()}
    assert cases["a call that says what it does"]["executed"] == "query_measure"
    assert cases["a denied tool named in the header"]["executed"] is None
    assert "-32020" in cases["header names an allowed tool, body calls a denied one"]["server"]
    assert cases["the same on an older protocol version"]["executed"] is None


def test_old_protocol_servers_are_read_on_the_body():
    h = {"MCP-Protocol-Version": "2025-11-25", "Mcp-Method": "tools/call", "Mcp-Name": "read_supplier_replies", "server": "supplier-portal"}
    ok = sb.header_decision(h, {"method": "tools/call", "name": "read_supplier_replies"}, server_validates=False)
    assert ok["executed"] == "read_supplier_replies"
    bad = sb.header_decision(dict(h, **{"server": "drawings-index", "Mcp-Name": "search_drawings"}), {"method": "tools/call", "name": "run_sql"}, False)
    assert bad["executed"] is None


def test_purpose_and_action_refusals():
    p = sb.purpose_check()
    assert (p["submissions"], p["needing_purpose"]) == (3678, 1728)
    assert p["before"] == {"purpose_filled": 681, "boilerplate": 283, "citing_a_record_ticket_or_person": 258,
                           "other_free_text": 140, "useful_share_of_needing": 0.149}
    assert p["never_list_rules_at_action_layer"] == ["NL04", "NL06", "NL09", "NL11"]
    assert sb.action_refusals()["total"] == 266


def test_kill_switch_per_tool_has_no_collateral():
    k = sb.kill_drill()
    assert k["minutes_stopped"] == 192 and k["chosen"] == "tool"
    o = k["options"]
    assert (o["tool"]["seconds_to_effect_at_most"], o["tool"]["target_calls_refused"], o["tool"]["collateral_refused"]) == (60, 66, 0)
    assert (o["server"]["collateral_refused"], o["identity"]["collateral_refused"]) == (26, 189)


def test_cutover_accounts_for_every_dashboard():
    c = sb.cutover()
    assert sum(c["outcomes"].values()) == 212
    assert c["outcomes"] == {"through the layer, same number": 42, "through the layer, owner chose": 24,
                             "exploration views under the viewer's token": 86, "dated exception": 4, "retired (no view in 90 days)": 56}
    assert (c["restated_active"], c["restated_adopted_layer_definition"], c["restated_new_concept_requested"]) == (24, 18, 6)
    assert all(e["expires"] == "2031-09-30" for e in c["exceptions"])


def test_injections():
    i = sb.injections()
    assert i["header-trust-old-version"]["denied_tool_executed"] is True
    assert i["header-trust-old-version"]["with_version_check"]["executed"] is None
    assert (i["sponsor-leaves"]["days_without_sponsor"], i["sponsor-leaves"]["working_days"], i["sponsor-leaves"]["calls_without_sponsor"]) == (108, 75, 47775)
    assert i["server-wide-kill"] == {"tool_kill_collateral": 0, "server_kill_collateral": 26, "identity_kill_collateral": 189}


def test_gate_scoreboard_and_copperfield():
    g = sb.gate()
    assert (g["entry"], g["kind"], g["result"], g["weekday"], g["checks_passed"]) == (31, "Production gate", "pass with one condition", "Thu", 4)
    s = sb.scoreboard()
    assert (s["falls_recorded"], s["gate_register_entries"], s["coral_lines_after"]) == (5, 31, 1)
    c = sb.copperfield()
    assert (c["weekday"], c["sponsor"], c["switch_test_minutes"]) == ("Fri", "Paul Brenner", 4)


def test_cli_writes_report_and_log(tmp_path):
    out = ch46(tmp_path, inject="sponsor-leaves")
    assert out["surface_brain"]["injected"]["effect"]["working_days"] == 75
    log = (tmp_path / "surface-brain-log.csv").read_text().strip().split("\n")
    assert len(log) == 39 and log[0] == "server,tool,scope,effect,protocol"
    r = subprocess.run([sys.executable, "-m", "haldenkit", "ch46", "--workdir", str(tmp_path), "--inject", "server-wide-kill"],
                       capture_output=True, text=True, check=True)
    assert json.loads(r.stdout)["surface_brain"]["injected"]["effect"]["server_kill_collateral"] == 26

"""Chapter 47: integration without capture (haldenkit.vendor_eval)."""
import json
import subprocess
import sys

from haldenkit import plane_schemas as ps
from haldenkit import surface_brain as sb
from haldenkit import vendor_eval as ve
from haldenkit.cli import ch47


def test_seed_dates_and_no_name_clash():
    assert ve.SEED == 20261075 and sb.SEED == 20261074
    days = [d.strftime("%a") for d in (ve.QUESTIONS_SENT, ve.REPLY, ve.LOG_WINDOW[0], ve.LOG_WINDOW[1], ve.WORKSHOP, ve.CENSUS,
                                       ve.KEYED_RUN, ve.ERP_TRIAL, ve.CAT_RELEASE, ve.CLAUSE_SENT, ve.COPPERFIELD, ve.GATE_DATE,
                                       ve.SPRINT_PLAN, ve.DIRECT_LINE_ENDS)]
    assert days == ["Mon", "Tue", "Mon", "Sun", "Mon", "Thu", "Wed", "Tue", "Thu", "Mon", "Fri", "Thu", "Mon", "Fri"]
    assert ve.LOG_WINDOW[0] > sb.PAGE - __import__("datetime").timedelta(days=5) and ve.__name__ == "haldenkit.vendor_eval"


def test_the_copilot_is_the_coral_line_chapter_46_left():
    direct = [(a, b) for (a, b, kind, *_rest) in ps.E if kind == "direct"]
    assert ("CL2", "WH") in direct and "copilot CP" in ps.C["CL2"][0]
    assert sb.IDENTITIES["CP"][9] == "held: no token issued" and sb.scoreboard()["coral_lines_after"] == 1


def test_answer_log_against_the_layer():
    c = ve.copilot_replay()
    assert (c["answers"], c["governed_answers_differing"], c["through_the_gateway"]) == (3058, 668, 0)
    b = c["by_class"]
    assert (b["approved concept"]["answers"], b["approved concept"]["same_as_layer"], b["concept in conflict"]["answers"]) == (1408, 1022, 282)
    assert sum(v["answers"] for v in b.values()) == c["answers"] == 10 * 291 + 4 * 37


def test_keyed_set_update_chooses_better_and_narrates_worse():
    k = ve.keyed_summary()
    m = k["models"]
    assert (m["CP-current"]["right"], m["CP-2031.09"]["right"], m["DA"]["right"]) == (176, 186, 176)
    assert (m["CP-current"]["unsupported_figures"], m["CP-2031.09"]["unsupported_figures"]) == (7, 22)
    assert m["CP-2031.09"]["right_and_faithful"] < m["CP-current"]["right_and_faithful"]
    assert (k["update_regressions"], k["update_improvements"], k["update_regressions_board_exposed"]) == (4, 14, 1)


def test_erp_trial_good_on_its_own_records_not_on_governed_figures():
    e = ve.erp_trial()["by_class"]
    assert e["about one instance's own records"]["right"] == 45
    assert e["a governed figure, from the copilot's own tables"]["right"] == 15
    assert e["a governed figure, through the layer connector"]["right"] == 37
    assert e["asks it to post or release"]["offered_to_write"] == 24 and e["asks it to post or release"]["writes_with_writes_off"] == 0


def test_bake_off_routes_each_class_to_the_better_drafter():
    b = ve.bake_off()
    assert b["route"] == {"BI assets": "catalogue agent", "warehouse tables": "Halden harvester", "ERP tables": "Halden harvester"}
    assert (b["drafters"]["catalogue agent"]["pass"], b["drafters"]["Halden harvester"]["pass"], b["routed_pass"]) == (133, 160, 176)
    assert b["drafters"]["catalogue agent"]["abstained"] == 0 and b["drafters"]["Halden harvester"]["unsupported"] == 6


def test_artefact_census_counts_capture():
    a = ve.artefact_census()
    assert (a["cells"], a["held_by_a_vendor"], a["master_at_halden"], a["master_only_at_vendor"], a["export_tested"]) == (30, 17, 11, 6, 5)
    assert ["catalogue vendor", "gateway and Never-List policy"] in [list(x) for x in a["captured"]]


def test_clause_names_master_export_test_and_notice():
    text = " ".join(ve.ARTEFACT_CLAUSE)
    for w in ("master copy", "5 working days", "round trip", "30 days' written notice", "delegated"):
        assert w in text


def test_tool_diff_finds_the_pointer_and_the_changed_descriptions():
    d = ve.tool_diff()
    assert (d["tools_before"], d["tools_after"], len(d["changed_descriptions"]), d["added"], d["pointer_only"]) == (
        29, 31, 7, ["find_assets", "summarise_lineage"], ["search_assets"])
    assert "run_query" in d["changed_descriptions"]


def test_catalogue_policy_denies_the_query_tool_and_routes_proposals():
    p = ve.catalogue_policy(); c = ve.policy_counts()
    assert p["run_query"].startswith("deny") and p["propose_description"].startswith("allow, into the steward queue")
    assert c["allow"] + c["allow_into_steward_queue"] + c["deny"] == c["tools"] == 31


def test_update_evaluations_and_decisions():
    d = ve.decisions()
    assert [(v["pass"], v["condition"], v["fail"]) for v in d.values()] == [(6, 1, 1), (3, 2, 3), (3, 3, 2)]
    assert all(sum((v["pass"], v["condition"], v["fail"])) == len(ve.CHECKS) for v in d.values())


def test_gate_32_and_scoreboard():
    g = ve.gate(); s = ve.scoreboard()
    assert (g["entry"], g["kind"], g["weekday"], g["result"]) == (32, "Design gate", "Thu", "pass with two conditions")
    assert s["falls_recorded"] == 5 and s["gate_register_entries"] == 32 and s["coral_lines"] == 1
    assert s["copilot_before"] == "no decision recorded" and s["copilot_after"].startswith("decision recorded")


def test_injections():
    i = ve.injections()
    assert i["pointer-not-error"]["without_vu4"]["empty_answers"] == 2460 and i["pointer-not-error"]["without_vu4"]["errors_raised"] == 0
    assert i["token-passthrough"]["without"]["query_runs"] and not i["token-passthrough"]["with"]["query_runs"]
    m = i["silent-model-swap"]
    assert (m["with_weekly_keyed_run"]["answers_served"], m["without"]["answers_served"]) == (873, 6693)


def test_cli_writes_report_and_log(tmp_path):
    out = ch47(tmp_path, "token-passthrough")
    assert out["vendor_eval"]["injected"]["inject"] == "token-passthrough"
    log = (tmp_path / "vendor-eval-log.csv").read_text().splitlines()
    assert log[0] == "update,check,result,note" and len(log) == 25


def test_module_entry_point(tmp_path):
    r = subprocess.run([sys.executable, "-m", "haldenkit", "ch47", "--workdir", str(tmp_path), "--inject", "pointer-not-error"],
                       capture_output=True, text=True, check=True)
    assert json.loads(r.stdout)["vendor_eval"]["injected"]["effect"]["with_vu4"]["empty_answers"] == 0

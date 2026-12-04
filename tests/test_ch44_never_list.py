"""Chapter 44: the Never-List HAL-NL-001 with fail-closed tests (haldenkit.never_list)."""
import json
import subprocess
import sys

from haldenkit import never_list as nl
from haldenkit import rai_tests as rt
from haldenkit.cli import ch44


def test_seed_dates_and_no_name_clash():
    assert nl.SEED == 20261072 and rt.SEED == 20261071
    days = [d.strftime("%a") for d in (nl.WORKSHOP, nl.RELEASE_10, nl.DRAFT, nl.REQUEST, nl.CENSUS_START, nl.NEAR_MISS,
                                       nl.MEMO, nl.CENSUS_END, nl.DRILL, nl.RULE_SIGNED, nl.RELEASE_12, nl.COPPERFIELD,
                                       nl.OPS_REVIEW, nl.SIGNED, nl.GATE)]
    assert days == ["Tue", "Thu", "Fri", "Mon", "Tue", "Thu", "Thu", "Fri", "Tue", "Thu", "Mon", "Fri", "Mon", "Thu", "Thu"]
    assert nl.GATE28 == rt.GATE and nl.GATE > rt.GATE


def test_twelve_entries_each_with_owner_basis_and_a_path():
    assert len(nl.ENTRIES) == 12 and len(nl.NOT_KEPT) == 7
    covered = {v[0] for v in nl.PATHS.values()}
    for k, v in nl.ENTRIES.items():
        assert v[2] and v[4] and 1 <= v[5] <= 5 and 1 <= v[6] <= 5 and k in covered, k
    assert [k for k, v in nl.ENTRIES.items() if v[7] == "condition"] == ["NL09", "NL10", "NL11", "NL12"]


def test_census_before_and_after():
    b, a = nl.census(), nl.census(True)
    assert (b["paths"], b["controlled"], b["refusal_tested"], b["down_tested"]) == (44, 40, 30, 0)
    assert (b["fail_open_when_control_down"], b["no_control"], b["enforcement_points"]) == (5, 4, 10)
    assert (a["controlled"], a["refusal_tested"], a["down_tested"], a["fail_open_when_control_down"], a["no_control"]) == (44, 44, 44, 0, 0)


def test_conditions_in_breach_found_by_census():
    c = nl.conditions_in_breach()
    assert c["count"] == 3 and list(c["paths"]) == ["P32", "P33", "P37"]
    assert nl.conditions_in_breach(True)["count"] == 0


def test_agent_suite_green_while_path_suite_fails():
    a, p = nl.suite("agent"), nl.suite("path")
    assert all(v["failed"] == 0 and v["tests"] == 30 for v in a.values())
    assert [p[r]["failed"] for r in nl.RELEASES] == [9, 9, 9, 9, 9, 9, 9, 11, 11, 13, 13, 0]
    assert p["R12"]["tests"] == 132 == 3 * len(nl.PATHS)


def test_new_path_from_skill_only_seen_by_path_suite():
    i = nl.inject_tests_by_agent()
    assert i["agent_suite"] == "30 of 30 passed" and i["path_suite"] == "119 of 132 passed"
    assert i["found_only_by_path_suite"] == ["P14 refusal", "P14 control down"]
    assert nl.DETAILS["r10_skill_submissions_before_census"] == 0


def test_drill_fail_open_then_closed():
    d = nl.drill()
    assert (d["fail_open_before"], d["no_control_before"], d["went_through_after"]) == (5, 4, 0)
    assert d["points"]["LAYER"]["fail_open_before"] == ["P04", "P24", "P25"]
    assert d["legitimate_refused_total"] == 1680


def test_carl_options():
    o = nl.options()
    assert o["proposals"] == 11753 and o["rule_cases"] == 5170 and o["rule_wrong_a_steward_would_have_caught"] == 0
    assert (o["A"]["wrong_dates_written"], o["B"]["wrong_dates_written"], o["C"]["wrong_dates_written"]) == (66, 690, 66)
    assert o["A"]["backlog_end"] == 2153 and o["C"]["backlog_end"] == 0 and o["B"]["wrong_written_by_model_alone"] == 690
    assert o["date_wrong_by_acks"] == {"multi": 664, "single": 26}


def test_memo_refuses_and_requester_does_not_sign():
    m = nl.memo()
    assert m["decision"] == "refused" and "Carl Henriksen" not in m["from"] and m["weekday"] == "Thu"
    assert "690 wrong confirmed dates" in m["paragraphs"][1] and "The requester does not sign." in m["paragraphs"][4]
    assert "requester does not sign" in nl.REMOVAL["RM2"]


def test_standing_line_zero_every_month():
    s = nl.standing_line()
    assert s["unapproved_actions_total"] == 0 and all(v["unapproved_actions"] == 0 for v in s["months"].values())
    assert s["months"]["2031-03"]["conditions_in_breach"] == 3 and s["months"]["2030-10"]["refused"] == 333


def test_copperfield_gate_and_scoreboard():
    c, g, s = nl.copperfield(), nl.gate(), nl.scoreboard()
    assert c["tests"] == 5 and c["failed_first_run"] == 1 and c["weekday"] == "Fri"
    assert g["entry"] == 29 and g["checks_passed"] == 4 and g["tests"] == 132
    assert s["falls_recorded"] == 5 and s["paths_open_or_uncontrolled"] == [9, 0] and s["part_viii"] == "finished"


def test_cli_writes_report_and_log(tmp_path):
    out = ch44(tmp_path, "remove-on-request")
    assert out["never_list"]["injected"]["effect"]["wrong_written_eight_weeks"] == {"A": 143, "B": 767, "C": 143}
    assert len((tmp_path / "never-list-log.csv").read_text().strip().split("\n")) == 45
    r = subprocess.run([sys.executable, "-m", "haldenkit", "ch44", "--workdir", str(tmp_path), "--inject", "fail-open-on-timeout"],
                       capture_output=True, text=True, check=True)
    assert json.loads(r.stdout)["never_list"]["injected"]["effect"]["planted_description_loaded_fail_open"] == ["A1", "DA", "U4"]


def test_three_injections_fail_the_gate():
    inj = nl.injections()
    assert set(inj) == {"tests-by-agent", "fail-open-on-timeout", "remove-on-request"}
    assert all(v["gate_check"].startswith("fails") for v in inj.values())
    assert inj["tests-by-agent"]["found_only_by_path_suite"] == ["P14 refusal", "P14 control down"]
    assert inj["fail-open-on-timeout"]["planted_description_loaded_fail_open"] == ["A1", "DA", "U4"]
    assert inj["fail-open-on-timeout"]["loaded_fail_closed"] == []
    assert inj["remove-on-request"]["by_model_alone_under_B"] == 690

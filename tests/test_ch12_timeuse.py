import dataclasses
import datetime as dt

from haldenkit import governance, lineage, opmodel as om, timeuse as tu
from haldenkit.cli import HERE, ch12

PIPES = HERE / "pipelines" / "inventory"


def test_schedule_is_ten_working_days_in_one_fortnight_and_every_community_is_watched():
    days = [d.date for d in tu.SCHEDULE]
    assert len(days) == len(set(days)) == 10
    assert min(days) == dt.date(2027, 4, 26) and max(days) == dt.date(2027, 5, 7)
    assert all(d.weekday() < 5 for d in days)
    assert {d.community for d in tu.SCHEDULE} == set(tu.COMMUNITIES)


def test_close_calendar_is_the_first_five_working_days():
    assert tu.close_day(dt.date(2027, 5, 3)) == 1 and tu.close_day(dt.date(2027, 5, 7)) == 5
    assert tu.close_day(dt.date(2027, 4, 30)) == 0
    assert tu.stratum(dt.date(2027, 4, 1)) == "quarter-end close"
    assert tu.stratum(dt.date(2027, 5, 6)) == "month-end close"


def test_schedule_problems_name_the_strata_the_sample_cannot_show():
    p = tu.schedule_problems()
    assert any(x.startswith("engineers: all 3 days month-end close") for x in p)
    assert any(x.startswith("plant: all 3 days outside the close") for x in p)
    assert not any(x.startswith("stewards") for x in p)   # stewards were stratified two and two


def test_no_observer_watches_people_they_manage_unless_injected():
    assert not any("manages" in x for x in tu.schedule_problems())
    inj = tu.schedule_problems(tu.inject_manager_observer())
    assert any("observer Ravi Sundaram manages" in x for x in inj)


def test_signals_are_deterministic_and_inside_observed_hours():
    a, b = tu.signals(), tu.signals()
    assert a == b and len(a) > 900
    for s in a:
        start, end = tu.HOURS[s.community]
        h, m = map(int, s.time.split(":"))
        assert start * 60 <= h * 60 + m < end * 60
    assert {s.code for s in a} <= set(tu.CODES) | {tu.AWAY}


def test_task_mix_excludes_away_and_shares_sum_to_one():
    mix = tu.task_mix()
    for c in tu.COMMUNITIES:
        m = mix[c]
        assert m["moments"] == m["away"] + m["observed"]
        assert abs(sum(x["share"] for x in m["codes"].values()) - 1) < 0.002
        for x in m["codes"].values():
            lo, hi = x["ci95"]
            assert lo <= x["share"] <= hi


def test_stewards_do_little_of_the_job_as_written_and_reconcile_most_in_the_close():
    mix = tu.task_mix()
    assert mix["stewards"]["planned_share"] < 0.15
    assert mix["stewards"]["largest_other"] == "reconciling figures"
    st = tu.by_stratum("stewards")
    assert st["month-end close"]["reconciling_figures"][0] > st["outside close"]["reconciling_figures"][0]
    assert mix["engineers"]["codes"]["tracing lineage in code"]["share"] > 0.2


def test_required_sample_size_matches_the_normal_approximation():
    assert tu.required_n(0.05) == 385
    assert tu.required_n(0.10) == 97
    assert tu.required_n(0.05, 0.2) == 246
    pr = tu.precision()
    for c in tu.COMMUNITIES:
        assert pr[c]["observed"] < 385 and 0.05 < pr[c]["worst_case_half_width"] < 0.06


def test_after_task_needs_are_mostly_meaning_or_owner_and_mostly_answered_by_people():
    nd = tu.needs()
    assert nd["all"]["share_meaning_or_owner"] > 0.5
    assert nd["all"]["share_from_catalogue_or_copilot"] < 0.05
    assert nd["plant"]["needs"]["what it means"] == max(nd["plant"]["needs"].values())
    assert nd["engineers"]["needs"]["where it comes from"] == max(nd["engineers"]["needs"].values())
    assert sum(nd[c]["tasks"] for c in tu.COMMUNITIES) == nd["all"]["tasks"]


def test_may_use_case_serves_more_observed_needs_than_february():
    f = tu.use_case_fit()
    assert f["may"]["share"] > 2 * f["february"]["share"]
    assert f["may"]["needs_served"] + 0 <= f["tasks_with_a_need"]


def test_first_four_weeks_of_s5_match_chapter_9_seeded_requests():
    counts = {}
    for r in om.requests():
        if r.sid == "S5":
            wk = r.received - dt.timedelta(days=r.received.weekday())
            counts[wk] = counts.get(wk, 0) + 1
    assert [counts[w] for w, _ in tu.WEEKLY_S5[:4]] == [n for _, n in tu.WEEKLY_S5[:4]]
    assert tu.weekly_summary()["first_four_weeks"] == 32


def test_observed_lineage_requests_mostly_unlogged_and_about_meaning():
    lr = tu.lineage_requests()
    assert lr["requests"] == 31 and lr["logged_in_S5"] == 10
    assert lr["share_logged"] < 0.35 and lr["share_meaning"] > 0.45
    assert lr["share_of_minutes_on_meaning"] > 0.6
    assert all(r.date in {d.date for d in tu.SCHEDULE if d.community == "engineers"} for r in tu.OBSERVED_LINEAGE)


def test_weekly_series_never_logs_more_observed_than_s5_recorded():
    lr = tu.lineage_requests()
    for row in tu.weekly_series():
        if row["seen_not_logged"] is not None:
            assert lr["observed_logged_by_week"][row["week"]] <= row["s5_logged"]


def test_three_design_changes_each_with_a_person_a_date_evidence_and_a_measure():
    assert tu.change_problems() == []
    assert len(tu.DESIGN_CHANGES) == 3
    team = (dataclasses.replace(tu.DESIGN_CHANGES[1], owner="Data Platform Engineering"),)
    assert any("not a person" in p for p in tu.change_problems(team))
    undated = (dataclasses.replace(tu.DESIGN_CHANGES[0], decided="", measure=""),)
    probs = tu.change_problems(undated)
    assert any("no decision date" in p for p in probs) and any("no measure" in p for p in probs)
    assert any("more than three" in p for p in tu.change_problems(tu.DESIGN_CHANGES + tu.DESIGN_CHANGES[:1]))


def test_quarter_end_injection_inflates_reconciliation_and_is_flagged():
    q = tu.quarter_end_effect()
    assert q["reconciling_share_quarter_end_sample"] > q["reconciling_share_as_observed"]
    assert any("every day is in the quarter-end close" in p for p in q["schedule_problems"])


def test_copperfield_tally_is_a_week_of_half_hours():
    c = tu.copperfield()
    assert c["marks"] == 100 and c["hours"] == 50
    assert c["covenant_ci95"][0] < c["shares"]["covenant workbook and certificate"] < c["covenant_ci95"][1]


def test_scoreboard_does_not_move_in_chapter_12():
    g, _ = lineage.parse_directory(PIPES)
    names, reg = governance.registry_after_naming()
    sb = tu.scoreboard(g, names, reg)
    assert sb["datasets_signable"] == "12 of 20"
    assert sb["agents_able_to_start"] == "2 of 5"
    assert sb["a3_blockers"] == ["concept:on-hand owned stock (unknown)"]
    assert sb["claims_total"] == 19


def test_cli_writes_the_protocol_and_runs_injections(tmp_path):
    out = ch12(tmp_path)
    assert (tmp_path / "observation-protocol.md").read_text().startswith("# Observation protocol")
    assert out["timeuse"]["change_problems"] == []
    inj = ch12(tmp_path, inject="manager-observer")["timeuse"]["injected"]["effect"]
    assert any("manages" in x for x in inj)

import datetime as dt

import pytest

from haldenkit import contracts as c
from haldenkit import incidents as inc
from haldenkit import quality_contract as qc
from haldenkit import readiness as rd
from haldenkit.cli import ch22


def _cr():
    cr = c.ChangeRequest("T", c.RELEASE, c.CR_FILED, "t")
    cr.move("classified", c.CR_FILED, "t", matrix=True)
    return cr


READERS = [x.name for x in c.CONSUMERS]


def test_dates_are_working_days_in_order_after_the_incident_standard():
    ds = [c.ANNOUNCED, c.CONTRACT_SIGNED, c.CR_FILED, c.NOTICE_SENT, c.NEGOTIATION, c.STANDARD_SIGNED]
    assert ds == sorted(ds) and all(d.weekday() < 5 for d in ds) and ds[0] > inc.STANDARD_SIGNED


def test_working_day_arithmetic():
    assert c.add_wd(dt.date(2028, 1, 7), 1) == dt.date(2028, 1, 10)
    assert c.wd_between(dt.date(2028, 1, 11), dt.date(2028, 2, 8)) == 20
    assert c.add_wd(c.NOTICE_SENT, 20) == dt.date(2028, 2, 8)


def test_contract_conforms_to_the_odcs_keys_it_uses():
    assert c.odcs_problems() == []
    assert c.odcs_problems("apiVersion: v3.2.0\nkind: Contract\nid: x\n") != []


def test_contract_covers_every_column_and_carries_the_chapter_19_tolerances():
    assert len(c.FIELDS) == 11 and "lead_days" not in c.FIELD_NAMES
    rows = c.tolerance_rows()
    assert {r["tid"] for r in rows} >= {"DQS-A4-03", "DQS-A4-04", "DQS-A4-09", "DQS-PL-01"}
    t = next(r for r in rows if r["tid"] == "DQS-A4-03")
    assert t["limit"] == 2.0 and t["owner"] == "Joanna Kessler"
    assert "never filled from any other date" in c.BY_NAME["confirmed_date"].meaning


def test_notice_period_is_derived_from_the_slowest_migration():
    d = c.derived_notice_days()
    assert d["slowest_migration_days"] == 12 and d["with_buffer"] == 18 and d["notice_days"] == c.NOTICE_DAYS["breaking"] == 20


def test_matrix_has_every_cell_and_the_expected_outcomes():
    rows = c.compatibility()
    assert len(rows) == len(c.RELEASE) * len(c.CONSUMERS) == 30
    get = lambda ch, who: next(r["outcome"] for r in rows if r["change"] == ch and r["consumer"].startswith(who))  # noqa: E731
    assert get("CH1", "A4") == "ok"
    assert get("CH2", "A4") == "breaks loudly" and get("CH2", "on-time") == "not affected"
    assert get("CH4", "A4") == "breaks silently"
    assert get("CH4", "supplier spend") == "not affected"


def test_a_rename_is_absorbed_by_a_mapping_in_the_semantic_layer():
    layer = next(x for x in c.CONSUMERS if x.via_layer)
    assert c.outcome("rename", "string", layer, "supplier_id") == "review"
    plain = c.CONSUMERS[0]
    assert c.outcome("rename", "string", plain, "supplier_id") == "breaks loudly"


def test_semantic_change_is_invisible_to_structure_and_breaks_silently():
    ch4 = [x for x in c.RELEASE if x.cid == "CH4"]
    assert c.structure_diff(ch4)["vs_contract_new"] == [] and c.structure_diff(ch4)["vs_contract_missing"] == []
    assert c.classify(ch4[0]) == "semantic"
    assert all(r["outcome"] == "breaks silently" for r in c.compatibility() if r["change"] == "CH4" and r["outcome"] != "not affected")


def test_versions_follow_the_class():
    v = c.versions_demo()
    assert v == {"release_as_proposed": "2.0.0", "additive_only": "1.1.0", "widening_only": "1.1.0", "text_only": "1.0.1"}


def test_candidate_check_holds_the_default_date_and_passes_the_amendment():
    prop = c.candidate_check(c.RELEASE)
    amended = c.hal_cr_0001()["candidate_as_amended"]
    assert prop["schema_only_verdict"] == "lands" and prop["contract_verdict"] == "held"
    assert prop["placeholder_lines"] == 460 == rd.a4_dry_run()["without_confirmed_date"]
    assert prop["placeholder_pct"] == 11.0 and prop["completeness_after_pct"] == 0.0
    assert amended["contract_verdict"] == "lands" and amended["placeholder_lines"] == 0


def test_the_completeness_rule_goes_green_when_the_fault_is_introduced():
    prop = c.candidate_check(c.RELEASE)
    assert prop["completeness_after_pct"] < prop["completeness_before_pct"] and not prop["completeness_new_breach"]


def test_undeclared_structure_change_is_caught_by_the_diff():
    ch = next(x for x in c.RELEASE if x.kind == "rename")
    declared = [c.Change("d", "add_optional", ch.new_name, "")]
    r = c.candidate_check([ch], declared=declared)
    assert r["structure_passes"] is False and r["structure"]["undeclared_missing"] == ["contact_email"]


def test_state_machine_refuses_illegal_moves_and_missing_evidence():
    cr = c.ChangeRequest("T", c.RELEASE, c.CR_FILED, "t")
    with pytest.raises(c.ChangeError):
        cr.move("scheduled", c.CR_FILED, "t", go_live=c.CR_FILED)
    with pytest.raises(c.ChangeError):
        cr.move("classified", c.CR_FILED, "t")
    cr.move("classified", c.CR_FILED, "t", matrix=True)
    with pytest.raises(c.ChangeError):
        cr.move("noticed", c.NOTICE_SENT, "t", readers=READERS, told=READERS[:2])


def test_notice_period_guard_counts_working_days_by_class():
    cr = _cr()
    cr.move("noticed", c.NOTICE_SENT, "t", readers=READERS, told=READERS)
    with pytest.raises(c.ChangeError):
        cr.move("scheduled", c.NOTICE_SENT, "t", go_live=c.add_wd(c.NOTICE_SENT, 19))
    cr.move("scheduled", c.NOTICE_SENT, "t", go_live=c.add_wd(c.NOTICE_SENT, 20))
    assert cr.cls == "semantic" and cr.required_notice() == 20


def test_additive_change_needs_five_days_only():
    cr = c.ChangeRequest("T", [c.RELEASE[0]], c.CR_FILED, "t")
    cr.move("classified", c.CR_FILED, "t", matrix=True)
    cr.move("noticed", c.NOTICE_SENT, "t", readers=["x"], told=["x"])
    cr.move("scheduled", c.NOTICE_SENT, "t", go_live=c.add_wd(c.NOTICE_SENT, 5))
    assert cr.cls == "additive"


def test_retirement_needs_overlap_acknowledgement_and_an_empty_read_log():
    cr = _cr()
    cr.move("noticed", c.NOTICE_SENT, "t", readers=READERS, told=READERS)
    go = c.add_wd(c.NOTICE_SENT, 20)
    cr.move("scheduled", c.NOTICE_SENT, "t", go_live=go)
    with pytest.raises(c.ChangeError):
        cr.move("live_beside", go, "t")
    cr.move("live_beside", go, "t", old_version_served=True)
    with pytest.raises(c.ChangeError):
        cr.move("retired", c.add_wd(go, 9), "t", acks=READERS, old_reads_last_5_days=0)
    with pytest.raises(c.ChangeError):
        cr.move("retired", c.add_wd(go, 10), "t", acks=READERS[:3], old_reads_last_5_days=0)
    with pytest.raises(c.ChangeError):
        cr.move("retired", c.add_wd(go, 10), "t", acks=READERS, old_reads_last_5_days=4)
    cr.move("retired", c.add_wd(go, 10), "t", acks=READERS, old_reads_last_5_days=0)
    assert cr.state == "retired"


def test_owner_exception_allows_retirement_with_unacknowledged_readers():
    cr = _cr()
    cr.move("noticed", c.NOTICE_SENT, "t", readers=READERS, told=READERS)
    go = c.add_wd(c.NOTICE_SENT, 20)
    cr.move("scheduled", c.NOTICE_SENT, "t", go_live=go)
    cr.move("live_beside", go, "t", old_version_served=True)
    cr.exception = "Joanna Kessler, in writing"
    cr.move("retired", c.add_wd(go, 10), "t", acks=[], old_reads_last_5_days=3)
    assert cr.state == "retired"


def test_live_change_cannot_be_withdrawn():
    cr = _cr()
    cr.move("noticed", c.NOTICE_SENT, "t", readers=READERS, told=READERS)
    go = c.add_wd(c.NOTICE_SENT, 20)
    cr.move("scheduled", c.NOTICE_SENT, "t", go_live=go)
    cr.move("live_beside", go, "t", old_version_served=True)
    with pytest.raises(c.ChangeError):
        cr.move("withdrawn", go, "t")


def test_cr_0001_as_it_happened():
    r = c.hal_cr_0001()
    assert r["weekdays_ok"] and r["class_as_proposed"] == "semantic"
    assert r["withdrawn"] == ["CH4"] and "CH7" in r["amended_changes"]
    assert (r["notice_sent"], r["go_live"], r["old_version_retired"]) == ("2028-01-11", "2028-02-08", "2028-02-22")
    assert len(r["readers_told"]) == 5 and r["notices_targeted"] < r["notices_broadcast"]


def test_replay_is_deterministic_and_orders_the_regimes():
    a, b = c.portfolio_replay(), c.portfolio_replay()
    assert a == b and a["changes"] == 180 and a["tables"] == 20
    reg = a["regimes"]
    assert reg["none"]["consumer_breaks_after_landing"] == a["loud_total"] + a["silent_total"]
    assert reg["schema diff"]["consumer_breaks_after_landing"] == a["silent_total"]
    assert reg["contract"]["consumer_breaks_after_landing"] == 0
    assert reg["contract"]["notices_sent"] < reg["schema diff"]["notices_sent"] and a["wasted_broadcast"] > 0


def test_replay_has_a_cost_the_contract_regime_admits():
    a = c.portfolio_replay()
    assert a["contract_mean_wait_days_per_change"] > 0 and a["notice_days_by_class"]["breaking"] == 20


def test_every_register_table_is_in_the_replay_and_copilot_reads_all_columns():
    t = c.estate_tables()
    assert len(t) == 20 and "fct_po_line" in t
    assert all("copilot" in v["consumers"] and v["consumers"]["copilot"] == v["columns"] for v in t.values())


def test_injection_rename_in_place_breaks_two_consumers_and_the_diff_would_have_held_it():
    r = c.inject_rename_in_place()
    assert r["n_broken"] == 2 and r["consumers_told_under_additive"] == 0
    assert r["diff_against_declaration_holds_it"] and r["version_declared"] == "1.1.0" and r["version_correct"] == "2.0.0"


def test_injection_schema_only_lets_460_wrong_chases_through():
    r = c.inject_schema_only()
    assert r["schema_only_verdict"] == "lands" and r["contract_verdict"] == "held" and r["wrong_chases"] == 460


def test_injection_no_overlap_costs_consumer_days_and_chases():
    r = c.inject_no_overlap()
    assert r["consumer_days_down"] == 8 and r["a4_chases_not_sent"] == rd.a4_dry_run()["chases_proposed"]
    assert r["retire_not_before"] == "2028-02-22" and r["with_overlap_consumer_days_down"] == 0


def test_copperfield_catches_all_three_before_the_certificate():
    r = c.copperfield()
    assert r["caught_before_the_certificate"] == 3 and r["notice_days_given"] < r["notice_days_in_contract"]
    assert r["changes"][2]["class"] == "semantic" and "amendment" in r["changes"][2]["needs"]


def test_scoreboard_counts():
    s = c.scoreboard()
    assert s["register_rows_under_contract"] == 6 and s["register_rows"] == 65 and s["consumers_by_name_only"] == 1
    assert s["tolerances_in_contract"] == 8 and s["fields_in_contract"] == 11


def test_standard_has_seven_clauses_and_names_four_signatories():
    md = c.standard_markdown()
    assert [k for k, _ in c.CLAUSES] == [f"K{i}" for i in range(1, 8)]
    assert "Elena Vasquez" in md and "Seun Adeyemi" in md and "Joanna Kessler" in md and "Ravi Sundaram" in md


def test_cli_writes_the_three_files_and_runs_each_injection(tmp_path):
    out = ch22(tmp_path)
    assert (tmp_path / "contract-HAL-CON-A4-001.yml").exists() and (tmp_path / "compatibility-matrix.csv").exists()
    assert (tmp_path / "change-standard-HAL-CON-001.md").exists() and out["contracts"]["contract"]["odcs_problems"] == []
    for name in ("rename-in-place", "schema-only", "no-overlap"):
        assert ch22(tmp_path, name)["contracts"]["injected"]["inject"] == name

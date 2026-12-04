import copy
import dataclasses
import json

from haldenkit import catalogue_audit as ca
from haldenkit import governance, interop as io, lineage
from haldenkit.cli import HERE

PIPES = HERE / "pipelines" / "inventory"


def _graph():
    g, _ = lineage.parse_directory(PIPES)
    return g


def test_mapping_covers_the_record_specification_exactly():
    assert io.mapping_problems() == []
    assert len(io.MAPPING) == 28 and len(io.RECORD_FIELDS) == 21
    assert set(io.RECORD_FIELDS) == {f.name for f in ca.RECORD_SPEC}


def test_mapping_problems_catch_a_missing_field_and_a_term_without_a_fit():
    broken = tuple(c for c in io.MAPPING if c.name != "legal_hold")
    assert any("legal_hold" in p for p in io.mapping_problems(broken))
    c0 = io.MAPPING[0]
    bad = (dataclasses.replace(c0, terms={**c0.terms, "Ossie": ("none", "datasets[].name")}),) + io.MAPPING[1:]
    assert any("fit none" in p for p in io.mapping_problems(bad))


def test_no_open_vocabulary_carries_ingestion_metadata_sensitivity_or_legal_hold():
    g_ = io.gap()
    assert g_["no_standard_home"] == ["ingestion", "metadata_sensitive", "legal_hold"]
    assert set(g_["no_standard_home_by_kind"]) == {"operational", "administrative"}


def test_administrative_metadata_is_the_weakest_kind_everywhere_but_odcs():
    cov = io.coverage(origin="record")
    for voc in ("DCAT", "PROV", "OpenLineage", "Ossie"):
        tech = cov[voc]["carried_by_kind"]["technical"]
        adm = cov[voc]["carried_by_kind"]["administrative"]
        t, tn = (int(x) for x in tech.split(" of "))
        a, an = (int(x) for x in adm.split(" of "))
        assert a / an < t / tn
    assert cov["Ossie"]["carried_by_kind"]["administrative"] == "0 of 10"


def test_every_vocabulary_accepts_a_team_as_owner():
    assert all(io.owner_carriage()["accepts_a_team_as_owner"].values())


def test_reference_types_leave_operational_and_most_administrative_metadata_uncovered():
    r = io.reference_types()
    assert r["covered"] == 11 and r["of"] == 21
    assert r["by_kind"]["operational"]["covered"] == 0
    assert r["by_kind"]["administrative"] == {"fields": 10, "covered": 3}


def test_profile_gives_one_home_per_concept_and_lists_extension_terms():
    p = io.profile()
    assert p["problems"] == []
    assert sum(p["homes"].values()) == 28
    assert p["extension_terms_count"] == 7
    bad = dict(io.HOME)
    bad["metric formula"] = "DCAT"
    assert any("cannot carry" in x for x in io.profile(bad)["problems"])


def test_round_trip_with_the_profile_is_lossless_for_dcat_and_standard_terms_are_not():
    rt = io.round_trip_report()
    assert rt["DCAT"]["fields_carried_profile"] == 21 and rt["DCAT"]["lost_profile"] == []
    assert rt["DCAT"]["fields_carried_standard"] == 14
    assert rt["Ossie"]["fields_carried_profile"] < 10
    assert all(x["records_changed"] == 0 for x in rt.values())


def test_import_refuses_a_team_urn_as_owner():
    r = next(x for x in ca.twenty_records() if x.name == "ext_P19_onhand")
    doc = io.export(r, "OpenLineage", "profile")
    key = next(k for k in doc["terms"] if k.startswith("owner|"))
    doc["terms"][key] = {"name": "team:p19-finance", "type": "OWNER"}
    back = io.import_(doc)
    assert "owner" not in back["fields"] and back["refused"]


def test_vendor_package_carries_most_and_passes_no_test():
    ea = io.export_acceptance()
    assert ea["refused"] == ["Latticework catalogue package"]
    vend = next(r for r in ea["rows"] if r["format"].startswith("Latticework"))
    assert vend["tests_passed"] == 0 and vend["record_fields_carried"] == 21
    assert io.inject_vendor_bump()["records_loaded"] == 0


def test_run_events_are_well_formed_and_one_run_is_open():
    ev = io.week_of_runs(_graph())
    rc = io.run_cycle_check(ev)
    assert rc["event_problems"] == 0 and rc["malformed_runs"] == 0
    assert rc["runs"] == 37 and rc["events"] == 73
    assert rc["by_state"] == {"COMPLETE": 35, "FAIL": 1, "open": 1}
    assert rc["open_runs"][0]["job"] == "04_rpt_board_inventory"


def test_run_ids_are_deterministic():
    a, b = io.week_of_runs(_graph()), io.week_of_runs(_graph())
    assert [e["run"]["runId"] for e in a] == [e["run"]["runId"] for e in b]


def test_runtime_trace_confirms_parsed_edges_and_verifies_the_inferred_one():
    g = _graph()
    cmp = io.compare_with_parsed(g, io.week_of_runs(g))
    assert cmp["parsed_and_observed"] == cmp["parsed_table_edges"] == 7
    assert cmp["inferred_edge_observed"]
    assert cmp["writers_of_ext_P19_onhand"] == ["load_onhand_workbook", "sp_refresh_plant_extract.P19"]
    e = io.verified_edge(io.week_of_runs(g))
    assert e.status == "verified" and e.confidence is None


def test_a_failed_run_generates_nothing_in_prov():
    p = io.runs_to_prov(io.week_of_runs(_graph()))
    assert p["activities"] == 37 and p["generated"] == 35 and p["activities_without_end"] == 1
    assert p["text"].startswith("document") and p["text"].endswith("endDocument")


def test_team_owner_passes_openlineage_but_fails_halden():
    ev = io.inject_team_owner(io.week_of_runs(_graph()))
    probs = {p for e in ev for p in io.event_problems(e)}
    assert probs == {"ext_P19_onhand: owner 'team:data-platform-engineering' is not a person"}


def test_odcs_contract_drift_is_caught_and_migration_takes_people_from_the_register():
    c = io.odcs_check(io.DC_001)
    assert c["errors"] == ["DC-001: steward 'Data Office' is not a person (Halden rule)"]
    assert len(c["warnings"]) == 3
    m = io.migrate_odcs(io.DC_001)
    assert io.odcs_check(m) == {"contract": "DC-001", "errors": [], "warnings": []}
    assert m["version"] == "1.3.0" and isinstance(m["team"], dict)
    assert io.odcs_check(io.DC_005)["errors"] == []


def test_odcs_required_keys():
    d = {k: v for k, v in io.DC_005.items() if k not in ("id", "version")}
    errs = io.odcs_check(d)["errors"]
    assert any("id missing" in e for e in errs) and any("version missing" in e for e in errs)


def test_ossie_versions_and_the_migration_that_loses_the_owner():
    doc = io.ossie_doc_011()
    assert io.ossie_check(doc, "0.1.1")["passes"]
    assert not io.ossie_check(doc, "0.3.0.dev0")["passes"]
    good = io.migrate_ossie(doc)
    assert io.ossie_check(good, "0.3.0.dev0")["passes"]
    assert good["nonportable_extensions"][0]["data"]["owner"] == "Walt Brubaker"
    bad = io.ossie_check(io.naive_migrate_ossie(doc), "0.3.0.dev0")
    assert not bad["passes"] and any("owner missing" in e for e in bad["errors"])
    assert json.loads(json.dumps(good)) == good


def test_versioned_test_fails_as_found_and_passes_pinned_after_fixes():
    a = io.versioned_test(events=io.week_of_runs(_graph()))
    assert a["artefacts"] == 26 and not a["passes_pinned"]
    assert a["pinned"]["fail"] == 2
    b = io.versioned_test_after_fixes()
    assert b["passes_pinned"]
    assert b["fails_next"] == ["Ossie model for INV-FIN-Q (as written, 0.1.1)"]
    n = io.versioned_test(migrate_with=io.naive_migrate_ossie)
    row = next(r for r in n["rows"] if "after migration" in r["artefact"])
    assert row["next"] == "fail"


def test_scoreboard_removes_the_lineage_blocker_only():
    names, reg = governance.registry_after_naming()
    s = io.scoreboard(_graph(), names, reg)
    assert s["a3_blockers_before"] == ["concept:on-hand owned stock (unknown)", "lineage:ext_P19_onhand"]
    assert s["a3_blockers_after"] == ["concept:on-hand owned stock (unknown)"]
    assert s["agents_able_to_start_after"] == "2 of 5"
    assert s["datasets_signable"] == "12 of 20" and s["claims_total"] == 19


def test_copperfield_contract():
    c = io.copperfield()
    assert len(c["errors_before"]) == 3 and c["errors_after"] == []


def test_mapping_markdown_lists_every_concept():
    md = io.mapping_markdown()
    assert all(f"| {c.name} |" in md for c in io.MAPPING)
    assert "Extension terms Halden defines and owns: 7." in md

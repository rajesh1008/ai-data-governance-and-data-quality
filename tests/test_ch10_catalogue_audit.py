import dataclasses
import datetime as dt

from haldenkit import catalogue_audit as ca
from haldenkit.workflow_scoring import is_person


def test_record_spec_makes_owner_and_steward_mandatory():
    names = {f.name for f in ca.RECORD_SPEC}
    assert len(ca.RECORD_SPEC) == 21 and len(ca.MANDATORY_ALWAYS) == 18
    assert {"owner", "steward", "asset_or_product", "source_generic", "source_specific", "ingestion",
            "retention_class", "metadata_sensitive"} <= set(ca.MANDATORY_ALWAYS)
    assert {"licence", "contract_id", "consumers"} <= names
    assert "licence" not in ca.MANDATORY_ALWAYS and "contract_id" not in ca.MANDATORY_ALWAYS


def test_export_matches_the_numbers_the_book_already_used():
    e = ca.catalogue_export()
    assert len(e) == 31412
    assert sum(x.described for x in e) == 1256
    assert round(100 * 1256 / len(e), 1) == 4.0
    names = {x.table for x in e if x.level == "table" and "inventory" in x.table}
    assert ca.search_for("inventory", e)["name_hits"] == 187
    assert ca.search_for("inventory", e)["name_hits_described"] == 5
    assert len(names) <= 187


def test_export_is_deterministic():
    a, b = ca.catalogue_export(), ca.catalogue_export()
    assert [x.entry_id for x in a] == [x.entry_id for x in b]
    assert ca.denominator(a) == ca.denominator(b)


def test_classification_of_table_entries():
    d = ca.denominator()
    assert d["table_entries_by_class"] == {"duplicate": 162, "gone": 271, "live": 1537, "scratch": 318}
    assert sum(d["table_entries_by_class"].values()) == d["table_entries"] == 2288


def test_measured_denominator():
    d = ca.denominator()
    assert d["governable_assets"] == 1537 + 297 == 1834
    assert d["assets_approved"] == 0
    assert d["assets_with_accepted_owner"] == 12
    assert d["assets_described_pct"] > d["entries_described_pct"]


def test_sweep_classes_add_up_and_are_mostly_push():
    s = ca.sweep_summary()
    assert s["found"] == sum(c.found for c in ca.SWEEP) == 297
    assert s["push"] == 217 and s["push_share"] > 0.7


def test_attribute_fill_does_not_separate_domains_but_specificity_does():
    c = ca.completeness()
    fills = [r["attribute_fill"] for r in c["rows"]]
    specs = [r["specificity"] for r in c["rows"]]
    assert max(fills) - min(fills) < 0.02
    assert max(specs) - min(specs) > 0.5
    assert c["level2_processes"] == 30
    assert {r["domain"] for r in c["rows"] if r["exhaustivity"] == 0} == {"People", "Assure"}


def test_tools_collapse_to_one_register_with_one_source_per_field():
    t = ca.collapse()
    assert t["tools"] == 29
    assert t["by_disposition"] == {"absorbed": 7, "feeds assets": 2, "refers by id": 13, "source of record": 6, "the register": 1}
    assert t["mandatory_fields_with_no_source"] == []
    assert t["fields_with_two_sources_of_record"] == {}
    assert "owner" in ca.REGISTER_DECIDES and "steward" in ca.REGISTER_DECIDES


def test_only_the_registry_names_owners():
    o = ca.owner_claims()
    assert o["by_state"] == {"agree": 9, "disagree": 5, "named nowhere": 1, "teams only": 5}
    assert o["registry_named"] == 12
    assert "rpt_board_inventory" in o["disagree"]
    for row in o["rows"]:
        assert all(not is_person(t) for t in row["teams"])


def test_everyone_can_see_all_metadata_is_refused():
    m = ca.metadata_visibility()
    assert m["verdict"] == "refused"
    assert m["sensitive_name_columns"] > 0 and m["deal_codename_columns"] > 0


def test_licences_read_by_agents_without_permission():
    lc = ca.licence_check()
    assert lc["external_feeds"] == 11
    assert lc["read_by_agent_without_permission"] == ["ext_steel_price_index", "ext_supplier_risk_scores",
                                                      "ext_industry_benchmark"]
    assert lc["expired"] == ["ext_energy_tariffs"]


def test_expired_licence_injection_is_caught():
    lc = ca.licence_check(licences=ca.inject_expired_licence())
    assert "ext_freight_rates" in lc["expired"]
    assert "ext_freight_rates" in lc["read_by_an_agent_or_copilot"]


def test_recrawl_moves_the_percentage_not_the_denominator():
    r = ca.recrawl_effect()
    assert r["entries_after"] > r["entries_before"]
    assert r["described_pct_after"] < r["described_pct_before"]
    assert r["governable_assets_after"] == r["governable_assets_before"]
    assert r["duplicates_after"] > r["duplicates_before"]


def test_enrichment_gate_on_the_twenty():
    g = ca.gate_report()
    assert g["eligible_count"] == 5 and g["of"] == 20
    assert "ext_P19_onhand" in g["eligible"]
    assert "pl_legacy_zz" not in g["eligible"]
    assert g["eligible"] == g["records_with_no_problems"]


def test_gate_fails_closed_on_team_and_missing_facts():
    r = {x.name: x for x in ca.twenty_records()}["rpt_board_inventory"]
    assert ca.enrichment_gate(r)[0]
    assert "no steward who is a person" in ca.enrichment_gate(dataclasses.replace(r, steward="Plant Systems team"))[1]
    assert "no retention class" in ca.enrichment_gate(dataclasses.replace(r, retention_class=None))[1]
    assert "metadata sensitive or not yet classified" in ca.enrichment_gate(dataclasses.replace(r, metadata_sensitive=None))[1]
    assert "not live" in ca.enrichment_gate(r, as_of=r.last_seen + dt.timedelta(days=91))[1]


def test_pl_legacy_zz_has_retention_but_no_owner():
    r = {x.name: x for x in ca.twenty_records()}["pl_legacy_zz"]
    assert r.retention_class == "FIN-07" and r.owner is None


def test_scoreboard_after_chapter_10():
    s = ca.scoreboard()
    assert s["datasets_signable_before"] == "11 of 20"
    assert s["datasets_signable_after"] == "12 of 20"
    assert s["newly_signable"] == ["ext_P19_onhand"]
    assert s["approved_descriptions_after"] == "0 of 1834"
    assert s["claims_total"] == 19


def test_copperfield_records():
    c = ca.copperfield()
    assert c["records"] == 5 and c["with_problems"] == 4
    assert "CD-03: owner missing" in c["problems"]


def test_spec_markdown_lists_every_field():
    md = ca.record_spec_markdown()
    for f in ca.RECORD_SPEC:
        assert f"`{f.name}`" in md

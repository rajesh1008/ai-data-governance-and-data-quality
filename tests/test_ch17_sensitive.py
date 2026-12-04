import csv
import io

from haldenkit import catalogue_audit as ca
from haldenkit import sensitive as se
from haldenkit.cli import ch17


def test_dates_are_working_days_in_order():
    ds = [se.DRY_RUN, se.STOPPED, se.SPRINT_START, se.JOANNA_SESSION, se.CONFIRM_END, se.STANDARD_SIGNED, se.GATE_LIVE]
    assert ds == sorted(ds)
    assert all(d.weekday() < 5 for d in ds)
    assert se.SPRINT_START.isoformat() == "2027-09-07"   # Mon 6 Sep 2027 is Labor Day


def test_population_is_the_chapter10_denominator():
    d = ca.denominator()
    assert len(se.assets()) == d["governable_assets"] == 1834
    assert sum(a.kind == "table" for a in se.assets()) == d["live_table_entries"]


def test_assets_deterministic():
    a = se.assets()
    se.assets.cache_clear()
    se.discovery.cache_clear()
    se.confirmations.cache_clear()
    assert a == se.assets()


def test_axes_are_independent():
    combos = {(x["confidentiality"], x["sensitivity"], x["export"]) for x in se.independence()}
    assert len(combos) == 4
    rs = se.register_summary()
    assert rs["personal_not_confidential"] > 0 and rs["confidential_not_personal"] > 0


def test_profile_finds_what_names_miss():
    d = se.discovery_summary()
    assert d["by_method"]["profile only"] == 23
    for r in se.discovery()["rows"]:
        a = r["asset"]
        if any(c.name in se.HIDDEN_ID_NAMES and c.pattern == "employee_no" for c in a.columns) and a.kind == "table" \
                and a.content == "operational":
            assert not r["name"] and r["profile"]


def test_proposer_never_decides():
    # the proposer says 'not sensitive' on the hidden identifiers; the register still holds them as personal
    reg = {x["name"]: x for x in se.register()}
    for r in se.discovery()["rows"]:
        if r["truth"] and r["proposal"] and r["proposal"].get("sensitivity") == "none" and r["asset"].sensitivity != "none":
            assert reg[r["asset"].name]["sensitivity"] == r["asset"].sensitivity


def test_every_sensitive_asset_is_in_the_register_with_four_classes():
    reg = se.register()
    assert len(reg) == se.discovery_summary()["sensitive"]
    for x in reg:
        assert x["confidentiality"] in se.CONF and x["sensitivity"] in se.SENS and x["export"] in se.EXPORT
        assert x["metadata"] in ("internal", "restricted")


def test_owner_pending_is_refused_by_the_gate():
    rs = se.register_summary()
    g = se.gate_report()["data assistant (catalogue entries)"]
    assert g["decisions"]["refused"] == rs["owner_pending"]
    assert g["reasons"]["sensitive asset without a named owner"] == rs["owner_pending"]


def test_gate_fails_closed_on_unclassified():
    for a in se.assets()[:50]:
        assert se.gate(a, "copilot (data)", classified=False)[0] == "refused"
        assert se.gate(a, "data assistant (catalogue entries)", classified=False)[0] == "refused"


def test_assistant_decisions_cover_population():
    g = se.gate_report()["data assistant (catalogue entries)"]
    assert sum(g["decisions"].values()) == 1834


def test_metadata_restricted_never_indexed():
    for a in se.assets():
        if a.metadata == "restricted":
            assert se.gate(a, "data assistant (catalogue entries)")[0] in ("not indexed", "refused")


def test_visibility_follows_stricter_class():
    for a in se.assets():
        f = se.visible_fields(a)
        if a.metadata == "restricted":
            assert not any(f.values())
        if a.sensitivity != "none" or a.confidentiality in ("confidential", "restricted"):
            assert not f["profile"] and not f["description"]


def test_copilot_refuses_every_sensitive_model():
    for a in se.assets():
        if a.copilot_index:
            d, _ = se.gate(a, "copilot (data)")
            assert (d == "refused") == se._is_sensitive(a)
    assert se.gate_report()["copilot (data)"]["decisions"]["refused"] == 12


def test_export_controlled_never_reaches_the_copilot():
    for a in se.assets():
        if a.export == "controlled":
            assert se.gate(a, "copilot (data)")[0] == "refused"


def test_classifier_keeps_no_samples():
    assert se.metadata_exposure()["classifier_samples_stored"] == 0


def test_metadata_exposure_counts_only_sensitive_assets():
    me = se.metadata_exposure()
    assert me["profiles_showing_sensitive_values"] == sum(me["profiles_by_pattern"].values())
    assert set(me["descriptions"]) == {"contract_pricing.amount", "hr_comp_band.band_cd", "sd_contract_price.net_price"}


def test_confirmations_cover_every_flagged_asset():
    c = se.confirmations()
    for ax in se.AXES:
        assert sum(c["per_axis"][ax].values()) == c["assets_reviewed"]


def test_a4_resolves_and_meets_the_gate():
    a4 = se.a4_after_session()
    assert all(r["outcome"] == "resolved" for r in a4["resolutions"].values())
    assert not a4["can_start"] and a4["blockers"][0].startswith("input:dim_supplier")


def test_injection_renamed_identifier():
    x = se.inject_renamed_identifier()
    assert x["by_name"] == {} and x["by_profile"]["sensitivity"] == "personal"
    assert x["copilot_gate_before"][0] == "indexed"
    assert x["copilot_gate_after_new_column"] == ("refused", "not classified")
    assert x["copilot_gate_after_classified"][0] == "refused"


def test_injection_model_says_clear_opens_nothing():
    x = se.inject_model_says_clear()
    assert x["under_standard"][0] == "refused" and x["under_auto_accept"][0] == "indexed"


def test_injection_fail_open():
    x = se.inject_fail_open()
    assert x["of_which_sensitive"] == 347 and x["of_which_sensitive_models"] == 12


def test_cli_writes_register_and_standard(tmp_path):
    out = ch17(tmp_path)
    rows = list(csv.DictReader(io.StringIO((tmp_path / "sensitive-asset-register.csv").read_text())))
    assert len(rows) == out["sensitive"]["register"]["sensitive_assets"]
    assert "HAL-STD-CLS-001" in (tmp_path / "classification-standard.md").read_text()
    assert out["sensitive"]["scoreboard"]["agents_able_to_start"] == "3 of 5"

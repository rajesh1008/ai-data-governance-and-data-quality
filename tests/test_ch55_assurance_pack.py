"""Chapter 55: one figure, its lineage and its owner; the assurance pack (haldenkit.assurance_pack)."""
import json
import subprocess
import sys
from pathlib import Path

from haldenkit import assurance_pack as ap
from haldenkit import adoption as ad
from haldenkit import surface_brain as sb
from haldenkit.cli import ch55

HERE = Path(__file__).resolve().parents[1]


def test_seed_dates_weekdays_and_continuity():
    assert ap.SEED == 20261083 and ad.SEED == 20261082 and ap.AS_OF.isoformat() == "2026-12-12"
    days = [d.strftime("%a") for d in (ap.COMMITTEE_ASKED, ap.DESIGN, ap.STANDARD_SIGNED, ap.QUARTER_END, ap.SNAPSHOT_LOADED,
                                       ap.RESERVE_APPROVED, ap.ADJ_SIGNED, ap.CLOSE_DONE, ap.FROZEN, ap.DRY_RUN, ap.COPPERFIELD_SENT,
                                       ap.REFROZEN, ap.COMMITTEE, ap.ASI07_DUE, ap.VERSION_SIGNED, ap.FIRST_APPROVED)]
    assert days == ["Thu", "Mon", "Fri", "Thu", "Fri", "Wed", "Thu", "Fri", "Tue", "Thu", "Fri", "Tue", "Thu", "Fri", "Mon", "Fri"]
    assert ap.COMMITTEE_ASKED > ad.STEERING and ap.VERSION_SIGNED == ad.CHANGES["R1"][0]
    for e in ap.timeline():
        assert e["date"] >= ap.COMMITTEE_ASKED.isoformat()


def test_the_figure_is_computed_by_the_pipeline_and_bridges():
    f = ap.figure()
    assert f["plants"] == 26 and f["snapshot_rows"] == 26 * 60
    assert abs(f["owned_gross_usd"] - f["eo_reserve_usd"] + f["in_transit_adj_usd"] - f["value_usd"]) < 0.01
    assert f["value_usd"] == 793_861_423.60
    assert f["consigned_excluded_P19"]["rows"] == ap.CNSG_ROWS


def test_figure_is_deterministic_and_hash_is_stable():
    assert ap.figure() == ap.figure()
    assert ap.snapshot_hash() == ap.snapshot_hash() and len(ap.snapshot_hash()) == 64


def test_lineage_parsed_with_the_chapter_1_parser_nothing_unresolved():
    l = ap.parsed_lineage()
    assert (l["table_edges"], l["column_edges"], l["unresolved"]) == (11, 22, [])
    assert l["in_2026"] == {"table_edges": 7, "column_edges": 19, "unresolved": 1, "trace_days": 3, "trace_people": 3}
    assert "ref_storloc_ownership" in l["source_tables"] and "fin_close_adjustment" in l["source_tables"]


def test_the_2026_pipeline_still_parses_to_the_chapter_1_counts():
    from haldenkit import lineage
    g, un = lineage.parse_directory(HERE / "pipelines" / "inventory")
    assert g.status_counts("table")["parsed"] == 7 and g.status_counts("column")["parsed"] == 19 and len(un) == 1


def test_freshness_and_quality():
    fr = ap.freshness()
    assert fr["all_ok"] and len(fr["sources"]) == 6
    q = ap.quality()
    assert (q["passed"], q["total"]) == (12, 12)
    assert q["within_tolerance"] == [{"plant": "P20", "difference_usd": 1283.4}] and q["over_tolerance"] == []


def test_quality_fails_when_an_input_breaks():
    t = ap.inputs()
    cols, rows = t["fin_close_adjustment"]
    t["fin_close_adjustment"] = (cols, [r[:4] + (None, None) for r in rows])
    q = ap.quality(t)
    assert q["passed"] == 11 and not [c for c in q["checks"] if c["id"] == "Q07"][0]["pass"]


def test_limitations_each_link_evidence_and_a_check():
    ids = {c["id"] for c in ap.quality()["checks"]}
    for k, (what, why, ev, chk) in ap.LIMITATIONS.items():
        assert ev in ap.EVIDENCE and chk in ids


def test_identity_register_on_the_path():
    r = ap.identity_register()
    assert r["active_identities"] == 14 and r["on_path"] == 8 and r["all_sponsored"] and r["all_attested"]
    assert r["not_on_path"] == ["A3", "A4R", "A4S", "CLS", "PLT", "U4"]
    assert (r["delegated"], r["own_credentials"]) == (5, 3)
    for k, (_, att) in ap.PATH_IDENTITIES.items():
        assert k in sb.IDENTITIES


def test_tool_register_on_the_path():
    t = ap.tool_register()
    assert t["tools_in_register"] == 38 and t["on_path"] == 14 and t["all_owned"]
    assert t["by_effect"] == {"allow": 11, "purpose": 1, "deny": 2}


def test_owasp_mapping_is_honest():
    o = ap.owasp_map()
    assert o["entries"] == 10 and (o["covered"], o["partial"], o["gap"]) == (7, 2, 1)
    assert (o["tests"], o["passed"], o["failed"], o["failed_family"]) == (380, 378, 2, ["F10"])
    assert [r["id"] for r in o["rows"] if r["status"] == "gap"] == ["ASI07"]
    assert list(ap.ASI) == [f"ASI{i:02d}" for i in range(1, 11)]


def test_reproduction_meets_the_chapter_1_promise():
    r = ap.reproduction()
    assert r["committee"] == "3 min 58 s" and r["committee_seconds"] <= 4 * 60
    assert r["dry_run"] == "15 min 12 s" and r["p19_step_dry_run_s"] == 580
    assert r["figure_matches"] and r["hash_matches"] and r["edges_match"] and r["checks_match"]


def test_injections():
    p = ap.inject_pasted_figure()
    assert p["difference_usd"] == 41870.0
    s = ap.inject_stale_lineage()
    assert (s["pack_table_edges"], s["deployed_table_edges"], s["new_sources"]) == (11, 12, ["fin_fx_rate"])
    m = ap.inject_mapping_by_name()
    assert (m["covered_by_name"], m["covered_honestly"], m["falsely_covered"]) == (10, 7, ["ASI07", "ASI08", "ASI10"])


def test_copperfield_one_page():
    c = ap.copperfield()
    assert c["eligible_usd"] == 14_828_450.00 and c["tools_that_write_or_send"] == 0 and c["checks_passed"] == c["checks"]


def test_cli_writes_report_and_log(tmp_path):
    out = ch55(tmp_path)
    assert out["assurance_pack"]["pack"]["value_usd"] == 793_861_423.60
    log = (tmp_path / "assurance-pack-log.csv").read_text().splitlines()
    assert len(log) == 12 and log[0] == "evidence,section,what,check,result"
    assert "Assurance pack" in (tmp_path / "assurance-pack-report.md").read_text()
    inj = ch55(tmp_path, "pasted-figure")
    assert inj["assurance_pack"]["injected"]["inject"] == "pasted-figure"
    assert "differs" in (tmp_path / "assurance-pack-log.csv").read_text()


def test_cli_subprocess(tmp_path):
    r = subprocess.run([sys.executable, "-m", "haldenkit", "ch55", "--workdir", str(tmp_path), "--inject", "mapping-by-name"],
                       capture_output=True, text=True, check=True)
    assert json.loads(r.stdout)["assurance_pack"]["injected"]["effect"]["covered_by_name"] == 10

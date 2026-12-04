"""Chapter 42: obligation-to-evidence map (haldenkit.obligations)."""
import json

from haldenkit import obligations as ob
from haldenkit import retention as rt
from haldenkit.cli import ch42


def test_seed_dates_and_no_name_clash():
    assert ob.SEED == 20261070 and rt.SEED == 20261069
    days = [d.strftime("%a") for d in (ob.COMMITTEE, ob.QUESTIONNAIRE, ob.WORKSHOP, ob.DRILL, ob.COPPERFIELD, ob.SIGNED, ob.GATE)]
    assert days == ["Thu", "Mon", "Thu", "Thu", "Fri", "Thu", "Thu"]
    assert ob.GATE > rt.GATE


def test_regimes_and_applicability():
    r = ob.regimes()
    assert r["regimes"] == 15 and len(r["binding_or_contract"]) == 8 and r["to_decide"] == ["EU-GDPR"]
    assert r["by_applicability"] == {"binds": 6, "binds by contract": 2, "to decide": 1, "reference": 4, "does not bind": 2}


def test_map_counts_only_binding_rows():
    m = ob.obligation_map()
    assert (m["obligations"], m["artefacts_used"]) == (26, 15)
    assert m["states"] == {"evidenced": 17, "stale": 3, "gap": 6} and m["evidenced_share"] == 0.654
    assert m["most_reused"][0] == ("E01", 6)
    assert all(ob.REGIMES[r["regime"]][1] in ob.BINDING for r in m["rows"])


def test_by_regime_and_gaps():
    b = ob.by_regime()
    assert b["EU-AIA"] == {"rows": 5, "evidenced": 1, "stale": 0, "gap": 4}
    assert b["SOX-404"]["evidenced"] == 4 and b["EU-DATA"]["gap"] == 2
    g = {x["artefact"]: x for x in ob.gaps()}
    assert set(g) == {"E12", "E13", "E14", "E15"} and g["E13"]["rows"] == ["O15", "O16", "O17", "O18"]
    assert g["E13"]["owner"] == g["E15"]["owner"] == "Arjun Mehta"


def test_policy_statement_is_never_evidence():
    assert "E16" not in {e for r in ob.obligation_map()["rows"] for e in r["evidence"]}
    i = ob.inject_evidence_by_assertion()
    assert (i["evidenced_share_honest"], i["evidenced_share_with_policy_as_evidence"], i["rows_that_flip"]) == (0.654, 1.0, 9)


def test_drill():
    d = ob.drill()
    assert d["requests"] == 24 and d["results"] == {"on time": 12, "late": 6, "not produced": 6}
    assert d["distinct_rows"] == 18 and d["not_produced_rows"] == ["O16", "O18", "O20", "O21"]
    assert d["late_rows"] == ["O03", "O19", "O22", "O23", "O25"]
    assert ob.drill() == d


def test_dates_match_the_text_read():
    c = ob.dates_check()
    assert c["dates_on_the_map"] == 9 and c["matching_the_text_read"] == 9 and c["differing"] == []
    assert ob.DATES["AI Act high-risk, Annex III"] == "2027-12-02"
    assert ob.DATES["AI Act high-risk, Annex I (product legislation, machinery through the Machinery Regulation)"] == "2028-08-02"
    assert ob.DATES["DPDP Rules main obligations"] == "2027-05-13"


def test_pre_omnibus_dates_injection():
    i = ob.inject_pre_omnibus_dates()
    assert i["dates_differing"] == 2 and (i["days_too_early_annex_iii"], i["days_too_early_annex_i"]) == (487, 366)


def test_headquarters_only_injection():
    i = ob.inject_headquarters_only()
    assert (i["rows_honest"], i["rows_by_headquarters"], i["rows_dropped"], i["gaps_hidden"]) == (26, 14, 12, 8)
    assert i["regimes_dropped"] == ["EU-AIA", "EU-DATA", "EU-GPAI", "MX-DP"]


def test_gate_copperfield_scoreboard():
    g = ob.gate()
    assert (g["entry"], g["weekday"], g["checks_passed"], g["rows"], g["gaps_dated"]) == (27, "Thu", 4, 26, 4)
    c = ob.copperfield()
    assert (c["binding_rows"], c["by_contract"], c["with_evidence"], c["weekday"]) == (4, 3, 3, "Fri")
    s = ob.scoreboard()
    assert s["falls_recorded"] == 5 and s["gate_register_entries"] == 27 and s["binding_rows_evidenced"] == "17 of 26"


def test_cli_writes_report_and_log(tmp_path):
    out = ch42(tmp_path, "headquarters-only")
    assert out["obligations"]["injected"]["effect"]["rows_dropped"] == 12
    log = (tmp_path / "obligations-log.csv").read_text().strip().split("\n")
    assert len(log) == 27 and log[0] == "row,regime,applicability,evidence,state,owner"
    assert "Worked scenario" in (tmp_path / "obligations-report.md").read_text()
    json.dumps(out, default=str)


def test_every_obligation_names_known_evidence_and_regime():
    for oid, (rg, text, evs) in ob.OBLIGATIONS.items():
        assert rg in ob.REGIMES and evs and all(e in ob.EVIDENCE for e in evs) and text

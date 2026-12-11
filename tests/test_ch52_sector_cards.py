"""Chapter 52: sector adaptations (haldenkit.sector_cards)."""
import json
import subprocess
import sys

from haldenkit import copperfield as cf
from haldenkit import sector_cards as sc
from haldenkit.cli import ch52


def test_seed_dates_and_continuity_with_chapter_51():
    assert sc.SEED == 20261080 and cf.SEED == 20261079
    days = [d.strftime("%a") for d in (sc.CALL, sc.LETTER, sc.CARDS_START, sc.CARDS_DONE, sc.WALKTHROUGH, sc.SCHEDULE_ADOPTED)]
    assert days == ["Tue", "Fri", "Mon", "Fri", "Thu", "Thu"]
    assert sc.CALL > cf.STANDARD_SIGNED and sc.AS_OF.isoformat() == "2026-12-11"


def test_every_card_keeps_every_decision():
    g = sc.adaptation_grid()
    assert g["cards"] == 11 and g["invariants"] == 8 and g["cells"] == 88 and g["dropped"] == 0
    assert g["counts"] == {"same": 57, "stricter": 17, "different evidence": 14}
    assert sum(g["counts"].values()) == g["cells"]
    for c in sc.CARDS:
        k = sc.card(c)
        assert k["holds"] == 8 and len(k["rows"]) == 8
        for r in k["rows"]:
            assert (r["mark"] == "same") == (r["why"] == "")


def test_most_changed_decision_is_readiness():
    g = sc.adaptation_grid()
    assert g["most_changed"] == "K4" and g["by_invariant"]["K4"]["same"] == 5
    assert g["by_invariant"]["K7"]["stricter"] == 5 and g["never_changed"] == []


def test_matrix_statuses_and_reference_injection():
    m = sc.matrix()
    assert m["texts"] == 12 and m["counts"] == {"applies": 7, "where": 9, "reference": 11} and m["binding_cells"] == 16
    assert m["obligation_cells_by_card"]["PROFSERV"] == 0 and m["obligation_cells_by_card"]["TELECOM"] == 3
    r = sc.matrix(reference_as_binding=True)
    assert r["counts"]["reference"] == 0 and r["binding_cells"] == 27


def test_matrix_cites_registered_sources():
    for t, v in sc.TEXTS.items():
        assert v[5].startswith("R")
    assert sc.TEXTS["DCAT3"][5] == "R046" and sc.TEXTS["EU-DATA"][4] == "2025-09-12"


def test_drill_counts():
    d = sc.drill()
    assert d["questions"] == 28 and d["counts"] == {"as it is": 12, "adapt": 11, "new": 5}
    assert d["answered_by_existing"] == 23 and d["share_existing_pct"] == 82.1
    assert all(sum(v.values()) == 4 for v in d["by_card"].values())
    for r in d["rows"]:
        assert (r["status"] == "new") == (r["chapters"] == "" or "gap" in r["artefact"])


def test_lender_schedule():
    ls = sc.lender_schedule()
    assert ls["questions"] == 6
    assert ls["borrowers"]["Copperfield"]["counts"] == {"evidenced": 5, "partly": 1, "not yet": 0}
    assert ls["borrowers"]["Halden"]["counts"]["evidenced"] == 6


def test_hospital_week_card_and_job_title():
    c = sc.hospital_week("card")
    j = sc.hospital_week("job_title")
    assert c["requests"] == j["requests"] == 240 and c["queued_for_review"] == 30 and c["passes"]
    assert c["reviewer_minutes_a_week"] == 30 * sc.NARRATIVE["reviewer_minutes_a_request"]
    assert j["nonroutine_answered_without_review"] == 30 and j["whole_record_without_justification"] == 7 and not j["passes"]


def test_telecom_clocks():
    t = sc.telecom_clocks()
    assert t["records"] == 6 and t["passes"] and [r["minimum_years"] for r in t["rows"]] == [1, 1, 1, 1, 2, 3]
    o = sc.telecom_clocks(one_clock_years=1)
    assert o["short"] == 2 and not o["passes"]
    assert o["short_records"] == ["Records of breaches and notifications", "SIM change counts"]


def test_bank_card_on_copperfield():
    b = sc.bank_card_on_copperfield()
    assert b["controls"] == 8 and b["already_held"] == 3 and b["added_minutes_a_month"] == 615
    assert b["upkeep_before"] == 215 and b["upkeep_after"] == 830 and b["share_of_spare_after_pct"] == 80.0
    assert b["times_the_upkeep"] == 3.9 and len(b["no_object_at_copperfield"]) == 2 and not b["passes"]
    assert b["share_of_spare_before_pct"] == cf.method_register()["upkeep_share_of_spare_pct"]


def test_injections_and_scoreboard():
    inj = sc.injections()
    assert set(inj) == {"bank-rulebook-copied", "role-equals-job-title", "one-retention-clock"}
    sb = sc.scoreboard()
    assert sb["falls_recorded"] == 6 and sb["gate_register_entries"] == 37 and sb["governed_products"] == 35
    assert sb["sector_cards"] == 11 and sb["drill_as_it_is_adapt_new"] == [12, 11, 5]


def test_timeline_and_narrative():
    tl = sc.timeline()
    assert [r["date"] for r in tl] == sorted(r["date"] for r in tl) and len(tl) == 6
    n = sc.narrative()
    assert n["card_weeks"] == n["card_weeks_check"] == 6
    td = sc.text_dates()
    assert [r["date"] for r in td] == sorted(r["date"] for r in td)


def test_report_and_log(tmp_path):
    out = ch52(tmp_path)
    assert (tmp_path / "sector-report.md").exists() and (tmp_path / "sector-log.csv").exists()
    lines = (tmp_path / "sector-log.csv").read_text().strip().split("\n")
    assert len(lines) == 1 + 88
    assert out["sector_cards"]["scoreboard"]["sector_cards"] == 11


def test_cli_runs_with_injection(tmp_path):
    r = subprocess.run([sys.executable, "-m", "haldenkit", "ch52", "--workdir", str(tmp_path), "--inject", "one-retention-clock"],
                       capture_output=True, text=True, check=True)
    out = json.loads(r.stdout)
    assert out["sector_cards"]["injected"]["effect"]["clocks"]["short"] == 2

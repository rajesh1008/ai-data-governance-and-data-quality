import csv
import datetime as dt
import io

from haldenkit import interop as io_
from haldenkit import observed as ob
from haldenkit.cli import ch14


def test_window_is_fourteen_days_from_monday_7_june_2027():
    assert ob.WINDOW[0] == dt.date(2027, 6, 7) and ob.WINDOW[-1] == dt.date(2027, 6, 20)
    assert len(ob.WINDOW) == 14 and ob.WINDOW[0].weekday() == 0


def test_runs_are_deterministic():
    a = [(x.path, x.start, x.state, x.tables) for x in ob.runs()]
    b = [(x.path, x.start, x.state, x.tables) for x in ob.runs()]
    assert a == b and len(a) == ob.run_summary()["runs"]


def test_only_nightly_and_weekly_files_run_in_the_window():
    sched = ob.schedule()
    ran = {x.path for x in ob.runs()}
    assert all(sched[p] in ("nightly", "weekly") for p in ran)
    assert ob.run_summary()["files_observed"] == len(ran)


def test_inferred_edges_are_never_counted_in_coverage():
    honest = ob.coverage()
    assert honest["inferred_counted"] is False and honest["guessed"] == 0
    bad = ob.coverage(count_inferred=True)
    assert bad["table_level"] > honest["table_level"]
    assert ob.inject_count_inferred()["table_level_honest"] == honest["table_level"]


def test_every_inferred_edge_carries_a_confidence_and_lives_in_its_own_store():
    store = ob.inferred_store()["edges"]
    assert store and all(e.status == "inferred" and 0 < e.confidence < 1 for e in store)
    rows = ob.reconcile()["rows"]
    assert all(r["status"] in ("verified", "parsed", "declared (claim)") for r in rows.values())


def test_stand_in_abstains_on_config_tables_and_binary_jobs():
    ab = ob.inferred_store()["abstentions"]
    assert ab["abstain: binary job file"] == 36
    assert ab["abstain: table names come from a configuration table, not the file"] == 40


def test_coverage_arithmetic_parsed_plus_observed():
    c = ob.coverage()
    assert c["unresolved_28_may"] == 153
    assert c["unresolved_observed"] + c["unresolved_not_yet_observed"] == 153
    assert c["table_level"] == 2144 + c["unresolved_observed"]
    assert sum(c["not_yet_observed_by_schedule"].values()) == c["unresolved_not_yet_observed"]
    assert all(v["column_level_observed"] == 0 for k, v in c["by_construct"].items()
               if k in ("ETL tool B binary job", "variables outside the repository (feeds.conf)"))


def test_openlineage_events_pass_the_chapter_12_check():
    chk = ob.event_check()
    assert chk["problems"] == 0 and chk["open_runs"] == 0 and chk["events"] == 2 * chk["runs_sampled"]
    assert chk["with_column_lineage"] > 0


def test_column_lineage_facet_shape():
    x = next(r for r in ob.runs() if r.columns and r.state == "COMPLETE")
    evs = ob.openlineage_events(x)
    out = evs[-1]["outputs"][0]
    facet = out["facets"]["columnLineage"]
    assert facet["fields"] and all("inputFields" in v for v in facet["fields"].values())
    assert all(io_.event_problems(e) == [] for e in evs)


def test_monday_job_edge_is_superseded_on_14_june():
    sup = ob.superseded()
    key = (ob.MONDAY_SRC, "ext_p19_onhand")
    assert key in sup and sup[key]["last_seen"] == dt.date(2027, 6, 7)
    w = ob.p19_writers()
    assert any(r["target"] == "ext_p19_onhand_monday" and r["day"] == "2027-06-14" for r in w)


def test_first_contradiction_is_on_monday_7_june():
    fc = ob.first_contradiction()
    assert fc["run"]["start"].startswith("2027-06-07")
    assert (fc["declared"]["source"], fc["declared"]["target"]) not in {tuple(e) for e in fc["run"]["edges"]}


def test_declared_edges_never_enter_the_graph():
    rows = ob.reconcile()["rows"]
    assert all(r["status"] == "declared (claim)" for r in rows.values() if r["band"] == "4 declared only")
    assert ob.reconcile()["graph_edges"] == sum(ob.reconcile()["by_band"][b] for b in ob.BANDS[:3])


def test_contradiction_counts_add_up():
    c = ob.contradictions()
    assert c["agree"] + c["contradicted"] + c["target_absent"] + c["unchecked"] == c["declared"]


def test_wilson_interval():
    lo, hi = ob.wilson(30, 30)
    assert hi == 1.0 and abs(lo - 0.886) < 0.001
    lo, hi = ob.wilson(0, 30)
    assert lo == 0.0 and abs(hi - 0.114) < 0.001


def test_validation_gradient_across_bands():
    v = ob.validation()
    rate = {b: v[b]["correct"] / v[b]["sampled"] for b in v}
    assert rate["1 parsed and observed"] >= rate["3 parsed, not observed"] > rate["4 declared only"]
    assert all(v[b]["sampled"] == 30 for b in v)


def test_stand_in_is_overconfident():
    c = ob.calibration()
    assert c["mean_confidence"] - c["observed_precision"] > 0.3
    assert all(x["precision"] < x["stated"] for x in c["by_construct"].values())


def test_board_chain_observed_every_night():
    b = ob.board_chain()
    assert b["table_edges"] == b["table_edges_observed"] == 7
    assert b["column_edges"] == b["column_edges_observed"] == 19
    assert b["plant_extract_targets_observed"] == 4 and b["min_runs_per_edge"] >= 13


def test_short_window_hides_the_monday_change():
    s = ob.inject_short_window()
    assert s["p19_monday_writer_seen"] is False
    assert s["unresolved_not_yet_observed"] > ob.coverage()["unresolved_not_yet_observed"]


def test_trusting_declared_adds_mostly_wrong_edges():
    t = ob.inject_trust_declared()
    assert t["added_and_wrong"] / t["declared_edges_added"] > 0.5


def test_hash_comparison_finds_drift_outside_the_board_chain():
    h = ob.hash_comparison()
    assert h["differ"] == sum(ob.N_DRIFT.values()) and h["board_chain_differ"] == 0


def test_cli_writes_report_and_csv(tmp_path):
    out = ch14(tmp_path)
    assert (tmp_path / "lineage-uncertainty-report.md").read_text().startswith("#")
    rows = list(csv.DictReader(io.StringIO((tmp_path / "lineage-edges.csv").read_text())))
    assert rows and {"source", "target", "band"} <= set(rows[0])
    assert out["observed"]["scoreboard"]["agents_able_to_start"] == "3 of 5"
    assert out["observed"]["scoreboard"]["inferred_edges_in_coverage"].startswith("0 ")


def test_copperfield_unused_views_not_observed():
    c = ob.copperfield()
    assert c["parsed"] == 39 and c["observed_in_june"] == 36 and len(c["parsed_not_observed"]) == 3


def test_verification_lapses_after_35_days_without_a_run():
    assert ob.verified_until(dt.date(2027, 6, 7)) == dt.date(2027, 7, 12)
    r = ob.reconcile()["rows"][(ob.MONDAY_SRC, "ext_p19_onhand")]
    assert r["superseded"] and r["verified_until"] == "2027-07-12"

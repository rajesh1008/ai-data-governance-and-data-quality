"""Command line entry point: `halden-kit ch01 --workdir data/`."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import fixtures, reconcile, lineage, definitions, decision_map, inject, governance, value

HERE = Path(__file__).resolve().parents[2]


def ch01(workdir: Path, inject_plant: str | None = None) -> dict:
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    if inject_plant:
        inject.consignment_by_location(paths.db, inject_plant)
    skipped = reconcile.run_pipelines(paths.db, pipes)
    b = reconcile.bridge(paths.db, rerun_copilot=bool(inject_plant))
    graph, unresolved = lineage.parse_directory(pipes)
    rec = definitions.conflict_record(definitions.inventory_definitions(),
                                      consequence="two inventory figures in one audit committee pack")
    return {
        "finance_figure_usd": b.finance_figure_usd,
        "copilot_figure_usd": b.copilot_figure_usd,
        "gap_usd": round(b.copilot_figure_usd - b.finance_figure_usd, 2),
        "bridge": {"timing": b.timing_usd, "consigned_CNSG_P19": b.consigned_cnsg_usd,
                   "eo_reserve": b.eo_reserve_usd, "in_transit_adj": -b.in_transit_usd},
        "unexplained_usd": b.unexplained_usd,
        "skipped_dynamic": skipped,
        "table_edges": graph.status_counts("table"),
        "column_edges": graph.status_counts("column"),
        "unresolved": unresolved,
        "unfiltered_flags": reconcile.find_unfiltered_flags(paths.db),
        "conflict_attributes": rec.differing_attributes if rec else {},
        "conflict_decision_from": rec.decision_needed_from if rec else "",
        "decision_map": decision_map.to_markdown(decision_map.halden_q3_map()),
    }


def ch02(workdir: Path) -> dict:
    """Chapter 2: the governance vocabulary run against the Halden fixtures."""
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    g = governance
    names0, reg0 = g.registry_end_of_chapter_1()
    names1, reg1 = g.registry_after_naming()
    import dataclasses
    reg2 = dict(reg1)
    reg2["INV-COPILOT"] = dataclasses.replace(reg1["INV-COPILOT"], owner="Operations nominee (placeholder)", status="approved")
    reg3 = dict(reg1)
    reg3["INV-FIN-Q"] = dataclasses.replace(reg1["INV-FIN-Q"], owner=None)
    res = lambda t, n, r: dataclasses.asdict(g.resolve(t, n, r))
    prov = g.to_prov_n(graph, "rpt_board_inventory")
    return {
        "universe": g.describe_universe(paths.db, "wh_inv_snapshot_daily", ("plant_id", "material_id"), "snapshot_date"),
        "row": g.annotate_row(paths.db, "2026-09-30", "P19", "M00000"),
        "authority": g.authority_audit(graph, "rpt_board_inventory"),
        "raci": {"as_found": g.raci_problems("approve a business definition", {"CFO": "A", "COO": "A", "steward": "R", "analyst": "C"}),
                 "repaired": g.raci_problems("approve a business definition", {"CFO": "A", "steward": "R", "analyst": "C"})},
        "prov": {k: prov[k] for k in ("entities", "activities", "derivations")} | {"text": prov["text"]},
        "resolve": {
            "end_of_chapter_1: 'inventory'": res("inventory", names0, reg0),
            "after naming: 'inventory, net, quarter-end'": res("inventory, net, quarter-end", names1, reg1),
            "after naming: 'inventory, gross, latest snapshot'": res("inventory, gross, latest snapshot", names1, reg1),
            "owner nominated and signs: 'inventory, gross, latest snapshot'": res("inventory, gross, latest snapshot", names1, reg2),
            "injection, finance owner leaves: 'inventory, net, quarter-end'": res("inventory, net, quarter-end", names1, reg3),
            "unregistered: 'on-time delivery'": res("on-time delivery", names1, reg1),
        },
        "fitness": [
            g.fitness(paths.db, g.UseSpec("quarter-end reporting to the board", "2026-10-22", required_snapshot="2026-09-30")),
            g.fitness(paths.db, g.UseSpec("P19 production planning, snapshot 3 days old", "2026-10-08", max_age_days=1, plant="P19", owned_stock_only=True)),
            g.fitness(paths.db, g.UseSpec("P19 production planning, snapshot 1 day old", "2026-10-06", max_age_days=1, plant="P19", owned_stock_only=True)),
        ],
    }


def ch03(workdir: Path) -> dict:
    """Chapter 3: the evidence-graded value map and the agents that cannot start."""
    import dataclasses
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    assets = dict(governance.ASSETS)
    ready0 = value.readiness(value.AGENTS, names, reg, assets, graph)
    # Step 1 of the plan: a named owner for the warehouse snapshot table
    assets1 = dict(assets)
    assets1["wh_inv_snapshot_daily"] = dataclasses.replace(assets["wh_inv_snapshot_daily"], owner="Walt Brubaker")
    ready1 = value.readiness(value.AGENTS, names, reg, assets1, graph)
    # Failure injection: both unowned warehouse tables now have owners, then the finance definition's owner leaves
    assets2 = dict(assets1)
    assets2["stg_inventory_q_end"] = dataclasses.replace(assets["stg_inventory_q_end"], owner="Walt Brubaker")
    ready2 = value.readiness(value.AGENTS, names, reg, assets2, graph)
    reg3 = dict(reg)
    reg3["INV-FIN-Q"] = dataclasses.replace(reg["INV-FIN-Q"], owner=None)
    ready3 = value.readiness(value.AGENTS, names, reg3, assets2, graph)
    short = lambda r: {a["agent"]: a["can_start"] for a in r["agents"]}  # noqa: E731
    return {
        "gap_by_cause": value.gap_by_cause(paths.db),
        "consignment_exposure": value.consignment_exposure(paths.db, "2026-10-05"),
        "filed_cases": [dataclasses.asdict(c) for c in value.FILED_CASES],
        "case_summary": value.case_summary(),
        "wilson_7_of_100": value.wilson(7, 100),
        "scenario_inputs": value.SCENARIO,
        "m1_labour_total_usd": (value.SCENARIO["analysts_in_close"] * value.SCENARIO["days_per_quarter_reconciling"]
                                * value.SCENARIO["quarters"] * value.SCENARIO["loaded_day_usd"]),
        "first_map": {"items": [dataclasses.asdict(i) for i in value.first_map()], "headline": value.headline(value.first_map())},
        "second_map": {"items": [dataclasses.asdict(i) for i in value.second_map(paths.db)], "headline": value.headline(value.second_map(paths.db))},
        "readiness": ready0,
        "blocker_counts": value.blocker_counts(ready0["agents"]),
        "unblock_plan": value.unblock_plan(ready0["agents"]),
        "after_owner_of_snapshot_table": short(ready1),
        "after_both_tables_owned": short(ready2),
        "after_finance_definition_owner_leaves": short(ready3),
        "after_owner_leaves_blockers": {a["agent"]: a["blockers"] for a in ready3["agents"] if a["blockers"]},
    }


def ch04(workdir: Path) -> dict:
    """Chapter 4: what a model can draft and what only a person can sign (deterministic stand-in drafters)."""
    from . import capability
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    return {"note": "No language model is called. The drafters are deterministic stand-ins; see haldenkit.capability.",
            "capability": capability.run_demo(paths.db, graph, names, reg)}


def ch05(workdir: Path) -> dict:
    """Chapter 5: name the owners, score twelve candidate workflows, baseline before tools, write the
    mechanism sentence. Deterministic; the question queue is seeded (haldenkit.workflow_scoring)."""
    from . import workflow_scoring
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    return {"note": "Worked scenario. No language model is called; the question queue is generated from seed 20261028.",
            "week_one": workflow_scoring.run_week_one(paths.db, graph, names, reg)}


def ch06(workdir: Path) -> dict:
    """Chapter 6: grade published evidence, trace two quoted numbers, recompute a commissioned study and
    size Halden's prize four ways. Deterministic; the deck is a Worked scenario (haldenkit.evidence_grades)."""
    from . import evidence_grades
    paths = fixtures.build(workdir)
    return {"evidence": evidence_grades.run_chapter(paths.db)}


def ch07(workdir: Path) -> dict:
    """Chapter 7: the Claim-Status Ledger, the claim audit and the eleven-instance test. Deterministic and seeded;
    Halden's documents and events are a Worked scenario (haldenkit.claims). Writes claim-status-ledger.csv."""
    from . import claims
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "claim-status-ledger.csv").write_text(claims.to_csv(claims.ledger_at("2026-12-31")))
    return {"claims": claims.run_chapter(), "csv": str(workdir / "claim-status-ledger.csv")}


def ch08(workdir: Path, inject_owner: bool = False) -> dict:
    """Chapter 8: the forty-question diagnostic over the four arcs. Deterministic; Halden's notes are a Worked
    scenario (haldenkit.diagnostic). Writes diagnostic-question-bank.md and the arc 2 report."""
    from . import diagnostic as dg
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "diagnostic-question-bank.md").write_text(dg.bank_markdown())
    notes = dg.notes_for(2)
    if inject_owner:
        notes = dg.inject_owner_contradiction(notes)
    (workdir / "diagnostic-report-arc2.md").write_text(dg.report_markdown(dg.report(2, notes)))
    return {"diagnostic": dg.run_chapter(), "bank": str(workdir / "diagnostic-question-bank.md"),
            "arc2_report": str(workdir / "diagnostic-report-arc2.md")}


def ch09(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 9: governance as a service. The operating-model matrix, the service catalogue with published levels,
    the first four weeks of requests, the pooling model and a RACI for six data products. Deterministic; Halden's
    requests and names are a Worked scenario (haldenkit.opmodel). Writes governance-service-catalogue.md."""
    from . import opmodel as om
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    cat = om.PUBLISHED
    if inject == "team-decider":
        cat = om.inject_team_decider()
    elif inject == "paused-clock":
        cat = om.inject_paused_clock()
    (Path(workdir) / "governance-service-catalogue.md").write_text(om.catalogue_markdown(cat))
    out = om.run_chapter(graph, names, reg)
    out["catalogue_checked"] = {"inject": inject, "problems": om.catalogue_problems(cat)}
    return {"opmodel": out, "catalogue_file": str(Path(workdir) / "governance-service-catalogue.md")}


def ch10(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 10: inventory before enrichment. The catalogue record specification, the measured denominator,
    the sweep for assets the crawler cannot see, completeness by exhaustivity and specificity, the 29 tools collapsed
    to one register, owners and licences tested, and the enrichment gate. Deterministic; Halden's catalogue export
    and sweep are a Worked scenario (haldenkit.catalogue_audit). Writes catalogue-record-spec.md."""
    from . import catalogue_audit as ca
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    (Path(workdir) / "catalogue-record-spec.md").write_text(ca.record_spec_markdown())
    out = ca.run_chapter(graph, names, reg)
    if inject == "recrawl":
        out["injected"] = {"inject": inject, "effect": ca.recrawl_effect()}
    elif inject == "expired-licence":
        lc = ca.licence_check(licences=ca.inject_expired_licence())
        out["injected"] = {"inject": inject, "effect": {k: x for k, x in lc.items() if k != "rows"},
                           "problems": [p for r in lc["rows"] for p in r["problems"]]}
    return {"catalogue_audit": out, "spec_file": str(Path(workdir) / "catalogue-record-spec.md")}


def ch11(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 11: metadata standards and interoperability. The mapping of 28 concepts across DCAT 3, PROV-O,
    OpenLineage, ODCS and Apache Ossie; the Halden interchange profile; round trips; the export acceptance tests;
    a week of OpenLineage run events; two contracts and one semantic model through their versions; the versioned
    interoperability test. Deterministic; Halden's artefacts are a Worked scenario (haldenkit.interop).
    Writes interchange-profile.md."""
    from . import interop as io
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    (Path(workdir) / "interchange-profile.md").write_text(io.mapping_markdown())
    out = io.run_chapter(graph, names, reg)
    if inject == "vendor-bump":
        out["injected"] = {"inject": inject, "effect": io.inject_vendor_bump()}
    elif inject == "ossie-migration":
        t = io.versioned_test(migrate_with=io.naive_migrate_ossie)
        out["injected"] = {"inject": inject, "effect": [r for r in t["rows"] if "after migration" in r["artefact"]]}
    elif inject == "team-owner":
        ev = io.inject_team_owner(io.week_of_runs(graph))
        out["injected"] = {"inject": inject, "effect": sorted({p for e in ev for p in io.event_problems(e)})}
    return {"interop": out, "profile_file": str(Path(workdir) / "interchange-profile.md")}


def ch12(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 12: a fortnight in three places. Random-moment time-use sampling of stewards, engineers and the P19
    plant; the question after each task; lineage requests by week; the assistant's first use case before and after;
    three design changes. Deterministic; Halden's people and days are a Worked scenario (haldenkit.timeuse).
    Writes observation-protocol.md."""
    from . import timeuse as tu
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    (Path(workdir) / "observation-protocol.md").write_text(tu.protocol_markdown())
    out = tu.run_chapter(graph, names, reg)
    if inject == "quarter-end":
        out["injected"] = {"inject": inject, "effect": tu.quarter_end_effect()}
    elif inject == "manager-observer":
        out["injected"] = {"inject": inject, "effect": tu.schedule_problems(tu.inject_manager_observer())}
    return {"timeuse": out, "protocol_file": str(Path(workdir) / "observation-protocol.md")}


def ch13(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 13: lineage is code. The deterministic parser over the whole pipeline estate (2,400 files in
    scope): census, four passes, the parser coverage report, the unresolved-construct list, accuracy against the
    generator's record and the 120 keyed files, the board chain, tables with two writers. Deterministic; Halden's
    estate is a Worked scenario (haldenkit.estate). Writes parser-coverage-report.md and unresolved-constructs.csv."""
    from . import estate as es
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    (Path(workdir) / "parser-coverage-report.md").write_text(es.coverage_markdown())
    (Path(workdir) / "unresolved-constructs.csv").write_text(es.unresolved_csv())
    out = es.run_chapter(graph, names, reg)
    if inject == "single-dialect":
        out["injected"] = {"inject": inject, "effect": es.inject_single_dialect()}
    elif inject == "no-schema":
        out["injected"] = {"inject": inject, "effect": es.inject_no_schema()}
    elif inject == "guess-dynamic":
        out["injected"] = {"inject": inject, "effect": es.inject_guess_dynamic()}
    return {"estate": out, "report_file": str(Path(workdir) / "parser-coverage-report.md"),
            "unresolved_file": str(Path(workdir) / "unresolved-constructs.csv")}


def ch14(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 14: observed, declared and inferred lineage. Two weeks of runtime capture (7 to 20 June 2027)
    reconciled with the parsed graph of Chapter 13, the catalogue's declared edges and a stand-in proposer's
    inferred edges (separate store, never counted). Deterministic; Worked scenario (haldenkit.observed). Writes
    lineage-uncertainty-report.md and lineage-edges.csv."""
    from . import observed as ob
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    (Path(workdir) / "lineage-uncertainty-report.md").write_text(ob.uncertainty_markdown())
    (Path(workdir) / "lineage-edges.csv").write_text(ob.edges_csv())
    out = ob.run_chapter(graph, names, reg)
    if inject == "short-window":
        out["injected"] = {"inject": inject, "effect": ob.inject_short_window()}
    elif inject == "count-inferred":
        out["injected"] = {"inject": inject, "effect": ob.inject_count_inferred()}
    elif inject == "trust-declared":
        out["injected"] = {"inject": inject, "effect": ob.inject_trust_declared()}
    return {"observed": out, "report_file": str(Path(workdir) / "lineage-uncertainty-report.md"),
            "edges_file": str(Path(workdir) / "lineage-edges.csv")}


def ch15(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 15: every definition found before any is resolved. Seven definitions of on-time delivery scored on
    the same June 2027 order lines; definition instances from report SQL, BI models, spreadsheets, the copilot log
    and contracts; the conflict register ranked by board exposure. Deterministic; Worked scenario
    (haldenkit.conflicts). Writes conflict-register.md and conflict-register.csv."""
    from . import conflicts as cf
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    (Path(workdir) / "conflict-register.md").write_text(cf.register_markdown())
    (Path(workdir) / "conflict-register.csv").write_text(cf.register_csv())
    out = cf.run_chapter(graph, names, reg)
    if inject == "formula-only":
        out["injected"] = {"inject": inject, "effect": cf.inject_formula_only()}
    elif inject == "rank-by-usage":
        out["injected"] = {"inject": inject, "effect": cf.inject_rank_by_usage()}
    elif inject == "resolve-by-majority":
        out["injected"] = {"inject": inject, "effect": cf.inject_resolve_by_majority()}
    return {"conflicts": out, "register_file": str(Path(workdir) / "conflict-register.md"),
            "csv_file": str(Path(workdir) / "conflict-register.csv")}


def ch16(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 16: the seven definitions re-expressed as time-logic parameters; the semantic model v0.2 (entities,
    relationships, calendars as data, four served measures, one local, two retired) checked by seven rules; the
    first conflict-resolution decision record DR-CNF-001. Deterministic; Worked scenario (haldenkit.semantic_model).
    Writes semantic-model.yml and decision-record-DR-CNF-001.md."""
    from . import semantic_model as sm
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    (Path(workdir) / "semantic-model.yml").write_text(sm.model_yaml())
    (Path(workdir) / "decision-record-DR-CNF-001.md").write_text(sm.decision_markdown())
    out = sm.run_chapter(graph, names, reg)
    if inject == "bare-name":
        out["injected"] = {"inject": inject, "effect": sm.inject_bare_name()}
    elif inject == "grain-fanout":
        out["injected"] = {"inject": inject, "effect": sm.inject_grain_fanout()}
    elif inject == "calendar-in-code":
        out["injected"] = {"inject": inject, "effect": sm.inject_calendar_in_code()}
    return {"semantic_model": out, "model_file": str(Path(workdir) / "semantic-model.yml"),
            "decision_file": str(Path(workdir) / "decision-record-DR-CNF-001.md")}


def ch17(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 17: sensitive data before indexing. The 1,834 governable assets classified on four axes set by
    different authorities (content, confidentiality, sensitivity, export) plus the metadata's own class; discovery
    by name, by profile and by a stand-in proposer, every proposal confirmed by its authority; the sensitive-asset
    register; metadata exposure; the index gate (fail closed) for the data assistant and the copilot.
    Deterministic; Worked scenario (haldenkit.sensitive). Writes sensitive-asset-register.csv and
    classification-standard.md."""
    from . import sensitive as se
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    (Path(workdir) / "sensitive-asset-register.csv").write_text(se.register_csv())
    (Path(workdir) / "classification-standard.md").write_text(se.standard_markdown())
    out = se.run_chapter(graph, names, reg)
    if inject == "renamed-id":
        out["injected"] = {"inject": inject, "effect": se.inject_renamed_identifier()}
    elif inject == "model-says-clear":
        out["injected"] = {"inject": inject, "effect": se.inject_model_says_clear()}
    elif inject == "fail-open":
        out["injected"] = {"inject": inject, "effect": se.inject_fail_open()}
    return {"sensitive": out, "register_file": str(Path(workdir) / "sensitive-asset-register.csv"),
            "standard_file": str(Path(workdir) / "classification-standard.md")}


def ch18(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 18: the Data Readiness Register. One row per field per use for the five agents on Carl's list and
    the data assistant (arc 4), scored on six columns (source, freshness, entitlement, quality, lineage, owner),
    each by its own rule; the red-field rule pauses any workflow with a red field at the Design gate.
    Deterministic; Worked scenario (haldenkit.readiness). Writes readiness-register.csv and readiness-rules.md."""
    from . import readiness as rd
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    (Path(workdir) / "readiness-register.csv").write_text(rd.register_csv())
    (Path(workdir) / "readiness-rules.md").write_text(rd.rules_markdown())
    out = rd.run_chapter(graph, names, reg)
    if inject == "table-clock":
        out["injected"] = {"inject": inject, "effect": rd.inject_table_clock()}
    elif inject == "average-score":
        out["injected"] = {"inject": inject, "effect": rd.inject_average_score()}
    elif inject == "field-only":
        out["injected"] = {"inject": inject, "effect": rd.inject_field_only()}
    return {"readiness": out, "register_file": str(Path(workdir) / "readiness-register.csv"),
            "rules_file": str(Path(workdir) / "readiness-rules.md")}


def ch19(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 19: quality dimensions and fitness for use. HAL-DQS-001 (one tolerance per dimension per decision,
    set by the decision's owner), the Data Readiness Register re-run with the tolerances, the issue-type map, and the
    supplier chaser's quality contract tested against 300 labelled lines with false positives and false negatives
    counted. Deterministic; Worked scenario (haldenkit.quality_contract). Writes dqs-HAL-DQS-001.md and
    quality-contract-HAL-QC-A4-001.yml."""
    from . import quality_contract as qc
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    (Path(workdir) / "dqs-HAL-DQS-001.md").write_text(qc.dqs_markdown())
    (Path(workdir) / f"quality-contract-{qc.CONTRACT_ID}.yml").write_text(qc.contract_yaml())
    out = qc.run_chapter(graph, names, reg)
    if inject == "one-tolerance":
        out["injected"] = {"inject": inject, "effect": qc.inject_one_tolerance()}
    elif inject == "unlabelled":
        out["injected"] = {"inject": inject, "effect": qc.inject_unlabelled()}
    elif inject == "team-sets":
        out["injected"] = {"inject": inject, "effect": qc.inject_team_sets()}
    return {"quality_contract": out, "spec_file": str(Path(workdir) / "dqs-HAL-DQS-001.md"),
            "contract_file": str(Path(workdir) / f"quality-contract-{qc.CONTRACT_ID}.yml")}


def ch20(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 20: profiling and anomaly detection. A clean replica of the supplier chaser's PO feed, one injector per
    issue type (12), and four detector families (deterministic checks, metric monitors with naive and seasonal
    baselines, an isolation forest, and rules from the stand-in rule suggester) benchmarked on 96 loads with an issue
    and 96 clean loads; recall by type and class, precision, false alarms and the deterministic share. Deterministic;
    Worked scenario (haldenkit.profiling). Writes profiling-benchmark.csv and monitoring-standard-HAL-MON-001.md."""
    from . import profiling as pf
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    (Path(workdir) / "profiling-benchmark.csv").write_text(pf.benchmark_csv())
    (Path(workdir) / f"monitoring-standard-{pf.STANDARD_ID}.md").write_text(pf.standard_markdown())
    out = pf.run_chapter(graph, names, reg)
    if inject == "gate-on-anomaly":
        out["injected"] = {"inject": inject, "effect": pf.inject_gate_on_anomaly()}
    elif inject == "learn-from-dirty":
        out["injected"] = {"inject": inject, "effect": pf.inject_learn_from_dirty()}
    elif inject == "one-number":
        out["injected"] = {"inject": inject, "effect": pf.inject_one_number()}
    return {"profiling": out, "benchmark_file": str(Path(workdir) / "profiling-benchmark.csv"),
            "standard_file": str(Path(workdir) / f"monitoring-standard-{pf.STANDARD_ID}.md")}


def ch21(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 21: quality incidents and remediation. The incident state machine, a seeded stream of monitor alerts
    over 360 tables with five alert-fatigue controls applied in order and a reader's queue, the P22/P25 conversion
    default as a reversible repair (137 lines, per-record approval, before-image, independent verification, one
    rollback), the quality status and the consumer notice, and HAL-INC-001. Deterministic; Worked scenario
    (haldenkit.incidents). Writes incident-states.csv and incident-standard-HAL-INC-001.md."""
    from . import incidents as inc
    paths = fixtures.build(workdir)
    pipes = HERE / "pipelines" / "inventory"
    reconcile.run_pipelines(paths.db, pipes)
    graph, _ = lineage.parse_directory(pipes)
    names, reg = governance.registry_after_naming()
    (Path(workdir) / "incident-states.csv").write_text(inc.transitions_csv())
    (Path(workdir) / f"incident-standard-{inc.STANDARD_ID}.md").write_text(inc.standard_markdown())
    out = inc.run_chapter(graph, names, reg)
    if inject == "no-before-image":
        out["injected"] = {"inject": inject, "effect": inc.inject_no_before_image()}
    elif inject == "humans-only-notice":
        out["injected"] = {"inject": inject, "effect": inc.inject_humans_only_notice()}
    elif inject == "no-ordering":
        out["injected"] = {"inject": inject, "effect": inc.inject_no_ordering()}
    return {"incidents": out, "states_file": str(Path(workdir) / "incident-states.csv"),
            "standard_file": str(Path(workdir) / f"incident-standard-{inc.STANDARD_ID}.md")}


def ch22(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 22: data contracts and evolution. The A4 PO-line feed contract in ODCS form, the compatibility matrix of release
    R-2028-01 against five consumers, change classification and versions, the producer-side candidate check, the change
    request as a state machine, a seeded replay of 2027's change log under three regimes, Copperfield's CD-02, and
    HAL-CON-001. Deterministic; Worked scenario (haldenkit.contracts). Writes contract-HAL-CON-A4-001.yml,
    compatibility-matrix.csv and change-standard-HAL-CON-001.md."""
    from . import contracts as ct
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / f"contract-{ct.CONTRACT_ID}.yml").write_text(ct.contract_yaml())
    (Path(workdir) / "compatibility-matrix.csv").write_text(ct.matrix_csv())
    (Path(workdir) / f"change-standard-{ct.STANDARD_ID}.md").write_text(ct.standard_markdown())
    out = ct.run_chapter()
    if inject == "rename-in-place":
        out["injected"] = {"inject": inject, "effect": ct.inject_rename_in_place()}
    elif inject == "schema-only":
        out["injected"] = {"inject": inject, "effect": ct.inject_schema_only()}
    elif inject == "no-overlap":
        out["injected"] = {"inject": inject, "effect": ct.inject_no_overlap()}
    return {"contracts": out, "contract_file": str(Path(workdir) / f"contract-{ct.CONTRACT_ID}.yml"),
            "matrix_file": str(Path(workdir) / "compatibility-matrix.csv"),
            "standard_file": str(Path(workdir) / f"change-standard-{ct.STANDARD_ID}.md")}


def ch23(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 23: freshness, temporal meaning and the ERP upgrade. A 28-day seeded stream of goods receipts at 26 plants after
    go-live, five freshness regimes against the scenario's truth, freshness as a field and four request policies, the month-end
    cut-off by event and load time, a bitemporal store for confirmed_date, a temporal lineage view, nightly change detection,
    Copperfield's certificate as known and as restated, and HAL-TMP-001. Deterministic; Worked scenario (haldenkit.freshness).
    Writes clocks.csv, temporal-edges.csv and temporal-standard-HAL-TMP-001.md."""
    from . import freshness as fr
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "clocks.csv").write_text(fr.clocks_csv())
    (Path(workdir) / "temporal-edges.csv").write_text(fr.edges_csv())
    (Path(workdir) / f"temporal-standard-{fr.STANDARD_ID}.md").write_text(fr.standard_markdown())
    out = fr.run_chapter()
    if inject == "table-max":
        out["injected"] = {"inject": inject, "effect": fr.inject_table_max()}
    elif inject == "load-time-as-event-time":
        out["injected"] = {"inject": inject, "effect": fr.inject_load_time_as_event_time()}
    elif inject == "caveat-only":
        out["injected"] = {"inject": inject, "effect": fr.inject_caveat_only()}
    return {"freshness": out, "clocks_file": str(Path(workdir) / "clocks.csv"), "edges_file": str(Path(workdir) / "temporal-edges.csv"),
            "standard_file": str(Path(workdir) / f"temporal-standard-{fr.STANDARD_ID}.md")}


def ch24(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 24: the five gates and the accountable executive's pack. The pack each gate requires, a gate decision as a function of
    the evidence, a chained gate register, Halden's 2027 decisions classified by gate, the first formal session of 30 March 2028
    (12 decisions), 300 seeded packs with known defects against the evaluator and three broken ones, Copperfield's one page, and
    HAL-GATE-001. Deterministic; Worked scenario (haldenkit.gates). Writes gate-register.csv, gate-standard-HAL-GATE-001.md and
    copperfield-gate-page.md."""
    from . import gates as gt
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "gate-register.csv").write_text(gt.register_csv())
    (Path(workdir) / f"gate-standard-{gt.STANDARD_ID}.md").write_text(gt.standard_markdown())
    (Path(workdir) / "copperfield-gate-page.md").write_text(gt.copperfield_markdown())
    out = gt.run_chapter()
    if inject == "expired-standard":
        out["injected"] = {"inject": inject, "effect": gt.inject_expired_standard()}
    elif inject == "mean-score":
        out["injected"] = {"inject": inject, "effect": gt.inject_mean_score()}
    elif inject == "no-reconstructor":
        out["injected"] = {"inject": inject, "effect": gt.inject_no_reconstructor()}
    return {"gates": out, "register_file": str(Path(workdir) / "gate-register.csv"),
            "standard_file": str(Path(workdir) / f"gate-standard-{gt.STANDARD_ID}.md"),
            "copperfield_file": str(Path(workdir) / "copperfield-gate-page.md")}


def ch25(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 25: the harvester. Its Intent and Design packs through gates.evaluate (register entries 13 to 15), the trial batch
    (tables read by A1, A3 and A5), the stand-in drafter and the checks before a steward sees anything, the review-queue fixture,
    proposed edges to BI models and spreadsheets decided on code or trace only, Copperfield's lot register, and three failure
    injections. Deterministic; Worked scenario (haldenkit.harvester). Writes review-queue.csv and harvester-design.md."""
    from . import harvester as hv
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "review-queue.csv").write_text(hv.review_queue_csv())
    (Path(workdir) / "harvester-design.md").write_text(hv.design_markdown())
    out = hv.run_chapter()
    if inject == "restate-name":
        out["injected"] = {"inject": inject, "effect": hv.inject_restate_name()}
    elif inject == "publish-on-similarity":
        out["injected"] = {"inject": inject, "effect": hv.inject_publish_on_similarity()}
    elif inject == "name-match-edge":
        out["injected"] = {"inject": inject, "effect": hv.inject_name_match_edge()}
    return {"harvester": out, "queue_file": str(Path(workdir) / "review-queue.csv"), "design_file": str(Path(workdir) / "harvester-design.md")}


def ch26(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 26: how much of this is AI? Every step of the four arcs classified as lookup, rule, retrieval, extraction or
    judgement; the deterministic share; each arc's items routed (deterministic, retrieval plus template, model with review,
    refused); the cost of an item by route in minutes and model calls; the kill switch; Copperfield's cut; three failure
    injections. Deterministic; Worked scenario (haldenkit.share). Writes step-classification.csv and share-summary.md."""
    from . import share as sh
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "step-classification.csv").write_text(sh.classification_csv())
    (Path(workdir) / "share-summary.md").write_text(sh.summary_markdown())
    out = sh.run_chapter()
    if inject == "count-the-stand-in":
        out["injected"] = {"inject": inject, "effect": sh.inject_count_the_stand_in()}
    elif inject == "retrieval-as-rule":
        out["injected"] = {"inject": inject, "effect": sh.inject_retrieval_as_rule()}
    elif inject == "blunt-switch":
        out["injected"] = {"inject": inject, "effect": sh.inject_blunt_switch()}
    return {"share": out, "classification_file": str(Path(workdir) / "step-classification.csv"),
            "summary_file": str(Path(workdir) / "share-summary.md")}


def ch27(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 27: confidence, calibration and fail-closed action. 1,200 scored edge proposals in three classes against the steward's
    decision on evidence; reliability bins and ECE; the overstatement above 0.85; routing bands derived from the curve; selective
    abstention; the fail-closed rule on missing, stale, out-of-range and unmeasured-class scores; the drift trigger; Copperfield;
    three failure injections. Deterministic; Worked scenario (haldenkit.calibration). Writes calibration-report.md and routing-bands.csv."""
    from . import calibration as cal
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "calibration-report.md").write_text(cal.report_markdown())
    (Path(workdir) / "routing-bands.csv").write_text(cal.routing_csv())
    out = cal.run_chapter()
    if inject == "trust-the-score":
        out["injected"] = {"inject": inject, "effect": cal.inject_trust_the_score()}
    elif inject == "one-curve-for-all-classes":
        out["injected"] = {"inject": inject, "effect": cal.inject_one_curve_for_all()}
    elif inject == "fail-open-on-missing":
        out["injected"] = {"inject": inject, "effect": cal.inject_fail_open_on_missing()}
    return {"calibration": out, "report_file": str(Path(workdir) / "calibration-report.md"),
            "bands_file": str(Path(workdir) / "routing-bands.csv")}


def ch28(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 28: the evaluation pyramid. A stratified golden set (six strata, sizes from the Wilson interval), the case register, an
    adversarial set and a regression suite, the deterministic unit checks, two stewards and a model grader measured against the experts
    (percent agreement, Cohen's kappa, false-pass rate, trust by stratum), twelve releases through the five release rules EV1 to EV5
    beside an average-score gate, monitoring (Chapter 27's drift check reused), Copperfield's 40 cases, three failure injections.
    Deterministic; Worked scenario (haldenkit.evals). Writes evaluation-report.md and releases.csv."""
    from . import evals as ev
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "evaluation-report.md").write_text(ev.report_markdown())
    (Path(workdir) / "releases.csv").write_text(ev.releases_csv())
    out = ev.run_chapter()
    if inject == "average-score-gate":
        out["injected"] = {"inject": inject, "effect": ev.inject_average_score_gate()}
    elif inject == "grader-grades-itself":
        out["injected"] = {"inject": inject, "effect": ev.inject_grader_grades_itself()}
    elif inject == "golden-set-from-the-prompt-examples":
        out["injected"] = {"inject": inject, "effect": ev.inject_golden_from_prompt_examples()}
    return {"evals": out, "report_file": str(Path(workdir) / "evaluation-report.md"), "releases_file": str(Path(workdir) / "releases.csv")}


def ch29(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 29: leaving shadow mode. The exit-criteria table, twelve weeks of the shadow log (17 July to 6 October 2028), the count checks,
    the component comparison across three ERP upgrades, the week-four catch, the Production gate refused (entries 16 to 18), Copperfield's four
    weeks, three failure injections. Deterministic; Worked scenario (haldenkit.shadow). Writes shadow-report.md and shadow-log.csv."""
    from . import shadow as sh
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "shadow-report.md").write_text(sh.report_markdown())
    (Path(workdir) / "shadow-log.csv").write_text(sh.log_csv())
    out = sh.run_chapter()
    if inject == "criteria-after-week-six":
        out["injected"] = {"inject": inject, "effect": sh.inject_criteria_after_week_six()}
    elif inject == "count-with-no-baseline":
        out["injected"] = {"inject": inject, "effect": sh.inject_count_with_no_baseline()}
    elif inject == "no-reviewer-limit":
        out["injected"] = {"inject": inject, "effect": sh.inject_no_reviewer_limit()}
    return {"shadow": out, "report_file": str(Path(workdir) / "shadow-report.md"), "log_file": str(Path(workdir) / "shadow-log.csv")}


def ch30(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 30: the steward review queue. Acceptance by position (200 steward-days of 120 items), the test of Chapter 29's 0.45 assumption,
    exposure ordering, the replay of the twelve shadow weeks at 60 a steward a day, the fatigue monitor, the decision record, Copperfield's
    ten a day, three failure injections. Deterministic; Worked scenario (haldenkit.review_queue). Writes queue-report.md and queue-log.csv."""
    from . import review_queue as rq
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "queue-report.md").write_text(rq.report_markdown())
    (Path(workdir) / "queue-log.csv").write_text(rq.log_csv())
    out = rq.run_chapter()
    inj = {"queue-sorted-by-age": rq.inject_queue_sorted_by_age, "record-without-evidence": rq.inject_record_without_evidence,
           "limit-raised-at-quarter-end": rq.inject_limit_raised_at_quarter_end}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"queue": out, "report_file": str(Path(workdir) / "queue-report.md"), "log_file": str(Path(workdir) / "queue-log.csv")}


def ch31(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 31: the semantic layer for twenty concepts. Resolution timeline, the interface and its refusals, the thesaurus test,
    the leak, board-pack coverage, the definition-change record, Copperfield, three failure injections. Deterministic; Worked scenario
    (haldenkit.semantic_layer). Writes semantic-report.md and semantic-log.csv."""
    from . import semantic_layer as sl
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "semantic-report.md").write_text(sl.report_markdown())
    (Path(workdir) / "semantic-log.csv").write_text(sl.log_csv())
    out = sl.run_chapter()
    inj = {"direct-queries-open": sl.inject_direct_queries_open, "thesaurus-as-definition": sl.inject_thesaurus_as_definition,
           "fail-open-on-missing": sl.inject_fail_open_on_missing}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"layer": out, "report_file": str(Path(workdir) / "semantic-report.md"), "log_file": str(Path(workdir) / "semantic-log.csv")}


def ch32(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 32: entitlement by schema, classification and purpose. Permission matrix, cross-role leakage test (four arms), small-cell
    rule and differencing, service identity, routes, the two decisions in order, Copperfield, three failure injections. Deterministic;
    Worked scenario (haldenkit.entitlement). Writes entitlement-report.md and entitlement-log.csv."""
    from . import entitlement as en
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "entitlement-report.md").write_text(en.report_markdown())
    (Path(workdir) / "entitlement-log.csv").write_text(en.log_csv())
    out = en.run_chapter()
    inj = {"service-identity-reads-all": en.inject_service_identity_reads_all, "threshold-only": en.inject_threshold_only,
           "unclassified-default-open": en.inject_unclassified_default_open}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"entitlement": out, "report_file": str(Path(workdir) / "entitlement-report.md"), "log_file": str(Path(workdir) / "entitlement-log.csv")}


def ch33(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 33: governed retrieval and context. Ten thousand evidence items in eight authority tiers, 900 questions through three
    arms (naive top-k, filtered after retrieval, the context contract), the poisoned-document test (60 plants, four defences), the
    index's access list against revocations, Copperfield, three failure injections. Deterministic; Worked scenario
    (haldenkit.context). Writes context-report.md and context-log.csv."""
    from . import context as cx
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "context-report.md").write_text(cx.report_markdown())
    (Path(workdir) / "context-log.csv").write_text(cx.log_csv())
    out = cx.run_chapter()
    inj = {"filter-after-retrieval": cx.inject_filter_after_retrieval, "authority-from-text": cx.inject_authority_from_text,
           "no-version-check": cx.inject_no_version_check}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"context": out, "report_file": str(Path(workdir) / "context-report.md"), "log_file": str(Path(workdir) / "context-log.csv")}


def ch34(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 34: copilots on governed data. A seeded warehouse built twice (a two-database test suite), 300 questions an owner would
    recognise, three designs (direct text-to-SQL, the same generator with governed context, a semantic request through the layer),
    execution against an independent oracle, the blocked-question matrix, exact match against execution, hostile questions,
    Copperfield, three failure injections. Deterministic; Worked scenario (haldenkit.nl2sql_eval). Writes nl2sql-report.md and
    nl2sql-log.csv."""
    from . import nl2sql_eval as nq
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "nl2sql-report.md").write_text(nq.report_markdown())
    (Path(workdir) / "nl2sql-log.csv").write_text(nq.log_csv())
    out = nq.run_chapter()
    inj = {"fallback-to-direct": nq.inject_fallback_to_direct, "no-preaggregation": nq.inject_no_preaggregation, "one-database": nq.inject_one_database}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"nl2sql": out, "report_file": str(Path(workdir) / "nl2sql-report.md"), "log_file": str(Path(workdir) / "nl2sql-log.csv")}


def ch35(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 35: autopsy of the override that slipped into the layer. Two values of on-time delivery from one layer, the semantic
    diff, the single-definition test, the exception register, the window of served answers, Copperfield, three failure injections.
    Deterministic; Worked scenario (haldenkit.autopsy_layer). Writes autopsy-report.md and autopsy-log.csv."""
    from . import autopsy_layer as al
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "autopsy-report.md").write_text(al.report_markdown())
    (Path(workdir) / "autopsy-log.csv").write_text(al.log_csv())
    out = al.run_chapter()
    inj = {"classify-by-record": al.inject_classify_by_record, "bypass-for-sync": al.inject_bypass_for_sync,
           "exception-without-expiry": al.inject_exception_without_expiry}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"autopsy": out, "report_file": str(Path(workdir) / "autopsy-report.md"), "log_file": str(Path(workdir) / "autopsy-log.csv")}


def ch36(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 36: a quality agent with stewards in the loop. Profile, rules confirmed by the owner and steward, detection,
    proposals as typed actions with evidence, approval per record, write-back through the ERP's change interface as the
    approver, outcome check, Copperfield, three failure injections. Deterministic; Worked scenario (haldenkit.quality_agent).
    Writes quality-agent-report.md and quality-agent-log.csv."""
    from . import quality_agent as qa
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "quality-agent-report.md").write_text(qa.report_markdown())
    (Path(workdir) / "quality-agent-log.csv").write_text(qa.log_csv())
    out = qa.run_chapter()
    inj = {"bulk-approve": qa.inject_bulk_approve, "service-credential-signs": qa.inject_service_credential_signs,
           "rules-unreviewed": qa.inject_rules_unreviewed}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"quality_agent": out, "report_file": str(Path(workdir) / "quality-agent-report.md"), "log_file": str(Path(workdir) / "quality-agent-log.csv")}


def ch37(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 37: supplier master data across forty ERP instances. The unowned golden table, the stand-in matcher's precision
    and recall at thresholds, the cost of false merges against missed matches, the disagreement evaluation set, survivorship
    rules with an owner per attribute, the cross-reference, per-pair review, Copperfield, three failure injections.
    Deterministic; Worked scenario (haldenkit.entity). Writes entity-report.md and entity-log.csv."""
    from . import entity as en
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "entity-report.md").write_text(en.report_markdown())
    (Path(workdir) / "entity-log.csv").write_text(en.log_csv())
    out = en.run_chapter()
    inj = {"bulk-merge": en.inject_bulk_merge, "bank-by-recency": en.inject_bank_by_recency, "overwrite-local": en.inject_overwrite_local}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"entity": out, "report_file": str(Path(workdir) / "entity-report.md"), "log_file": str(Path(workdir) / "entity-log.csv")}


def ch38(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 38: autopsy of 340 supplier links approved in six minutes from a list view. Reconstruction from the action log,
    the misrouted payments, reversal through the write-back trail, the markings drill on derived data, a second approver
    above a value threshold, the pace rule, Copperfield, three failure injections. Deterministic; Worked scenario
    (haldenkit.autopsy_merge). Writes autopsy-merge-report.md and autopsy-merge-log.csv."""
    from . import autopsy_merge as am
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "autopsy-merge-report.md").write_text(am.report_markdown())
    (Path(workdir) / "autopsy-merge-log.csv").write_text(am.log_csv())
    out = am.run_chapter()
    inj = {"page-approve": am.inject_page_approve, "vendor-merge-side-effect": am.inject_vendor_merge_side_effect,
           "survivor-markings": am.inject_survivor_markings}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"autopsy_merge": out, "report_file": str(Path(workdir) / "autopsy-merge-report.md"), "log_file": str(Path(workdir) / "autopsy-merge-log.csv")}


def ch39(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 39: the agent data contract. The census of thirteen clients (owner, identity, tools, memory, instructions,
    Rule of Two), a replay of 28 days of agent reads under the read rules in order (definition, authority, quality status,
    freshness, entitlement, lineage), the incident reads of Chapter 38's keys, a poisoned tool description, a poisoned
    memory entry, the twelve conformance tests before and at the gate, Copperfield, three failure injections.
    Deterministic; Worked scenario (haldenkit.agent_contract). Writes agent-contract-report.md and agent-contract-log.csv."""
    from . import agent_contract as ac
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "agent-contract-report.md").write_text(ac.report_markdown())
    (Path(workdir) / "agent-contract-log.csv").write_text(ac.log_csv())
    out = ac.run_chapter()
    inj = {"description-unpinned": ac.inject_description_unpinned, "memory-without-provenance": ac.inject_memory_without_provenance,
           "freshness-without-definition": ac.inject_freshness_without_definition}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"agent_contract": out, "report_file": str(Path(workdir) / "agent-contract-report.md"), "log_file": str(Path(workdir) / "agent-contract-log.csv")}


def ch40(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 40: document sets and the readiness record they need before retrieval. The site census (broad grants,
    ownerless, inactive, sensitive, unlabelled), a replay of 14 days of the office assistant's file references, the
    temporary hide-from-assistant control and the owners' access review, the drawings index (U5), generated documents and
    their lineage labels, sessions that combine inbound content, sensitive files and an outbound channel, the readiness
    states before and at the gate, Copperfield, three failure injections.
    Deterministic; Worked scenario (haldenkit.documents). Writes documents-report.md and documents-log.csv."""
    from . import documents as dc
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "documents-report.md").write_text(dc.report_markdown())
    (Path(workdir) / "documents-log.csv").write_text(dc.log_csv())
    out = dc.run_chapter()
    inj = {"hide-as-permission": dc.inject_hide_as_permission, "label-from-text": dc.inject_label_from_text,
           "generated-as-evidence": dc.inject_generated_as_evidence}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"documents": out, "report_file": str(Path(workdir) / "documents-report.md"), "log_file": str(Path(workdir) / "documents-log.csv")}


def ch41(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 41: retention, deletion and evidence. The annual HR-10 disposal batch, the retention lineage map of every
    store a personnel record reached (copies, a test environment, a vector index, generated summaries, agent memory,
    assistant transcripts, MCP server logs, gateway logs, backups), the legal hold resolved into objects, the vector-index
    probe, the disposal run, purge times, the backup restore drill, the deletion state machine, Copperfield, three
    failure injections. Deterministic; Worked scenario (haldenkit.retention). Writes retention-report.md and
    retention-log.csv."""
    from . import retention as rt
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "retention-report.md").write_text(rt.report_markdown())
    (Path(workdir) / "retention-log.csv").write_text(rt.log_csv())
    out = rt.run_chapter()
    inj = {"delete-ignores-hold": rt.inject_delete_ignores_hold, "embedding-as-anonymous": rt.inject_embedding_as_anonymous,
           "restore-without-ledger": rt.inject_restore_without_ledger}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"retention": out, "report_file": str(Path(workdir) / "retention-report.md"), "log_file": str(Path(workdir) / "retention-log.csv")}


def ch42(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 42: regulation for governed data and AI. The regimes on Halden's map with their applicability, the
    obligations read from each text, the evidence artefacts earlier chapters produce, the obligation-to-evidence map,
    the gaps with owners, the evidence drill, the dates read from the consolidated texts, Copperfield and three failure
    injections. Deterministic; Worked scenario (haldenkit.obligations). Writes obligations-report.md and
    obligations-log.csv."""
    from . import obligations as ob
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "obligations-report.md").write_text(ob.report_markdown())
    (Path(workdir) / "obligations-log.csv").write_text(ob.log_csv())
    out = ob.run_chapter()
    inj = {"evidence-by-assertion": ob.inject_evidence_by_assertion, "pre-omnibus-dates": ob.inject_pre_omnibus_dates,
           "headquarters-only": ob.inject_headquarters_only}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"obligations": out, "report_file": str(Path(workdir) / "obligations-report.md"), "log_file": str(Path(workdir) / "obligations-log.csv")}


def ch43(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 43: responsible AI in data governance. The responsible-AI test set with owners, the planted-change test
    of the definition sign queue (two rounds), the fairness test of the staffing assistant under a governed
    special-category exception, the explanation, privacy and security checks over the texts agents read, the origin
    of the drafter's example pool, the cross-check against Singapore's four areas, Copperfield and three failure
    injections. Deterministic; Worked scenario (haldenkit.rai_tests). Writes rai-report.md and rai-log.csv."""
    from . import rai_tests as rt43
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "rai-report.md").write_text(rt43.report_markdown())
    (Path(workdir) / "rai-log.csv").write_text(rt43.log_csv())
    out = rt43.run_chapter()
    inj = {"approval-rate-as-oversight": rt43.inject_approval_rate_as_oversight,
           "synthetic-population": rt43.inject_synthetic_population, "summary-first": rt43.inject_summary_first}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"rai_tests": out, "report_file": str(Path(workdir) / "rai-report.md"), "log_file": str(Path(workdir) / "rai-log.csv")}


def ch44(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 44: what not to automate. The Never-List HAL-NL-001 (twelve entries with owners), the census of every
    path to a Never-List action, the path suite (three tests a path) against twelve releases, the fail-closed drill,
    the three options for Carl Henriksen's request with the refusal memo, the monthly standing line, Copperfield and
    three failure injections. Deterministic; Worked scenario (haldenkit.never_list). Writes never-list-report.md and
    never-list-log.csv."""
    from . import never_list as nl44
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "never-list-report.md").write_text(nl44.report_markdown())
    (Path(workdir) / "never-list-log.csv").write_text(nl44.log_csv())
    out = nl44.run_chapter()
    inj = {"tests-by-agent": nl44.inject_tests_by_agent, "fail-open-on-timeout": nl44.inject_fail_open_on_timeout,
           "remove-on-request": nl44.inject_remove_on_request}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"never_list": out, "report_file": str(Path(workdir) / "never-list-report.md"), "log_file": str(Path(workdir) / "never-list-log.csv")}


def ch45(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 45: the architecture of the governance plane. One model (23 components, 53 edges), the census of the 31
    diagrams before it, the five views generated from it (high-level design, deployment, sequences, lineage, recovery
    and state transitions), the consistency check, the low-level design (identifiers, event schemas, permissions,
    idempotency, retries, receipts, reconciliation), capacity and cost arithmetic, Copperfield, gate 30 and three
    failure injections. Deterministic; Worked scenario (haldenkit.plane_schemas). Writes plane-report.md and
    plane-log.csv."""
    from . import plane_schemas as ps45
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "plane-report.md").write_text(ps45.report_markdown())
    (Path(workdir) / "plane-log.csv").write_text(ps45.log_csv())
    out = ps45.run_chapter()
    inj = {"view-drift": ps45.inject_view_drift, "retry-without-idempotency": ps45.inject_retry_without_idempotency,
           "breaking-event-change": ps45.inject_breaking_event_change}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"plane": out, "report_file": str(Path(workdir) / "plane-report.md"), "log_file": str(Path(workdir) / "plane-log.csv")}


def ch46(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 46: surface and brain. The census of the BI platform's direct line to the warehouse, the committee pack's
    exhibits, the catalogue's ask feature against the sign gate, the surface-and-brain rule, the identity plane (sponsor,
    owner, end date, review, token type for every non-human identity), enterprise-managed authorization, per-tool policy on
    the Mcp-Method and Mcp-Name headers, purpose justification and Never-List rules at the action layer, the kill switch per
    tool and its drill, the BI cut-over, gate 31, Copperfield and three failure injections. Deterministic; Worked scenario
    (haldenkit.surface_brain). Writes surface-brain-report.md and surface-brain-log.csv."""
    from . import surface_brain as sb46
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "surface-brain-report.md").write_text(sb46.report_markdown())
    (Path(workdir) / "surface-brain-log.csv").write_text(sb46.log_csv())
    out = sb46.run_chapter()
    inj = {"header-trust-old-version": sb46.inject_header_trust_old_version, "sponsor-leaves": sb46.inject_sponsor_leaves,
           "server-wide-kill": sb46.inject_server_wide_kill}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"surface_brain": out, "report_file": str(Path(workdir) / "surface-brain-report.md"), "log_file": str(Path(workdir) / "surface-brain-log.csv")}


def ch47(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 47: integration without capture. The BI copilot's answer log against the layer, a keyed question set for the
    copilot's current model, its update and Halden's own assistant, the ERP copilot in a copy, a description bake-off
    between the catalogue vendor's agent and Halden's harvester, the artefact census and the artefact clause, the
    vendor-update evaluation (VU1 to VU8) on three updates, the catalogue release's tool-list change and per-tool policy,
    gate 32, Copperfield and three failure injections. Deterministic; Worked scenario (haldenkit.vendor_eval). Writes
    vendor-eval-report.md and vendor-eval-log.csv."""
    from . import vendor_eval as ve47
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "vendor-eval-report.md").write_text(ve47.report_markdown())
    (Path(workdir) / "vendor-eval-log.csv").write_text(ve47.log_csv())
    out = ve47.run_chapter()
    inj = {"pointer-not-error": ve47.inject_pointer_not_error, "token-passthrough": ve47.inject_token_passthrough,
           "silent-model-swap": ve47.inject_silent_model_swap}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"vendor_eval": out, "report_file": str(Path(workdir) / "vendor-eval-report.md"), "log_file": str(Path(workdir) / "vendor-eval-log.csv")}


def ch48(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 48: sprints with vendors and IT. HAL-DOD-001's three definitions (Ready R1 to R6, Done D1 to D9, Accepted A1
    to A4), Latticework's sprint 19 checked story by story against its own definition of done and Halden's, the story accepted
    as Done with no never-list test (fall 6), the skill file tested against its previous version, the Ready check for the BI
    vendor's first sprint, three acceptance records, the gap between Accepted and the Production gate, gates 33 to 35,
    Copperfield and three failure injections. Deterministic; Worked scenario (haldenkit.acceptance). Writes
    acceptance-report.md and acceptance-log.csv."""
    from . import acceptance as ac48
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "acceptance-report.md").write_text(ac48.report_markdown())
    (Path(workdir) / "acceptance-log.csv").write_text(ac48.log_csv())
    out = ac48.run_chapter()
    inj = {"done-without-never-list-test": ac48.inject_done_without_never_list_test, "demo-as-acceptance": ac48.inject_demo_as_acceptance,
           "skill-bump-without-baseline": ac48.inject_skill_bump_without_baseline}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"acceptance": out, "report_file": str(Path(workdir) / "acceptance-report.md"), "log_file": str(Path(workdir) / "acceptance-log.csv")}


def ch49(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 49: after the vendor leaves. The Hand-Over Board of fourteen items replayed on days 0, 30, 60 and 90, the five
    proofs, the rule that chooses a managed service or ownership, the duties and assets found by reading the vendor's schedules
    and tickets, the ticket history and the six incident classes, the on-call arithmetic, the runbook and its cold reads,
    INC-0007, the refresh calendar, the eight hand-over clauses, gate 36, Copperfield and three failure injections.
    Deterministic; Worked scenario (haldenkit.handover). Writes handover-report.md and handover-log.csv."""
    from . import handover as ho49
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "handover-report.md").write_text(ho49.report_markdown())
    (Path(workdir) / "handover-log.csv").write_text(ho49.log_csv())
    out = ho49.run_chapter()
    inj = {"feature-code-in-vendor-repository": ho49.inject_feature_code_in_vendor_repository, "duty-not-in-runbook": ho49.inject_duty_not_in_runbook,
           "one-name-three-items": ho49.inject_one_name_three_items}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"handover": out, "report_file": str(Path(workdir) / "handover-report.md"), "log_file": str(Path(workdir) / "handover-log.csv")}


def ch50(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 50: build, buy and the cost of running it. The run-cost ledger of HAL-COST-001, January 2032 replayed with the
    account cap and with workflow caps, the model forecast and the cost per successful outcome, the cost per governed product by
    named drivers (and spread evenly, for comparison), the worth-it test, prevention against detection on the board inventory
    figure, the comparison with Latticework, the bake-off of four ways to monitor 212 tables, gate 37, Copperfield and three
    failure injections. Deterministic; Worked scenario (haldenkit.costing). Writes cost-report.md and cost-log.csv."""
    from . import costing as co50
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "cost-report.md").write_text(co50.report_markdown())
    (Path(workdir) / "cost-log.csv").write_text(co50.log_csv())
    out = co50.run_chapter()
    inj = {"analogue-in-headline": co50.inject_analogue_in_headline, "bakeoff-on-vendor-data": co50.inject_bakeoff_on_vendor_data,
           "account-cap-only": co50.inject_account_cap_only}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"costing": out, "report_file": str(Path(workdir) / "cost-report.md"), "log_file": str(Path(workdir) / "cost-log.csv")}


def ch51(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 51: Copperfield Dairy's one ERP, the method at a smaller scale. The method register (28 methods kept the same, made
    smaller or left out), Copperfield's fourteen signed pages, Halden's five gate packs read item by item at Copperfield's scale,
    the readiness register for arc 1 and arc 4, the golden set of fifty, twelve months of cost and benefit, the comparison with
    Halden, where the small site did better and where it should not try, the runner-and-decider check, CF-STD-001 and three
    failure injections. Deterministic; Worked scenario (haldenkit.copperfield). Writes copperfield-report.md and copperfield-log.csv."""
    from . import copperfield as cf51
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "copperfield-report.md").write_text(cf51.report_markdown())
    (Path(workdir) / "copperfield-log.csv").write_text(cf51.log_csv())
    out = cf51.run_chapter()
    inj = {"no-entitlement-source": cf51.inject_no_entitlement_source, "one-person-runs-and-decides": cf51.inject_one_person_runs_and_decides,
           "golden-set-of-twenty": cf51.inject_golden_set_of_twenty}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"copperfield": out, "report_file": str(Path(workdir) / "copperfield-report.md"), "log_file": str(Path(workdir) / "copperfield-log.csv")}


def ch52(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 52: sector adaptations. The eight decisions the method never drops (K1 to K8), eleven sector case cards, the
    jurisdiction and evidence matrix of twelve texts, the drill of 28 questions marked against the book's artefacts, the lender's
    six questions for borrowers, the hospital card's week of requests, the telecom card's record clocks, the bank card copied onto
    Copperfield and three failure injections. Deterministic; Worked scenario (haldenkit.sector_cards). Writes sector-report.md
    and sector-log.csv."""
    from . import sector_cards as sc52
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "sector-report.md").write_text(sc52.report_markdown())
    (Path(workdir) / "sector-log.csv").write_text(sc52.log_csv())
    out = sc52.run_chapter()
    inj = {"bank-rulebook-copied": sc52.inject_bank_rulebook_copied, "role-equals-job-title": sc52.inject_role_equals_job_title,
           "one-retention-clock": sc52.inject_one_retention_clock}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"sector_cards": out, "report_file": str(Path(workdir) / "sector-report.md"), "log_file": str(Path(workdir) / "sector-log.csv")}


def ch53(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 53: the workforce after the tools. The census of 30 duties and the eight roles mapped to owner, steward and
    custodian, the sponsor and tool-owner loads read from Chapter 46, the skills map, the current career language read on
    11 December 2026, the disputed-metric case and the hiring panel's rubric, Copperfield's second reader and three failure
    injections. Deterministic; Worked scenario (haldenkit.skills_map). Writes skills-report.md and skills-log.csv."""
    from . import skills_map as sm53
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "skills-report.md").write_text(sm53.report_markdown())
    (Path(workdir) / "skills-log.csv").write_text(sm53.log_csv())
    out = sm53.run_chapter()
    inj = {"title-assigns-duty": sm53.inject_title_assigns_duty, "key-person-leaves": sm53.inject_key_person_leaves,
           "keywords-instead-of-case": sm53.inject_keywords_instead_of_case}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"skills_map": out, "report_file": str(Path(workdir) / "skills-report.md"), "log_file": str(Path(workdir) / "skills-log.csv")}


def ch54(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 54: change without theatre. A year of Halden's logs (52 weeks of 2032, seven teams, 288 people enabled) read
    for adoption: tried, weekly and regular users, calls and override rate by team and quarter, the four announcements against
    the four changes, the old sentiment line, the resistance log classified by cause (with three practitioner
    objections as adoption cases), tutorials, the steward queue and skill files, Copperfield's second reader in use, and three
    failure injections. Deterministic; Worked scenario (haldenkit.adoption). Writes adoption-report.md and adoption-log.csv."""
    from . import adoption as ad54
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "adoption-report.md").write_text(ad54.report_markdown())
    (Path(workdir) / "adoption-log.csv").write_text(ad54.log_csv(script=(inject == "script-user")))
    out = ad54.run_chapter()
    inj = {"script-user": ad54.inject_script_user, "tried-as-adopted": ad54.inject_tried_as_adopted,
           "resistance-as-training": ad54.inject_resistance_as_training}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"adoption": out, "report_file": str(Path(workdir) / "adoption-report.md"), "log_file": str(Path(workdir) / "adoption-log.csv")}


def ch55(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 55: one figure, its lineage and its owner. The assurance pack for INV-FIN-Q at Thu 31 Mar 2033: the frozen snapshot
    (26 plants), the 2033 pipeline run in SQLite and parsed for lineage, definition and owner, freshness, twelve quality checks,
    six limitations, the agent identities and tools on the figure's path, adversarial test families mapped to the OWASP Top 10 for
    Agentic Applications, the third person's reproduction, Copperfield's one page for its bank, and three failure injections.
    Deterministic; Worked scenario (haldenkit.assurance_pack). Writes assurance-pack-report.md and assurance-pack-log.csv."""
    from . import assurance_pack as ap55
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "assurance-pack-report.md").write_text(ap55.report_markdown())
    (Path(workdir) / "assurance-pack-log.csv").write_text(ap55.log_csv(inject))
    out = ap55.run_chapter()
    inj = {"pasted-figure": ap55.inject_pasted_figure, "stale-lineage": ap55.inject_stale_lineage, "mapping-by-name": ap55.inject_mapping_by_name}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"assurance_pack": out, "report_file": str(Path(workdir) / "assurance-pack-report.md"), "log_file": str(Path(workdir) / "assurance-pack-log.csv")}


def ch56(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 56: the board pack. The number register behind the Data Office paper of the May 2033 board meeting: thirty numbers on six
    pages, each with a claim status, gate status, named owner and baseline; the February paper's 83 numbers audited; the builder's refusals;
    the schedule for the eleven packs still to build; a third person's reading; and three failure injections.
    Deterministic; Worked scenario (haldenkit.board_pack). Writes board-pack-report.md and board-pack-register.csv."""
    from . import board_pack as bp56
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "board-pack-report.md").write_text(bp56.report_markdown())
    (Path(workdir) / "board-pack-register.csv").write_text(bp56.register_csv(inject))
    out = bp56.run_chapter()
    inj = {"derived-inherits-best": bp56.inject_derived_best, "moved-baseline": bp56.inject_moved_baseline, "blank-gate-is-green": bp56.inject_blank_is_green}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"board_pack": out, "report_file": str(Path(workdir) / "board-pack-report.md"), "log_file": str(Path(workdir) / "board-pack-register.csv")}


def ch57(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 57: the twelve-month roadmap. The gate register projected forward from Mon 23 May 2033 to the board of Thu 18 May 2034:
    twenty-four items with named owners, dates, builder-days and dependencies, the first thirty days in detail, five planned gate
    entries with what stops if each fails, monthly load against capacity, and three failure injections.
    Deterministic; Worked scenario (haldenkit.roadmap). Writes roadmap-report.md and roadmap.csv."""
    from . import roadmap as rm57
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "roadmap-report.md").write_text(rm57.report_markdown())
    (Path(workdir) / "roadmap.csv").write_text(rm57.roadmap_csv(inject))
    out = rm57.run_chapter()
    inj = {"dependency-after": rm57.inject_dependency_after, "no-stop-rule": rm57.inject_no_stop_rule, "capacity-blind": rm57.inject_capacity_blind}
    if inject in inj:
        out["injected"] = {"inject": inject, "effect": inj[inject]()}
    return {"roadmap": out, "report_file": str(Path(workdir) / "roadmap-report.md"), "log_file": str(Path(workdir) / "roadmap.csv")}


def ch58(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 58 (draft kit): the outcome ledger beside the roadmap. Each of the 24 roadmap items with its delivered date or
    OPEN, slip in working days and quarter; gates run against planned; three failure injections. Deterministic; Worked scenario
    (haldenkit.outcome_ledger). Writes outcome-ledger-report.md and outcome-ledger.csv."""
    from . import outcome_ledger as ol58
    Path(workdir).mkdir(parents=True, exist_ok=True)
    (Path(workdir) / "outcome-ledger-report.md").write_text(ol58.report_markdown())
    (Path(workdir) / "outcome-ledger.csv").write_text(ol58.ledger_csv())
    return ol58.run_chapter(inject)


def ch59(workdir: Path, inject: str | None = None) -> dict:
    """Chapter 59: From both sides of the table — conversation scripts and defence index
    (haldenkit.interview_index). Writes ch59_defence_index.csv and ch59_defence_report.md."""
    from . import interview_index as ii59
    return ii59.run(workdir, inject)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="halden-kit")
    p.add_argument("chapter", choices=["ch01", "ch02", "ch03", "ch04", "ch05", "ch06", "ch07", "ch08", "ch09", "ch10", "ch11", "ch12", "ch13", "ch14", "ch15", "ch16", "ch17", "ch18", "ch19", "ch20", "ch21", "ch22", "ch23", "ch24", "ch25", "ch26", "ch27", "ch28", "ch29", "ch30", "ch31", "ch32", "ch33", "ch34", "ch35", "ch36", "ch37", "ch38", "ch39", "ch40", "ch41", "ch42", "ch43", "ch44", "ch45", "ch46", "ch47", "ch48", "ch49", "ch50", "ch51", "ch52", "ch53", "ch54", "ch55", "ch56", "ch57", "ch58", "ch59"])
    p.add_argument("--workdir", default="data", type=Path)
    p.add_argument("--inject-consignment", metavar="PLANT", default=None,
                   help="Chapter 1 failure injection: mark PLANT's consignment by storage location CNSG")
    p.add_argument("--inject-owner-contradiction", action="store_true",
                   help="Chapter 8 failure injection: two notes disagree on who owns fct_ship_line")
    p.add_argument("--inject", choices=["team-decider", "paused-clock", "recrawl", "expired-licence", "vendor-bump",
                                        "ossie-migration", "team-owner", "quarter-end", "manager-observer",
                                        "single-dialect", "no-schema", "guess-dynamic",
                                        "short-window", "count-inferred", "trust-declared",
                                        "formula-only", "rank-by-usage", "resolve-by-majority",
                                        "bare-name", "grain-fanout", "calendar-in-code",
                                        "renamed-id", "model-says-clear", "fail-open",
                                        "table-clock", "average-score", "field-only",
                                        "one-tolerance", "unlabelled", "team-sets",
                                        "gate-on-anomaly", "learn-from-dirty", "one-number",
                                        "no-before-image", "humans-only-notice", "no-ordering",
                                        "rename-in-place", "schema-only", "no-overlap",
                                        "table-max", "load-time-as-event-time", "caveat-only",
                                        "expired-standard", "mean-score", "no-reconstructor",
                                        "restate-name", "publish-on-similarity", "name-match-edge", "count-the-stand-in", "retrieval-as-rule", "blunt-switch",
                                        "trust-the-score", "one-curve-for-all-classes", "fail-open-on-missing",
                                        "average-score-gate", "grader-grades-itself", "golden-set-from-the-prompt-examples", "criteria-after-week-six", "count-with-no-baseline", "no-reviewer-limit", "queue-sorted-by-age", "record-without-evidence", "limit-raised-at-quarter-end", "direct-queries-open", "thesaurus-as-definition", "fail-open-on-missing", "service-identity-reads-all", "threshold-only", "unclassified-default-open", "filter-after-retrieval", "authority-from-text", "no-version-check", "fallback-to-direct", "no-preaggregation", "one-database", "classify-by-record", "bypass-for-sync", "exception-without-expiry", "bulk-approve", "service-credential-signs", "rules-unreviewed", "bulk-merge", "bank-by-recency", "overwrite-local", "page-approve", "vendor-merge-side-effect", "survivor-markings", "description-unpinned", "memory-without-provenance", "freshness-without-definition", "hide-as-permission", "label-from-text", "generated-as-evidence", "delete-ignores-hold", "embedding-as-anonymous", "restore-without-ledger", "evidence-by-assertion", "pre-omnibus-dates", "headquarters-only", "approval-rate-as-oversight", "synthetic-population", "summary-first", "tests-by-agent", "fail-open-on-timeout", "remove-on-request", "view-drift", "retry-without-idempotency", "breaking-event-change", "header-trust-old-version", "sponsor-leaves", "server-wide-kill", "pointer-not-error", "token-passthrough", "silent-model-swap", "done-without-never-list-test", "demo-as-acceptance", "skill-bump-without-baseline", "feature-code-in-vendor-repository", "duty-not-in-runbook", "one-name-three-items", "analogue-in-headline", "bakeoff-on-vendor-data", "account-cap-only", "no-entitlement-source", "one-person-runs-and-decides", "golden-set-of-twenty", "bank-rulebook-copied", "role-equals-job-title", "one-retention-clock", "title-assigns-duty", "key-person-leaves", "keywords-instead-of-case", "script-user", "tried-as-adopted", "resistance-as-training", "pasted-figure", "stale-lineage", "mapping-by-name", "derived-inherits-best", "moved-baseline", "blank-gate-is-green", "dependency-after", "no-stop-rule", "capacity-blind", "silent-drop", "hindsight-replan", "benefit-before-delivery", "unbacked-claim", "one-sided-script", "missing-probe"], default=None,
                   help="Chapter 9 (team-decider, paused-clock), Chapter 10 (recrawl, expired-licence) or Chapter 11 "
                        "(vendor-bump, ossie-migration, team-owner) or Chapter 12 (quarter-end, manager-observer) or Chapter 13 (single-dialect, no-schema, guess-dynamic) or Chapter 14 (short-window, count-inferred, trust-declared) or Chapter 15 (formula-only, rank-by-usage, resolve-by-majority) or Chapter 16 (bare-name, grain-fanout, calendar-in-code) or Chapter 17 (renamed-id, model-says-clear, fail-open) or Chapter 18 (table-clock, average-score, field-only) or Chapter 19 (one-tolerance, unlabelled, team-sets) or Chapter 20 (gate-on-anomaly, learn-from-dirty, one-number) or Chapter 21 (no-before-image, humans-only-notice, no-ordering) or Chapter 22 (rename-in-place, schema-only, no-overlap) or Chapter 23 (table-max, load-time-as-event-time, caveat-only) or Chapter 24 (expired-standard, mean-score, no-reconstructor) or Chapter 25 (restate-name, publish-on-similarity, name-match-edge) or Chapter 26 (count-the-stand-in, retrieval-as-rule, blunt-switch) or Chapter 27 (trust-the-score, one-curve-for-all-classes, fail-open-on-missing) or Chapter 28 (average-score-gate, grader-grades-itself, golden-set-from-the-prompt-examples) or Chapter 29 (criteria-after-week-six, count-with-no-baseline, no-reviewer-limit) or Chapter 30 (queue-sorted-by-age, record-without-evidence, limit-raised-at-quarter-end) "
                        "failure injection")
    a = p.parse_args(argv)
    if a.chapter == "ch31":
        print(json.dumps(ch31(a.workdir, a.inject), indent=2, default=str))
    if a.chapter == "ch32":
        print(json.dumps(ch32(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch33":
        print(json.dumps(ch33(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch34":
        print(json.dumps(ch34(a.workdir, a.inject), indent=2, default=str))
    if a.chapter == "ch35":
        print(json.dumps(ch35(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch36":
        print(json.dumps(ch36(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch37":
        print(json.dumps(ch37(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch47":
        print(json.dumps(ch47(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch50":
        print(json.dumps(ch50(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch51":
        print(json.dumps(ch51(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch52":
        print(json.dumps(ch52(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch53":
        print(json.dumps(ch53(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch54":
        print(json.dumps(ch54(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch56":
        print(json.dumps(ch56(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch59":
        print(json.dumps(ch59(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch58":
        print(json.dumps(ch58(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch57":
        print(json.dumps(ch57(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch55":
        print(json.dumps(ch55(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch49":
        print(json.dumps(ch49(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch48":
        print(json.dumps(ch48(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch46":
        print(json.dumps(ch46(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch45":
        print(json.dumps(ch45(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch44":
        print(json.dumps(ch44(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch43":
        print(json.dumps(ch43(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch42":
        print(json.dumps(ch42(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch41":
        print(json.dumps(ch41(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch40":
        print(json.dumps(ch40(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch39":
        print(json.dumps(ch39(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch38":
        print(json.dumps(ch38(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch30":
        print(json.dumps(ch30(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch29":
        print(json.dumps(ch29(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch28":
        print(json.dumps(ch28(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch27":
        print(json.dumps(ch27(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch26":
        print(json.dumps(ch26(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch25":
        print(json.dumps(ch25(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch24":
        print(json.dumps(ch24(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch23":
        print(json.dumps(ch23(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch22":
        print(json.dumps(ch22(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch21":
        print(json.dumps(ch21(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch20":
        print(json.dumps(ch20(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch18":
        print(json.dumps(ch18(a.workdir, a.inject), indent=2, default=str))
    if a.chapter == "ch19":
        print(json.dumps(ch19(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch17":
        print(json.dumps(ch17(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch16":
        print(json.dumps(ch16(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch15":
        print(json.dumps(ch15(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch14":
        print(json.dumps(ch14(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch13":
        print(json.dumps(ch13(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch12":
        print(json.dumps(ch12(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch11":
        print(json.dumps(ch11(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch10":
        print(json.dumps(ch10(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch09":
        print(json.dumps(ch09(a.workdir, a.inject), indent=2, default=str))
        return
    if a.chapter == "ch08":
        print(json.dumps(ch08(a.workdir, a.inject_owner_contradiction), indent=2, default=str))
        return
    if a.chapter == "ch07":
        print(json.dumps(ch07(a.workdir), indent=2, default=str))
        return
    if a.chapter == "ch06":
        print(json.dumps(ch06(a.workdir), indent=2, default=str))
        return
    if a.chapter == "ch05":
        print(json.dumps(ch05(a.workdir), indent=2, default=str))
        return
    if a.chapter == "ch04":
        print(json.dumps(ch04(a.workdir), indent=2, default=str))
        return
    if a.chapter == "ch03":
        print(json.dumps(ch03(a.workdir), indent=2, default=str))
        return
    if a.chapter == "ch02":
        print(json.dumps(ch02(a.workdir), indent=2, default=str))
        return
    print(json.dumps(ch01(a.workdir, a.inject_consignment), indent=2, default=str))


if __name__ == "__main__":
    main()

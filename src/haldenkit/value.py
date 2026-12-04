"""Chapter 3: an evidence-graded value map, and the agents that cannot start.

Everything here is deterministic. Amounts that come from the fixtures are computed from the
database; amounts labelled ``scenario`` are Worked-scenario assumptions with a named owner.
"""
from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median

from . import definitions as defs
from . import governance as g
from . import reconcile
from .lineage import LineageGraph

# ---------------------------------------------------------------------------
# 1. Evidence grades. The headline number may contain grades 1 and 2 only.
# ---------------------------------------------------------------------------
GRADES = {
    1: "Measured: computed from our own records by a query anyone can rerun",
    2: "Modelled: our own records plus a stated assumption with a named owner",
    3: "Analogue: another organisation's filed or published case; shows what can happen, not what we will gain",
    4: "Asserted: a survey average, a vendor or analyst claim, or a statement with no method we can inspect",
}
HEADLINE_GRADES = {1, 2}


@dataclass(frozen=True)
class ValueItem:
    item_id: str
    label: str
    category: str          # restatement, write-down, master data, decision, ai dependency, labour
    low_usd: float
    base_usd: float
    high_usd: float
    grade: int
    mechanism: str = ""    # one sentence: this data fault causes this cost through this step
    owner: str | None = None        # who owns the assumption or the measurement
    baseline: str = ""     # what is measured today, by whom
    overlap_key: str | None = None  # items sharing a key are the same money seen twice
    source: str = ""       # kit function, scenario note or reference id


def cfo_test(item: ValueItem) -> list[str]:
    """Reasons a finance leader would reject the item. An empty list means it may enter the headline."""
    why = []
    if not item.mechanism.strip():
        why.append("no mechanism sentence")
    if not item.owner:
        why.append("no named owner for the measurement or assumption")
    if not item.baseline.strip():
        why.append("no baseline")
    if item.grade not in HEADLINE_GRADES:
        why.append(f"grade {item.grade} cannot enter the headline")
    if not (item.low_usd <= item.base_usd <= item.high_usd):
        why.append("range is not ordered low <= base <= high")
    return why


def headline(items: list[ValueItem]) -> dict:
    """Sum accepted items, counting each overlap group once (the largest base wins). Never mix grades."""
    accepted = [i for i in items if not cfo_test(i)]
    kept: dict[str, ValueItem] = {}
    dropped_overlap = []
    for it in accepted:
        key = it.overlap_key or it.item_id
        if key in kept:
            loser = it if it.base_usd <= kept[key].base_usd else kept[key]
            if loser is it:
                dropped_overlap.append(it.item_id)
            else:
                dropped_overlap.append(kept[key].item_id)
                kept[key] = it
        else:
            kept[key] = it
    rows = list(kept.values())
    out = {
        "items_offered": len(items),
        "items_accepted": len(rows),
        "dropped_as_overlap": sorted(dropped_overlap),
        "rejected": {i.item_id: cfo_test(i) for i in items if cfo_test(i)},
        "low_usd": round(sum(i.low_usd for i in rows), 2),
        "base_usd": round(sum(i.base_usd for i in rows), 2),
        "high_usd": round(sum(i.high_usd for i in rows), 2),
    }
    offered = sum(i.base_usd for i in items)
    out["offered_base_usd"] = round(offered, 2)
    out["accepted_share_of_offered"] = round(out["base_usd"] / offered, 4) if offered else 0.0
    out["offered_by_grade_usd"] = {k: round(sum(i.base_usd for i in items if i.grade == k), 2) for k in sorted(GRADES)}
    return out


# ---------------------------------------------------------------------------
# 2. Errors by cause: the Chapter 1 bridge, classified
# ---------------------------------------------------------------------------
BRIDGE_CAUSES = {
    "reporting basis": "gross against net of the excess-and-obsolete reserve",
    "time basis": "a later snapshot than quarter end",
    "ownership convention": "vendor-owned stock marked by storage location, not by the special-stock flag",
    "manual adjustment": "goods in transit added by hand in the finance model",
}


def gap_by_cause(db: Path | str) -> dict:
    b = reconcile.bridge(db)
    parts = {"reporting basis": b.eo_reserve_usd, "time basis": b.timing_usd,
             "ownership convention": b.consigned_cnsg_usd, "manual adjustment": -b.in_transit_usd}
    gap = round(b.copilot_figure_usd - b.finance_figure_usd, 2)
    absolute = sum(abs(v) for v in parts.values())
    rows = [{"cause": k, "usd": round(v, 2), "meaning": BRIDGE_CAUSES[k],
             "share_of_absolute": round(abs(v) / absolute, 4)} for k, v in parts.items()]
    rows.sort(key=lambda r: -abs(r["usd"]))
    return {"gap_usd": gap, "unexplained_usd": b.unexplained_usd, "causes": rows,
            "errors_in_a_datum": 0,
            "note": "every dollar of the gap is a difference of definition, time or convention; none is a wrong number"}


def consignment_exposure(db: Path | str, snapshot: str) -> dict:
    """Vendor-owned stock in the snapshot, by plant: what a plan that reads all stock would overcount."""
    con = sqlite3.connect(db)
    try:
        rows = con.execute(
            "SELECT plant_id, COUNT(*), ROUND(SUM(qty*std_cost_usd),2) FROM wh_inv_snapshot_daily "
            "WHERE snapshot_date=? AND (stor_loc='CNSG' OR special_stock_ind='K') GROUP BY plant_id ORDER BY plant_id",
            (snapshot,)).fetchall()
    finally:
        con.close()
    return {"snapshot": snapshot, "plants": {p: {"rows": n, "usd": v} for p, n, v in rows},
            "total_usd": round(sum(v for _, _, v in rows), 2)}


# ---------------------------------------------------------------------------
# 3. Filed cases (levels F in references.md). Amounts as stated in the filings.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FiledCase:
    name: str
    year: int
    usd: float
    kind: str          # "record error" or "forecast or decision"
    what: str
    ref: str


FILED_CASES = (
    FiledCase("Quantum Fuel Systems", 2015, 836_000, "record error",
              "inventory overstated after clerical errors in physical counts and valuation", "R054"),
    FiledCase("DSS, Inc. (Premier Packaging)", 2022, 2_119_000, "record error",
              "inventory overstated converting quantities into the ERP's unit of measure", "R003"),
    FiledCase("Xos, Inc.", 2023, 2_800_000, "record error",
              "physical-count recording errors overstated inventory and understated cost of goods sold", "R053"),
    FiledCase("Cutera, Inc.", 2023, 5_000_000, "record error",
              "system-of-record inventory above the physical count at 30 June 2023 (preliminary)", "R052"),
    FiledCase("Unity Software", 2022, 110_000_000, "data fault among other causes",
              "2022 revenue headwind from two issues, one being bad data ingested from a customer", "R055"),
    FiledCase("Zillow Group", 2021, 304_000_000, "forecast or decision",
              "inventory write-down after buying homes above estimates of future selling prices", "R060"),
)


def case_summary() -> dict:
    inv = [c for c in FILED_CASES if c.ref in {"R054", "R003", "R053", "R052"}]
    amounts = [c.usd for c in inv]
    return {"inventory_record_errors": len(inv), "min_usd": min(amounts), "max_usd": max(amounts),
            "median_usd": median(amounts),
            "unity_to_largest_inventory_error": round(110_000_000 / max(amounts), 1),
            "zillow_to_largest_inventory_error": round(304_000_000 / max(amounts), 1)}


# ---------------------------------------------------------------------------
# 4. Sampling: the Friday Afternoon Measurement as a number with an interval
# ---------------------------------------------------------------------------
def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    """Point estimate and Wilson score interval for a proportion."""
    p = successes / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(p, 4), round(centre - half, 4), round(centre + half, 4)


# ---------------------------------------------------------------------------
# 5. The two value maps (Worked scenario inputs are explicit constants)
# ---------------------------------------------------------------------------
# Worked scenario inputs (Halden is fictional). Each has an owner.
SCENARIO = {
    "analysts_in_close": 6, "days_per_quarter_reconciling": 9, "quarters": 4, "loaded_day_usd": 640,
    "share_removable_low_base_high": (0.25, 0.5, 0.75),
    "carry_rate": 0.18,  # annual cost of holding stock, set by the CFO's treasury team
    "p_plan_counts_vendor_stock_low_base_high": (0.05, 0.15, 0.30),
    "supplier_records": 61_000, "duplicates_in_sample": 7, "sample_size": 100, "usd_per_duplicate_year": 85,
}


def first_map() -> list[ValueItem]:
    """Elena's first map, as shown to the CFO. Built from what the decks and surveys say."""
    return [
        ValueItem("F1", "Poor data quality costs organisations $12.9M a year on average (analyst survey)",
                  "decision", 12_900_000, 12_900_000, 12_900_000, 4, "", None, "", None, "R058"),
        ValueItem("F2", "Avoid a restatement like the DSS one ($2.119M)", "restatement",
                  2_119_000, 2_119_000, 2_119_000, 3, "", None, "", "restatement", "R003"),
        ValueItem("F3", "Agents on ERP data promised in the plan (sum of the five on the list)", "ai dependency",
                  11_500_000, 11_500_000, 11_500_000, 4, "", None, "", "agents", "scenario: Carl's list"),
        ValueItem("F4", "Vendor claim: 80% of lineage automated, so the team shrinks", "labour",
                  900_000, 900_000, 900_000, 4, "", None, "", None, "scenario: vendor deck"),
        ValueItem("F5", "Half of knowledge-worker time is lost to hidden data factories", "labour",
                  20_000_000, 20_000_000, 20_000_000, 4, "", None, "", "labour", "R057"),
        ValueItem("F6", "Reconciliation labour in the close (Walt's estimate, no log)", "labour",
                  100_000, 140_000, 180_000, 2, "analysts reconcile figures by hand at each close", "Walt Brubaker",
                  "", "labour", "scenario"),
    ]


def second_map(db: Path | str, snapshot: str = "2026-10-05") -> list[ValueItem]:
    s = SCENARIO
    base_days = s["analysts_in_close"] * s["days_per_quarter_reconciling"] * s["quarters"]
    labour_total = base_days * s["loaded_day_usd"]
    lo, ba, hi = (round(labour_total * x, 2) for x in s["share_removable_low_base_high"])
    exposure = consignment_exposure(db, snapshot)["plants"].get("P19", {"usd": 0.0})["usd"]
    p_lo, p_ba, p_hi = s["p_plan_counts_vendor_stock_low_base_high"]
    cr = s["carry_rate"]
    pt, wl, wh = wilson(s["duplicates_in_sample"], s["sample_size"])
    dup = lambda r: round(r * s["supplier_records"] * s["usd_per_duplicate_year"], 2)  # noqa: E731
    return [
        ValueItem("M1", "Close reconciliation labour removed by one approved definition per figure", "labour",
                  lo, ba, hi, 2,
                  "analysts rebuild the same bridge each quarter because no definition is written down, so a written definition removes the rebuild",
                  "Walt Brubaker", "time log of six analysts over four closes, kept by Hannah Voss", "labour",
                  "scenario inputs"),
        ValueItem("M2", "Carrying cost of P19 production planned on stock the plant does not own", "decision",
                  round(exposure * p_lo * cr, 2), round(exposure * p_ba * cr, 2), round(exposure * p_hi * cr, 2), 2,
                  "a plan that reads vendor-owned stock as available builds against it, and the extra build is carried at the treasury rate",
                  "Steven Kaminski (carry rate); P19 plant manager (frequency)",
                  f"consigned value at P19 on {snapshot} from the snapshot table, $ {exposure:,.2f}", None,
                  "kit: value.consignment_exposure"),
        ValueItem("M3", "Duplicate supplier records: handling cost per year", "master data",
                  dup(wl), dup(pt), dup(wh), 2,
                  "two records for one supplier split payments and invoices, and each duplicate costs an AP handling cycle a year",
                  "AP lead, with Walt Brubaker as steward", f"{s['duplicates_in_sample']} duplicates in a sample of {s['sample_size']} supplier records",
                  None, "kit: value.wilson"),
        ValueItem("M4", "Restatement or write-down avoided", "restatement", 0.0, 0.0, 0.0, 3,
                  "an inventory misstatement found after filing forces a restatement; the filed cases show it happens, not what it costs Halden",
                  "Patrick Mulcahy", "none: no Halden restatement history in the fixtures", "restatement",
                  "R003, R052, R053, R054"),
        ValueItem("M5", "Agents on ERP data: value of the five on Carl's list", "ai dependency", 0.0, 0.0, 0.0, 4,
                  "an agent that reads governed definitions can act, and one that cannot resolve a concept cannot start",
                  "Carl Henriksen", "zero agents can start today", "agents", "kit: value.agent_start_check"),
    ]


# ---------------------------------------------------------------------------
# 6. Agents that cannot start
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Agent:
    agent_id: str
    name: str
    concepts: tuple[str, ...]
    tables: tuple[str, ...] = ()
    claimed_usd: float = 0.0   # Worked scenario: the figure on Carl's list (grade 4)
    unresolved_tables: tuple[str, ...] = ()   # tables whose producing code the parser could not resolve


AGENTS = (
    Agent("A1", "Close explainer", ("inventory, net, quarter-end",), ("rpt_board_inventory",), 1_200_000),
    Agent("A2", "Board question assistant", ("inventory",), ("wh_inv_snapshot_daily",), 800_000),
    Agent("A3", "P19 production-planning agent", ("on-hand owned stock",), ("ext_P19_onhand",), 4_500_000,
          ("ext_P19_onhand",)),
    Agent("A4", "Supplier delivery chaser", ("on-time delivery",), (), 2_000_000),
    Agent("A5", "Excess-and-obsolete reviewer", ("inventory, net, quarter-end",),
          ("wh_inv_reserve", "wh_inv_snapshot_daily"), 3_000_000),
)


def agent_start_check(agent: Agent, names: dict[str, list[str]], registry: dict[str, defs.Definition],
                      assets: dict[str, g.Asset], graph: LineageGraph | None = None) -> dict:
    """An agent may start only if every concept resolves, every source (and everything upstream of it) has a
    named owner, and no source comes from code the parser could not resolve. The check never guesses."""
    blockers: list[str] = []
    for c in agent.concepts:
        r = g.resolve(c, names, registry)
        if r.outcome != "resolved":
            blockers.append(f"concept:{c} ({r.outcome})")
    tables = set(agent.tables)
    if graph is not None:
        for t in agent.tables:
            tables |= {e.source for e in graph.upstream(t)}
    for t in sorted(tables):
        a = assets.get(t)
        if a is None or a.owner is None:
            blockers.append(f"owner:{t}")
    for t in agent.unresolved_tables:
        blockers.append(f"lineage:{t}")
    return {"agent": agent.agent_id, "name": agent.name, "can_start": not blockers, "blockers": blockers,
            "claimed_usd": agent.claimed_usd}


def readiness(agents: tuple[Agent, ...], names, registry, assets, graph=None) -> dict:
    rows = [agent_start_check(a, names, registry, assets, graph) for a in agents]
    return {"agents": rows, "can_start": sum(r["can_start"] for r in rows), "total": len(rows),
            "claimed_usd": sum(r["claimed_usd"] for r in rows),
            "claimed_usd_startable": sum(r["claimed_usd"] for r in rows if r["can_start"])}


def unblock_plan(rows: list[dict]) -> list[dict]:
    """Greedy order of prerequisite actions: each step picks the action that completes the most claimed value,
    then the one that removes the most blockers, then the alphabetically first. Deterministic."""
    remaining = {r["agent"]: set(r["blockers"]) for r in rows if r["blockers"]}
    value = {r["agent"]: r["claimed_usd"] for r in rows}
    done: set[str] = set()
    plan = []
    while remaining:
        actions = sorted({b for bl in remaining.values() for b in bl})

        def score(act):
            finishes = sum(value[a] for a, bl in remaining.items() if bl == {act})
            touches = sum(1 for bl in remaining.values() if act in bl)
            return (-finishes, -touches, act)
        act = min(actions, key=score)
        done.add(act)
        newly = []
        for a in list(remaining):
            remaining[a].discard(act)
            if not remaining[a]:
                newly.append(a)
                del remaining[a]
        started = {r["agent"] for r in rows if not r["blockers"]} | {a for p in plan for a in p["agents_enabled"]} | set(newly)
        plan.append({"step": len(plan) + 1, "action": act, "agents_enabled": sorted(newly),
                     "cumulative_agents": len(started),
                     "cumulative_claimed_usd": sum(value[a] for a in started)})
    return plan


def blocker_counts(rows: list[dict]) -> dict[str, int]:
    """How many agents each prerequisite blocks, most blocking first."""
    counts: dict[str, int] = {}
    for r in rows:
        for b in r["blockers"]:
            counts[b] = counts.get(b, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))

"""Chapter 2: the governance vocabulary as small, testable code.

Six ideas, each a few lines, all deterministic:

* ``describe_universe``  the data universe, data elements and data points of a table;
* ``annotate_row``       one row of data with its four kinds of metadata;
* ``authority_audit``    owner, steward and custodian for every table upstream of a figure;
* ``to_prov_n``          the same lineage written as W3C PROV-N (entity, activity, agent);
* ``resolve``            a fail-closed lookup of a business term, as an agent would do it;
* ``fitness``            one table, several named uses, a verdict for each.

The ownership registry below is a *Worked scenario* for Halden at the end of
Chapter 1 (fictional); the counts and values come from the seeded fixtures.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from . import definitions as defs
from .lineage import LineageGraph


# --------------------------------------------------------------------------
# 1. Datum, data element, data universe
# --------------------------------------------------------------------------
def describe_universe(db: Path | str, table: str, entity_cols: tuple[str, ...], time_col: str) -> dict:
    """Describe what a table claims to cover and how it is shaped.

    * universe: the set of entities (distinct combinations of ``entity_cols``);
    * periods: distinct values of ``time_col``;
    * data elements: the columns, with declared types;
    * data points (datums): rows times columns;
    * shape: ``cross-section`` (one period), ``time series`` (one entity) or ``panel``.
    """
    con = sqlite3.connect(db)
    try:
        cols = [(r[1], r[2]) for r in con.execute(f"PRAGMA table_info({table})")]
        rows = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        ent = ", ".join(entity_cols)
        entities = con.execute(f"SELECT COUNT(*) FROM (SELECT DISTINCT {ent} FROM {table})").fetchone()[0]
        periods = con.execute(f"SELECT COUNT(DISTINCT {time_col}) FROM {table}").fetchone()[0]
    finally:
        con.close()
    shape = "panel" if entities > 1 and periods > 1 else ("cross-section" if periods == 1 else "time series")
    return {"table": table, "rows": rows, "data_elements": len(cols), "data_points": rows * len(cols),
            "universe_entities": entities, "periods": periods, "shape": shape,
            "elements": [c for c, _ in cols]}


# --------------------------------------------------------------------------
# 2. One row, four kinds of metadata
# --------------------------------------------------------------------------
BUSINESS_GLOSSARY = {
    "stor_loc": "Storage location within the plant. Convention differs by plant: at P19 'CNSG' marks vendor-owned consignment stock.",
    "special_stock_ind": "Special-stock indicator. 'K' marks vendor consignment at most plants; blank elsewhere.",
    "qty": "Quantity on hand in the base unit of measure.",
    "std_cost_usd": "Standard cost per base unit, US dollars.",
}


def annotate_row(db: Path | str, snapshot_date: str, plant_id: str, material_id: str) -> dict:
    """Return the datums of one snapshot row and its technical, business, operational and administrative metadata."""
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    try:
        row = con.execute(
            "SELECT * FROM wh_inv_snapshot_daily WHERE snapshot_date=? AND plant_id=? AND material_id=?",
            (snapshot_date, plant_id, material_id)).fetchone()
        if row is None:
            raise KeyError("no such row")
        types = {r[1]: r[2] for r in con.execute("PRAGMA table_info(wh_inv_snapshot_daily)")}
        n_rows = con.execute("SELECT COUNT(*) FROM wh_inv_snapshot_daily WHERE snapshot_date=?",
                             (snapshot_date,)).fetchone()[0]
        latest = con.execute("SELECT MAX(snapshot_date) FROM wh_inv_snapshot_daily").fetchone()[0]
    finally:
        con.close()
    data = {k: row[k] for k in row.keys()}
    asset = ASSETS["wh_inv_snapshot_daily"]
    return {
        "data": data,
        "technical": {"table": "wh_inv_snapshot_daily", "types": types, "keys": ["snapshot_date", "plant_id", "material_id"]},
        "business": {k: BUSINESS_GLOSSARY[k] for k in ("stor_loc", "special_stock_ind", "qty", "std_cost_usd")},
        "operational": {"rows_in_this_snapshot": n_rows, "latest_snapshot_in_table": latest,
                        "is_latest": snapshot_date == latest},
        "administrative": {"owner": asset.owner, "steward": asset.steward, "custodian": asset.custodian,
                           "classification": asset.classification},
    }


# --------------------------------------------------------------------------
# 3. Authority: owner, steward, custodian
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Asset:
    name: str
    owner: str | None          # accountable executive
    steward: str | None        # reviews and decides for the owner
    custodian: str | None      # operates the system that holds the data
    classification: str = "internal"


DPE = "Data Platform Engineering (Ravi Sundaram)"
MFIN = "Manufacturing Finance (Walt Brubaker)"
# Worked scenario: who is recorded where at the end of Chapter 1.
ASSETS: dict[str, Asset] = {a.name: a for a in (
    Asset("rpt_board_inventory", "Walt Brubaker", "senior analyst, Manufacturing Finance", DPE, "confidential"),
    Asset("mart_inventory_net_by_plant", "Walt Brubaker", "senior analyst, Manufacturing Finance", DPE, "confidential"),
    Asset("int_inventory_owned", "Walt Brubaker", None, DPE, "confidential"),
    Asset("stg_inventory_q_end", None, None, DPE, "confidential"),
    Asset("wh_inv_snapshot_daily", None, None, DPE, "confidential"),
    Asset("wh_inv_reserve", "Walt Brubaker", None, MFIN, "confidential"),
    Asset("fin_manual_adjustment", "Walt Brubaker", None, MFIN, "confidential"),
)}


def authority_audit(graph: LineageGraph, figure_table: str, assets: dict[str, Asset] = ASSETS) -> dict:
    """List every table upstream of ``figure_table`` with the roles it lacks."""
    upstream = sorted({figure_table} | {e.source for e in graph.upstream(figure_table)})
    rows, gaps = [], 0
    for t in upstream:
        a = assets.get(t) or Asset(t, None, None, None)
        missing = [r for r in ("owner", "steward", "custodian") if getattr(a, r) is None]
        gaps += len(missing)
        rows.append({"table": t, "owner": a.owner, "steward": a.steward, "custodian": a.custodian, "missing": missing})
    return {"figure": figure_table, "tables": len(upstream), "tables_with_gaps": sum(1 for r in rows if r["missing"]),
            "role_gaps": gaps, "tables_without_owner": [r["table"] for r in rows if "owner" in r["missing"]],
            "rows": rows}


# Decision rights: exactly one Accountable, at least one Responsible, and the Accountable is a person.
def raci_problems(decision: str, roles: dict[str, str]) -> list[str]:
    problems = []
    accountable = [r for r, v in roles.items() if "A" in v]
    if len(accountable) != 1:
        problems.append(f"{decision}: {len(accountable)} accountable roles (need exactly one)")
    elif any(w in accountable[0].lower() for w in ("committee", "council", "board", "team")):
        problems.append(f"{decision}: accountable role '{accountable[0]}' is a group, not a person")
    if not any("R" in v for v in roles.values()):
        problems.append(f"{decision}: nobody responsible")
    return problems


# --------------------------------------------------------------------------
# 4. Provenance as PROV-N
# --------------------------------------------------------------------------
def to_prov_n(graph: LineageGraph, figure_table: str, agent_of: dict[str, str] | None = None) -> dict:
    """Write the table-level lineage of ``figure_table`` as PROV-N.

    Entities are tables, activities are the SQL files that built them, derivations follow the parsed
    edges, one organisation agent is associated with every activity, and each table with a recorded owner is attributed to that person. The text is written to match
    the PROV-DM notation; it has not been checked with an external PROV validator.
    """
    agent = (agent_of or {}).get("default", "ex:data_platform_engineering")
    edges = graph.upstream(figure_table)
    ents = sorted({figure_table} | {e.source for e in edges} | {e.target for e in edges})
    acts = sorted({e.evidence for e in edges})
    aid = lambda f: "ex:act_" + f.rsplit(".", 1)[0]
    lines = ["document", "prefix ex <https://example.org/halden#>", f"agent({agent}, [prov:type='prov:Organization'])"]
    owners = sorted({ASSETS[t].owner for t in ents if t in ASSETS and ASSETS[t].owner})
    slug = lambda n: "ex:" + n.lower().replace(" ", "_")
    lines += [f"agent({slug(o)}, [prov:type='prov:Person'])" for o in owners]
    lines += [f"entity(ex:{t})" for t in ents]
    lines += [f"activity({aid(f)})" for f in acts]
    for f in acts:
        lines.append(f"wasAssociatedWith({aid(f)}, {agent}, -)")
    for e in edges:
        lines.append(f"used({aid(e.evidence)}, ex:{e.source}, -)")
    for t in sorted({e.target for e in edges}):
        for f in sorted({e.evidence for e in edges if e.target == t}):
            lines.append(f"wasGeneratedBy(ex:{t}, {aid(f)}, -)")
    for e in edges:
        lines.append(f"wasDerivedFrom(ex:{e.target}, ex:{e.source})")
    for t in ents:
        if t in ASSETS and ASSETS[t].owner:
            lines.append(f"wasAttributedTo(ex:{t}, {slug(ASSETS[t].owner)})")
    lines.append("endDocument")
    return {"entities": len(ents), "activities": len(acts), "derivations": len(edges), "text": "\n".join(lines)}


# --------------------------------------------------------------------------
# 5. A fail-closed lookup of a business term
# --------------------------------------------------------------------------
@dataclass
class Resolution:
    outcome: str                 # resolved / ambiguous / refused / unknown
    definition_id: str | None
    reason: str
    candidates: list[str] = field(default_factory=list)


def resolve(term: str, names: dict[str, list[str]], registry: dict[str, defs.Definition]) -> Resolution:
    """Resolve ``term`` to exactly one approved, owned definition, or say why not. Never guess."""
    ids = names.get(term.strip().lower(), [])
    if not ids:
        return Resolution("unknown", None, f"no definition is registered under '{term}'")
    if len(ids) > 1:
        return Resolution("ambiguous", None, f"'{term}' names {len(ids)} definitions; ask which is meant", sorted(ids))
    d = registry[ids[0]]
    if d.status != "approved" or not d.owner:
        why = "no named owner" if not d.owner else f"status is '{d.status}'"
        return Resolution("refused", d.definition_id, f"{d.definition_id} is not approved: {why}", [d.definition_id])
    return Resolution("resolved", d.definition_id, f"{d.definition_id}, owner {d.owner}", [d.definition_id])


def registry_end_of_chapter_1() -> tuple[dict[str, list[str]], dict[str, defs.Definition]]:
    fin, cop = defs.inventory_definitions()
    fin = replace(fin, status="approved")
    reg = {fin.definition_id: fin, cop.definition_id: cop}
    return {"inventory": ["INV-FIN-Q", "INV-COPILOT"]}, reg


def registry_after_naming() -> tuple[dict[str, list[str]], dict[str, defs.Definition]]:
    _, reg = registry_end_of_chapter_1()
    return {"inventory, net, quarter-end": ["INV-FIN-Q"],
            "inventory, gross, latest snapshot": ["INV-COPILOT"]}, reg


# --------------------------------------------------------------------------
# 6. Fitness for a named use
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class UseSpec:
    name: str
    as_of: str                       # ISO date the question is asked
    required_snapshot: str | None = None
    max_age_days: int | None = None
    plant: str | None = None
    owned_stock_only: bool = False


def fitness(db: Path | str, spec: UseSpec) -> dict:
    con = sqlite3.connect(db)
    try:
        latest = con.execute("SELECT MAX(snapshot_date) FROM wh_inv_snapshot_daily").fetchone()[0]
        have = {r[0] for r in con.execute("SELECT DISTINCT snapshot_date FROM wh_inv_snapshot_daily")}
        reasons: list[str] = []
        if spec.required_snapshot and spec.required_snapshot not in have:
            reasons.append(f"snapshot {spec.required_snapshot} is not in the table")
        used = spec.required_snapshot or latest
        if spec.max_age_days is not None:
            age = (date.fromisoformat(spec.as_of) - date.fromisoformat(used)).days
            if age > spec.max_age_days:
                reasons.append(f"snapshot {used} is {age} days old; this use allows {spec.max_age_days}")
        n_v, v_v = 0, 0.0
        if spec.owned_stock_only:
            q = ("SELECT COUNT(*), COALESCE(SUM(qty*std_cost_usd),0) FROM wh_inv_snapshot_daily "
                 "WHERE snapshot_date=? AND (stor_loc='CNSG' OR special_stock_ind='K')")
            args: list = [used]
            if spec.plant:
                q += " AND plant_id=?"
                args.append(spec.plant)
            n_v, v_v = con.execute(q, args).fetchone()
            if n_v:
                reasons.append(f"{n_v} rows (${v_v:,.2f}) are vendor-owned consignment stock and need excluding")
    finally:
        con.close()
    return {"use": spec.name, "snapshot_used": used, "fit": not reasons, "reasons": reasons,
            "vendor_owned_rows": n_v, "vendor_owned_value_usd": round(v_v, 2)}


# --------------------------------------------------------------------------
# 7. Finding versus correction
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Finding:
    finding_id: str
    asset: str
    description: str
    raised_by: str


@dataclass(frozen=True)
class Correction:
    finding_id: str
    record_key: str
    old: str
    new: str
    approved_by: str


def approve_correction(finding: Finding, record_key: str, old: str, new: str, approver: str | None) -> Correction:
    """A correction is one record, one named approver. Findings never change data by themselves."""
    if not approver or not approver.strip():
        raise ValueError("a correction needs a named approver")
    if record_key.strip() in {"", "*", "ALL"} or "," in record_key:
        raise ValueError("a correction is per record, never in bulk")
    return Correction(finding.finding_id, record_key, old, new, approver)

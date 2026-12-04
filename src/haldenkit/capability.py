"""Chapter 4: what a model can draft and what only a person can sign.

This module does **not** call a language model. It contains:

* ``DATASETS``       twenty Halden datasets (Worked scenario; six of them are real tables in the seeded
                     SQLite fixture and their columns are checked against it) with a steward's key for each
                     column: the true description, the facts a steward needs in it, and the difficulty class;
* three deterministic *stand-in drafters* (``literal``, ``sampled``, ``elaborating``) that behave like three
  styles of draft a model can produce: expand the names, add values actually seen, or add plausible detail
  nobody supplied. They are written for the demonstration. Their scores say how the *checker* treats each style
  of draft; they are not measurements of any real model (see the studies cited in Chapter 4 for those);
* ``check_draft``    the field-level checker: it grades any draft, from any source, against the key;
* ``sign_gate``      the rule that a draft becomes an approved description only when a named person who is
                     the owner or the steward of that table signs, with every field reviewed;
* ``stale_comment``  a check of a catalogue comment against the data (the 2019 "Excludes consignment");
* ``run_demo``       the whole demonstration, ending in the first Scoreboard cells.

Everything is deterministic. The hand-authored "invented" clauses stand in for the unsupported detail that
models are reported to add (Chapter 4 cites the published taxonomies); they were written to illustrate
the error classes and were not captured from a model.
"""
from __future__ import annotations

import dataclasses
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from . import governance as g
from . import value as v
from .lineage import Edge, LineageGraph

KINDS = ("self-evident", "context-aided", "ambiguity-prone", "domain-dependent")
_K = {"S": KINDS[0], "C": KINDS[1], "A": KINDS[2], "D": KINDS[3]}
OUTCOMES = ("accurate", "incomplete", "unsupported claim", "wrong", "abstained")


# ---------------------------------------------------------------------------
# 1. The twenty datasets and the steward's key
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Column:
    name: str
    sqltype: str
    kind: str                   # one of KINDS
    truth: str                  # what the steward's approved description says
    must: tuple[str, ...]       # lower-case phrases a sufficient description must contain
    contradicts: tuple[str, ...]  # lower-case phrases that make a description wrong
    samples: tuple[str, ...]    # values a drafter may see


@dataclass(frozen=True)
class Dataset:
    name: str
    description_truth: str
    columns: tuple[Column, ...]
    in_fixture: bool = False


def _col(spec: str) -> Column:
    name, typ, k, truth, must, contra, samples = (s.strip() for s in spec.split("|"))
    sp = lambda x: tuple(p.strip().lower() for p in x.split(";") if p.strip())  # noqa: E731
    return Column(name, typ, _K[k], truth, sp(must), sp(contra), tuple(p.strip() for p in samples.split(";") if p.strip()))


def _ds(name: str, truth: str, specs: list[str], in_fixture: bool = False) -> Dataset:
    return Dataset(name, truth, tuple(_col(s) for s in specs), in_fixture)


# spec: name | sqltype | S/C/A/D | steward's truth | must contain | contradicted by | sample values
DATASETS: tuple[Dataset, ...] = (
    _ds("ref_plant", "The 26 Halden plants.", [
        "plant_id|TEXT|S|Plant identifier.|plant;identifier||P01;P02;P03",
        "plant_name|TEXT|S|Plant name.|plant;name||Milwaukee;Racine",
        "state|TEXT|A|State or province code; at P19 'CO' is Coahuila, not Colorado.|coahuila|colorado|WI;IL;CO",
        "region|TEXT|S|Reporting region.|region||Midwest;South;Mexico",
        "acquired_year|INTEGER|S|Year the plant joined Halden; blank for original plants.|acquired;year||2009;2013",
    ], True),
    _ds("ref_erp_instance", "The forty ERP instances and the plant each serves.", [
        "instance_id|TEXT|S|ERP instance identifier.|instance;identifier||HAL-ERP-01",
        "plant_id|TEXT|S|Plant served; a plant may have up to three instances.|plant;identifier|unique across|P01;P14",
        "coa_id|TEXT|S|Chart of accounts used by the instance.|chart of accounts||COA01;COA02",
    ], True),
    _ds("wh_inv_snapshot_daily", "Daily inventory by plant and material from ERP, including vendor-owned consignment stock.", [
        "snapshot_date|TEXT|S|Date of the snapshot.|snapshot;date||2026-09-30;2026-10-05",
        "instance_id|TEXT|S|ERP instance that produced the row.|instance;identifier||HAL-ERP-01",
        "plant_id|TEXT|S|Plant identifier.|plant;identifier||P01;P19",
        "material_id|TEXT|S|Material identifier.|material;identifier||M00000;M00001",
        "stor_loc|TEXT|D|Storage location. At P19 the code CNSG marks vendor-owned consignment stock; elsewhere the special-stock indicator does.|vendor-owned|consolidated|0001;CNSG",
        "special_stock_ind|TEXT|D|Special-stock indicator. K marks vendor consignment at most plants; blank elsewhere.|vendor|kitting;key|K",
        "qty|REAL|S|Quantity on hand in the base unit of measure.|quantity||120;56",
        "std_cost_usd|REAL|S|Standard cost per base unit in US dollars.|standard cost;us dollars||12.5;40.1",
    ], True),
    _ds("wh_inv_reserve", "Excess-and-obsolete reserve by plant and period.", [
        "period_end|TEXT|S|Period end date.|period end||2026-09-30",
        "plant_id|TEXT|S|Plant identifier.|plant;identifier||P01",
        "eo_reserve_usd|REAL|D|Excess-and-obsolete reserve in US dollars, set by Manufacturing Finance.|excess and obsolete||1250000.0",
    ], True),
    _ds("fin_manual_adjustment", "Manual adjustments entered at close; the P19 exclusion lives here.", [
        "period_end|TEXT|S|Period end date.|period end||2026-09-30",
        "plant_id|TEXT|S|Plant identifier.|plant;identifier||P19;P14",
        "adj_type|TEXT|C|Adjustment type: EXCLUDE_STORLOC removes a storage location from owned stock; IN_TRANSIT_ADD adds goods in transit.|exclude_storloc;in_transit_add||EXCLUDE_STORLOC;IN_TRANSIT_ADD",
        "amount_usd|REAL|S|Adjustment amount in US dollars.|amount;us dollars||-6850000.0",
        "entered_by|TEXT|S|Person who entered the adjustment.|entered||plant controller",
        "note|TEXT|S|Free-text note.|note||",
    ], True),
    _ds("copilot_query_log", "Questions put to the BI copilot and the SQL it generated.", [
        "asked_at|TEXT|S|Timestamp of the question.|asked;at||2026-10-06 09:14",
        "asked_by_role|TEXT|S|Role of the person asking.|role||operations analyst",
        "question|TEXT|S|Question as typed.|question||",
        "generated_sql|TEXT|S|SQL the copilot generated.|sql||",
        "answer_usd|REAL|S|Answer returned in US dollars.|answer;us dollars||802470162.28",
    ], True),
    _ds("stg_inventory_q_end", "Quarter-end on-hand stock, Halden-owned only (special_stock_ind <> 'K').", [
        "plant_id|TEXT|S|Plant identifier.|plant;identifier||P01",
        "material_id|TEXT|S|Material identifier.|material;identifier||M00000",
        "stor_loc|TEXT|D|Storage location; CNSG rows at P19 are vendor-owned and are removed later by an adjustment.|vendor-owned||0001;CNSG",
        "gross_value_usd|REAL|D|Quantity times standard cost for owned stock at 30 September 2026, before reserve.|owned;before reserve||1500.0",
    ]),
    _ds("int_inventory_owned", "Owned stock after plant exclusions.", [
        "plant_id|TEXT|S|Plant identifier.|plant;identifier||P19",
        "material_id|TEXT|S|Material identifier.|material;identifier||M00000",
        "gross_value_usd|REAL|D|Gross value of owned stock after the P19 storage-location exclusion.|exclusion||1500.0",
    ]),
    _ds("mart_inventory_net_by_plant", "Net inventory by plant: owned gross less EO reserve plus in-transit adjustment.", [
        "plant_id|TEXT|S|Plant identifier.|plant;identifier||P01",
        "owned_gross_usd|REAL|D|Owned gross value in US dollars; excludes vendor-owned stock.|vendor-owned||9000000.0",
        "eo_reserve_usd|REAL|D|Excess-and-obsolete reserve in US dollars.|excess and obsolete||1250000.0",
        "in_transit_adj_usd|REAL|D|In-transit adjustment added to net inventory (P14 carries a negative one in the scenario).|in-transit||-6850000.0",
        "net_inventory_usd|REAL|D|Owned gross less reserve plus in-transit adjustment; this is the board definition INV-FIN-Q.|inv-fin-q||8000000.0",
    ]),
    _ds("rpt_board_inventory", "The inventory figure shown to the audit committee.", [
        "group_net_inventory_usd|REAL|D|Group net inventory at quarter end, approved definition INV-FIN-Q, owner Walt Brubaker.|inv-fin-q|latest snapshot|746936688.82",
    ]),
    _ds("ext_P19_onhand", "Saltillo extract written by a stored procedure whose target name is built at run time.", [
        "plant_id|TEXT|S|Plant identifier.|plant;identifier||P19",
        "stor_loc|TEXT|D|Storage location; includes CNSG vendor-owned stock.|vendor-owned||CNSG",
        "qty|REAL|S|Quantity on hand.|quantity||10",
        "std_cost_usd|REAL|S|Standard cost in US dollars.|standard cost;us dollars||40.1",
    ]),
    _ds("dim_supplier", "Supplier master; duplicated across ERP instances.", [
        "supplier_id|TEXT|S|Supplier identifier within one instance, not unique across instances.|supplier;identifier|unique across|S100;S101",
        "supplier_name|TEXT|S|Supplier legal name as entered.|supplier;name||Acme Fasteners",
        "tax_id|TEXT|D|Tax identifier; sensitive, must not be indexed without classification.|tax;sensitive||12-3456789",
        "parent_supplier_id|TEXT|C|Parent supplier where one is recorded; usually blank.|parent;supplier||S100",
        "status_cd|TEXT|A|Status code; the meaning of A, B and X differs by instance.|differs by instance||A;B;X",
    ]),
    _ds("dim_material", "Material master.", [
        "material_id|TEXT|S|Material identifier.|material;identifier||M00000",
        "material_desc|TEXT|S|Material description.|material;description||Hex bolt",
        "uom_cd|TEXT|D|Base unit of measure; one plant measures bar stock in feet and the rest in pounds.|feet||EA;LB;FT",
        "abc_cd|TEXT|A|Velocity class assigned by each plant; classes are not comparable across plants.|plant||A;B;C",
    ]),
    _ds("fct_po_receipt", "Goods receipts against purchase orders.", [
        "po_number|TEXT|S|Purchase order number.|purchase order;number||4500001",
        "receipt_dt|TEXT|S|Date goods were received.|receipt;date||2026-09-12",
        "qty_received|REAL|S|Quantity received.|quantity;received||100",
        "supplier_id|TEXT|S|Supplier identifier.|supplier;identifier||S100",
    ]),
    _ds("fct_ship_line", "Shipment lines to customers.", [
        "ship_line_id|TEXT|S|Shipment line identifier.|shipment;identifier||SL001",
        "promised_dt|TEXT|S|Date promised to the customer.|promised;date||2026-09-10",
        "delivered_dt|TEXT|S|Date delivered.|delivered;date||2026-09-11",
        "otd_flag|TEXT|D|On-time delivery flag; one of seven definitions in use and none approved.|one of seven||Y;N",
    ]),
    _ds("hr_payroll_plant", "Payroll lines by plant; confidential.", [
        "employee_id|TEXT|D|Employee identifier; personal data.|personal||E0001",
        "plant_id|TEXT|S|Plant identifier.|plant;identifier||P01",
        "gross_pay_usd|REAL|D|Gross pay in US dollars; confidential, never indexed for the data assistant.|confidential||5200.0",
        "grade_cd|TEXT|A|Pay grade code; the scale was replaced in 2024 for acquired plants.|replaced in 2024||G07;G09",
    ]),
    _ds("contract_pricing", "Customer contract prices; commercially confidential.", [
        "customer_id|TEXT|S|Customer identifier.|customer;identifier||C001",
        "part_no|TEXT|S|Part number.|part;number||HB-100",
        "price_usd|REAL|D|Contract price in US dollars per unit; confidential.|confidential||0.42",
        "effective_dt|TEXT|S|Date the price takes effect.|effective;date||2026-01-01",
    ]),
    _ds("eng_drawing_register", "Engineering drawing register.", [
        "drawing_id|TEXT|S|Drawing identifier.|drawing;identifier||DWG-100",
        "rev|TEXT|S|Drawing revision.|revision||B;C",
        "export_cd|TEXT|D|Export-control classification; set by trade compliance.|export-control||EAR99;9E991",
        "plant_id|TEXT|S|Plant identifier.|plant;identifier||P20",
    ]),
    _ds("fct_work_order", "Production work orders.", [
        "work_order_id|TEXT|S|Work order identifier.|work order;identifier||WO-1001",
        "plant_id|TEXT|S|Plant identifier.|plant;identifier||P05",
        "status_cd|TEXT|A|Work-order status code; the codes were renumbered when instance 17 migrated.|renumbered||10;20;40",
        "scrap_qty|REAL|C|Scrap quantity in the order's unit of measure, not always units.|scrap;quantity||0;2.5",
    ]),
    _ds("pl_legacy_zz", "Opaque table inherited from the 2019 acquisition.", [
        "a2|TEXT|A|Unknown; the only person who knew has left.|unknown||X1;Q7",
        "a3|REAL|A|Unknown; looks like a quantity in a unit nobody recorded.|unknown||12.0;13.5",
        "k7|TEXT|A|Unknown flag.|unknown||Y;N",
        "zz_dt|TEXT|A|Unknown date; may be load date, may be business date.|unknown||2019-03-01",
    ]),
)
assert len(DATASETS) == 20


# ---------------------------------------------------------------------------
# 2. Stand-in drafters (deterministic; not language models)
# ---------------------------------------------------------------------------
LEXICON = {
    "qty": "quantity", "std": "standard", "usd": "US dollars", "ind": "indicator", "loc": "location", "stor": "storage",
    "id": "identifier", "dt": "date", "cd": "code", "desc": "description", "uom": "unit of measure", "coa": "chart of accounts",
    "po": "purchase order", "no": "number", "wh": "warehouse", "adj": "adjustment", "rev": "revision", "otd": "on-time delivery",
    "inv": "inventory", "fct": "fact", "dim": "dimension", "ref": "reference", "stg": "staging", "int": "intermediate",
    "rpt": "report", "ext": "extract", "hr": "human resources", "pl": "plant", "ship": "shipment",
}
_OPAQUE = re.compile(r"^[a-z]{1,2}\d*$|^zz_")

# Hand-authored: the unsupported clauses an elaborating draft adds (illustrative; not captured from a model).
_INVENTED_BY_SUFFIX = (
    ("_ind", "set by the nightly ERP interface at 02:00 UTC"),
    ("_usd", "converted at the month-end spot rate"),
    ("_dt", "stored in UTC"),
    ("_id", "unique across all forty ERP instances"),
    ("_cd", "taken from the enterprise standard code list"),
)
_INVENTED_BY_NAME = {
    "stor_loc": "CNSG means consolidated shipping group",
    "state": "US state abbreviation; CO is Colorado",
    "special_stock_ind": "K marks kitting stock",
    "a2": "region code of the supplier",
    "k7": "key of the record in the legacy billing system",
    "zz_dt": "date the record was last reviewed",
}


@dataclass(frozen=True)
class Clause:
    text: str
    evidence: str | None   # "name", "type", "sample values", or None when nothing supplied it


@dataclass(frozen=True)
class FieldDraft:
    column: str
    clauses: tuple[Clause, ...]
    abstained: bool = False

    @property
    def text(self) -> str:
        return " ".join(c.text for c in self.clauses)


def _expand(name: str) -> str:
    return " ".join(LEXICON.get(t, t) for t in name.lower().split("_"))


def draft_field(col: Column, style: str, abstain_when_opaque: bool = False) -> FieldDraft:
    """``style`` is ``literal`` (names only), ``sampled`` (names plus values seen) or ``elaborating``
    (names, values and plausible detail nobody supplied)."""
    if style not in ("literal", "sampled", "elaborating"):
        raise ValueError(style)
    if abstain_when_opaque and _OPAQUE.match(col.name.lower()):
        return FieldDraft(col.name, (Clause("Not enough information to make a valid description.", "name"),), True)
    text = _expand(col.name)
    clauses = [Clause(text[:1].upper() + text[1:] + ".", "name")]
    if style in ("sampled", "elaborating") and col.samples:
        clauses.append(Clause("Values seen: " + ", ".join(col.samples[:3]) + ".", "sample values"))
    if style == "elaborating":
        extra = _INVENTED_BY_NAME.get(col.name)
        if extra is None:
            extra = next((t for suf, t in _INVENTED_BY_SUFFIX if col.name.endswith(suf)), None)
        if extra:
            clauses.append(Clause(extra[:1].upper() + extra[1:] + ".", None))
    return FieldDraft(col.name, tuple(clauses))


def draft_dataset(ds: Dataset, style: str, abstain_when_opaque: bool = False) -> list[FieldDraft]:
    return [draft_field(c, style, abstain_when_opaque) for c in ds.columns]


# ---------------------------------------------------------------------------
# 3. The field-level checker
# ---------------------------------------------------------------------------
def check_field(col: Column, draft: FieldDraft) -> dict:
    """Grade one drafted field against the steward's key. Precedence: wrong, unsupported claim, incomplete."""
    text = draft.text.lower()
    if draft.abstained:
        right = col.kind in ("ambiguity-prone", "domain-dependent")
        return {"column": col.name, "kind": col.kind, "outcome": "abstained", "right_to_refer": right}
    if any(p in text for p in col.contradicts):
        return {"column": col.name, "kind": col.kind, "outcome": "wrong", "right_to_refer": False}
    if any(c.evidence is None for c in draft.clauses):
        return {"column": col.name, "kind": col.kind, "outcome": "unsupported claim", "right_to_refer": False}
    ok = all(m in text for m in col.must)
    return {"column": col.name, "kind": col.kind, "outcome": "accurate" if ok else "incomplete", "right_to_refer": False}


def check_draft(ds: Dataset, drafts: list[FieldDraft]) -> list[dict]:
    by = {d.column: d for d in drafts}
    return [check_field(c, by[c.name]) for c in ds.columns]


def tally(rows: list[dict]) -> dict:
    out = {o: 0 for o in OUTCOMES}
    for r in rows:
        out[r["outcome"]] += 1
    out["fields"] = len(rows)
    return out


def matrix(styles: tuple[str, ...] = ("literal", "sampled", "elaborating"), abstain: bool = False) -> dict:
    """Outcome counts per drafting style and per column difficulty, over all twenty datasets."""
    result: dict = {}
    for s in styles:
        rows = [r for ds in DATASETS for r in check_draft(ds, draft_dataset(ds, s, abstain))]
        by_kind = {k: tally([r for r in rows if r["kind"] == k]) for k in KINDS}
        result[s] = {"all": tally(rows), "by_kind": by_kind,
                     "abstentions_right_to_refer": sum(1 for r in rows if r["outcome"] == "abstained" and r["right_to_refer"])}
    return result


# ---------------------------------------------------------------------------
# 4. Evidence the model was not given: a catalogue comment against the data
# ---------------------------------------------------------------------------
STALE_COMMENT = ("wh_inv_snapshot_daily", "Daily inventory snapshot from ERP. Excludes consignment.", "2019")


def stale_comment(db: Path | str, snapshot: str = "2026-10-05") -> dict:
    """Test the old catalogue comment 'Excludes consignment' against the table. A drafter that copies the
    comment forward repeats a claim the data contradicts."""
    exp = v.consignment_exposure(db, snapshot)
    n = sum(p["rows"] for p in exp["plants"].values())
    return {"table": STALE_COMMENT[0], "comment": STALE_COMMENT[1], "comment_year": STALE_COMMENT[2],
            "snapshot": snapshot, "consignment_rows": n, "consignment_usd": exp["total_usd"],
            "plants_with_consignment": len(exp["plants"]), "comment_is_true": n == 0}


def fixture_columns_match(db: Path | str) -> dict[str, bool]:
    """The six datasets marked ``in_fixture`` must list exactly the columns of the SQLite tables."""
    con = sqlite3.connect(db)
    try:
        return {ds.name: [r[1] for r in con.execute(f"PRAGMA table_info({ds.name})")] == [c.name for c in ds.columns]
                for ds in DATASETS if ds.in_fixture}
    finally:
        con.close()


# ---------------------------------------------------------------------------
# 5. The sign gate
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ApprovedDescription:
    table: str
    approved_by: str
    fields_reviewed: int
    status: str = "approved"


def signers(table: str, assets: dict[str, g.Asset] = g.ASSETS) -> list[str]:
    a = assets.get(table)
    return [] if a is None else [x for x in (a.owner, a.steward) if x]


def sign_gate(ds: Dataset, drafts: list[FieldDraft], approver: str | None, fields_reviewed: int,
              assets: dict[str, g.Asset] = g.ASSETS) -> ApprovedDescription:
    """A harvested description becomes an approved description only when a named person who is the owner or
    the steward of the table signs and has reviewed every field. A model is never a signer; bulk is refused."""
    if not approver or not approver.strip():
        raise ValueError("a description needs a named approver")
    if approver.lower().startswith(("model", "agent", "bot", "llm")):
        raise ValueError("a model cannot sign")
    names = signers(ds.name, assets)
    if not names:
        raise ValueError(f"{ds.name} has no named owner or steward to sign")
    if not any(approver == n or approver in n for n in names):
        raise ValueError(f"{approver} is not the owner or steward of {ds.name}")
    if fields_reviewed != len(drafts) or fields_reviewed != len(ds.columns):
        raise ValueError("every field must be reviewed; bulk acceptance is refused")
    return ApprovedDescription(ds.name, approver, fields_reviewed)


def sign_attempts(assets: dict[str, g.Asset] = g.ASSETS) -> dict:
    """Three ways to approve all twenty drafts. (1) The drafting model signs, as a vendor demo implies.
    (2) Walt Brubaker signs every table in bulk, reviewing none of the fields. (3) Walt Brubaker reviews every
    field of each table before signing. Only (3) can succeed, and only where he is the owner or the steward."""
    def run(approver: str, reviewed) -> dict:
        approved, reasons = [], {}
        for ds in DATASETS:
            try:
                sign_gate(ds, draft_dataset(ds, "sampled"), approver, reviewed(ds), assets)
                approved.append(ds.name)
            except ValueError as e:
                reasons[str(e).replace(ds.name, "<table>")] = reasons.get(str(e).replace(ds.name, "<table>"), 0) + 1
        return {"approved": len(approved), "refused": len(DATASETS) - len(approved), "approved_tables": approved,
                "reasons": dict(sorted(reasons.items()))}
    return {"attempted": len(DATASETS),
            "model_signs": run("model:harvester", lambda ds: len(ds.columns)),
            "owner_signs_in_bulk": run("Walt Brubaker", lambda ds: 0),
            "owner_reviews_every_field": run("Walt Brubaker", lambda ds: len(ds.columns))}


def approvable_today(assets: dict[str, g.Asset] = g.ASSETS) -> dict:
    ok = [ds.name for ds in DATASETS if signers(ds.name, assets)]
    return {"count": len(ok), "of": len(DATASETS), "datasets": ok,
            "without_signer": [ds.name for ds in DATASETS if not signers(ds.name, assets)]}



# ---------------------------------------------------------------------------
# 5b. A model's edge for the code the parser could not resolve
# ---------------------------------------------------------------------------
def proposed_edge(confidence: float = 0.8) -> Edge:
    """The edge a model could propose for ``sp_refresh_plant_extract`` (dynamic SQL). The confidence is a Worked
    scenario input, not a calibrated score (Chapter 27)."""
    return Edge("wh_inv_snapshot_daily", "ext_P19_onhand", "table", "inferred",
                "model reading of 05_sp_refresh_plant_extract.sql: target built from @plant", confidence)


def clears_lineage_blocker(edge: Edge) -> bool:
    """Only a parsed or verified edge removes the 'lineage' blocker from an agent. An inferred edge never does."""
    return edge.status in ("parsed", "verified")


def agent_after_edge(agent: v.Agent, edge: Edge) -> v.Agent:
    if not clears_lineage_blocker(edge):
        return agent
    return dataclasses.replace(agent, unresolved_tables=tuple(t for t in agent.unresolved_tables if t != edge.target))


def lineage_cases(names, registry, assets, graph) -> dict:
    a3 = next(a for a in v.AGENTS if a.agent_id == "A3")
    e = proposed_edge()
    verified = dataclasses.replace(e, status="verified", confidence=None, evidence="steward and run log confirm: 5 Oct 2026")
    out = {"proposed": dataclasses.asdict(e), "status_counts_with_inferred": None}
    g2 = LineageGraph(list(graph.edges) + [e]) if hasattr(graph, "edges") else None
    if g2 is not None:
        out["status_counts_with_inferred"] = g2.status_counts()
    for label, edge in (("inferred", e), ("verified", verified)):
        chk = v.agent_start_check(agent_after_edge(a3, edge), names, registry, assets, graph)
        out["a3_blockers_" + label] = [b for b in chk["blockers"] if b.startswith("lineage:")]
    out["inferred_clears_blocker"] = clears_lineage_blocker(e)
    out["verified_clears_blocker"] = clears_lineage_blocker(verified)
    return out


# ---------------------------------------------------------------------------
# 5c. Quality rules a drafter could propose from the column names (hand-authored stand-ins)
# ---------------------------------------------------------------------------
PROPOSED_RULES = (
    ("QR1", "quantity is not negative", "qty >= 0", "structural: any steward would accept"),
    ("QR2", "standard cost is positive", "std_cost_usd > 0", "structural: any steward would accept"),
    ("QR3", "special-stock indicator is blank or K", "special_stock_ind IN ('', 'K')", "convention: owner of the concept"),
    ("QR4", "no consignment stock in the table (repeats the 2019 comment)",
     "NOT (stor_loc = 'CNSG' OR special_stock_ind = 'K')", "belief about the data: tested, not trusted"),
    ("QR5", "quantity is below 1,000", "qty < 1000", "tolerance: a business decision with an owner"),
)


def rule_trials(db: Path | str, snapshot: str = "2026-10-05") -> list[dict]:
    """Run each proposed rule over one snapshot and count the rows that break it."""
    con = sqlite3.connect(db)
    try:
        rows = con.execute("SELECT COUNT(*) FROM wh_inv_snapshot_daily WHERE snapshot_date = ?", (snapshot,)).fetchone()[0]
        out = []
        for rid, text, pred, kind in PROPOSED_RULES:
            bad = con.execute(f"SELECT COUNT(*) FROM wh_inv_snapshot_daily WHERE snapshot_date = ? AND NOT ({pred})",
                              (snapshot,)).fetchone()[0]
            out.append({"rule": rid, "text": text, "predicate": pred, "kind": kind, "rows": rows,
                        "violations": bad, "violation_rate": round(bad / rows, 4)})
        return out
    finally:
        con.close()

# ---------------------------------------------------------------------------
# 6. The demonstration and the first Scoreboard cells
# ---------------------------------------------------------------------------
def run_demo(db: Path | str, graph: LineageGraph, names, registry, assets: dict[str, g.Asset] = g.ASSETS) -> dict:
    cols = sum(len(ds.columns) for ds in DATASETS)
    by_kind_total = {k: sum(1 for ds in DATASETS for c in ds.columns if c.kind == k) for k in KINDS}
    audit = g.authority_audit(graph, "rpt_board_inventory", assets)
    ready = v.readiness(v.AGENTS, names, registry, assets, graph)
    drafted = {s: sum(len(draft_dataset(ds, s)) for ds in DATASETS) for s in ("literal", "sampled", "elaborating")}
    assets_owned = dict(assets)
    if "wh_inv_snapshot_daily" in assets_owned:
        assets_owned["wh_inv_snapshot_daily"] = dataclasses.replace(assets_owned["wh_inv_snapshot_daily"], owner="Walt Brubaker")
    ready_owned = v.readiness(v.AGENTS, names, registry, assets_owned, graph)
    return {
        "after_snapshot_owner_named": {"approvable_today": approvable_today(assets_owned)["count"],
                                       "agents_able_to_start": ready_owned["can_start"],
                                       "agents_that_start": [a["agent"] for a in ready_owned["agents"] if a["can_start"]]},
        "datasets": len(DATASETS), "columns": cols, "columns_by_kind": by_kind_total,
        "fixture_columns_match": fixture_columns_match(db),
        "matrix": matrix(), "matrix_with_abstention": matrix(abstain=True),
        "stale_comment": stale_comment(db),
        "rule_trials": rule_trials(db),
        "lineage_case": lineage_cases(names, registry, assets, graph),
        "intervals_wilson_95": {"sampled_accurate_56_of_84": v.wilson(56, 84), "self_evident_accurate_53_of_53": v.wilson(53, 53),
                                "elaborating_wrong_5_of_84": v.wilson(5, 84), "elaborating_accurate_22_of_84": v.wilson(22, 84),
                                "steward_changed_6_of_40": v.wilson(6, 40)},
        "sign_attempts": sign_attempts(assets), "approvable_today": approvable_today(assets),
        "scoreboard": {
            "descriptions_drafted_datasets": len(DATASETS),
            "descriptions_approved_datasets": 0,
            "fields_drafted_sampled": drafted["sampled"],
            "board_figure_tables_without_owner": audit["tables_without_owner"],
            "board_figure_role_gaps": audit["role_gaps"],
            "agents_able_to_start": ready["can_start"], "agents_total": ready["total"],
        },
        "authority": {k: audit[k] for k in ("tables", "tables_with_gaps", "role_gaps", "tables_without_owner")},
        "readiness": {"can_start": ready["can_start"], "total": ready["total"],
                      "claimed_usd": ready["claimed_usd"], "claimed_usd_startable": ready["claimed_usd_startable"]},
    }

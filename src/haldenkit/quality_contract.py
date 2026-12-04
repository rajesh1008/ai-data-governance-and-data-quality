"""Chapter 19: quality dimensions, fitness for use and the quality contract.

The Data Readiness Register (Chapter 18) left the quality column amber in 55 of 65 rows because no owner had said
what good enough meant for the decision a field feeds. This module holds the answer Halden wrote down:

* ``DIMENSIONS``    the book's seven dimensions, one term per concept, each with the question it asks and what it is
                    measured against; ``MAPPING`` sets them beside the six of the 2013 practitioner paper, the ODCS
                    v3 dimension values and the names in a manufacturing-derived set (names only)
* ``TOLERANCES``    HAL-DQS-001 entries: one tolerance per dimension per decision, each with the decision's owner, the
                    date set, the reaction when it is breached and the latest measurement (Worked scenario)
* ``register_after``  the Chapter 18 register re-run with the tolerances; colours still come from the six rules
* ``ISSUE_TYPES``   table, row, value and multi-table issues mapped to a dimension and to a Halden consequence
* ``labelled_sample`` / ``contract_result``  the supplier chaser's quality contract tested against 300 open lines
                    labelled by a person, with false positives and false negatives counted per check
* ``cost_sweep``    expected minutes of rework per 1,000 open lines for each threshold of the date-plausibility check,
                    for two uses with different costs of a missed defect

Halden is a Worked scenario. Tolerances, measurements and labels are written by hand or generated with a fixed seed.
No language model is called.
"""
from __future__ import annotations

import datetime as dt
import functools
import random
from collections import Counter
from dataclasses import dataclass, replace

from . import readiness as rd

SEED = 20261047
EMAILS_SENT = dt.date(2027, 10, 22)     # Fri: Ravi's emails, one per owner, listing quality cells waiting
GAUGE_ROOM = dt.date(2027, 10, 26)      # Tue: Elena and Walt with Graciela Ruiz in the P19 gauge room
TEMPLATE_SIGNED = dt.date(2027, 10, 28)  # Thu: HAL-DQS-001 v1.0, the specification template
SESSIONS_FROM = dt.date(2027, 11, 1)    # Mon: owners' sessions, one hour each, Mon to Thu
OWNERS_BY = dt.date(2027, 11, 5)        # Fri: tolerances due; Joanna's A4 scope decision
RERUN = dt.date(2027, 11, 8)            # Mon: the register re-run with the tolerances
REVIEW_GATE = "the November Design gate"

# ---------------------------------------------------------------------------
# Dimensions: one term per concept
# ---------------------------------------------------------------------------
DIMENSIONS = {
    "accuracy": ("does the value agree with the thing or event it records?",
                 "the world, or a trusted reference: a count, a receipt, a bank statement, a bounce log"),
    "completeness": ("is every value, and every record, that the decision needs present?",
                     "the population the decision covers (value level: missing values; record level: missing records)"),
    "validity": ("does the value meet its declared type, format, range and list?",
                 "the specification: a pattern, a code list, a range"),
    "consistency": ("do two representations of the same fact agree?",
                    "another field, table or system that records the same fact"),
    "timeliness": ("did the value arrive in time for the decision?",
                   "the decision's clock (freshness at read time is the register's own column)"),
    "uniqueness": ("is each thing recorded once?",
                   "the key the decision treats as one thing"),
    "precision": ("is the value recorded finely enough for the decision?",
                  "the resolution the decision needs: unit of measure, decimal places, time grain"),
}
DIM_ORDER = tuple(DIMENSIONS)

# book term -> (2013 practitioner paper, ODCS v3 quality dimension, manufacturing-derived set, names only)
MAPPING = {
    "accuracy": ("Accuracy", "accuracy", "accuracy (same name)"),
    "completeness": ("Completeness", "completeness (values); coverage (records)", "completeness (same name)"),
    "validity": ("Validity", "conformity", "not mapped"),
    "consistency": ("Consistency", "consistency", "not mapped"),
    "timeliness": ("Timeliness", "timeliness", "timeliness (same name)"),
    "uniqueness": ("Uniqueness", "uniqueness", "not mapped"),
    "precision": ("no equivalent", "no equivalent (Halden records accuracy plus a custom property)", "precision (same name)"),
}
UNMAPPED_NAMES = ("conformity", "congruence", "collection", "cohesion")   # names in the set whose definitions we have not read
ODCS_DIMENSION = {"accuracy": "accuracy", "completeness": "completeness", "validity": "conformity",
                  "consistency": "consistency", "timeliness": "timeliness", "uniqueness": "uniqueness",
                  "precision": "accuracy"}

REACTIONS = ("fail closed per record", "pause the workflow", "warn the owner")
TEAM = ("Elena Vasquez", "Ravi Sundaram", "Hannah Voss", "Tomás Ortega", "Priya Raman", "Teresa Lund")


@dataclass(frozen=True)
class Tolerance:
    tid: str
    wid: str
    field: str
    dimension: str
    measure: str          # what is counted, in words
    op: str               # "<=" or "=="
    limit: float
    unit: str             # "rows", "percent", "percent of value", "USD", "weeks"
    owner: str
    set_on: dt.date
    reaction: str
    measured: float | None    # latest check; None: tolerance set, no check yet
    evidence: str

    def within(self) -> bool | None:
        if self.measured is None:
            return None
        return self.measured <= self.limit if self.op == "<=" else self.measured == self.limit


def _T(tid, wid, field, dim, measure, op, limit, unit, owner, day, reaction, measured, evidence):
    return Tolerance(tid, wid, field, dim, measure, op, limit, unit, owner, dt.date(2027, 11, day), reaction,
                     measured, evidence)


W, M, J, JT, O = "Walt Brubaker", "Marcus Odell", "Joanna Kessler", "Javier Trevino", "Owen Brandt"
PLANT_NAMES = "plant names not on the approved plant list (ref_plant, 26 plants)"

# ---------------------------------------------------------------------------
# A5's last-movement dates (Worked scenario; seed 20261047)
# ---------------------------------------------------------------------------
CONVERSION_DEFAULT = dt.date(2027, 3, 6)       # the upgrade of P22's and P25's instances wrote this date
CONVERTED_PLANTS = ("P22", "P25")
IDLE_DAYS = 365                                 # the E&O reviewer flags stock idle for more than a year


@functools.lru_cache(maxsize=1)
def stock_lines() -> tuple[dict, ...]:
    """Stock lines the E&O reviewer reads on the register day: value at standard and the last-movement date as the
    snapshot holds it, with the true date of the last issue or receipt (known from the instance's archive)."""
    rnd = random.Random(SEED)
    out = []
    for p in rd.PLANTS:
        for i in range(rnd.randint(180, 260)):
            value = round(rnd.lognormvariate(8.2, 1.3), 2)
            true_idle = int(rnd.expovariate(1 / 210))
            true_last = rd.REGISTER_DAY - dt.timedelta(days=true_idle)
            recorded = true_last
            if p in CONVERTED_PLANTS and true_last < CONVERSION_DEFAULT and rnd.random() < 0.9:
                recorded = CONVERSION_DEFAULT       # history not migrated; conversion date written instead
            out.append({"plant": p, "line": f"{p}-{i:04d}", "value_usd": value, "true_last": true_last,
                        "recorded_last": recorded})
    return tuple(out)


def a5_last_movement() -> dict:
    lines = stock_lines()
    total = sum(x["value_usd"] for x in lines)
    defaulted = [x for x in lines if x["recorded_last"] == CONVERSION_DEFAULT and x["true_last"] != CONVERSION_DEFAULT]
    dv = sum(x["value_usd"] for x in defaulted)
    idle = lambda d: (rd.REGISTER_DAY - d).days > IDLE_DAYS
    missed = [x for x in lines if idle(x["true_last"]) and not idle(x["recorded_last"])]
    flagged_true = [x for x in lines if idle(x["true_last"])]
    return {"stock_lines": len(lines), "value_usd": round(total, 2), "defaulted_lines": len(defaulted),
            "defaulted_value_usd": round(dv, 2), "defaulted_value_pct": round(100 * dv / total, 1),
            "converted_plants": list(CONVERTED_PLANTS), "default_date": CONVERSION_DEFAULT.isoformat(),
            "idle_lines_truly": len(flagged_true), "idle_lines_missed": len(missed),
            "idle_value_missed_usd": round(sum(x["value_usd"] for x in missed), 2)}


@functools.lru_cache(maxsize=1)
def _a5_pct() -> float:
    return a5_last_movement()["defaulted_value_pct"]


TOLERANCES: tuple[Tolerance, ...] = (
    # A1 Close explainer (Walt): the board figure's explanation to finance
    _T("DQS-A1-01", "A1", "mart_inventory_net_by_plant.plant_id", "validity", "plant keys not in ref_plant", "==", 0,
       "rows", W, 1, "pause the workflow", 0, "nightly check against ref_plant"),
    _T("DQS-A1-02", "A1", "fin_manual_adjustment.reason_text", "completeness",
       "manual adjustments of $50,000 or more without a written reason", "==", 0, "rows", W, 1,
       "pause the workflow", 0, "Q3 2027 close workbook, 41 adjustments"),
    _T("DQS-A1-03", "A1", "rpt_board_inventory.group_net_inventory_usd", "precision", "figure carried to the cent",
       "==", 0, "rows", W, 1, "pause the workflow", 0, "board figure stored as numeric(18,2)"),
    _T("DQS-PL-01", "A1", "ref_plant.plant_name", "validity", PLANT_NAMES, "==", 0, "rows", M, 2,
       "fail closed per record", 0, "ref_plant against the plant list Marcus signs"),
    # A3 P19 production-planning agent (Javier)
    _T("DQS-A3-01", "A3", "ext_P19_onhand.material_id", "validity", "material ids not in P19's material master",
       "==", 0, "rows", JT, 2, "fail closed per record", 0, "nightly extract against the P19 material master"),
    _T("DQS-A3-02", "A3", "ext_P19_onhand.stor_loc", "validity", "storage locations not on P19's list (CNSG included)",
       "==", 0, "rows", JT, 2, "fail closed per record", 0, "P19 storage-location list, 14 codes"),
    _T("DQS-A3-03", "A3", "ext_P19_onhand.special_stock_ind", "consistency",
       "lines under CNSG not marked consigned, or marked consigned outside CNSG", "==", 0, "rows", JT, 2,
       "fail closed per record", 0, "cross-field rule from INV-FIN-Q and P19-OHAB"),
    _T("DQS-A3-04", "A3", "ext_P19_onhand_monday.counted_qty", "accuracy",
       "variance against the weekly blind recount of 30 bins", "<=", 1.0, "percent", JT, 2,
       "warn the owner", 0.4, "Lupe Ibarra's blind recount, last eight Mondays"),
    _T("DQS-A3-05", "A3", "ext_P19_onhand_monday.counted_qty", "precision",
       "count lines in a unit other than the base unit of measure", "==", 0, "rows", JT, 2,
       "fail closed per record", 0, "count sheet unit against the material master"),
    _T("DQS-A3-06", "A3", "ext_P19_onhand_monday.count_ts", "timeliness",
       "Mondays in the last eight when the count was not loaded by 10:00", "==", 0, "weeks", JT, 2,
       "warn the owner", 0, "load log, Mondays 6 Sep to 25 Oct 2027"),
    _T("DQS-PL-01", "A3", "ref_plant.plant_name", "validity", PLANT_NAMES, "==", 0, "rows", M, 2,
       "fail closed per record", 0, "ref_plant against the plant list Marcus signs"),
    # A4 Supplier delivery chaser (Joanna; receipts and plants Marcus)
    _T("DQS-A4-01", "A4", "fct_po_line.po_number", "uniqueness", "open (po_number, po_line) pairs held more than once",
       "==", 0, "rows", J, 3, "fail closed per record", 0, "warehouse check, 4,180 open lines"),
    _T("DQS-A4-01", "A4", "fct_po_line.po_line", "uniqueness", "open (po_number, po_line) pairs held more than once",
       "==", 0, "rows", J, 3, "fail closed per record", 0, "warehouse check, 4,180 open lines"),
    _T("DQS-A4-02", "A4", "fct_po_line.supplier_id", "validity", "supplier ids not in dim_supplier", "==", 0, "rows",
       J, 3, "fail closed per record", 0, "warehouse check against dim_supplier"),
    _T("DQS-A4-03", "A4", "fct_po_line.confirmed_date", "completeness", "open lines without a confirmed date", "<=",
       2.0, "percent", J, 3, "fail closed per record", None, "A4 dry run (readiness.a4_dry_run)"),
    _T("DQS-A4-04", "A4", "fct_po_line.confirmed_date", "accuracy",
       "confirmed dates equal to the PO date (placeholders)", "<=", 0.5, "percent", J, 3, "fail closed per record",
       None, "labelled sample, 300 open lines"),
    _T("DQS-A4-05", "A4", "fct_po_line.ordered_qty", "validity", "ordered quantities of zero or less", "==", 0, "rows",
       J, 3, "fail closed per record", 0, "warehouse check"),
    _T("DQS-A4-06", "A4", "fct_po_line.open_qty", "consistency",
       "open lines where open quantity is not ordered less received (17 change-capture plants)", "==", 0, "rows", J, 3,
       "fail closed per record", 0, "warehouse check"),
    _T("DQS-A4-07", "A4", "dim_supplier_contact_v.supplier_name", "completeness", "suppliers with open lines and no name",
       "==", 0, "rows", J, 3, "fail closed per record", 0, "view check, 612 suppliers with open lines"),
    _T("DQS-A4-08", "A4", "dim_supplier_contact_v.contact_name", "completeness",
       "suppliers with open lines and no contact name", "<=", 1.0, "percent", J, 3, "fail closed per record", 0.7,
       "view check, 612 suppliers with open lines"),
    _T("DQS-A4-09", "A4", "dim_supplier_contact_v.contact_email", "validity", "malformed addresses", "<=", 0.5,
       "percent", J, 3, "fail closed per record", 0.2, "pattern check, 612 suppliers"),
    _T("DQS-A4-10", "A4", "dim_supplier_contact_v.contact_email", "accuracy",
       "chase emails returned undelivered in the last 90 days", "<=", 1.0, "percent", J, 3, "warn the owner", None,
       "mail system bounce log (not yet connected)"),
    _T("DQS-A4-11", "A4", "dim_supplier_contact_v.preferred_language", "completeness",
       "suppliers with no language (English is used)", "<=", 10.0, "percent", J, 3, "warn the owner", 4.4,
       "view check, 612 suppliers"),
    _T("DQS-A4-12", "A4", "fct_po_receipt.received_qty", "accuracy",
       "receipt lines reversed as posting errors in the last 90 days", "<=", 0.5, "percent", M, 4, "warn the owner", 0.3,
       "receipt reversals, 26 plants"),
    _T("DQS-A4-13", "A4", "fct_po_receipt.receipt_ts", "validity", "receipt times in the future or before the PO date",
       "==", 0, "rows", M, 4, "fail closed per record", 0, "warehouse check"),
    _T("DQS-PL-01", "A4", "ref_plant.plant_name", "validity", PLANT_NAMES, "==", 0, "rows", M, 2,
       "fail closed per record", 0, "ref_plant against the plant list Marcus signs"),
    _T("DQS-PL-02", "A4", "ref_plant.dock_calendar_id", "completeness", "plants without a dock calendar", "==", 0, "rows",
       M, 4, "pause the workflow", 0, "26 plants"),
    # A5 Excess-and-obsolete reviewer (Walt; quarter-end gross Owen)
    _T("DQS-A5-01", "A5", "wh_inv_snapshot_daily.qty", "accuracy", "quarter-end count variance, value weighted", "<=",
       0.5, "percent of value", W, 4, "pause the workflow", 0.3, "Q3 2027 cycle counts, 26 plants"),
    _T("DQS-A5-02", "A5", "wh_inv_snapshot_daily.std_cost_usd", "validity", "lines with zero or missing standard cost",
       "<=", 0.1, "percent of value", W, 4, "fail closed per record", 0.0, "snapshot check"),
    _T("DQS-A5-03", "A5", "wh_inv_snapshot_daily.std_cost_usd", "precision", "unit costs held to fewer than 4 decimals",
       "==", 0, "rows", W, 4, "fail closed per record", 0, "snapshot holds numeric(18,4)"),
    _T("DQS-A5-04", "A5", "wh_inv_snapshot_daily.material_id", "validity", "material ids not in the material master",
       "==", 0, "rows", W, 4, "fail closed per record", 0, "snapshot check"),
    _T("DQS-A5-05", "A5", "wh_inv_snapshot_daily.plant_id", "validity", "plant keys not in ref_plant", "==", 0, "rows",
       W, 4, "fail closed per record", 0, "snapshot check"),
    _T("DQS-A5-06", "A5", "wh_inv_snapshot_daily.special_stock_ind", "consistency",
       "consigned stock (K, or CNSG at P19) counted as owned", "==", 0, "rows", W, 4, "fail closed per record", 0,
       "INV-FIN-Q rule applied to the snapshot"),
    _T("DQS-A5-07", "A5", "wh_inv_snapshot_daily.last_movement_date", "accuracy",
       "value of lines whose last-movement date is a conversion default", "<=", 0.5, "percent of value", W, 4,
       "pause the workflow", None, "P22 and P25 archives (quality_contract.a5_last_movement)"),
    _T("DQS-A5-08", "A5", "stg_inventory_q_end.gross_value_usd", "consistency",
       "unexplained difference to the general ledger inventory accounts", "==", 0.0, "USD", O, 4,
       "pause the workflow", 0.0, "Q3 2027 reconciliation"),
)


def _measured(t: Tolerance) -> float | None:
    """Measurements computed by the kit rather than written by hand."""
    if t.tid == "DQS-A4-03":
        return rd.a4_dry_run()["without_confirmed_date_pct"]
    if t.tid == "DQS-A4-04":
        return contract_result()["placeholder_pct"]
    if t.tid == "DQS-A5-07":
        return _a5_pct()
    return t.measured


@functools.lru_cache(maxsize=1)
def tolerances() -> tuple[Tolerance, ...]:
    return tuple(replace(t, measured=_measured(t)) for t in TOLERANCES)


def tolerance_problems(ts=None) -> list[str]:
    """The template's rules: the decision's owner sets every tolerance; nobody in the data teams may; every
    tolerance names its dimension, unit and reaction."""
    ts = ts if ts is not None else tolerances()
    owners = {w.wid: w.owner for w in rd.WORKFLOWS}
    out = []
    for t in ts:
        if t.owner in TEAM:
            out.append(f"{t.tid} {t.field}: set by {t.owner}, who keeps the data, not the decision")
        if t.dimension not in DIMENSIONS:
            out.append(f"{t.tid}: '{t.dimension}' is not one of the seven dimensions")
        if t.reaction not in REACTIONS:
            out.append(f"{t.tid}: reaction '{t.reaction}' is not one of {REACTIONS}")
        if t.op not in ("<=", "=="):
            out.append(f"{t.tid}: operator {t.op}")
        field_owner = rd.owner_of(next(f for f in rd.FIELDS if f.wid == t.wid and f.field == t.field))
        if t.owner not in (owners[t.wid], field_owner):
            out.append(f"{t.tid}: {t.owner} owns neither the decision ({owners[t.wid]}) nor the field ({field_owner})")
    return out


# ---------------------------------------------------------------------------
# The register re-run with the tolerances
# ---------------------------------------------------------------------------
DEFERRED = ("A2", "DA")   # redesigns due at the November Design gate; tolerances set for the redesigned use


def _cell(ts: list[Tolerance]) -> tuple[str, str] | None:
    if not ts:
        return None
    w = [t.within() for t in ts]
    txt = "; ".join(f"{t.tid} {t.dimension} {t.measure} {t.op} {t.limit:g} {t.unit}: "
                    f"{'not yet checked' if t.measured is None else f'measured {t.measured:g}'}" for t in ts)
    if False in w:
        return "red", txt
    if None in w:
        return "amber", txt
    return "green", txt


def register_after(ts=None) -> tuple[dict, ...]:
    ts = ts if ts is not None else tolerances()
    rows = []
    for f, r in zip(rd.FIELDS, rd.register()):
        mine = [t for t in ts if t.wid == f.wid and t.field == f.field]
        cell = _cell(mine)
        if cell is None:
            rows.append(dict(r))
            continue
        cells = dict(r["cells"], quality=cell[0])
        reasons = dict(r["reasons"], quality=cell[1])
        rows.append(dict(r, cells=cells, reasons=reasons, status=rd._worst(cells.values())))
    return tuple(rows)


def asked() -> dict:
    """Which quality cells the owners were asked to settle by 5 November, and which wait for a redesign."""
    before = rd.register()
    waiting = [r for r in before if r["cells"]["quality"] == "amber"]
    ask = [r for r in waiting if r["workflow"] not in DEFERRED]
    deferred = [r for r in waiting if r["workflow"] in DEFERRED]
    return {"waiting_on_2027_10_20": len(waiting), "asked": len(ask), "deferred_to_redesign": len(deferred),
            "asked_by_owner": dict(Counter(r["owner"] for r in ask).most_common()),
            "deferred_by_owner": dict(Counter(r["owner"] for r in deferred).most_common())}


def quality_before_after() -> dict:
    b, a = rd.cells_by_column(rd.register())["quality"], rd.cells_by_column(register_after())["quality"]
    pb, pa = rd.per_workflow(rd.register()), rd.per_workflow(register_after())
    return {"quality_before": b, "quality_after": a,
            "per_workflow_before": {k: [v["green"], v["amber"], v["red"]] for k, v in pb.items()},
            "per_workflow_after": {k: [v["green"], v["amber"], v["red"]] for k, v in pa.items()},
            "without_red_before": sum(1 for v in pb.values() if not v["red"]),
            "without_red_after": sum(1 for v in pa.values() if not v["red"]),
            "newly_red": [(r["workflow"], r["field"]) for r0, r in zip(rd.register(), register_after())
                          if r["status"] == "red" and r0["status"] != "red"],
            "all_green_workflows": [k for k, v in pa.items() if v["fields"] == v["green"]]}


def tolerance_summary() -> dict:
    ts = tolerances()
    w = Counter("not yet checked" if t.within() is None else "within" if t.within() else "breach" for t in ts)
    return {"entries": len(ts), "distinct_ids": len({t.tid for t in ts}), "rows_covered": len({(t.wid, t.field) for t in ts}),
            "by_dimension": dict(Counter(t.dimension for t in ts)), "by_owner": dict(Counter(t.owner for t in ts).most_common()),
            "by_reaction": dict(Counter(t.reaction for t in ts)), "results": dict(w),
            "breaches": [(t.tid, t.field, t.measured, t.op, t.limit, t.unit) for t in ts if t.within() is False],
            "not_yet_checked": [(t.tid, t.field) for t in ts if t.within() is None],
            "shared_across_uses": sorted({t.tid for t in ts if sum(1 for u in ts if u.tid == t.tid and u.field == t.field) > 1})}


def dimensions_by_decision() -> dict:
    """The grid: for each workflow that proceeds, which dimensions carry a tolerance, and the result."""
    out = {}
    for wid in ("A1", "A3", "A4", "A5"):
        row = {}
        for d in DIM_ORDER:
            ts = [t for t in tolerances() if t.wid == wid and t.dimension == d]
            if not ts:
                row[d] = None
                continue
            w = [t.within() for t in ts]
            row[d] = {"tolerances": len(ts), "result": "breach" if False in w else "not yet checked" if None in w else "within",
                      "example": f"{ts[0].measure} {ts[0].op} {ts[0].limit:g} {ts[0].unit}"}
        out[wid] = row
    # existing tolerances from Chapter 18 (bridge, Monday count) appear in the register's own reasons
    return out


def same_field_two_decisions() -> dict:
    """wh_inv_snapshot_daily.qty: one column, a tolerance for the E&O review, none yet for the redesigned uses."""
    f = "wh_inv_snapshot_daily.qty"
    return {r["workflow"]: {"quality": r["cells"]["quality"], "reason": r["reasons"]["quality"]}
            for r in register_after() if r["field"] == f}


# ---------------------------------------------------------------------------
# Issue types mapped to dimensions and consequences
# ---------------------------------------------------------------------------
ISSUE_TYPES = (
    ("table", "late arrival", "timeliness", "receipts at nine plants arrive a day late; A4 chases deliveries already signed for"),
    ("table", "schema change", "validity", "a renamed column breaks a check silently; the field reads empty"),
    ("table", "untraceable change", "consistency", "a table rewritten in place; yesterday's figure cannot be reproduced"),
    ("row", "incomplete rows", "completeness", "460 open lines without a confirmed date are never chased"),
    ("row", "duplicate rows", "uniqueness", "one PO line chased twice; the supplier gets two emails"),
    ("row", "temporal inconsistency", "timeliness", "a receipt time earlier than its PO date; lead time negative"),
    ("value", "missing values", "completeness", "a manual adjustment without a reason; the close explainer cannot explain it"),
    ("value", "incorrect values", "accuracy", "last-movement dates written as the conversion date; idle stock looks active"),
    ("value", "invalid values", "validity", "a malformed contact email; the chase goes nowhere"),
    ("value", "imprecise values", "precision", "bar stock counted in feet against a unit of each; quantity off by the bar length"),
    ("multi", "relational failures", "consistency", "a PO line pointing at a supplier record that was merged away"),
    ("multi", "inconsistent sources", "consistency", "the snapshot and the quarter-end table disagree; two inventory figures"),
)


def issue_map() -> dict:
    return {"rows": [{"level": a, "issue": b, "dimension": c, "consequence": d} for a, b, c, d in ISSUE_TYPES],
            "by_level": dict(Counter(a for a, *_ in ISSUE_TYPES)),
            "by_dimension": dict(Counter(c for _, _, c, _ in ISSUE_TYPES))}


# ---------------------------------------------------------------------------
# The supplier chaser's quality contract and its labelled cases
# ---------------------------------------------------------------------------
SAMPLE_N = 300
LABELLER = "Denise Okafor"
LABELLED_ON = dt.date(2027, 11, 2)   # Tue
CHECKS = (
    ("C1", "completeness", "confirmed date present"),
    ("C2", "validity", "contact email well formed"),
    ("C3", "uniqueness", "one open line per (po_number, po_line)"),
    ("C4", "timeliness", "receipts for the line's plant as of within 2 h of the read"),
    ("C5", "accuracy", "confirmed date after the PO date and within the plausibility limit"),
)
PLAUSIBILITY_DAYS = 240       # Joanna's limit for C5, chosen from the sweep for automatic chases
DEFECTS = ("missing date", "placeholder date", "year typo", "malformed email", "duplicate line",
           "received since as-of", "re-promised by email")


@functools.lru_cache(maxsize=1)
def labelled_sample() -> tuple[dict, ...]:
    """300 open lines drawn from the 4,180 on 20 October, each with the facts a check can see and the label Denise
    Okafor gave after asking the buyer (defect or not, and which)."""
    rnd = random.Random(SEED + 1)
    lines = rd.po_lines()
    pick = rnd.sample(range(len(lines)), SAMPLE_N)
    out = []
    for k, i in enumerate(pick):
        x = lines[i]
        po_date = rd.REGISTER_DAY - dt.timedelta(days=rnd.randint(10, 120))
        defects = []
        conf = x["confirmed_date"]
        lead = None
        long_lead = False
        if conf is None:
            defects.append("missing date")
        else:
            u = rnd.random()
            if u < 0.035:
                defects.append("placeholder date")
                lead = 0
            elif u < 0.075:
                defects.append("year typo")
                lead = rnd.randint(180, 420)
            elif u < 0.15:
                long_lead = True                       # castings and forgings: genuine long lead times
                lead = rnd.randint(90, 330)
            else:
                lead = rnd.randint(7, 90)
            if rnd.random() < 0.025 and not defects:
                defects.append("re-promised by email")   # nothing in the data shows it
        email_ok = rnd.random() > 0.01
        if not email_ok:
            defects.append("malformed email")
        dup = rnd.random() < 0.006
        if dup:
            defects.append("duplicate line")
        if x["received_in_gap"]:
            defects.append("received since as-of")
        out.append({"case": f"LC-{k + 1:03d}", "po_line": x["po_line"], "plant": x["plant"], "nightly": x["nightly"],
                    "has_date": conf is not None, "lead_days": lead, "long_lead": long_lead, "email_ok": email_ok,
                    "duplicate": dup, "defects": tuple(defects), "label": "defect" if defects else "good"})
    return tuple(out)


def run_check(cid: str, x: dict, limit: int = PLAUSIBILITY_DAYS) -> bool:
    """True if the check flags the line (holds it back from an automatic chase)."""
    if cid == "C1":
        return not x["has_date"]
    if cid == "C2":
        return not x["email_ok"]
    if cid == "C3":
        return x["duplicate"]
    if cid == "C4":
        return x["nightly"]          # the check can only see the plant's as-of time, not which line was received
    if cid == "C5":
        return x["has_date"] and (x["lead_days"] <= 0 or x["lead_days"] > limit)
    raise KeyError(cid)


def _confusion(flags, labels) -> dict:
    c = Counter((f, l) for f, l in zip(flags, labels))
    return {"tp": c[(True, "defect")], "fp": c[(True, "good")], "fn": c[(False, "defect")], "tn": c[(False, "good")]}


@functools.lru_cache(maxsize=8)
def contract_result(limit: int = PLAUSIBILITY_DAYS, checks: tuple[str, ...] = ("C1", "C2", "C3", "C4", "C5")) -> dict:
    s = labelled_sample()
    labels = [x["label"] for x in s]
    per = {}
    for cid, dim, text in CHECKS:
        if cid not in checks:
            continue
        flags = [run_check(cid, x, limit) for x in s]
        conf = _confusion(flags, labels)
        caught = Counter(d for x, f in zip(s, flags) if f for d in x["defects"])
        per[cid] = {"dimension": dim, "check": text, **conf, "flagged": sum(flags), "defects_caught": dict(caught)}
    union = [any(run_check(c, x, limit) for c in checks) for x in s]
    tot = _confusion(union, labels)
    missed = Counter(d for x, f in zip(s, union) if not f for d in x["defects"])
    fp_why = Counter("nightly plant" if x["nightly"] else "long lead" if x["long_lead"] else "other"
                     for x, f in zip(s, union) if f and x["label"] == "good")
    by_defect = Counter(d for x in s for d in x["defects"])
    return {"labelled_by": LABELLER, "labelled_on": LABELLED_ON.isoformat(), "sample": len(s),
            "defective": labels.count("defect"), "good": labels.count("good"), "defects_by_kind": dict(by_defect),
            "plausibility_days": limit, "per_check": per, "contract": tot,
            "missed_by_kind": dict(missed), "false_positives_by_reason": dict(fp_why),
            "placeholder_pct": round(100 * by_defect["placeholder date"] / sum(1 for x in s if x["has_date"]), 1)}


def contract_by_use() -> dict:
    """After Joanna's decision: automatic chases at the 17 change-capture plants (C1 to C5, limit 240 days) and drafts
    for buyer review at the nine nightly plants (C4 no longer holds a line back; the buyer sees every draft)."""
    s = labelled_sample()
    out = {}
    for use, pred, checks, lim in (("automatic chase (17 plants)", lambda x: not x["nightly"], ("C1", "C2", "C3", "C5"), PLAUSIBILITY_DAYS),
                                   ("draft for buyer review (9 plants)", lambda x: x["nightly"], ("C1", "C2", "C3", "C5"),
                                    DRAFT_PLAUSIBILITY_DAYS)):
        xs = [x for x in s if pred(x)]
        flags = [any(run_check(c, x, lim) for c in checks) for x in xs]
        conf = _confusion(flags, [x["label"] for x in xs])
        missed = Counter(d for x, f in zip(xs, flags) if not f for d in x["defects"])
        out[use] = {"lines": len(xs), "defective": sum(x["label"] == "defect" for x in xs), "plausibility_days": lim,
                    **conf, "missed_by_kind": dict(missed)}
    return out


DRAFT_PLAUSIBILITY_DAYS = 330   # chosen from the sweep for the draft use

COSTS = {   # Joanna's minutes per case (Worked scenario): a held good line costs a buyer's check;
            # a defect that goes out costs the unwinding of a wrong chase, or a buyer's catch at review
    "automatic chase": {"fp_minutes": 6, "fn_minutes": 45},
    "draft for buyer review": {"fp_minutes": 6, "fn_minutes": 8},
}
SWEEP = (60, 90, 120, 150, 180, 210, 240, 270, 300, 330, 365, 420)


def cost_sweep() -> dict:
    """Expected minutes per 1,000 open lines from C5 alone at each plausibility limit, for each use. Only the cases
    the limit decides are counted: long-lead lines (false positive if held) and year typos (false negative if
    passed)."""
    s = labelled_sample()
    out = {}
    for use, c in COSTS.items():
        pts = []
        for lim in SWEEP:
            fp = sum(1 for x in s if x["long_lead"] and x["lead_days"] > lim)
            fn = sum(1 for x in s if "year typo" in x["defects"] and x["lead_days"] <= lim)
            minutes = (fp * c["fp_minutes"] + fn * c["fn_minutes"]) * 1000 / len(s)
            pts.append({"limit_days": lim, "fp": fp, "fn": fn, "minutes_per_1000": round(minutes, 1)})
        best = min(pts, key=lambda p: (p["minutes_per_1000"], p["limit_days"]))
        out[use] = {"costs": c, "points": pts, "best_limit_days": best["limit_days"],
                    "best_minutes_per_1000": best["minutes_per_1000"]}
    return out


def miss_cost_sensitivity(fn_minutes=(8, 15, 30, 45, 60), fp_minutes: int = 6) -> list[dict]:
    """Best plausibility limit as the cost of a missed defect changes (Exercise 6): the minimum can only stay or
    move to a more permissive limit as a miss gets cheaper."""
    s = labelled_sample()
    out = []
    for m in fn_minutes:
        pts = []
        for lim in SWEEP:
            fp = sum(1 for x in s if x["long_lead"] and x["lead_days"] > lim)
            fn = sum(1 for x in s if "year typo" in x["defects"] and x["lead_days"] <= lim)
            pts.append(((fp * fp_minutes + fn * m) * 1000 / len(s), lim))
        best = min(pts)
        out.append({"miss_minutes": m, "best_limit_days": best[1], "best_minutes_per_1000": round(best[0], 1),
                    "minutes_per_1000_at_330": round(dict((l, v) for v, l in pts)[330], 1)})
    return out


CONTRACT_ID = "HAL-QC-A4-001"


def labelled_cases() -> list[dict]:
    """Ten cases the contract keeps as tests: what each check must do, including the misses it is known to make."""
    s = labelled_sample()
    want = (("missing date", "C1 flags; never chased; routed to the buyer", "true positive"),
            ("placeholder date", "C5 flags (lead 0 days)", "true positive"),
            ("year typo", "C5 flags if lead > limit", "true positive at the chosen limit"),
            ("malformed email", "C2 flags", "true positive"),
            ("duplicate line", "C3 flags", "true positive"),
            ("received since as-of", "C4 flags every line at a nightly plant", "true positive"),
            ("re-promised by email", "no check can see it; chased on the old date", "false negative, accepted, owner informed"))
    out = []
    for d, expect, kind in want:
        x = next((x for x in s if d in x["defects"]), None)
        if x is not None:
            out.append({"case": x["case"], "label": f"defect: {d}", "expected": expect, "kind": kind,
                        "flagged_by": [c for c, *_ in CHECKS if run_check(c, x)]})
    for why, pred, expect in (("long lead", lambda x: x["long_lead"] and x["lead_days"] > PLAUSIBILITY_DAYS,
                               "C5 flags a genuine long lead; buyer confirms in 6 minutes"),
                              ("nightly plant", lambda x: x["nightly"] and x["label"] == "good",
                               "C4 holds a good line at a nightly plant")):
        x = next((x for x in s if pred(x)), None)
        if x is not None:
            out.append({"case": x["case"], "label": f"good ({why})", "expected": expect, "kind": "false positive, accepted",
                        "flagged_by": [c for c, *_ in CHECKS if run_check(c, x)]})
    good = next(x for x in s if x["label"] == "good" and not any(run_check(c, x) for c, *_ in CHECKS))
    out.append({"case": good["case"], "label": "good", "expected": "no check flags; chased on its date", "kind": "true negative",
                "flagged_by": []})
    return out


def contract_yaml() -> str:
    """The contract's quality section in ODCS v3 form (library and sql rules), with Halden's custom properties."""
    def q(id_, dim, desc, body, impact, sev):
        lines = [f"      - id: {id_}", f"        dimension: {ODCS_DIMENSION[dim]}", f"        description: \"{desc}\""]
        lines += [f"        {b}" for b in body]
        lines += [f"        severity: {sev}", f"        businessImpact: \"{impact}\"",
                  "        customProperties:", "          - property: dqsDimension", f"            value: {dim}",
                  "          - property: owner", f"            value: {J}"]
        return lines
    out = ["apiVersion: v3.2.0", "kind: DataContract", f"id: {CONTRACT_ID}", "name: Supplier delivery chaser, quality",
           "version: 1.0.0", "status: draft", "schema:", "  - name: fct_po_line", "    properties:",
           "      - name: confirmed_date", "        quality:"]
    out += ["  " + l for l in q("DQS-A4-03", "completeness", "Open lines without a confirmed date",
                               ["metric: nullValues", "mustBeLessOrEqualTo: 2.0", "unit: percent"],
                               "line cannot be chased on a date; buyer chases by hand", "error")]
    out += ["  " + l for l in q("DQS-A4-04", "accuracy", "Confirmed date equal to PO date (placeholder)",
                               ["type: sql", "query: |", "  SELECT 100.0 * SUM(CASE WHEN confirmed_date = po_date THEN 1 ELSE 0 END)",
                                "         / NULLIF(SUM(CASE WHEN confirmed_date IS NOT NULL THEN 1 ELSE 0 END), 0) FROM {object}",
                                "mustBeLessOrEqualTo: 0.5", "unit: percent"],
                               "chase sent on a date nobody promised", "error")]
    out += ["  - name: dim_supplier_contact_v", "    properties:", "      - name: contact_email", "        quality:"]
    out += ["  " + l for l in q("DQS-A4-09", "validity", "Malformed contact email",
                               ["metric: invalidValues", "arguments:", "  pattern: '^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$'",
                                "mustBeLessOrEqualTo: 0.5", "unit: percent"],
                               "chase cannot be delivered", "error")]
    out += ["customProperties:", "  - property: labelledCases", f"    value: \"{SAMPLE_N} lines labelled by {LABELLER}, {LABELLED_ON.isoformat()}\"",
            "  - property: plausibilityDays", f"    value: {PLAUSIBILITY_DAYS}"]
    return "\n".join(out) + "\n"


def dqs_markdown() -> str:
    lines = ["# HAL-DQS-001 Data Quality Specification, v1.0", "",
             f"Template signed {TEMPLATE_SIGNED.isoformat()}; tolerances set by the decisions' owners by {OWNERS_BY.isoformat()}.",
             "Worked scenario (halden-kit v0.1.0, haldenkit.quality_contract).", "", "## Rules", "",
             "- One entry per field, per dimension, per decision. The decision's owner (or the field's owner, for that decision) sets the tolerance; nobody in the data teams does.",
             "- Every entry names a dimension, a measure, a limit with its unit, the evidence for the latest check and the reaction when it is breached.",
             "- A breach turns the register's quality cell red; a tolerance with no check yet keeps it amber.", "",
             "## Entries", "", "| id | workflow | field | dimension | measure | limit | owner | reaction | latest |",
             "|---|---|---|---|---|---|---|---|---|"]
    for t in tolerances():
        latest = "not yet checked" if t.measured is None else f"{t.measured:g}"
        lines.append(f"| {t.tid} | {t.wid} | `{t.field}` | {t.dimension} | {t.measure} | {t.op} {t.limit:g} {t.unit} | "
                     f"{t.owner} | {t.reaction} | {latest} |")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Joanna's decision, Copperfield, injections, Scoreboard
# ---------------------------------------------------------------------------
def a4_decision() -> dict:
    d = rd.a4_dry_run()
    return {"date": OWNERS_BY.isoformat(), "by": J,
            "decision": "automatic chases at the 17 change-capture plants; chases at the nine nightly plants become drafts for buyer review, a separate use with its own register rows",
            "confirmed_date": f"tolerance kept at 2.0%; measured {d['without_confirmed_date_pct']}% ({d['without_confirmed_date']} of {d['open_lines']}); red; lines without a date are never chased",
            "plausibility_days": PLAUSIBILITY_DAYS, "draft_use_best_limit_days": cost_sweep()["draft for buyer review"]["best_limit_days"]}


def copperfield() -> dict:
    """Copperfield Dairy, November 2027: Dana's three tolerances for the borrowing-base certificate (Worked scenario)."""
    return {"owner": "Dana Whitfield", "decision": "the monthly borrowing-base certificate Paul Brenner signs for the bank",
            "tolerances": [
                {"field": "bill-and-hold quantity", "dimension": "consistency", "tolerance": "agrees with Dana's register to the case",
                 "October": "within (0 cases)"},
                {"field": "lot age at month-end", "dimension": "timeliness", "tolerance": "lot dates final by day 2",
                 "October": "breach (corrections to day 5)"},
                {"field": "eligible inventory value", "dimension": "accuracy",
                 "tolerance": "differs from the ERP valuation by no more than $5,000", "October": "within ($1,240)"}],
            "decision_taken": "certificate moved to day 6 by agreement with the bank; lot-age line drafted after day 5",
            "minutes_per_month_added": 30}


SNAPSHOT_COLUMNS_A5 = 7   # the seven snapshot columns the E&O reviewer reads


def inject_one_tolerance() -> dict:
    """A single table-level tolerance for the snapshot, for every use: a quality score of at least 98% of checked
    cells passing (the share of cells across the seven columns A5 reads, every row)."""
    lines = stock_lines()
    bad_rows = sum(1 for x in lines if x["recorded_last"] == CONVERSION_DEFAULT and x["true_last"] != CONVERSION_DEFAULT)
    cells = len(lines) * SNAPSHOT_COLUMNS_A5
    score = round(100 * (1 - bad_rows / cells), 1)
    a = a5_last_movement()
    return {"rows": len(lines), "cells_checked": cells, "cells_failing": bad_rows, "table_score_pct": score,
            "table_tolerance_pct": 98.0, "passes": score >= 98.0,
            "a5_with_per_decision_tolerance": f"{a['defaulted_value_pct']}% of value against 0.5%: breach",
            "idle_lines_missed": a["idle_lines_missed"], "idle_value_missed_usd": a["idle_value_missed_usd"]}


def inject_unlabelled() -> dict:
    """The contract tested only by its own pass rate, with no labelled cases: every check 'passes' its threshold and
    the known misses are invisible."""
    r = contract_result()
    s = labelled_sample()
    flagged = r["contract"]["tp"] + r["contract"]["fp"]
    return {"lines": len(s), "flagged": flagged, "flag_rate_pct": round(100 * flagged / len(s), 1),
            "what_an_unlabelled_contract_reports": "checks ran; flag rate within expectations",
            "what_the_labels_show": {"false_negatives": r["contract"]["fn"], "missed_by_kind": r["missed_by_kind"],
                                     "false_positives": r["contract"]["fp"], "false_positives_by_reason": r["false_positives_by_reason"]}}


def inject_team_sets() -> dict:
    """The data team writes the tolerances itself to clear the amber cells before the gate."""
    ts = tuple(replace(t, owner="Ravi Sundaram") for t in tolerances())
    probs = tolerance_problems(ts)
    return {"tolerances": len(ts), "refused": sum("who keeps the data" in p for p in probs), "first": probs[:2],
            "quality_cells_changed": 0}


def scoreboard(graph=None, names=None, registry=None) -> dict:
    out = rd.scoreboard(graph, names, registry)
    qa = quality_before_after()
    ts = tolerance_summary()
    ask = asked()
    pw = rd.per_workflow(register_after())
    out["readiness_per_workflow"] = {k: f"{v['fields']} fields: {v['green']} green, {v['amber']} amber, {v['red']} red"
                                     for k, v in pw.items()}
    out["workflows_without_red_field"] = f"{qa['without_red_after']} of {len(pw)}"
    out["quality_tolerances"] = (f"{ts['entries']} entries in HAL-DQS-001 covering {ts['rows_covered']} register rows; "
                                 f"{ts['results'].get('within', 0)} within, {ts['results'].get('breach', 0)} breach, "
                                 f"{ts['results'].get('not yet checked', 0)} not yet checked; "
                                 f"{ask['deferred_to_redesign']} cells wait for the redesigns")
    out["quality_column"] = f"{qa['quality_after'].get('green', 0)} green, {qa['quality_after'].get('amber', 0)} amber, {qa['quality_after'].get('red', 0)} red (was {qa['quality_before'].get('green', 0)}, {qa['quality_before'].get('amber', 0)}, {qa['quality_before'].get('red', 0)})"
    a = a5_last_movement()
    out["a5_blocker"] = f"accuracy on last_movement_date ({a['defaulted_value_pct']}% of value at {', '.join(CONVERTED_PLANTS)} carries the conversion date, against 0.5%)"
    r = contract_result()
    out["a4_quality_contract"] = (f"{CONTRACT_ID}: {len(CHECKS)} checks, {r['sample']} labelled lines; "
                                  f"FP {r['contract']['fp']}, FN {r['contract']['fn']}")
    able = [w for w in ("A1", "A2", "A3", "A4", "A5") if pw[w]["red"] == 0]
    out["agents_able_to_start"] = f"{len(able)} of 5 ({', '.join(able)}; A5 now has a red field)"
    return out


def run_chapter(graph=None, names=None, registry=None) -> dict:
    return {"dates": {"emails_sent": EMAILS_SENT.isoformat(), "gauge_room": GAUGE_ROOM.isoformat(),
                      "template_signed": TEMPLATE_SIGNED.isoformat(), "sessions_from": SESSIONS_FROM.isoformat(),
                      "labelled_on": LABELLED_ON.isoformat(), "owners_by": OWNERS_BY.isoformat(), "rerun": RERUN.isoformat()},
            "dimensions": {k: {"asks": v[0], "against": v[1]} for k, v in DIMENSIONS.items()},
            "mapping": {k: {"practitioner_paper_2013": v[0], "odcs": v[1], "manufacturing_set": v[2]} for k, v in MAPPING.items()},
            "unmapped_names": list(UNMAPPED_NAMES), "asked": asked(), "tolerance_summary": tolerance_summary(),
            "tolerance_problems": tolerance_problems(), "quality_before_after": quality_before_after(),
            "dimensions_by_decision": dimensions_by_decision(), "same_field_two_decisions": same_field_two_decisions(),
            "a5_last_movement": a5_last_movement(), "issue_map": issue_map(), "contract": contract_result(),
            "labelled_cases": labelled_cases(), "contract_by_use": contract_by_use(), "cost_sweep": cost_sweep(), "miss_cost_sensitivity": miss_cost_sensitivity(), "a4_decision": a4_decision(),
            "copperfield": copperfield(), "scoreboard": scoreboard(graph, names, registry)}

"""Chapter 18: the Data Readiness Register.

Every field an agent, assistant or copilot workflow reads gets one row per use, scored on six columns, each with
its own authority and its own rule:

* source       the approved definition names this field (or a parsed input to it) for the concept the workflow
               uses it to answer; a bare name that resolves to no definition, or a retired measure, is red
* freshness    the age of the oldest input on the field's lineage at the workflow's read time, against the SLA
               the workflow's owner set; the table's load time is not the field's age
* entitlement  the workflow reads under the asking person's rights, or every person it serves may see the
               field's classes; a service account that reads above its audience is red
* quality      the field's owner has set a tolerance for this decision and the latest check is within it;
               no tolerance is amber, a breach is red
* lineage      uncertainty band from Chapter 14 at column level (1 green; 2 or 3, or table level only, amber;
               4, 5 or unresolved red)
* owner        a named person has accepted the asset and, where the field carries written values such as
               descriptions, the values themselves

A field's colour is its worst cell. The red-field rule: any red field pauses the workflow at the Design gate;
amber fields pass as conditions, each with a named person and a date. No scores are averaged.

Halden is a Worked scenario. Field lists, timestamps, tolerances and the A4 dry run are written by hand or
generated with a fixed seed below. No language model is called.
"""
from __future__ import annotations

import csv
import datetime as dt
import functools
import io
import random
from collections import Counter
from dataclasses import dataclass, replace

from . import governance as g
from . import observed as ob
from . import semantic_model as sm
from . import sensitive as se

SEED = 20261046
HANDED_OVER = dt.date(2027, 10, 4)      # Mon: Elena hands the register to Ravi Sundaram
RULES_WRITTEN = dt.date(2027, 10, 6)    # Wed: Ravi writes the six rules with each column's authority
VIEW_APPROVED = dt.date(2027, 10, 12)   # Tue: Joanna approves the contact view without bank columns
VIEW_BUILT = dt.date(2027, 10, 13)      # Wed: Tomas Ortega builds dim_supplier_contact_v
RECEIPTS_OWNED = dt.date(2027, 10, 18)  # Mon: Marcus Odell accepts fct_po_receipt
REGISTER_DAY = dt.date(2027, 10, 20)    # Wed: first full run of the register, each workflow at its read time
DESIGN_REVIEW = dt.date(2027, 10, 21)   # Thu: arc 4 Design review, Carl chairs; paused
JOANNA_BY = dt.date(2027, 11, 5)        # Fri: Joanna's decision on A4's scope is due

COLUMNS = ("source", "freshness", "entitlement", "quality", "lineage", "owner")
COLOURS = ("green", "amber", "red")
AUTHORITY = {
    "source": "the owner of the approved definition the field answers (definitions register)",
    "freshness": "the workflow's owner sets the SLA; Ravi Sundaram's team measures the age",
    "entitlement": "Neil Hartmann (access policy) with Ingrid Solberg (classes, HAL-STD-CLS-001)",
    "quality": "the field's owner sets the tolerance for this decision",
    "lineage": "LIN-014 uncertainty bands (Ravi Sundaram's team)",
    "owner": "the owner register (S6 acceptances)",
}
CONF = se.CONF
SENS = se.SENS


@dataclass(frozen=True)
class Workflow:
    wid: str
    name: str
    owner: str
    audience: str
    ceiling: tuple[str, str]      # highest confidentiality and sensitivity every person served may see
    access: str                   # "service" (one account for everyone) or "on behalf" (the asker's own rights)
    reads_at: dt.time             # when it reads, on the register day
    kind: str                     # agent | assistant


WORKFLOWS = (
    Workflow("A1", "Close explainer", "Walt Brubaker", "Manufacturing Finance and group finance",
             ("confidential", "none"), "service", dt.time(9, 0), "agent"),
    Workflow("A2", "Board question assistant", "Carl Henriksen", "board members and the executive office",
             ("confidential", "none"), "service", dt.time(8, 0), "agent"),
    Workflow("A3", "P19 production-planning agent", "Javier Trevino", "P19 planners",
             ("internal", "none"), "service", dt.time(5, 0), "agent"),
    Workflow("A4", "Supplier delivery chaser", "Joanna Kessler", "buyers in Procurement, and each supplier for its own lines",
             ("internal", "personal"), "service", dt.time(8, 0), "agent"),
    Workflow("A5", "Excess-and-obsolete reviewer", "Walt Brubaker", "Manufacturing Finance",
             ("confidential", "none"), "service", dt.time(7, 0), "agent"),
    Workflow("DA", "Data assistant (arc 4)", "Carl Henriksen", "all employees",
             ("internal", "none"), "service", dt.time(8, 0), "assistant"),
)
WF = {w.wid: w for w in WORKFLOWS}


@dataclass(frozen=True)
class Field:
    wid: str
    field: str                    # table.column
    system: str
    used_for: str                 # what the workflow uses it to answer or do
    concept: str | None = None    # business concept resolved through the definitions register
    source: str = "named"         # named | parsed input | copy | retired | (resolved from concept)
    as_of: dt.datetime | None = None    # newest complete data on the oldest input along its lineage
    loaded_at: dt.datetime | None = None  # when the table itself was last written (the table clock)
    sla_hours: float | None = None
    period_final: bool | None = None    # period-end data: final for the period asked about
    classes: tuple[str, str] | None = None   # (confidentiality, sensitivity); None: from the sensitive register
    grant_reviewed: bool = True
    tolerance_by: str | None = None
    tolerance: str | None = None
    check: str | None = None      # within | breach (latest check against the tolerance)
    band: int = 1                 # Chapter 14 uncertainty band; 0 = unresolved
    column_level: bool = True
    owner: str | None = "table"   # "table": take the asset's owner; None: nobody
    values_accepted: bool = True  # for written values (descriptions): has a named person accepted them?


D = dt.datetime
DAY = REGISTER_DAY


def _at(h: int, m: int = 0, days: int = 0) -> dt.datetime:
    return D(DAY.year, DAY.month, DAY.day, h, m) + dt.timedelta(days=days)


BRIDGE = ("Walt Brubaker", "quarter-end bridge: unexplained $0.00", "within")
Q3_FINAL = dict(period_final=True)
NIGHT = dict(as_of=_at(0, 0), loaded_at=_at(2, 40), sla_hours=24)
CDC = dict(as_of=_at(7, 45), loaded_at=_at(7, 45), sla_hours=2)
RECEIPTS = dict(as_of=_at(6, 0, days=-1), loaded_at=_at(7, 24), sla_hours=2)

FIELDS: tuple[Field, ...] = (
    # A1 Close explainer: explains the quarter-end inventory figure (INV-FIN-Q) to finance
    Field("A1", "rpt_board_inventory.group_net_inventory_usd", "warehouse", "the board figure", "inventory, net, quarter-end",
          **Q3_FINAL, tolerance_by=BRIDGE[0], tolerance=BRIDGE[1], check=BRIDGE[2]),
    Field("A1", "mart_inventory_net_by_plant.net_inventory_usd", "warehouse", "net by plant", source="parsed input",
          **Q3_FINAL, tolerance_by=BRIDGE[0], tolerance=BRIDGE[1], check=BRIDGE[2]),
    Field("A1", "mart_inventory_net_by_plant.owned_gross_usd", "warehouse", "gross owned stock", source="parsed input",
          **Q3_FINAL, tolerance_by=BRIDGE[0], tolerance=BRIDGE[1], check=BRIDGE[2]),
    Field("A1", "mart_inventory_net_by_plant.eo_reserve_usd", "warehouse", "reserve by plant", source="parsed input",
          **Q3_FINAL, tolerance_by=BRIDGE[0], tolerance=BRIDGE[1], check=BRIDGE[2]),
    Field("A1", "mart_inventory_net_by_plant.in_transit_adj_usd", "warehouse", "in-transit adjustment", source="parsed input",
          **Q3_FINAL, tolerance_by=BRIDGE[0], tolerance=BRIDGE[1], check=BRIDGE[2]),
    Field("A1", "mart_inventory_net_by_plant.plant_id", "warehouse", "plant key", source="parsed input", **Q3_FINAL),
    Field("A1", "fin_manual_adjustment.amount_usd", "warehouse (from the close workbook)", "manual adjustments",
          source="parsed input", **Q3_FINAL, tolerance_by=BRIDGE[0], tolerance=BRIDGE[1], check=BRIDGE[2]),
    Field("A1", "fin_manual_adjustment.reason_text", "warehouse (from the close workbook)", "why each adjustment was made",
          source="parsed input", **Q3_FINAL, column_level=False),
    Field("A1", "wh_inv_reserve.eo_reserve_usd", "warehouse", "reserve detail", source="parsed input",
          **Q3_FINAL, tolerance_by=BRIDGE[0], tolerance=BRIDGE[1], check=BRIDGE[2]),
    Field("A1", "ref_plant.plant_name", "warehouse", "plant names in the explanation", source="named",
          as_of=_at(2, 40), loaded_at=_at(2, 40), sla_hours=168),
    # A2 Board question assistant: answers ad hoc "inventory" questions from the daily snapshot
    Field("A2", "wh_inv_snapshot_daily.qty", "warehouse", "inventory quantity", "inventory", **NIGHT),
    Field("A2", "wh_inv_snapshot_daily.std_cost_usd", "warehouse", "inventory value", "inventory", **NIGHT),
    Field("A2", "wh_inv_snapshot_daily.special_stock_ind", "warehouse", "owned or consigned", "inventory", **NIGHT),
    Field("A2", "wh_inv_snapshot_daily.stor_loc", "warehouse", "storage location", "inventory", **NIGHT),
    Field("A2", "wh_inv_snapshot_daily.plant_id", "warehouse", "plant", "inventory", **NIGHT),
    Field("A2", "wh_inv_snapshot_daily.snapshot_date", "warehouse", "as-of date", "inventory", **NIGHT),
    # A3 P19 production-planning agent: plans from "on-hand available to build" (P19-OHAB)
    Field("A3", "ext_P19_onhand.qty", "warehouse (nightly plant extract)", "on-hand quantity", "on-hand available to build",
          as_of=_at(23, 0, days=-1), loaded_at=_at(23, 40, days=-1), sla_hours=30,
          tolerance_by="Javier Trevino", tolerance="Monday count variance within 0.5%", check="within"),
    Field("A3", "ext_P19_onhand.material_id", "warehouse (nightly plant extract)", "material key", "on-hand available to build",
          as_of=_at(23, 0, days=-1), loaded_at=_at(23, 40, days=-1), sla_hours=30),
    Field("A3", "ext_P19_onhand.stor_loc", "warehouse (nightly plant extract)", "storage location", "on-hand available to build",
          as_of=_at(23, 0, days=-1), loaded_at=_at(23, 40, days=-1), sla_hours=30),
    Field("A3", "ext_P19_onhand.special_stock_ind", "warehouse (nightly plant extract)", "owned stock only", "on-hand available to build",
          as_of=_at(23, 0, days=-1), loaded_at=_at(23, 40, days=-1), sla_hours=30),
    Field("A3", "ext_P19_onhand_monday.counted_qty", "warehouse (Monday count load)", "Monday physical count",
          "on-hand available to build", as_of=_at(6, 5, days=-2), loaded_at=_at(9, 10, days=-2), sla_hours=168,
          classes=("internal", "none"), owner="Javier Trevino"),
    Field("A3", "ext_P19_onhand_monday.count_ts", "warehouse (Monday count load)", "when the count was taken",
          "on-hand available to build", as_of=_at(6, 5, days=-2), loaded_at=_at(9, 10, days=-2), sla_hours=168,
          classes=("internal", "none"), owner="Javier Trevino"),
    Field("A3", "ref_plant.plant_name", "warehouse", "plant name", source="named",
          as_of=_at(2, 40), loaded_at=_at(2, 40), sla_hours=168),
    # A4 Supplier delivery chaser (after the contact view, 13 Oct)
    Field("A4", "fct_po_line.po_number", "warehouse (change capture from ERP)", "which order to chase",
          "supplier on-time delivery (inbound)", **CDC, classes=("internal", "none"), owner="Joanna Kessler"),
    Field("A4", "fct_po_line.po_line", "warehouse (change capture from ERP)", "which line",
          "supplier on-time delivery (inbound)", **CDC, classes=("internal", "none"), owner="Joanna Kessler"),
    Field("A4", "fct_po_line.supplier_id", "warehouse (change capture from ERP)", "whom to chase",
          "supplier on-time delivery (inbound)", **CDC, classes=("internal", "none"), owner="Joanna Kessler"),
    Field("A4", "fct_po_line.confirmed_date", "warehouse (change capture from ERP)", "the date the supplier confirmed",
          "supplier on-time delivery (inbound)", **CDC, classes=("internal", "none"), owner="Joanna Kessler",
          tolerance_by="Joanna Kessler", tolerance="open lines without a confirmed date at most 2.0%"),
    Field("A4", "fct_po_line.ordered_qty", "warehouse (change capture from ERP)", "quantity ordered",
          "supplier on-time delivery (inbound)", **CDC, classes=("internal", "none"), owner="Joanna Kessler"),
    Field("A4", "fct_po_line.open_qty", "warehouse (derived: ordered less received)", "whether anything is still due",
          "supplier on-time delivery (inbound)", as_of=_at(6, 0, days=-1), loaded_at=_at(7, 45), sla_hours=2,
          classes=("internal", "none"), owner="Joanna Kessler"),
    Field("A4", "fct_po_receipt.received_qty", "warehouse (receipts: change capture, 17 plants; nightly extract, 9)",
          "what has arrived", "supplier on-time delivery (inbound)", **RECEIPTS, classes=("internal", "none"),
          band=2, owner="Marcus Odell"),
    Field("A4", "fct_po_receipt.receipt_ts", "warehouse (receipts: change capture, 17 plants; nightly extract, 9)",
          "when it arrived", "supplier on-time delivery (inbound)", **RECEIPTS, classes=("internal", "none"),
          band=2, owner="Marcus Odell"),
    Field("A4", "dim_supplier_contact_v.supplier_name", "warehouse (view, built 13 Oct)", "name in the email", source="named",
          as_of=_at(2, 40), loaded_at=_at(2, 40), sla_hours=24, classes=("internal", "none"), band=3, owner="Joanna Kessler"),
    Field("A4", "dim_supplier_contact_v.contact_name", "warehouse (view, built 13 Oct)", "addressee", source="named",
          as_of=_at(2, 40), loaded_at=_at(2, 40), sla_hours=24, classes=("internal", "personal"), band=3, owner="Joanna Kessler"),
    Field("A4", "dim_supplier_contact_v.contact_email", "warehouse (view, built 13 Oct)", "where the chase goes", source="named",
          as_of=_at(2, 40), loaded_at=_at(2, 40), sla_hours=24, classes=("internal", "personal"), band=3, owner="Joanna Kessler"),
    Field("A4", "dim_supplier_contact_v.preferred_language", "warehouse (view, built 13 Oct)", "language of the email",
          source="named", as_of=_at(2, 40), loaded_at=_at(2, 40), sla_hours=24, classes=("internal", "none"), band=3,
          owner="Joanna Kessler"),
    Field("A4", "ref_plant.plant_name", "warehouse", "delivery address", source="named",
          as_of=_at(2, 40), loaded_at=_at(2, 40), sla_hours=168),
    Field("A4", "ref_plant.dock_calendar_id", "warehouse", "receiving days", source="named",
          as_of=_at(2, 40), loaded_at=_at(2, 40), sla_hours=168),
    # A5 Excess-and-obsolete reviewer
    Field("A5", "wh_inv_reserve.eo_reserve_usd", "warehouse", "current reserve", "inventory, net, quarter-end",
          source="parsed input", **Q3_FINAL, tolerance_by=BRIDGE[0], tolerance=BRIDGE[1], check=BRIDGE[2]),
    Field("A5", "wh_inv_snapshot_daily.qty", "warehouse", "quantity on hand", "inventory, net, quarter-end",
          source="parsed input", **NIGHT),
    Field("A5", "wh_inv_snapshot_daily.std_cost_usd", "warehouse", "value at standard", "inventory, net, quarter-end",
          source="parsed input", **NIGHT),
    Field("A5", "wh_inv_snapshot_daily.material_id", "warehouse", "material", "inventory, net, quarter-end",
          source="parsed input", **NIGHT),
    Field("A5", "wh_inv_snapshot_daily.plant_id", "warehouse", "plant", "inventory, net, quarter-end",
          source="parsed input", **NIGHT),
    Field("A5", "wh_inv_snapshot_daily.special_stock_ind", "warehouse", "owned stock only", "inventory, net, quarter-end",
          source="parsed input", **NIGHT),
    Field("A5", "wh_inv_snapshot_daily.last_movement_date", "warehouse", "age since last movement",
          "inventory, net, quarter-end", source="parsed input", **NIGHT, column_level=False),
    Field("A5", "stg_inventory_q_end.gross_value_usd", "warehouse", "quarter-end gross", "inventory, net, quarter-end",
          source="parsed input", **Q3_FINAL),
    # DA Data assistant (arc 4): the design of 30 Sep 2027, with a preview of rows from the dataset it names
    Field("DA", "catalogue_entry.name", "catalogue", "which dataset exists", source="named",
          as_of=_at(22, 0, days=-3), loaded_at=_at(22, 0, days=-3), sla_hours=168, classes=("internal", "none"),
          owner="Hannah Voss"),
    Field("DA", "catalogue_entry.owner", "catalogue (from the owner register)", "who to ask", source="named",
          as_of=_at(22, 0, days=-3), loaded_at=_at(22, 0, days=-3), sla_hours=168, classes=("internal", "none"),
          owner="Hannah Voss"),
    Field("DA", "catalogue_entry.classes", "catalogue (from the sensitive-asset register)", "what may be shown",
          source="named", as_of=_at(22, 0, days=-3), loaded_at=_at(22, 0, days=-3), sla_hours=168,
          classes=("internal", "none"), owner="Ingrid Solberg"),
    Field("DA", "catalogue_entry.description", "catalogue (harvested by Metadata Assist)", "what the dataset holds",
          source="named", as_of=_at(22, 0, days=-3), loaded_at=_at(22, 0, days=-3), sla_hours=None,
          classes=("internal", "none"), band=2, owner="Hannah Voss", values_accepted=False),
    Field("DA", "definition.text", "definitions register", "what the concept means", source="named",
          as_of=_at(18, 0, days=-1), loaded_at=_at(18, 0, days=-1), sla_hours=24, classes=("internal", "none"),
          owner="each definition's owner"),
    Field("DA", "definition.owner", "definitions register", "who decides the concept", source="named",
          as_of=_at(18, 0, days=-1), loaded_at=_at(18, 0, days=-1), sla_hours=24, classes=("internal", "none"),
          owner="each definition's owner"),
    Field("DA", "definition.status", "definitions register", "approved or not", source="named",
          as_of=_at(18, 0, days=-1), loaded_at=_at(18, 0, days=-1), sla_hours=24, classes=("internal", "none"),
          owner="each definition's owner"),
    Field("DA", "hr_comp_band.band_cd", "warehouse (preview)", "preview rows", source="named", **NIGHT),
    Field("DA", "hr_comp_band.headcount", "warehouse (preview)", "preview rows", source="named", **NIGHT),
    Field("DA", "hr_employee_master.plant_id", "warehouse (preview)", "preview rows", source="named", **NIGHT),
    Field("DA", "hr_employee_master.termination_reason", "warehouse (preview)", "preview rows", source="named", **NIGHT),
    Field("DA", "hr_payroll_plant.overtime_hours", "warehouse (preview)", "preview rows", source="named", **NIGHT),
    Field("DA", "sd_contract_price.net_price", "warehouse (preview)", "preview rows", source="named", **NIGHT),
    Field("DA", "sd_contract_price.customer_id", "warehouse (preview)", "preview rows", source="named", **NIGHT),
    Field("DA", "contract_pricing.amount", "warehouse (preview)", "preview rows", source="named", **NIGHT),
    Field("DA", "fct_ship_line.on_time_flag", "warehouse (preview)", "on-time delivery in a preview", source="retired", **NIGHT),
    Field("DA", "fct_ship_line.qty", "warehouse (preview)", "preview rows", source="named", **NIGHT),
    Field("DA", "wh_inv_snapshot_daily.qty", "warehouse (preview)", "inventory in a preview", "inventory", **NIGHT),
    Field("DA", "wh_inv_snapshot_daily.std_cost_usd", "warehouse (preview)", "inventory in a preview", "inventory", **NIGHT),
    Field("DA", "ref_plant.plant_name", "warehouse (preview)", "preview rows", source="named",
          as_of=_at(2, 40), loaded_at=_at(2, 40), sla_hours=168),
)

# A4's design as written on Fri 1 Oct 2027: the supplier fields came from dim_supplier directly (SELECT *).
A4_BEFORE_VIEW = (
    ("dim_supplier.supplier_name", ("restricted", "personal")),
    ("dim_supplier.contact_email", ("restricted", "personal")),
    ("dim_supplier.preferred_language", ("restricted", "personal")),
    ("dim_supplier.supplier_bank_clabe", ("restricted", "personal")),
    ("dim_supplier.bank_account_no", ("restricted", "personal")),
    ("dim_supplier.bank_name", ("restricted", "personal")),
    ("dim_supplier.tax_id", ("restricted", "personal")),
)


# ---------------------------------------------------------------------------
# Lookups into earlier chapters
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def _assets() -> dict:
    return {a.name: a for a in se.assets()}


def _owner_of_table(table: str) -> str | None:
    a = _assets().get(table)
    if a is not None and a.owner:
        return a.owner
    ga = g.ASSETS.get(table)
    if ga is not None and ga.owner:
        return ga.owner
    return se.OWNED_ALREADY.get(table)


def _classes(f: Field) -> tuple[str, str]:
    if f.classes is not None:
        return f.classes
    a = _assets()[f.field.split(".")[0]]
    return a.confidentiality, a.sensitivity


@functools.lru_cache(maxsize=1)
def _registry():
    names, reg = g.registry_after_naming()
    n2, r2 = sm.names_after()
    names = {**names, **n2}
    reg = {**reg, **r2}
    names["supplier on-time delivery (inbound)"] = ["SOTD-PO"]
    reg["SOTD-PO"] = replace(reg["SOTD-PO"], status="approved")
    names["on-hand available to build"] = ["P19-OHAB"]
    reg["P19-OHAB"] = ob.OHAB
    return names, reg


def resolve(concept: str):
    names, reg = _registry()
    return g.resolve(concept, names, reg)


# ---------------------------------------------------------------------------
# The six rules
# ---------------------------------------------------------------------------
def source_cell(f: Field) -> tuple[str, str]:
    if f.source == "retired":
        return "red", "the measure behind it was retired (DR-CNF-001); the name now means OTD-GRP"
    if f.concept is not None:
        r = resolve(f.concept)
        if r.outcome != "resolved":
            return "red", f"'{f.concept}' resolves to no approved definition ({r.outcome})"
    if f.source in ("named", "parsed input"):
        return "green", "named by the approved definition" if f.source == "named" else "parsed input to the named source"
    if f.source == "copy":
        return "amber", "a copy of the named source, not itself named"
    return "red", f"source not established ({f.source})"


def age_hours(f: Field, table_clock: bool = False) -> float | None:
    wf = WF[f.wid]
    read = D.combine(REGISTER_DAY, wf.reads_at)
    t = f.loaded_at if table_clock else f.as_of
    return None if t is None else round((read - t).total_seconds() / 3600, 1)


def freshness_cell(f: Field, table_clock: bool = False) -> tuple[str, str]:
    if f.period_final is not None:
        return ("green", "closed-period data, final") if f.period_final else ("red", "period not final")
    age = age_hours(f, table_clock)
    if age is None:
        return "red", "no as-of time recorded; cannot be checked at read time"
    if f.sla_hours is None:
        return "amber", f"{age} h old; no SLA set by the workflow's owner"
    if age <= f.sla_hours:
        return "green", f"{age} h against {f.sla_hours:g} h"
    return "red", f"{age} h against {f.sla_hours:g} h"


def entitlement_cell(f: Field) -> tuple[str, str]:
    wf = WF[f.wid]
    if wf.access == "on behalf":
        return "green", "read with the asking person's own rights"
    conf, sens = _classes(f)
    cmax, smax = wf.ceiling
    if CONF.index(conf) > CONF.index(cmax) or SENS.index(sens) > SENS.index(smax):
        return "red", f"service account reads {conf}/{sens}; audience ({wf.audience}) may see {cmax}/{smax}"
    if not f.grant_reviewed:
        return "amber", "within the audience's classes; grant not reviewed by the owner"
    return "green", f"{conf}/{sens} within {cmax}/{smax}"


def quality_cell(f: Field, check: str | None = None) -> tuple[str, str]:
    if f.tolerance is None:
        return "amber", "no tolerance set by the owner for this decision"
    c = check or f.check
    if c == "within":
        return "green", f"{f.tolerance} ({f.tolerance_by}); latest check within"
    if c == "breach":
        return "red", f"{f.tolerance} ({f.tolerance_by}); latest check outside"
    return "amber", f"{f.tolerance} ({f.tolerance_by}); not yet checked"


def lineage_cell(f: Field) -> tuple[str, str]:
    if f.band == 0:
        return "red", "unresolved"
    label = ob.BANDS[f.band - 1]
    if f.band in (4, 5):
        return "red", f"band {label}"
    if f.band in (2, 3) or not f.column_level:
        return "amber", f"band {label}" + ("" if f.column_level else ", table level only")
    return "green", f"band {label}, column level"


def owner_of(f: Field) -> str | None:
    return _owner_of_table(f.field.split(".")[0]) if f.owner == "table" else f.owner


def owner_cell(f: Field) -> tuple[str, str]:
    o = owner_of(f)
    if not o:
        return "red", "no named owner"
    if not f.values_accepted:
        return "red", f"owner {o}; 0 of 1,834 values accepted by a named person"
    return "green", o


def _worst(colours) -> str:
    cs = list(colours)
    return "red" if "red" in cs else "amber" if "amber" in cs else "green"


# ---------------------------------------------------------------------------
# A4's dry run on the register day (Worked scenario; seed 20261046)
# ---------------------------------------------------------------------------
PLANTS = tuple(f"P{i:02d}" for i in range(1, 27))
NIGHTLY_PLANTS = ("P03", "P08", "P11", "P14", "P19", "P20", "P22", "P24", "P25")   # receipts via the acquired ETL tool
OPEN_LINES = 4_180


@functools.lru_cache(maxsize=1)
def po_lines() -> tuple[dict, ...]:
    """Open purchase-order lines on Wed 20 Oct 2027 08:00 as the warehouse shows them."""
    rnd = random.Random(SEED)
    out = []
    for i in range(OPEN_LINES):
        plant = rnd.choice(PLANTS)
        confirmed = None if rnd.random() < 0.114 else REGISTER_DAY + dt.timedelta(days=rnd.randint(-12, 30))
        out.append({"po_line": f"45{i:06d}-{rnd.randint(1, 9):02d}", "plant": plant, "confirmed_date": confirmed,
                    "nightly": plant in NIGHTLY_PLANTS,
                    # received on the dock between the warehouse's as-of time (Tue 06:00) and the read (Wed 08:00)
                    "received_in_gap": plant in NIGHTLY_PLANTS and confirmed is not None and confirmed <= REGISTER_DAY
                    and rnd.random() < 0.21})
    return tuple(out)


def a4_dry_run() -> dict:
    lines = po_lines()
    missing = sum(x["confirmed_date"] is None for x in lines)
    due = [x for x in lines if x["confirmed_date"] is not None and x["confirmed_date"] < REGISTER_DAY]
    wrong = [x for x in due if x["received_in_gap"]]
    nightly_due = [x for x in due if x["nightly"]]
    return {"open_lines": len(lines), "without_confirmed_date": missing,
            "without_confirmed_date_pct": round(100 * missing / len(lines), 1),
            "chases_proposed": len(due), "chases_at_nightly_plants": len(nightly_due),
            "chases_for_lines_already_received": len(wrong),
            "wrong_share_at_nightly_plants_pct": round(100 * len(wrong) / len(nightly_due), 1),
            "nightly_plants": list(NIGHTLY_PLANTS), "plants_on_change_capture": len(PLANTS) - len(NIGHTLY_PLANTS)}


def _quality_check(f: Field) -> str | None:
    if f.field == "fct_po_line.confirmed_date":
        d = a4_dry_run()
        return "breach" if d["without_confirmed_date_pct"] > 2.0 else "within"
    return f.check


# ---------------------------------------------------------------------------
# The register
# ---------------------------------------------------------------------------
def evaluate(f: Field, table_clock: bool = False) -> dict:
    cells = {"source": source_cell(f), "freshness": freshness_cell(f, table_clock),
             "entitlement": entitlement_cell(f), "quality": quality_cell(f, _quality_check(f)),
             "lineage": lineage_cell(f), "owner": owner_cell(f)}
    return {"workflow": f.wid, "field": f.field, "system": f.system, "used_for": f.used_for,
            "cells": {k: v[0] for k, v in cells.items()}, "reasons": {k: v[1] for k, v in cells.items()},
            "status": _worst(v[0] for v in cells.values()), "age_hours": age_hours(f, table_clock),
            "sla_hours": f.sla_hours, "owner": owner_of(f)}


@functools.lru_cache(maxsize=4)
def register(table_clock: bool = False) -> tuple[dict, ...]:
    return tuple(evaluate(f, table_clock) for f in FIELDS)


def per_workflow(rows=None) -> dict:
    rows = rows if rows is not None else register()
    out = {}
    for w in WORKFLOWS:
        rs = [r for r in rows if r["workflow"] == w.wid]
        st = Counter(r["status"] for r in rs)
        out[w.wid] = {"name": w.name, "owner": w.owner, "fields": len(rs), "green": st.get("green", 0),
                      "amber": st.get("amber", 0), "red": st.get("red", 0),
                      "design": "paused (red field)" if st.get("red") else "may pass Design with conditions"
                      if st.get("amber") else "may pass Design"}
    return out


def red_fields(wid: str | None = None, rows=None) -> list[dict]:
    rows = rows if rows is not None else register()
    return [{"workflow": r["workflow"], "field": r["field"],
             "red": {k: r["reasons"][k] for k, c in r["cells"].items() if c == "red"}}
            for r in rows if r["status"] == "red" and (wid is None or r["workflow"] == wid)]


def reds_by_column(rows=None) -> dict:
    rows = rows if rows is not None else register()
    out = {c: Counter() for c in COLUMNS}
    for r in rows:
        for c, col in r["cells"].items():
            if col == "red":
                out[c][r["workflow"]] += 1
    return {c: dict(v) for c, v in out.items()}


def cells_by_column(rows=None) -> dict:
    rows = rows if rows is not None else register()
    return {c: dict(Counter(r["cells"][c] for r in rows)) for c in COLUMNS}


def summary() -> dict:
    rows = register()
    st = Counter(r["status"] for r in rows)
    pw = per_workflow(rows)
    return {"rows": len(rows), "distinct_fields": len({r["field"] for r in rows}),
            "green": st.get("green", 0), "amber": st.get("amber", 0), "red": st.get("red", 0),
            "workflows": len(WORKFLOWS), "workflows_without_red": sum(1 for v in pw.values() if v["red"] == 0),
            "cells": cells_by_column(rows), "reds_by_column": reds_by_column(rows)}


def conditions() -> list[dict]:
    """Amber cells in workflows that may pass Design: each becomes a condition with a person and a date."""
    pw = per_workflow()
    out = []
    for r in register():
        if pw[r["workflow"]]["red"]:
            continue
        for c, col in r["cells"].items():
            if col == "amber":
                who = {"quality": r["owner"], "lineage": "Ravi Sundaram", "freshness": WF[r["workflow"]].owner,
                       "entitlement": "Neil Hartmann", "source": "Elena Vasquez", "owner": "Hannah Voss"}[c]
                out.append({"workflow": r["workflow"], "field": r["field"], "column": c, "reason": r["reasons"][c],
                            "who": who, "by": "before the Shadow gate"})
    return out


def conditions_by_person() -> dict:
    return dict(Counter(c["who"] for c in conditions()).most_common())


def quality_tolerances_waiting() -> dict:
    """Fields whose quality cell is amber for want of a tolerance, by the owner who would set it (every workflow)."""
    c = Counter()
    for r in register():
        if r["cells"]["quality"] == "amber":
            c[r["owner"]] += 1
    return dict(c.most_common())


def one_field_three_uses(field: str = "wh_inv_snapshot_daily.qty") -> list[dict]:
    return [{"workflow": r["workflow"], "used_for": next(f.used_for for f in FIELDS if f.wid == r["workflow"] and f.field == field),
             "status": r["status"], "cells": r["cells"],
             "red": {k: r["reasons"][k] for k, col in r["cells"].items() if col == "red"}}
            for r in register() if r["field"] == field]


def a4_before_view() -> dict:
    """A4's supplier fields as designed on 1 Oct (dim_supplier, SELECT *): every one red on entitlement."""
    wf = WF["A4"]
    reds = []
    for name, (conf, sens) in A4_BEFORE_VIEW:
        f = Field("A4", name, "warehouse", "supplier details", source="named", as_of=_at(2, 40), loaded_at=_at(2, 40),
                  sla_hours=24, classes=(conf, sens), owner="Joanna Kessler")
        col, why = entitlement_cell(f)
        reds.append({"field": name, "entitlement": col, "reason": why})
    return {"fields": len(reds), "red_on_entitlement": sum(r["entitlement"] == "red" for r in reds), "rows": reds,
            "audience": wf.audience, "replaced_by": "dim_supplier_contact_v (4 fields, no bank columns), built "
            + VIEW_BUILT.isoformat()}


def a4_blockers() -> list[str]:
    out = []
    for r in register():
        if r["workflow"] == "A4" and r["status"] == "red":
            for c, col in r["cells"].items():
                if col == "red":
                    out.append(f"{c}:{r['field']} ({r['reasons'][c]})")
    return out


def trace(field: str = "fct_po_receipt.received_qty") -> list[dict]:
    """The red field through four systems, nightly-extract plants (Worked scenario; times are Milwaukee time)."""
    f = next(x for x in FIELDS if x.wid == "A4" and x.field == field)
    read = D.combine(REGISTER_DAY, WF["A4"].reads_at)
    return [
        {"system": "ERP (nine plants' instances)", "event": "goods receipts posted up to the business-day cut-off",
         "time": f.as_of.isoformat(sep=" ", timespec="minutes")},
        {"system": "acquired ETL tool", "event": "nightly extract of the previous business day",
         "time": _at(2, 0).isoformat(sep=" ", timespec="minutes")},
        {"system": "warehouse", "event": "fct_po_receipt merged (hourly; the table clock)",
         "time": f.loaded_at.isoformat(sep=" ", timespec="minutes")},
        {"system": "gateway (A4 reads)", "event": "A4 reads received_qty",
         "time": read.isoformat(sep=" ", timespec="minutes"),
         "table_clock_age_hours": age_hours(f, True), "field_age_hours": age_hours(f), "sla_hours": f.sla_hours},
    ]


def arc4_review() -> dict:
    reds = red_fields("DA")
    return {"date": DESIGN_REVIEW.isoformat(), "chair": "Carl Henriksen", "attending": ["Ingrid Solberg", "Neil Hartmann",
            "Ravi Sundaram", "Hannah Voss", "Elena Vasquez"], "decision": "paused at Design",
            "red_fields": len(reds), "by_column": {c: sum(1 for r in reds if c in r["red"]) for c in COLUMNS},
            "redesign": ["remove the preview of rows (the use case is who to ask, not the answer)",
                         "show descriptions only once a named person has accepted them",
                         "answer 'inventory' and other bare names with the approved names and their owners"],
            "redesign_by": "Hannah Voss with Latticework Data, for the Design gate in November"}


def copperfield() -> dict:
    """Copperfield Dairy: the borrowing-base certificate an ERP vendor's assistant offered to draft (Worked scenario)."""
    return {"workflow": "draft the monthly borrowing-base certificate", "fields": 9, "green": 4, "amber": 3, "red": 2,
            "red_fields": {"bill-and-hold quantity": "lineage: typed by hand from Dana's register, no link",
                           "lot age at month-end": "freshness: ERP lot dates corrected up to day 5; certificate due day 3"},
            "decision": "Paul Brenner: the assistant drafts seven lines; Dana Whitfield fills the two red lines by hand and initials them",
            "hours": 2}


# ---------------------------------------------------------------------------
# Failure injections
# ---------------------------------------------------------------------------
def inject_table_clock() -> dict:
    """Freshness read from each table's load time instead of the oldest input on the field's lineage."""
    honest, clock = register(), register(table_clock=True)
    flipped = [(a["workflow"], a["field"], a["age_hours"], b["age_hours"], a["sla_hours"])
               for a, b in zip(honest, clock) if a["cells"]["freshness"] == "red" and b["cells"]["freshness"] == "green"]
    d = a4_dry_run()
    return {"fields_shown_green_wrongly": [{"workflow": w, "field": fl, "field_age_hours": h, "table_clock_hours": c,
                                            "sla_hours": s} for w, fl, h, c, s in flipped],
            "a4_red_before": per_workflow(honest)["A4"]["red"], "a4_red_after": per_workflow(clock)["A4"]["red"],
            "a4_still_red_on": [k for k, v in red_fields("A4", clock)[0]["red"].items()] if red_fields("A4", clock) else [],
            "chases_for_lines_already_received": d["chases_for_lines_already_received"],
            "chases_proposed": d["chases_proposed"]}


def score(rows) -> float:
    pts = sum({"green": 1.0, "amber": 0.5, "red": 0.0}[c] for r in rows for c in r["cells"].values())
    return round(100 * pts / (6 * len(rows)), 1)


def inject_average_score(threshold: float = 75.0) -> dict:
    """A readiness score (green 1, amber 0.5, red 0, averaged over every cell) instead of the red-field rule."""
    out = {}
    for w in WORKFLOWS:
        rs = [r for r in register() if r["workflow"] == w.wid]
        s = score(rs)
        out[w.wid] = {"score": s, "passes_threshold": s >= threshold, "red_fields": sum(r["status"] == "red" for r in rs)}
    return {"threshold": threshold, "workflows": out,
            "with_red_fields_that_pass": [k for k, v in out.items() if v["passes_threshold"] and v["red_fields"]]}


def inject_field_only() -> dict:
    """One colour per field instead of one row per field per use. A shared catalogue badge usually shows the best
    colour any use earned ("certified"); a cautious team shows the worst. Both are computed."""
    rank = {"green": 0, "amber": 1, "red": 2}
    out = {}
    for mode in ("best", "worst"):
        pick: dict[str, dict] = {}
        for r in register():
            cur = pick.get(r["field"])
            if cur is None or (rank[r["status"]] < rank[cur["status"]] if mode == "best" else rank[r["status"]] > rank[cur["status"]]):
                pick[r["field"]] = r
        merged = [dict(r, status=pick[r["field"]]["status"], cells=pick[r["field"]]["cells"]) for r in register()]
        before, after = per_workflow(), per_workflow(merged)
        out[mode] = {"rows_changed": sum(1 for a, b in zip(register(), merged) if a["status"] != b["status"]),
                     "red_by_workflow": {k: [before[k]["red"], after[k]["red"]] for k in before},
                     "paused": [k for k, v in after.items() if v["red"]]}
    out["paused_by_the_rule"] = [k for k, v in per_workflow().items() if v["red"]]
    return out


# ---------------------------------------------------------------------------
# Output files, Scoreboard and the chapter run
# ---------------------------------------------------------------------------
def register_csv() -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["workflow", "field", "used_for", "status"] + list(COLUMNS) + [f"{c}_reason" for c in COLUMNS] + ["owner"])
    for r in register():
        w.writerow([r["workflow"], r["field"], r["used_for"], r["status"]] + [r["cells"][c] for c in COLUMNS]
                   + [r["reasons"][c] for c in COLUMNS] + [r["owner"]])
    return buf.getvalue()


RULE_TEXT = (
    "Any red field pauses the workflow at the Design gate. Amber fields pass as conditions, each with a named "
    "person and a date, and must be green before the Shadow gate. A field's colour is its worst cell. "
    "Colours are computed from evidence by the six rules; nobody sets a colour by hand, and no score is averaged."
)


def rules_markdown() -> str:
    lines = ["# HAL-REG-RDY-001 Data Readiness Register: rules, v1.0", "",
             f"Kept by Ravi Sundaram from {HANDED_OVER.isoformat()}; rules written {RULES_WRITTEN.isoformat()}.",
             "Worked scenario (halden-kit v0.1.0, haldenkit.readiness).", "", "## The red-field rule", "", RULE_TEXT, "",
             "## Columns and their authorities", ""]
    lines += [f"- {c}: {AUTHORITY[c]}" for c in COLUMNS]
    lines += ["", "## Colours", "",
              "- source: green if the approved definition names the field or a parsed input to it; amber if a copy; "
              "red if the concept resolves to no approved definition or the measure was retired",
              "- freshness: age of the oldest input on the field's lineage at the read time; green within the SLA; "
              "amber if no SLA is set; red beyond the SLA or if no as-of time is recorded",
              "- entitlement: green if read with the asker's rights or within the audience's classes; amber if the "
              "grant is unreviewed; red if a service account reads above its audience",
              "- quality: green within the owner's tolerance for this decision; amber if no tolerance; red if outside",
              "- lineage: green band 1 at column level; amber bands 2 and 3 or table level only; red bands 4 and 5 or unresolved",
              "- owner: green if a named person accepted the asset (and any written values); red otherwise", ""]
    return "\n".join(lines)


def scoreboard(graph=None, names=None, registry=None) -> dict:
    out = se.scoreboard(graph, names, registry)
    pw = per_workflow()
    out["readiness_per_workflow"] = {k: f"{v['fields']} fields: {v['green']} green, {v['amber']} amber, {v['red']} red"
                                     for k, v in pw.items()}
    out["workflows_without_red_field"] = f"{sum(1 for v in pw.values() if v['red'] == 0)} of {len(pw)}"
    out["a4_blockers"] = a4_blockers()
    out["arc4_data_assistant"] = f"paused at Design {DESIGN_REVIEW.isoformat()} ({pw['DA']['red']} red fields)"
    out["agents_able_to_start"] = "3 of 5"
    return out


def run_chapter(graph=None, names=None, registry=None) -> dict:
    return {"dates": {"handed_over": HANDED_OVER.isoformat(), "rules_written": RULES_WRITTEN.isoformat(),
                      "view_approved": VIEW_APPROVED.isoformat(), "view_built": VIEW_BUILT.isoformat(),
                      "receipts_owned": RECEIPTS_OWNED.isoformat(), "register_day": REGISTER_DAY.isoformat(),
                      "design_review": DESIGN_REVIEW.isoformat(), "joanna_by": JOANNA_BY.isoformat()},
            "summary": summary(), "per_workflow": per_workflow(), "red_fields": red_fields(),
            "a4_before_view": a4_before_view(), "a4_dry_run": a4_dry_run(), "a4_blockers": a4_blockers(),
            "trace": trace(), "one_field_three_uses": one_field_three_uses(), "arc4_review": arc4_review(),
            "conditions_by_person": conditions_by_person(), "conditions": len(conditions()),
            "quality_tolerances_waiting": quality_tolerances_waiting(),
            "copperfield": copperfield(), "scoreboard": scoreboard(graph, names, registry)}

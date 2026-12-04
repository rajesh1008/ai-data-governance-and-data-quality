"""Chapter 16: definitions as semantic models, and the first conflict-resolution decision record.

Chapter 15 (``haldenkit.conflicts``) found seven definitions of on-time delivery and scored them on the same June
2027 order lines. This module expresses the outcome of the first resolution session (Tue 3 August 2027) as a
semantic model and a decision record:

* ``TimeLogic``                 the parameters every on-time definition is made of (reference date, reissue rule,
                                event, partial-shipment rule, calendar, grace, customer-requested holds, month);
                                ``evaluate`` and ``score`` apply them, and ``reexpress`` proves that each of the seven
                                Chapter 15 rules is one setting of these parameters (same June figures, line by line)
* ``ENTITIES``, ``RELATIONS``   order, order line, shipment, delivery, customer, plant, contract and calendar day,
                                with keys, grain and cardinality
* ``calendar_table``            calendars as data (one row per calendar per day, with the date each row was
                                recorded), including one late correction, so a published figure can be reproduced
                                as it was known at the cut-off (``as_recorded``) or as corrected
* ``MEASURES``, ``model``       the approved model (v0.2): four served measures, one local variant not served, two
                                retired; and the July draft (v0.1) the arc 2 team built before the decision
* ``validate``                  seven deterministic checks on a model (one served measure per name, one owner, grain
                                declared and consistent, calendars present as data, decision record cited, no
                                fan-out, no retired definition served)
* ``decision_record``           DR-CNF-001, written in the shape of an architecture decision record
* ``board_bridge``              June 2027 board figure under the old and the approved definition, step by step
* ``routes``                    which reports, workbooks, models and copilot routes change
* ``a4_after_decision``         A4 re-declared with the two concepts it needs; the customer one now resolves
* injections: ``inject_bare_name``, ``inject_grain_fanout``, ``inject_calendar_in_code``

Halden is a Worked scenario. Every line, hold, reissue reason and calendar row is generated with a fixed seed or
written by hand below. No language model is called.
"""
from __future__ import annotations

import datetime as dt
import functools
import random
from collections import defaultdict
from dataclasses import dataclass, field, replace

from . import conflicts as cf
from . import definitions as defs
from . import governance as g
from . import value as v

SEED = cf.SEED + 1
SESSION = dt.date(2027, 8, 3)            # Tue: first resolution session, 09:00 to 11:00, Walt chairs, Marcus decides
PROPOSAL = dt.date(2027, 8, 6)           # Fri: Marcus's written decision, DR-CNF-001 status proposed
COPILOT_FLAG_OFF = dt.date(2027, 8, 9)   # Mon: the warehouse flag removed from the copilot's index
APPROVED = dt.date(2027, 8, 11)          # Wed: Carl approves; DR-CNF-001 accepted
MODEL_V02 = dt.date(2027, 8, 31)         # Tue: semantic model v0.2 merged (DEF-001's end-of-August date)
BOARD_CUTOFF_JULY = dt.date(2027, 7, 19)  # data cut-off for the July board pack (sent Thu 22 July)
FLAG_SUNSET = dt.date(2027, 12, 31)
REVIEW = dt.date(2028, 2, 1)             # review of DR-CNF-001 after the first quarter of 2028 plans
HOLD_SHARE = 0.10                        # share of board-late lines that were held at the customer's request
CUSTOMER_REISSUE_SHARE = 0.55            # share of reissued orders reissued at the customer's request
PRIVATE_ADJUSTERS = ("P14", "P20")       # plants whose controllers excluded customer holds in a private sheet


# ---------------------------------------------------------------------------
# 1. Facts the seven definitions need that Chapter 15 did not record per line
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def line_facts() -> dict[tuple[str, int], dict]:
    """Per line: was it held at the customer's request (ERP reason code CRH), and, for reissued orders, who asked
    for the reissue. Seeded; holds are drawn only from lines late under the board definition, because a hold
    delays delivery."""
    r = random.Random(SEED)
    brd = cf.RULES["OTD-BRD"]
    out = {}
    for x in cf.shipments():
        late = not cf.line_on_time(x, brd)
        hold = late and r.random() < HOLD_SHARE
        reason = None
        if x.original_requested is not None:
            reason = "customer" if r.random() < CUSTOMER_REISSUE_SHARE else "halden"
        out[(x.order_id, x.line_no)] = {"customer_hold": hold, "reissue_by": reason}
    return out


# ---------------------------------------------------------------------------
# 2. Time logic as parameters
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class TimeLogic:
    reference: str = "promised"      # promised | requested
    reissue: str = "reset"           # reset | original | original_if_halden
    event: str = "delivery"          # ship | delivery
    partial: str = "complete"        # first | complete | fill95
    calendar: str = "by_event"       # plant | group | customer | by_event (ship: plant; delivery: customer)
    grace: int = 0                   # working days of the calendar in use
    holds: str = "include"           # include | exclude_customer_requested
    month: str = "reference"         # the month of the reference date
    calendar_mode: str = "data"      # data | weekday_rule (injection: calendar written in code)

    def cal(self) -> str:
        if self.calendar == "by_event":
            return "plant" if self.event == "ship" else "customer"
        return self.calendar

    def describe(self) -> dict:
        return {"reference date": self.reference, "reissued orders": self.reissue, "event": self.event,
                "partial shipments": self.partial, "calendar": self.calendar, "grace (working days)": self.grace,
                "customer-requested holds": self.holds, "month": "month of the reference date"}


def from_rule(rule: cf.Rule) -> TimeLogic:
    return TimeLogic(reference=rule.ref, reissue="original" if rule.reissue == "original" else "reset",
                     event=rule.event, partial=rule.partial, calendar=rule.calendar, grace=rule.grace)


def _ref(x: cf.Line, tl: TimeLogic) -> dt.date:
    keep = tl.reissue == "original" or (tl.reissue == "original_if_halden"
                                        and line_facts()[(x.order_id, x.line_no)]["reissue_by"] == "halden")
    if keep and x.original_requested is not None:
        return x.original_requested if tl.reference == "requested" else x.original_promised
    return x.requested if tl.reference == "requested" else x.promised


def _working(day: dt.date, calendar: str, plant: str, mode: str) -> bool:
    if mode == "weekday_rule":
        return day.weekday() < 5
    return cf.working(day, calendar, plant)


def _add_working(day: dt.date, n: int, calendar: str, plant: str, mode: str) -> dt.date:
    while not _working(day, calendar, plant, mode):
        day += dt.timedelta(days=1)
    for _ in range(n):
        day += dt.timedelta(days=1)
        while not _working(day, calendar, plant, mode):
            day += dt.timedelta(days=1)
    return day


def due(x: cf.Line, tl: TimeLogic) -> dt.date:
    ref = _ref(x, tl)
    if tl.event == "ship":
        ref = ref - dt.timedelta(days=x.planned_transit)
    return _add_working(ref, tl.grace, tl.cal(), x.plant, tl.calendar_mode)


def event_date(x: cf.Line, tl: TimeLogic) -> dt.date:
    idx = 0 if tl.event == "ship" else 2
    if tl.partial == "first":
        return x.shipments[0][idx]
    if tl.partial == "complete":
        return x.shipments[-1][idx]
    need, got = 0.95 * x.qty, 0
    for s in x.shipments:
        got += s[1]
        if got >= need:
            return s[idx]
    return x.shipments[-1][idx]


def evaluate(x: cf.Line, tl: TimeLogic) -> dict:
    """One line through the time logic: included?, reference date, due date, event date, verdict."""
    ref = _ref(x, tl)
    inc = cf.MONTH[0] <= ref <= cf.MONTH[1]
    if tl.holds == "exclude_customer_requested" and line_facts()[(x.order_id, x.line_no)]["customer_hold"]:
        inc = False
    d, e = due(x, tl), event_date(x, tl)
    return {"included": inc, "reference": ref, "due": d, "event": e, "on_time": e <= d}


def score(tl: TimeLogic, grain: str = "line", plant: str | None = None, lines=None,
          plant_holds: tuple[str, ...] = ()) -> dict:
    """Score June 2027. ``plant_holds`` applies the hold exclusion only at those plants (the private adjustment)."""
    lines = lines if lines is not None else cf.shipments()
    per_line = []
    for x in lines:
        if plant is not None and x.plant != plant:
            continue
        t = tl if x.plant not in plant_holds else replace(tl, holds="exclude_customer_requested")
        ev = evaluate(x, t)
        if ev["included"]:
            per_line.append((x, ev["on_time"]))
    if grain == "line":
        n, k = len(per_line), sum(ok for _, ok in per_line)
    else:
        orders = defaultdict(list)
        for x, ok in per_line:
            orders[x.order_id].append(ok)
        n, k = len(orders), sum(all(o) for o in orders.values())
    return {"population": n, "unit": grain + "s", "on_time": k, "pct": round(100 * k / n, 1) if n else None}


def reexpress() -> dict:
    """Each Chapter 15 rule as a TimeLogic setting; the June score must match the Chapter 15 score exactly, and the
    verdict must match on every line."""
    out = {}
    for r in cf.OTD:
        tl = from_rule(r)
        mine = score(tl, grain=r.grain)
        theirs = cf.score(r)
        same_lines = all(cf.line_on_time(x, r) == evaluate(x, tl)["on_time"] for x in cf.shipments())
        out[r.rule_id] = {"pct_ch15": theirs["pct"], "pct_model": mine["pct"],
                          "population_match": mine["population"] == theirs["population"],
                          "every_line_same_verdict": same_lines}
    return out


# ---------------------------------------------------------------------------
# 3. Entities, relationships and calendars as data
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Entity:
    name: str
    key: tuple[str, ...]
    source: str
    description: str


ENTITIES = (
    Entity("customer", ("customer_id",), "`dim_customer`", "a party that orders; key accounts carry a contract"),
    Entity("plant", ("plant_id",), "`ref_plant`", "one of the 26 plants; each has a working calendar"),
    Entity("order", ("order_id",), "`fct_sales_order`", "what a customer asked for, on one plant"),
    Entity("order_line", ("order_id", "line_no"), "`fct_ship_line`", "one item and quantity on an order; carries the "
           "requested date, the promised date, the original dates if reissued, and the hold reason"),
    Entity("shipment", ("order_id", "line_no", "shipment_no"), "`fct_shipment`", "a quantity leaving a plant's dock "
           "on a date; a line may ship in parts"),
    Entity("delivery", ("order_id", "line_no", "shipment_no"), "`fct_delivery` (carrier proof of delivery)",
           "a shipment received by the customer on a date"),
    Entity("contract", ("contract_id",), "`ref_contract_sla` (new)", "a key-account agreement with its grace and "
           "credit rate as data"),
    Entity("calendar_day", ("calendar_id", "day", "recorded_at"), "`ref_calendar_day` (new)",
           "one day in one calendar, working or not, with when the row was recorded"),
)
RELATIONS = (
    ("order", "customer", "many to one"), ("order", "plant", "many to one"), ("order_line", "order", "many to one"),
    ("shipment", "order_line", "many to one"), ("delivery", "shipment", "one to one"),
    ("customer", "contract", "many to zero or one"), ("plant", "calendar_day", "one to many (plant calendar)"),
    ("customer", "calendar_day", "one to many (receiving calendar; default for all in August 2027)"),
)
CALENDAR_LOADED = dt.date(2026, 12, 1)
CORRECTION_RECORDED = dt.date(2027, 7, 28)


@functools.lru_cache(maxsize=1)
def stocktake() -> tuple[str, dt.date]:
    """The plant and June day reported, after the July cut-off, as a stocktake closure. Chosen from plant working
    days in June 2027 on which the plant shipped nothing (so the correction contradicts no shipment), as the one on
    which the most plant-dispatch verdicts would change; then the most lines due; then the earliest day."""
    plt = cf.RULES["OTD-PLT"]
    best = None
    for p in cf.PLANTS:
        shipped = {s_[0] for x in cf.shipments() if x.plant == p for s_ in x.shipments}
        lines = [x for x in cf.shipments() if x.plant == p and cf.in_month(x, plt)]
        d = cf.MONTH[0]
        while d <= cf.MONTH[1]:
            if cf.working(d, "plant", p) and d not in shipped:
                nd = cf.roll(d + dt.timedelta(days=1), "plant", p)
                due_d = [x for x in lines if cf.due(x, plt) == d]
                flips = sum(1 for x in due_d if d < x.shipments[0][0] <= nd)
                key = (-flips, -len(due_d), d, p)
                if due_d and (best is None or key < best[0]):
                    best = (key, p, d)
            d += dt.timedelta(days=1)
    return best[1], best[2]


def calendar_table(start=dt.date(2027, 5, 1), end=dt.date(2027, 8, 31)) -> list[dict]:
    """Calendars as rows: 26 plant calendars, the group calendar and the default customer receiving calendar."""
    rows = []
    d = start
    while d <= end:
        for p in cf.PLANTS:
            rows.append({"calendar_id": f"plant:{p}", "day": d, "working": cf.working(d, "plant", p),
                         "recorded_at": CALENDAR_LOADED, "note": ""})
        for cid, cal in (("group", "group"), ("customer:default", "customer")):
            rows.append({"calendar_id": cid, "day": d, "working": cf.working(d, cal, "P01"),
                         "recorded_at": CALENDAR_LOADED,
                         "note": "Juneteenth observed" if d == cf.JUNETEENTH_OBSERVED else ""})
        d += dt.timedelta(days=1)
    plant, day = stocktake()
    rows.append({"calendar_id": f"plant:{plant}", "day": day, "working": False,
                 "recorded_at": CORRECTION_RECORDED, "note": "stocktake closure, reported late"})
    return rows


def as_recorded(rows: list[dict], known_at: dt.date) -> dict[tuple[str, dt.date], bool]:
    """The calendar as it was known on ``known_at``: for each (calendar, day) the latest row recorded by then."""
    best: dict[tuple[str, dt.date], tuple[dt.date, bool]] = {}
    for r in rows:
        if r["recorded_at"] <= known_at:
            k = (r["calendar_id"], r["day"])
            if k not in best or r["recorded_at"] >= best[k][0]:
                best[k] = (r["recorded_at"], r["working"])
    return {k: w for k, (_, w) in best.items()}


def restatement() -> dict:
    """The corrected plant's June plant-dispatch figure as published (calendar known at the July cut-off) and as
    corrected (calendar known at the end of August)."""
    plant, day = stocktake()
    rows = calendar_table()
    known = as_recorded(rows, BOARD_CUTOFF_JULY)
    now = as_recorded(rows, MODEL_V02)
    plt = cf.RULES["OTD-PLT"]
    lines = [x for x in cf.shipments() if x.plant == plant and cf.in_month(x, plt)]

    def count(cal):
        k = 0
        for x in lines:
            ref = x.promised - dt.timedelta(days=x.planned_transit)
            while not cal[(f"plant:{plant}", ref)]:
                ref += dt.timedelta(days=1)
            k += x.shipments[0][0] <= ref
        return k

    k0, k1 = count(known), count(now)
    return {"plant": plant, "day": day.isoformat(), "weekday": day.strftime("%a"),
            "recorded_at": CORRECTION_RECORDED.isoformat(), "published_cutoff": BOARD_CUTOFF_JULY.isoformat(),
            "lines": len(lines), "on_time_as_published": k0, "pct_as_published": round(100 * k0 / len(lines), 1),
            "on_time_as_corrected": k1, "pct_as_corrected": round(100 * k1 / len(lines), 1),
            "matches_ch15_plant_score": round(100 * k0 / len(lines), 1) == cf.score(plt, plant=plant)["pct"],
            "group_measure_affected": False,
            "rule": "a closed month is restated only by the measure owner's decision, shown beside the published figure"}


# ---------------------------------------------------------------------------
# 4. Measures and the model
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Measure:
    measure_id: str
    name: str                     # the name people and agents use; one served measure per name
    label: str
    grain: str                    # entity the measure counts
    time_logic: TimeLogic
    owner: str | None
    status: str                   # approved | local | retired | draft
    served: bool
    decision: str | None          # decision record that approved it
    replaces: tuple[str, ...]
    users: tuple[str, ...]
    numerator: str = ""
    denominator: str = ""
    counts_over: str = ""         # entity the aggregation actually runs over (fan-out check)
    note: str = ""


GROUP_TL = TimeLogic(reference="promised", reissue="original_if_halden", event="delivery", partial="complete",
                     calendar="by_event", grace=0, holds="exclude_customer_requested")
PLANT_TL = from_rule(cf.RULES["OTD-PLT"])
CS_TL = from_rule(cf.RULES["OTD-CS"])
CON_TL = replace(from_rule(cf.RULES["OTD-CON"]), grace=-1)   # -1: grace read per contract from ref_contract_sla
ERP_TL = from_rule(cf.RULES["OTD-ERP"])
ETL_TL = from_rule(cf.RULES["OTD-ETL"])
SLS_TL = from_rule(cf.RULES["OTD-SLS"])

MEASURES = (
    Measure("OTD-GRP", "on-time delivery", "On-time delivery (group)", "order_line", GROUP_TL, "Marcus Odell",
            "approved", True, "DR-CNF-001", ("OTD-BRD",),
            ("board pack", "audit committee", "investor relations", "the copilot", "agents"),
            "order lines delivered complete by the promised date", "order lines due in the month", "order_line",
            "the board measure, with three corrections to its time logic"),
    Measure("OTD-PLT", "on-time dispatch, plant", "On-time dispatch (plant)", "order_line", PLANT_TL, "Marcus Odell",
            "approved", True, "DR-CNF-001", ("OTD-PLT",), ("plant managers", "operations review", "plant bonus scheme"),
            "order lines first shipped by the last ship day", "order lines due in the month", "order_line",
            "unchanged for 2027; customer holds excluded for every plant from 1 January 2028"),
    Measure("OTD-CS", "customer OTIF (order)", "Customer OTIF (order)", "order", CS_TL, "Leah Brennan",
            "approved", True, "DR-CNF-001", ("OTD-CS",), ("customer service", "customer complaints review"),
            "orders with every line delivered complete by the requested date", "orders due in the month", "order"),
    Measure("OTD-CON", "on-time delivery, contractual", "On-time delivery (contract)", "order_line", CON_TL,
            "the commercial director", "approved", True, "DR-CNF-001", ("OTD-CON",),
            ("key-account managers", "service-credit calculation"),
            "key-account lines delivered complete within the contract's grace", "key-account lines due in the month",
            "order_line", "grace and credit rate read per contract; twelve contracts all say 2 days and 2%"),
    Measure("OTD-ERP", "ERP schedule-line completion", "ERP schedule-line completion", "order_line", ERP_TL,
            "divisional schedulers", "local", False, "DR-CNF-001", ("OTD-ERP",),
            ("divisional schedulers", "weekly expediting meeting"), counts_over="order_line",
            note="operational, per instance; stays in the ERP report; not served by the semantic layer"),
    Measure("OTD-ETL", "fct_ship_line.on_time_flag", "Warehouse flag (legacy)", "order_line", ETL_TL, None, "retired",
            False, "DR-CNF-001", ("OTD-ETL",), ("warehouse reports built on `fct_ship_line`",), counts_over="order_line",
            note="removed from the copilot's index Mon 9 Aug 2027; reports migrated by 31 Dec 2027; then dropped"),
    Measure("OTD-SLS", "sales operations on-time", "Sales operations on-time (retired)", "order_line", SLS_TL, None,
            "retired", False, "DR-CNF-001", ("OTD-SLS",), ("sales directors",), counts_over="order_line",
            note="no longer sent to customers; key accounts get the contractual measure"),
)
MEASURE = {m.measure_id: m for m in MEASURES}


def measure_score(m: Measure, plant: str | None = None) -> dict:
    """June 2027 under a measure. The contractual measure counts key-account lines only and reads its grace from
    the contract table (all twelve contracts say two working days)."""
    if m.measure_id == "OTD-CON":
        lines = [x for x in cf.shipments() if x.key_account]
        return score(replace(m.time_logic, grace=cf.RULES["OTD-CON"].grace), grain="line", plant=plant, lines=lines)
    return score(m.time_logic, grain="order" if m.grain == "order" else "line", plant=plant)


def model() -> dict:
    """Semantic model v0.2 (approved), as data."""
    return {"name": "halden_delivery", "version": "0.2", "merged": MODEL_V02.isoformat(),
            "entities": ENTITIES, "relations": RELATIONS,
            "calendars": ["plant:P01 to plant:P26", "group", "customer:default"], "calendar_source": "ref_calendar_day",
            "measures": MEASURES,
            "dimensions": ("plant", "division", "customer", "key account", "reference month"),
            "names": {m.name: [m.measure_id] for m in MEASURES if m.served}}


def draft_v01() -> dict:
    """The arc 2 team's July draft, built from the BI model and the warehouse before any decision. Kept to show
    what the checks catch."""
    brd = Measure("otd_pct", "on-time delivery", "OTD %", "", replace(from_rule(cf.RULES["OTD-BRD"])),
                  None, "draft", True, None, ("OTD-BRD",), ("board pack",), counts_over="order_line")
    flag = Measure("otd_flag_pct", "on-time delivery", "On Time Delivery", "order_line",
                   replace(ETL_TL, calendar_mode="weekday_rule"), "Data Platform Engineering", "draft", True, None,
                   ("OTD-ETL",), ("the copilot",), counts_over="order_line")
    otif = Measure("otif_pct", "customer OTIF", "OTIF", "order", CS_TL, "Leah Brennan", "draft", True, None,
                   ("OTD-CS",), ("customer service",), counts_over="order_line",
                   note="counts order rows after joining to lines")
    ms = (brd, flag, otif)
    return {"name": "halden_delivery", "version": "0.1", "entities": ENTITIES[:5], "relations": RELATIONS[:4],
            "calendars": [], "measures": ms, "dimensions": ("plant", "customer", "month"),
            "names": {"on-time delivery": ["otd_pct", "otd_flag_pct"], "customer OTIF": ["otif_pct"]}}


PERSON_OWNERS = {"Marcus Odell", "Leah Brennan", "the commercial director", "Joanna Kessler", "divisional schedulers"}


def _is_person(owner: str | None) -> bool:
    return bool(owner) and owner in PERSON_OWNERS and owner != "divisional schedulers"


def validate(m: dict) -> list[dict]:
    """Seven checks. Returns findings; an empty list means the model passes."""
    out = []
    ent = {e.name for e in m["entities"]}
    served = [x for x in m["measures"] if x.served]
    for name, ids in m["names"].items():
        live = [i for i in ids if any(x.measure_id == i and x.served for x in m["measures"])]
        if len(live) != 1:
            out.append({"check": "one served measure per name", "item": name,
                        "finding": f"'{name}' serves {len(live)} measures: {', '.join(live)}"})
    for x in served:
        if not _is_person(x.owner):
            out.append({"check": "a person owns every served measure", "item": x.measure_id,
                        "finding": f"owner is {x.owner or 'missing'}"})
        if x.grain not in ent:
            out.append({"check": "grain declared as an entity", "item": x.measure_id,
                        "finding": f"grain '{x.grain}' is not an entity of the model"})
        if x.counts_over and x.grain in ent and x.counts_over != x.grain:
            out.append({"check": "no fan-out", "item": x.measure_id,
                        "finding": f"counts {x.grain} rows over a join to {x.counts_over}; each {x.grain} is counted "
                                   f"once per {x.counts_over}"})
        if x.time_logic.calendar_mode != "data" or not m["calendars"]:
            out.append({"check": "calendars are data", "item": x.measure_id,
                        "finding": "working days computed by a weekday rule in code" if
                        x.time_logic.calendar_mode != "data" else "the model holds no calendar table"})
        if not x.decision:
            out.append({"check": "decision record cited", "item": x.measure_id, "finding": "no decision record"})
        if x.status == "retired":
            out.append({"check": "no retired definition served", "item": x.measure_id, "finding": "retired but served"})
    return out


# ---------------------------------------------------------------------------
# 5. What changes: the board figure, the plants, the routes, A4
# ---------------------------------------------------------------------------
def board_bridge() -> dict:
    """June 2027: OTD-BRD to OTD-GRP, one correction at a time (cumulative)."""
    brd = from_rule(cf.RULES["OTD-BRD"])
    s0 = score(brd)
    s1 = score(replace(brd, calendar="by_event"))
    s2 = score(replace(brd, calendar="by_event", reissue="original_if_halden"))
    s3 = score(GROUP_TL)
    steps = [("OTD-BRD as published (plant calendar)", s0),
             ("delivery events on the customer's receiving calendar", s1),
             ("orders reissued by Halden keep the original promise", s2),
             ("lines held at the customer's request (ERP reason CRH) left out", s3)]
    rows = []
    prev = None
    for lab, s in steps:
        rows.append({"step": lab, "population": s["population"], "on_time": s["on_time"], "pct": s["pct"],
                     "change_points": None if prev is None else round(s["pct"] - prev, 1)})
        prev = s["pct"]
    return {"month": "June 2027", "steps": rows, "before": s0["pct"], "after": s3["pct"],
            "change_points": round(s3["pct"] - s0["pct"], 1),
            "holds_in_june": sum(1 for x in cf.shipments() if cf.in_month(x, cf.RULES["OTD-BRD"])
                                 and line_facts()[(x.order_id, x.line_no)]["customer_hold"]),
            "reissued_june": sum(1 for x in cf.shipments() if x.original_requested is not None
                                 and evaluate(x, GROUP_TL)["included"]),
            "reissued_by_halden_june": sum(1 for x in cf.shipments() if x.original_requested is not None
                                           and line_facts()[(x.order_id, x.line_no)]["reissue_by"] == "halden"
                                           and evaluate(x, GROUP_TL)["included"]),
            "plants_at_92_group": sum(1 for p in cf.PLANTS if (score(GROUP_TL, plant=p)["pct"] or 0) >= cf.BONUS_TARGET),
            "p19_group": score(GROUP_TL, plant="P19")["pct"]}


def plant_view() -> dict:
    """The plant measure is unchanged in 2027. The P14 and P20 private adjustment, made visible."""
    out = {}
    for p in PRIVATE_ADJUSTERS:
        base = score(PLANT_TL, plant=p)
        adj = score(PLANT_TL, plant=p, plant_holds=(p,))
        out[p] = {"official": base["pct"], "with_private_adjustment": adj["pct"],
                  "lines_left_out": base["population"] - adj["population"],
                  "points": round(adj["pct"] - base["pct"], 1)}
    all_ex = sum(1 for p in cf.PLANTS if (score(PLANT_TL, plant=p, plant_holds=tuple(cf.PLANTS))["pct"] or 0)
                 >= cf.BONUS_TARGET)
    return {"plant_measure_june": score(PLANT_TL)["pct"],
            "plants_at_92": sum(1 for p in cf.PLANTS if (score(PLANT_TL, plant=p)["pct"] or 0) >= cf.BONUS_TARGET),
            "private_adjustment": out,
            "plants_at_92_if_holds_excluded_everywhere": all_ex,
            "bonus_rule": "2027 bonus paid on OTD-PLT as published; P14 and P20 adjustments shown as a separate "
                          "column, not paid on; hold exclusion for every plant from 1 January 2028"}


def contract_view() -> dict:
    c = cf.credits()
    return {"contracts": cf.KEY_ACCOUNTS, "grace_days_all": 2, "credit_rate_all": cf.CREDIT_RATE,
            "june_credits_usd": c["june_credits_usd"], "annualised_usd": c["annualised_usd"],
            "contract_pct": cf.score(cf.RULES["OTD-CON"])["pct"], "changed": False}


ACTIONS = {
    "OTD-BRD": "renamed: served as OTD-GRP under 'on-time delivery'",
    "OTD-PLT": "relabelled 'On-time dispatch (plant)'; formula unchanged for 2027",
    "OTD-CS": "relabelled 'Customer OTIF (order)'; served as its own measure",
    "OTD-CON": "unchanged; grace and credit rate moved into ref_contract_sla",
    "OTD-ERP": "unchanged; local to the ERP, not served",
    "OTD-ETL": "retired: copilot route removed 9 Aug; reports migrate by 31 Dec 2027",
    "OTD-SLS": "retired: replaced by the contractual and group measures",
}


def routes() -> dict:
    """Every place a definition was found in Chapter 15, and what happens to it."""
    where = cf.where_each_lives()
    rows = []
    for rid, srcs in where.items():
        for src, n in sorted(srcs.items()):
            change = not (rid in ("OTD-CON", "OTD-ERP") or (rid == "OTD-PLT" and src == "spreadsheet"))
            if rid == "OTD-ETL" and src == "copilot log":
                act = "copilot answers rerouted to OTD-GRP (flag removed from the index)"
            elif rid == "OTD-BRD" and src == "copilot log":
                act = "copilot answers already on the board measure; now OTD-GRP"
            elif rid == "OTD-PLT" and src == "spreadsheet":
                act = "plant workbooks keep the formula; heading relabelled by each plant by 30 Sep"
                change = True
            else:
                act = ACTIONS[rid]
            rows.append({"definition": rid, "where": src, "count": n, "action": act, "changes": change})
    copilot = cf.copilot_sample()["by_route"]
    return {"rows": rows, "places": sum(r["count"] for r in rows),
            "places_changing": sum(r["count"] for r in rows if r["changes"]),
            "places_unchanged": sum(r["count"] for r in rows if not r["changes"]),
            "copilot_january_routes": copilot,
            "copilot_answers_that_would_move": sum(n for k, n in copilot.items() if "flag" in k or "own SQL" in k)}


def names_after() -> tuple[dict[str, list[str]], dict[str, defs.Definition]]:
    names, reg = {}, {}
    for m in MEASURES:
        if not m.served:
            continue
        names[m.name.lower()] = [m.measure_id]
        reg[m.measure_id] = defs.Definition(concept=m.name, definition_id=m.measure_id, formula=m.numerator,
                                            grain=m.grain, time_basis=m.time_logic.reference + " date",
                                            calendar=m.time_logic.calendar, unit=f"% of {m.grain}s", owner=m.owner,
                                            status="approved")
    names["supplier on-time delivery (inbound)"] = ["SOTD-PO", "SOTD-RCV"]
    for i in ("SOTD-PO", "SOTD-RCV"):
        reg[i] = defs.Definition(concept="supplier on-time delivery (inbound)", definition_id=i,
                                 formula="share of purchase-order lines received by the date on the purchase order",
                                 owner="Joanna Kessler")
    return names, reg


A4_CONCEPTS = ("on-time delivery", "supplier on-time delivery (inbound)")
JOANNA_SESSION = dt.date(2027, 9, 14)


def a4_after_decision() -> dict:
    names, reg = names_after()
    res = {c: g.resolve(c, names, reg) for c in A4_CONCEPTS}
    blockers = [f"concept:{c} ({r.outcome})" for c, r in res.items() if r.outcome != "resolved"]
    a4 = next(a for a in v.AGENTS if a.agent_id == "A4")
    return {"agent": a4.agent_id, "name": a4.name, "concepts_declared_in_ch03": list(a4.concepts),
            "concepts_redeclared": list(A4_CONCEPTS),
            "resolutions": {c: {"outcome": r.outcome, "definition": r.definition_id, "reason": r.reason,
                                "candidates": r.candidates} for c, r in res.items()},
            "blockers": blockers, "can_start": not blockers,
            "next": f"supplier on-time delivery session, Joanna Kessler decides, {JOANNA_SESSION.isoformat()}"}


def resolver_answers() -> dict:
    names, reg = names_after()
    terms = ("on-time delivery", "on-time dispatch, plant", "customer OTIF (order)",
             "on-time delivery, contractual", "OTD %", "fct_ship_line.on_time_flag")
    return {t: (lambda r: {"outcome": r.outcome, "definition": r.definition_id})(g.resolve(t, names, reg))
            for t in terms}


# ---------------------------------------------------------------------------
# 6. The decision record
# ---------------------------------------------------------------------------
SENTENCES = (   # the one sentence each holder brought on Tue 3 August (written by hand; Worked scenario)
    ("09:06", "OTD-PLT", "Javier Trevino for the plant managers",
     "It tells a plant whether it got the goods off its own dock on the day it promised."),
    ("09:08", "OTD-ETL", "Ravi Sundaram", "It was written so that warehouse reports had a flag; nobody asked for it."),
    ("09:09", "OTD-ERP", "a divisional scheduler", "It tells the scheduler which schedule lines are still open."),
    ("09:11", "OTD-BRD", "Kofi Mensah", "It tells the board whether customers received what Halden promised."),
    ("09:13", "OTD-SLS", "Michelle Tran", "It gave sales a number to show customers before there was a better one."),
    ("09:15", "OTD-CS", "Leah Brennan", "It tells us how often a customer's whole order arrived on the day they asked for."),
    ("09:17", "OTD-CON", "the commercial director",
     "It decides which late lines earn a key account its 2% credit."),
)

OPTIONS = (
    ("O1", "One definition everywhere (the board's), all others retired",
     "one number; but plants lose the measure of what they control, contracts cannot be changed by Halden alone, "
     "and the bonus would change mid-year"),
    ("O2", "Keep all seven, label each",
     "nobody loses anything; the copilot and agents still face seven candidates under one name"),
    ("O3", "One meaning per name: the group measure takes the bare name; plant, customer and contract measures keep "
           "their own names and owners; the flag and the sales figure retire; the ERP report stays local",
     "chosen"),
)


def decision_record() -> dict:
    bb, pv, rt = board_bridge(), plant_view(), routes()
    return {
        "id": "DR-CNF-001", "title": "On-time delivery: one meaning per name",
        "status": [("proposed", PROPOSAL.isoformat()), ("accepted", APPROVED.isoformat())],
        "register_row": "CNF-001", "request": "DEF-001",
        "decision_maker": "Marcus Odell (owner)", "approver": "Carl Henriksen (COO)",
        "chair": "Walt Brubaker", "consulted": [f"{who} ({rid})" for _, rid, who, _ in SENTENCES],
        "informed": ["Steven Kaminski", "Elena Vasquez", "Hannah Voss", "Ingrid Solberg", "the audit committee"],
        "context": "Seven definitions of on-time delivery are in use (register CNF-001). June 2027 scores range from "
                   "59.9% to 93.8%; the board figure is 81.7%. The copilot answers from the warehouse flag. A4 cannot "
                   "start while the name is ambiguous.",
        "options": OPTIONS,
        "decision": [
            f"'on-time delivery' means OTD-GRP: order lines delivered complete by the promised date, on the "
            f"customer's receiving calendar, orders reissued by Halden keep the original promise, lines held at the "
            f"customer's request (ERP reason CRH) are left out; owner Marcus Odell.",
            "OTD-PLT is served as 'on-time dispatch, plant'; formula unchanged for 2027; the 2027 bonus is paid on it "
            "as published; from 1 January 2028 customer holds are left out at every plant.",
            "OTD-CS is served as 'customer OTIF (order)', owner Leah Brennan.",
            "OTD-CON is served as 'on-time delivery, contractual', owner the commercial director; grace and credit "
            "rate are read per contract.",
            "OTD-ERP stays in the ERP as 'ERP schedule-line completion'; not served.",
            f"OTD-ETL is retired: removed from the copilot's index {COPILOT_FLAG_OFF.isoformat()}; reports migrate by "
            f"{FLAG_SUNSET.isoformat()}; the column is then dropped.",
            "OTD-SLS is retired; key accounts are sent the contractual measure.",
            "Calendars are data (ref_calendar_day) with the date each row was recorded; a closed month is restated "
            "only by the owner's decision, shown beside the published figure."],
        "consequences": [
            f"The June board figure moves from {bb['before']}% to {bb['after']}% ({bb['change_points']:+} points).",
            f"No plant's 2027 bonus figure changes; {pv['plants_at_92']} of 26 plants meet 92% on the plant measure.",
            f"The P14 and P20 private adjustments become a visible column "
            f"({pv['private_adjustment']['P14']['points']:+} and {pv['private_adjustment']['P20']['points']:+} points).",
            f"{rt['places_changing']} of {rt['places']} places where a definition was found change; "
            f"{rt['places_unchanged']} do not.",
            "A4 still cannot start: supplier on-time delivery (inbound) has two definitions."],
        "confirmation": ["semantic model v0.2 passes the seven checks (validate) before merge",
                         "the resolver returns OTD-GRP for 'on-time delivery' and unknown for the flag's column name",
                         "every on-time figure in the September board pack names its measure"],
        "not_decided": ["whether the 2028 bonus target stays at 92% once holds are left out (Carl, with HR)",
                        "customer receiving calendars for the twelve key accounts (Leah, by 30 September)",
                        "whether directors want the June to July figures restated in the board pack (Steven)"],
        "review": REVIEW.isoformat(),
    }


def decision_markdown() -> str:
    d = decision_record()
    L = [f"# {d['id']}: {d['title']}", "",
         "Status: " + "; ".join(f"{s} {t}" for s, t in d["status"]),
         f"Register row: {d['register_row']}  Request: {d['request']}",
         f"Decides: {d['decision_maker']}  Approves: {d['approver']}  Chair: {d['chair']}", "",
         "## Context", "", d["context"], "", "## Considered options", ""]
    L += [f"- {o}: {t}. {why}" for o, t, why in d["options"]]
    L += ["", "## Decision", ""] + [f"{i}. {x}" for i, x in enumerate(d["decision"], 1)]
    L += ["", "## Consequences", ""] + [f"- {x}" for x in d["consequences"]]
    L += ["", "## Confirmation", ""] + [f"- {x}" for x in d["confirmation"]]
    L += ["", "## Not decided", ""] + [f"- {x}" for x in d["not_decided"]]
    L += ["", f"Review: {d['review']}", ""]
    return "\n".join(L)


def model_yaml() -> str:
    import yaml
    m = model()
    doc = {"semantic_model": {"name": m["name"], "version": m["version"], "decision": "DR-CNF-001",
                              "entities": [{"name": e.name, "key": list(e.key), "source": e.source} for e in ENTITIES],
                              "relationships": [{"from": a, "to": b, "cardinality": c} for a, b, c in RELATIONS],
                              "calendars": {"source": m["calendar_source"], "ids": m["calendars"]},
                              "measures": [{"id": x.measure_id, "name": x.name, "label": x.label, "grain": x.grain,
                                            "owner": x.owner, "status": x.status, "served": x.served,
                                            "numerator": x.numerator or None, "denominator": x.denominator or None,
                                            "time_logic": {k: val for k, val in x.time_logic.__dict__.items()
                                                           if k != "calendar_mode"}}
                                           for x in MEASURES]}}
    return yaml.safe_dump(doc, sort_keys=False, width=110)


def model_diff() -> list[str]:
    """v0.1 (July draft) to v0.2 (merged Tue 31 August 2027), as a reviewer reads it."""
    a, b = draft_v01(), model()
    L = []
    old = {x.measure_id: x for x in a["measures"]}
    new = {x.measure_id: x for x in b["measures"]}
    for i in old:
        L.append(f"- measure {i} ({old[i].label}) under '{old[i].name}'")
    for i, x in new.items():
        tag = "+" if x.served else "~"
        L.append(f"{tag} measure {i} '{x.name}' grain {x.grain} owner {x.owner or 'none'} status {x.status}")
    ents_new = [e.name for e in b["entities"] if e not in a["entities"]]
    L.append(f"+ entities {', '.join(ents_new)}")
    L.append("+ calendars ref_calendar_day (plant:P01 to plant:P26, group, customer:default; recorded_at kept)")
    L.append("- name 'on-time delivery' -> otd_pct, otd_flag_pct")
    L.append("+ name 'on-time delivery' -> OTD-GRP")
    return L


# ---------------------------------------------------------------------------
# 7. Failure injections
# ---------------------------------------------------------------------------
def inject_bare_name() -> dict:
    """Serve the group and plant measures both under 'on-time delivery' (what the July draft did with two others)."""
    m = model()
    m = dict(m, names=dict(m["names"], **{"on-time delivery": ["OTD-GRP", "OTD-PLT"]}))
    names, reg = names_after()
    names["on-time delivery"] = ["OTD-GRP", "OTD-PLT"]
    r = g.resolve("on-time delivery", names, reg)
    return {"findings": validate(m), "resolver": r.outcome, "candidates": r.candidates,
            "figures_a_reader_could_get": {"OTD-GRP": score(GROUP_TL)["pct"], "OTD-PLT": score(PLANT_TL)["pct"]},
            "a4_can_start": False}


def inject_grain_fanout() -> dict:
    """Count orders by counting rows after joining orders to their lines: each order counted once per line."""
    lines = [x for x in cf.shipments() if evaluate(x, CS_TL)["included"]]
    per_order = defaultdict(list)
    for x in lines:
        per_order[x.order_id].append(evaluate(x, CS_TL)["on_time"])
    ok_orders = {o for o, vs in per_order.items() if all(vs)}
    rows = len(lines)
    rows_ok = sum(1 for x in lines if x.order_id in ok_orders)
    right = score(CS_TL, grain="order")
    return {"right_pct": right["pct"], "right_population": right["population"], "fanned_rows": rows,
            "fanned_pct": round(100 * rows_ok / rows, 1), "points_off": round(100 * rows_ok / rows - right["pct"], 1),
            "check": validate(dict(draft_v01(), names={"customer OTIF": ["otif_pct"]},
                                   measures=(draft_v01()["measures"][2],), calendars=["x"]))}


def inject_calendar_in_code() -> dict:
    """Write working days as 'Monday to Friday' in code instead of reading the calendars as data."""
    right = score(GROUP_TL)
    wrong = score(replace(GROUP_TL, calendar_mode="weekday_rule"))
    plant_right = score(PLANT_TL)
    plant_wrong = score(replace(PLANT_TL, calendar_mode="weekday_rule"))
    mx = {p: (score(PLANT_TL, plant=p)["pct"], score(replace(PLANT_TL, calendar_mode="weekday_rule"), plant=p)["pct"])
          for p in sorted(cf.MEXICO)}
    return {"group_right": right["pct"], "group_wrong": wrong["pct"], "plant_right": plant_right["pct"],
            "plant_wrong": plant_wrong["pct"], "mexican_plants_plant_measure": mx}


# ---------------------------------------------------------------------------
# 8. One line through the approved time logic, the Scoreboard, Copperfield
# ---------------------------------------------------------------------------
def trace_line(order_id: str = "SO-19-00855", line_no: int = 2) -> dict:
    x = next(l for l in cf.shipments() if l.order_id == order_id and l.line_no == line_no)
    out = {"order": order_id, "line": line_no, "plant": x.plant, "customer": x.customer,
           "promised": x.promised.isoformat(), "requested": x.requested.isoformat(),
           "reissued": x.original_requested is not None,
           "customer_hold": line_facts()[(x.order_id, x.line_no)]["customer_hold"], "measures": {}}
    for mid in ("OTD-GRP", "OTD-PLT", "OTD-CS", "OTD-CON"):
        m = MEASURE[mid]
        tl = replace(m.time_logic, grace=2) if mid == "OTD-CON" else m.time_logic
        e = evaluate(x, tl)
        out["measures"][mid] = {"reference": e["reference"].isoformat(), "calendar": tl.cal(),
                                "due": e["due"].isoformat(), "due_day": e["due"].strftime("%a"),
                                "event": e["event"].isoformat(), "event_kind": tl.event, "on_time": e["on_time"]}
    return out


def scoreboard(graph=None, names=None, registry=None) -> dict:
    out = cf.scoreboard(graph, names, registry)
    a4 = a4_after_decision()
    bb = board_bridge()
    s = cf.register_summary()
    out["definitions_in_conflict"] = (f"{s['in_conflict']} found; 1 resolved (CNF-001); {s['in_conflict'] - 1} open "
                                      f"({s['in_board_pack'] - 1} in the board pack)")
    out["board_pack_conflicts_with_owner"] = f"{s['board_with_owner'] - 1} of {s['in_board_pack'] - 1} open"
    out["on_time_definitions"] = "7 found; 4 approved as named measures, 1 local, 2 retired"
    out["conflicts_resolved_by_decision_record"] = "1 of 212 (DR-CNF-001, accepted 2027-08-11)"
    out["board_on_time_figure"] = f"names its measure; June 2027 {bb['before']}% (OTD-BRD) restated {bb['after']}% (OTD-GRP)"
    out["semantic_model_checks"] = f"v0.1 {len(validate(draft_v01()))} findings; v0.2 {len(validate(model()))}"
    out["a4_blockers"] = a4["blockers"]
    return out


def copperfield() -> dict:
    """Copperfield Dairy: the borrowing-base figure as a three-line model with a time rule (Worked scenario)."""
    return {"entities": ["inventory lot", "product", "location"], "measure": "borrowing base inventory",
            "grain": "inventory lot at month-end", "time_rule": "stock older than the facility agreement's limit is "
            "ineligible; age measured from production date", "calendar": "calendar month-end (the agreement's)",
            "decided_by": "Paul Brenner", "record": "one page, three options, signed", "hours": 2}


def run_chapter(graph=None, names=None, registry=None) -> dict:
    v1, v2 = draft_v01(), model()
    return {"dates": {"session": SESSION.isoformat(), "proposal": PROPOSAL.isoformat(),
                      "copilot_flag_off": COPILOT_FLAG_OFF.isoformat(), "approved": APPROVED.isoformat(),
                      "model_v02": MODEL_V02.isoformat(), "review": REVIEW.isoformat()},
            "sentences": [{"time": t, "definition": rid, "who": who, "sentence": s} for t, rid, who, s in SENTENCES],
            "reexpress": reexpress(),
            "measures": [{"id": m.measure_id, "name": m.name, "grain": m.grain, "owner": m.owner, "status": m.status,
                          "served": m.served, "june_pct": measure_score(m)["pct"],
                          "population": measure_score(m)["population"], "unit": measure_score(m)["unit"]}
                         for m in MEASURES],
            "board_bridge": board_bridge(), "plant_view": plant_view(), "contract_view": contract_view(),
            "trace": trace_line(), "restatement": restatement(),
            "calendar_rows": len(calendar_table()),
            "validate_v01": validate(v1), "validate_v02": validate(v2),
            "routes": routes(), "resolver": resolver_answers(), "a4": a4_after_decision(),
            "decision": {k: val for k, val in decision_record().items() if k not in ("options",)},
            "diff": model_diff(), "copperfield": copperfield(),
            "scoreboard": scoreboard(graph, names, registry)}

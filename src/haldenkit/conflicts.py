"""Chapter 15: finding every definition in use before resolving any.

``haldenkit.definitions`` (Chapter 1) records a definition as data and compares two definitions attribute by
attribute. This module builds the Chapter 15 fortnight on it:

* ``OTD``                          the seven definitions of on-time delivery found at Halden, each with its home,
                                   holder, users and the business reason behind it, as structured rules
* ``shipments`` and ``score``      a seeded month of order lines (June 2027) scored seven ways
* ``timeline``                     one order line whose dates make it on time under some definitions and late
                                   under others
* ``lineage_handover``             every job that writes an on-time figure, taken from the Chapter 14 graph
* ``instances`` and ``detect``     every definition instance found in report SQL, BI semantic models, spreadsheets,
                                   the copilot log and contracts; grouped by concept; conflicts detected by
                                   comparing normalised attributes (never by name alone)
* ``november``                     the hand-built list of November 2026 checked against what discovery found
* ``register``                     the conflict register, ranked by board exposure (board-pack appearances times
                                   the money or decision the figure moves), not by how many reports use it
* ``plant_targets``, ``credits``   the numbers that move when each definition is applied
* ``copilot_sample``               which definition the copilot used in the 41 on-time answers of January
* ``a4_after_discovery``           A4's blocker once the seven are registered under one name
* injections: ``inject_formula_only`` (the calendar-only conflict disappears), ``inject_rank_by_usage``,
  ``inject_resolve_by_majority``

Halden is a Worked scenario. Every instance, shipment and money figure is generated with a fixed seed; the
detector's results are whatever that model of the estate produces. No language model is called.
"""
from __future__ import annotations

import datetime as dt
import functools
import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace

from . import definitions as defs
from . import estate as es
from . import governance as g
from . import value as v

SEED = es.SEED + 15
MONTH = (dt.date(2027, 6, 1), dt.date(2027, 6, 30))
DISCOVERY = (dt.date(2027, 6, 28), dt.date(2027, 7, 9))      # Mon 28 June to Fri 9 July 2027
SIDE_BY_SIDE = dt.date(2027, 7, 7)                           # Wed 7 July: the seven on one page
HANDED_TO_WALT = dt.date(2027, 7, 16)                        # Fri 16 July: register handed over
FIRST_RESOLUTION = dt.date(2027, 8, 3)                       # Tue 3 August: first session, Walt in the chair
JUNETEENTH_OBSERVED = dt.date(2027, 6, 18)                   # Fri; 19 June 2027 is a Saturday
MEXICO = {"P14", "P19", "P20", "P24"}
PLANTS = [f"P{i:02d}" for i in range(1, 27)]
BONUS_TARGET = 92.0                                          # plant scorecard target (per cent)
CREDIT_RATE = 0.02                                           # key-account service credit per late line value
KEY_ACCOUNTS = 12


# ---------------------------------------------------------------------------
# 1. The seven definitions as rules
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Rule:
    rule_id: str
    name: str
    ref: str          # promised | requested
    event: str        # ship | delivery
    grain: str        # line | order
    partial: str      # first | complete | fill95
    calendar: str     # plant | group | customer
    grace: int        # working days after the due date
    reissue: str      # original | reset
    home: str
    held_by: str
    users: tuple[str, ...]
    reason: str
    board_pages: tuple[str, ...] = ()

    def formula(self) -> str:
        ev = {"ship": "ship_date", "delivery": "delivery_date"}[self.event]
        which = {"first": f"first {ev}", "complete": f"{ev} of the last quantity",
                 "fill95": f"{ev} by which 95% of quantity has gone"}[self.partial]
        due = {"promised": "promise_date", "requested": "requested_date"}[self.ref]
        g_ = f" + {self.grace} working days" if self.grace else ""
        return f"share of {self.grain}s where {which} <= {due}{g_}"

    def definition(self) -> defs.Definition:
        filt = ("reissued orders keep the original date",) if self.reissue == "original" else (
            "reissued orders are new orders",)
        return defs.Definition(concept="on-time delivery", definition_id=self.rule_id, formula=self.formula(),
                               filters=filt, grain=f"{self.grain}, month of the due date",
                               time_basis=f"{self.ref} date", calendar=f"{self.calendar} calendar",
                               unit=f"% of {self.grain}s", owner=None, users=self.users, source=self.home)


OTD = (
    Rule("OTD-PLT", "Plant dispatch", "promised", "ship", "line", "first", "plant", 0, "reset",
         "plant scorecard workbooks (26) and `rpt_plant_otd`", "plant managers, through Marcus Odell's operations "
         "excellence team", ("plant managers", "operations review", "plant bonus scheme"),
         "a plant controls when goods leave its dock, not the carrier; it promised the date, so it is measured "
         "against the promise, on its own working days"),
    Rule("OTD-ETL", "Warehouse flag", "promised", "ship", "line", "first", "group", 0, "reset",
         "`fct_ship_line.on_time_flag` (pipeline, 2019)", "Data Platform Engineering (Ravi Sundaram)",
         ("the copilot", "warehouse reports built on `fct_ship_line`"),
         "written in 2019 from the plant definition, with the group calendar because the plant calendars were "
         "not in the warehouse"),
    Rule("OTD-ERP", "ERP delivery performance", "promised", "ship", "line", "complete", "plant", 0, "reset",
         "standard delivery-performance report in eleven ERP instances", "divisional schedulers",
         ("divisional schedulers", "weekly expediting meeting"),
         "the ERP marks a schedule line delivered only when the last quantity has gone"),
    Rule("OTD-BRD", "Board pack", "promised", "delivery", "line", "complete", "plant", 0, "reset",
         "BI semantic model measure `OTD %` (operations model)", "Kofi Mensah, FP&A, for Steven Kaminski",
         ("board pack", "audit committee", "investor relations"),
         "the board wants what the customer received against what Halden promised, line by line",
         ("p. 9 group operations", "p. 11 fasteners", "p. 12 hydraulics", "p. 13 assemblies",
          "p. 18 Mexico plants", "p. 27 COO update", "p. 31 COO update (copilot)")),
    Rule("OTD-SLS", "Sales operations", "requested", "ship", "line", "fill95", "plant", 0, "reset",
         "monthly sales operations report (spreadsheet with SQL extract)", "Michelle Tran, sales operations",
         ("sales directors", "account reviews"),
         "sales commits to the customer's date; a line 95% shipped is treated as served"),
    Rule("OTD-CS", "Customer service OTIF", "requested", "delivery", "order", "complete", "customer", 0,
         "original", "customer-service OTIF dashboard (BI model, customer-service workspace)",
         "Leah Brennan, customer service", ("customer service", "customer complaints review"),
         "a customer judges the whole order against the date it asked for, on its own receiving days, and a "
         "cancelled-and-reissued order is still the order it placed"),
    Rule("OTD-CON", "Key-account contracts", "requested", "delivery", "line", "complete", "customer", 2,
         "original", "service-level clauses in twelve key-account contracts", "the commercial team (contract "
         "owners), with Legal", ("key-account managers", "service-credit calculation"),
         "the contracts give two working days' grace against the requested date and pay a credit per late line"),
)
RULES = {r.rule_id: r for r in OTD}


# ---------------------------------------------------------------------------
# 2. Calendars
# ---------------------------------------------------------------------------
def working(day: dt.date, calendar: str, plant: str) -> bool:
    """Plant calendar: Mexican plants work Monday to Saturday; US plants Monday to Friday and work on 18 June.
    Group and customer calendars: Monday to Friday, with Juneteenth observed on Friday 18 June 2027."""
    if calendar == "plant":
        return day.weekday() < (6 if plant in MEXICO else 5)
    return day.weekday() < 5 and day != JUNETEENTH_OBSERVED


def roll(day: dt.date, calendar: str, plant: str) -> dt.date:
    while not working(day, calendar, plant):
        day += dt.timedelta(days=1)
    return day


def add_working(day: dt.date, n: int, calendar: str, plant: str) -> dt.date:
    day = roll(day, calendar, plant)
    for _ in range(n):
        day = roll(day + dt.timedelta(days=1), calendar, plant)
    return day


# ---------------------------------------------------------------------------
# 3. A month of order lines (seeded)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Line:
    order_id: str
    line_no: int
    plant: str
    customer: str
    key_account: bool
    requested: dt.date                      # delivery date the customer asked for
    promised: dt.date                       # delivery date Halden confirmed
    original_requested: dt.date | None      # set on reissued orders
    original_promised: dt.date | None
    planned_transit: int                    # calendar days the plant plans between dock and customer
    qty: int
    shipments: tuple[tuple[dt.date, int, dt.date], ...]   # (ship date, qty, delivery date)
    value_usd: float


def _ship_day(d: dt.date, plant: str) -> dt.date:
    while d.weekday() == 6 or (plant not in MEXICO and d.weekday() == 5):
        d += dt.timedelta(days=1)
    return d


@functools.lru_cache(maxsize=1)
def shipments() -> tuple[Line, ...]:
    r = random.Random(SEED)
    weights = [3 if p in ("P01", "P02", "P19", "P14", "P05") else 2 if int(p[1:]) % 3 == 0 else 1 for p in PLANTS]
    key = [f"C{n:03d}" for n in range(1, KEY_ACCOUNTS + 1)]
    out = []
    start = dt.date(2027, 5, 17)
    for n in range(1, 4201):
        plant = r.choices(PLANTS, weights)[0]
        cust = r.choice(key) if r.random() < 0.18 else f"C{r.randint(13, 420):03d}"
        req = start + dt.timedelta(days=r.randint(0, 60))
        while req.weekday() >= 5:
            req += dt.timedelta(days=1)
        u = r.random()
        off = 0 if u < 0.86 else r.randint(1, 4) if u < 0.97 else -1
        prom = req + dt.timedelta(days=off)
        while prom.weekday() >= 5:
            prom += dt.timedelta(days=1)
        reissued = r.random() < 0.04
        oreq = req - dt.timedelta(days=r.randint(3, 10)) if reissued else None
        oprom = (prom - (req - oreq)) if reissued else None
        transit = r.choice((1, 2, 2, 3, 3, 4)) + (1 if plant in MEXICO else 0)
        for ln in range(1, r.choice((1, 1, 2, 2, 3, 4)) + 1):
            qty = r.choice((50, 100, 200, 250, 500, 1000, 2000))
            u = r.random()
            slip = -r.randint(0, 2) if u < 0.91 else 1 if u < 0.955 else r.randint(2, 6)
            planned = prom - dt.timedelta(days=transit)
            while not working(planned, "plant", plant):
                planned -= dt.timedelta(days=1)
            s1 = _ship_day(planned + dt.timedelta(days=slip), plant)
            def deliver(sd: dt.date) -> dt.date:
                d = sd + dt.timedelta(days=transit + (1 if r.random() < 0.05 else 0))
                while d.weekday() >= 5 or d == JUNETEENTH_OBSERVED:
                    d += dt.timedelta(days=1)
                return d
            if r.random() < 0.10:
                first = int(qty * r.choice((0.6, 0.75, 0.9, 0.96)))
                s2 = _ship_day(s1 + dt.timedelta(days=r.randint(1, 6)), plant)
                sh = ((s1, first, deliver(s1)), (s2, qty - first, deliver(s2)))
            else:
                sh = ((s1, qty, deliver(s1)),)
            price = r.choice((1.8, 2.4, 3.1, 6.5, 12.0, 27.5))
            out.append(Line(f"SO-{plant[1:]}-{n:05d}", ln, plant, cust, cust in key, req, prom, oreq, oprom, transit,
                            qty, sh, round(qty * price, 2)))
    return tuple(out)


def _ref(line: Line, rule: Rule) -> dt.date:
    if rule.reissue == "original" and line.original_requested is not None:
        return line.original_requested if rule.ref == "requested" else line.original_promised
    return line.requested if rule.ref == "requested" else line.promised


def due(line: Line, rule: Rule) -> dt.date:
    """The date the event must happen by. Ship-based definitions measure the dock date, so the plant's planned
    transit is taken off the reference delivery date; the result is rolled to a working day of the rule's calendar
    and any grace is added in that calendar's working days."""
    ref = _ref(line, rule)
    if rule.event == "ship":
        ref = ref - dt.timedelta(days=line.planned_transit)
    return add_working(ref, rule.grace, rule.calendar, line.plant)


def event_date(line: Line, rule: Rule) -> dt.date:
    idx = 0 if rule.event == "ship" else 2
    if rule.partial == "first":
        return line.shipments[0][idx]
    if rule.partial == "complete":
        return line.shipments[-1][idx]
    need, got = 0.95 * line.qty, 0
    for s in line.shipments:
        got += s[1]
        if got >= need:
            return s[idx]
    return line.shipments[-1][idx]


def line_on_time(line: Line, rule: Rule) -> bool:
    return event_date(line, rule) <= due(line, rule)


def in_month(line: Line, rule: Rule) -> bool:
    return MONTH[0] <= _ref(line, rule) <= MONTH[1]


def score(rule: Rule, lines=None, plant: str | None = None) -> dict:
    lines = lines if lines is not None else shipments()
    pop = [x for x in lines if in_month(x, rule) and (plant is None or x.plant == plant)]
    if rule.grain == "line":
        n, k = len(pop), sum(line_on_time(x, rule) for x in pop)
    else:
        orders = defaultdict(list)
        for x in pop:
            orders[x.order_id].append(line_on_time(x, rule))
        n, k = len(orders), sum(all(v_) for v_ in orders.values())
    return {"rule": rule.rule_id, "population": n, "unit": rule.grain + "s", "on_time": k,
            "pct": round(100 * k / n, 1) if n else None}


def side_by_side() -> dict:
    rows = [dict(score(r), name=r.name, held_by=r.held_by, home=r.home) for r in OTD]
    pcts = [x["pct"] for x in rows]
    lines = shipments()
    return {"month": "June 2027", "order_lines_generated": len(lines),
            "orders_generated": len({x.order_id for x in lines}),
            "reissued_lines": sum(x.original_requested is not None for x in lines),
            "partial_lines": sum(len(x.shipments) > 1 for x in lines),
            "rows": rows, "highest": max(pcts), "lowest": min(pcts), "spread_points": round(max(pcts) - min(pcts), 1),
            "board_figure": next(x["pct"] for x in rows if x["rule"] == "OTD-BRD")}


def differences() -> dict:
    """Attribute-level comparison of the seven, with the Chapter 1 detector."""
    rec = defs.conflict_record([r.definition() for r in OTD])
    pairs = {}
    for i, a in enumerate(OTD):
        for b in OTD[i + 1:]:
            pairs[f"{a.rule_id}|{b.rule_id}"] = sorted(defs.compare(a.definition(), b.definition()))
    only_calendar = [p for p, d in pairs.items() if d == ["calendar"]]
    return {"differing_attributes": rec.differing_attributes if rec else {}, "pairs": pairs,
            "pairs_differing_only_in_calendar": only_calendar,
            "distinct_by_all_attributes": len({tuple(sorted(r.definition().normalised().items())) for r in OTD}),
            "distinct_by_formula_only": len({r.definition().normalised()["formula"] for r in OTD})}


def axes_table() -> list[dict]:
    return [{"rule": r.rule_id, "name": r.name, "reference": r.ref, "event": r.event, "grain": r.grain,
             "partial": r.partial, "calendar": r.calendar, "grace_days": r.grace, "reissue": r.reissue} for r in OTD]


def timeline() -> dict:
    """One P19 key-account line on which the plant calendar and the group calendar disagree: the first such line
    in order-number order."""
    best = None
    for x in shipments():
        if x.plant != "P19" or not x.key_account or not all(in_month(x, r) for r in OTD):
            continue
        res = {r.rule_id: line_on_time(x, r) for r in OTD}
        if res["OTD-PLT"] != res["OTD-ETL"]:
            best = (x, res)
            break
    x, res = best
    return {"order": x.order_id, "line": x.line_no, "plant": x.plant, "customer": x.customer,
            "key_account": x.key_account, "qty": x.qty, "planned_transit_days": x.planned_transit,
            "requested": x.requested.isoformat(), "promised": x.promised.isoformat(),
            "shipments": [{"ship": s.isoformat(), "ship_day": s.strftime("%a"), "qty": q, "delivered": d.isoformat(),
                           "delivered_day": d.strftime("%a")} for s, q, d in x.shipments],
            "verdicts": {r.rule_id: {"on_time": res[r.rule_id], "due": due(x, r).isoformat(),
                                     "due_day": due(x, r).strftime("%a"),
                                     "event": event_date(x, r).isoformat()} for r in OTD},
            "on_time_count": sum(res.values()), "late_count": len(OTD) - sum(res.values())}


def plant_targets() -> dict:
    """Plants at or above the 95% scorecard target under each line-level definition."""
    out = {}
    for r in OTD:
        if r.grain != "line":
            continue
        hits = [p for p in PLANTS if (score(r, plant=p)["pct"] or 0) >= BONUS_TARGET]
        out[r.rule_id] = {"plants_at_target": len(hits), "of": len(PLANTS)}
    p19 = {r.rule_id: score(r, plant="P19")["pct"] for r in OTD}
    return {"target_pct": BONUS_TARGET, "by_rule": out, "p19_by_rule": p19}


def credits() -> dict:
    """Service credits on key-account lines late under the contract definition, and what the other
    definitions would have said about the same lines (June 2027; annualised by twelve, Worked scenario)."""
    con = RULES["OTD-CON"]
    lines = [x for x in shipments() if x.key_account and in_month(x, con)]
    late = [x for x in lines if not line_on_time(x, con)]
    june = round(sum(x.value_usd for x in late) * CREDIT_RATE, 2)
    brd_late = [x for x in lines if in_month(x, RULES["OTD-BRD"]) and not line_on_time(x, RULES["OTD-BRD"])]
    return {"key_account_lines": len(lines), "late_under_contract": len(late), "credit_rate": CREDIT_RATE,
            "june_credits_usd": june, "annualised_usd": round(june * 12, 2),
            "key_account_lines_late_under_board": len(brd_late)}


# ---------------------------------------------------------------------------
# 4. Where on-time figures are written: the Chapter 14 graph hands over the list
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def lineage_handover() -> dict:
    from . import observed as ob
    rows = ob.reconcile()["rows"]
    graph = {k: x for k, x in rows.items() if x["band"] != ob.BANDS[3]}
    targets = sorted({t for (_, t) in graph if "otd" in t})
    by_layer = Counter(t.split("_", 1)[0] for t in targets)
    writers = defaultdict(set)
    for res in es.run_pass("D"):
        if res.status == "resolved":
            for _, t in res.tables:
                if es.canon(t) in targets:
                    writers[es.canon(t)].add(res.path)
    for e, s in ob.observed().items():
        if e[1] in targets:
            writers[e[1]] |= s["files"]
    files = sorted({p for ps in writers.values() for p in ps})
    figure_tables = [t for t in targets if t.startswith(("mart_", "rpt_"))]
    r = random.Random(SEED + 1)
    pick = {t: r.choices(("OTD-ETL", "OTD-PLT", "OTD-ERP", "OTD-BRD", "OTD-SLS", None),
                         (52, 9, 7, 4, 3, 25))[0] for t in figure_tables}
    verified = sum(1 for (s, t), x in graph.items() if t in targets and x["status"] == "verified")
    return {"tables_written": len(targets), "by_layer": dict(sorted(by_layer.items())), "writer_files": len(files),
            "edges_into_them": sum(1 for (_, t) in graph if t in targets), "edges_verified_by_trace": verified,
            "figure_tables": len(figure_tables),
            "figure_tables_by_definition": dict(sorted(Counter(x or "passes a figure through" for x in pick.values()).items())),
            "first_figure_tables": figure_tables[:6], "assignment": pick}


# ---------------------------------------------------------------------------
# 5. Every definition instance in the estate, grouped and compared
# ---------------------------------------------------------------------------
SOURCES = ("report SQL", "BI semantic model", "spreadsheet", "copilot log", "contract or scorecard")


@dataclass(frozen=True)
class Instance:
    label: str               # what the source calls it
    concept: str             # after label normalisation
    source: str              # one of SOURCES
    location: str
    definition: defs.Definition


@dataclass(frozen=True)
class Spec:
    concept: str
    domain: str
    n_defs: int
    differs: str                  # attribute the variants differ in
    board_pages: int = 0
    money_usd: float = 0.0
    money_basis: str = ""
    holders: tuple[str, ...] = ()
    owner: str | None = None
    november: bool = True
    note: str = ""


# Board-pack conflicts, written by hand (money is what the figure moves or decides, Worked scenario input).
BOARD = (
    Spec("on-time delivery", "operations", 7, "formula", 7, 0.0, "service credits plus plant bonus pool",
         ("plants", "Data Platform", "schedulers", "FP&A", "sales operations", "customer service", "commercial"),
         "Marcus Odell"),
    Spec("order backlog, month-end", "sales", 2, "calendar", 3, 2_400_000, "revenue-timing decision at close",
         ("FP&A", "plant controllers (last-Saturday close)"), None, False,
         "identical formula; two plants close on the last Saturday of the month"),
    Spec("inventory turns", "finance", 3, "formula", 3, 1_900_000, "working-capital target in the incentive plan",
         ("FP&A", "plant controllers", "supply chain"), "Walt Brubaker"),
    Spec("scrap rate", "production", 4, "filters", 2, 2_100_000, "scrap cost and the cost-down programme",
         ("plants", "quality", "manufacturing finance")),
    Spec("first-pass yield", "quality", 3, "grain", 2, 1_200_000, "warranty reserve review", ("quality", "plants")),
    Spec("days sales outstanding", "finance", 2, "time_basis", 2, 1_500_000, "bank covenant calculation",
         ("treasury", "credit control"), "Steven Kaminski"),
    Spec("headcount", "people", 3, "unit", 2, 900_000, "labour budget", ("HR", "FP&A", "plants")),
    Spec("recordable incident rate", "safety", 2, "filters", 2, 1_300_000, "safety disclosure", ("EHS", "plants")),
    Spec("supplier lead time", "procurement", 3, "formula", 1, 1_700_000, "safety-stock policy",
         ("procurement", "planning", "receiving"), "Joanna Kessler"),
    Spec("gross margin by plant", "finance", 2, "formula", 2, 2_800_000, "plant investment decisions",
         ("FP&A", "manufacturing finance"), "Walt Brubaker"),
    Spec("capacity utilisation", "production", 3, "time_basis", 2, 1_100_000, "capital expenditure requests",
         ("plants", "engineering")),
    Spec("customer complaints rate", "quality", 2, "grain", 1, 400_000, "key-account reviews",
         ("customer service", "quality")),
    Spec("excess and obsolete stock", "finance", 2, "filters", 2, 2_600_000, "EO reserve", ("FP&A", "plants"),
         "Walt Brubaker"),
    Spec("freight cost per unit", "logistics", 2, "unit", 1, 700_000, "freight tender", ("logistics", "FP&A")),
    Spec("energy per unit", "operations", 2, "unit", 1, 300_000, "sustainability report", ("EHS", "plants")),
    Spec("overtime hours", "people", 2, "filters", 1, 600_000, "labour budget", ("HR", "plants")),
    Spec("warranty claims", "quality", 2, "time_basis", 1, 800_000, "warranty reserve", ("quality", "finance")),
    Spec("purchase price variance", "procurement", 2, "formula", 1, 1_400_000, "procurement savings claim",
         ("procurement", "FP&A"), "Joanna Kessler"),
    Spec("forecast accuracy", "planning", 3, "formula", 1, 500_000, "inventory policy", ("planning", "sales")),
    Spec("net working capital", "finance", 2, "time_basis", 1, 1_600_000, "incentive plan", ("treasury", "FP&A")),
    Spec("expedite cost", "logistics", 2, "filters", 1, 450_000, "freight budget", ("logistics", "plants")),
    Spec("machine downtime", "production", 3, "formula", 1, 650_000, "maintenance budget", ("plants", "maintenance")),
    Spec("active customers", "sales", 2, "time_basis", 1, 350_000, "sales targets", ("sales", "FP&A")),
    Spec("price realisation", "sales", 2, "formula", 1, 1_250_000, "pricing actions", ("sales", "FP&A")),
    Spec("cost of poor quality", "quality", 3, "filters", 1, 950_000, "quality programme", ("quality", "finance")),
    Spec("employee turnover", "people", 2, "time_basis", 1, 400_000, "retention plan", ("HR", "plants")),
    Spec("order intake", "sales", 2, "calendar", 1, 1_050_000, "sales guidance", ("sales", "FP&A")),
    Spec("supplier on-time delivery (inbound)", "procurement", 2, "formula", 1, 550_000,
         "supplier scorecard and sourcing decisions", ("procurement", "receiving"), "Joanna Kessler",
         note="a homonym: procurement used 'on-time delivery' for supplier deliveries; split into its own concept"),
    Spec("material availability", "planning", 2, "grain", 1, 300_000, "production plan", ("planning", "plants")),
    Spec("returns rate", "sales", 2, "grain", 1, 250_000, "customer credit notes", ("customer service", "sales")),
    Spec("standard cost roll variance", "finance", 2, "time_basis", 1, 1_150_000, "quarter-end inventory valuation",
         ("manufacturing finance", "plant controllers"), "Walt Brubaker"),
)
# November candidates that discovery showed were one definition under two names (not conflicts).
SYNONYM_PAIRS = (
    ("net sales", "net revenue", True), ("units shipped", "shipped quantity", False),
    ("open orders", "order book", False), ("production volume", "units produced", False),
    ("quality holds", "blocked stock", False), ("receipts", "goods received", False),
    ("supplier count", "active suppliers", False), ("labour hours", "direct hours", False),
    ("plant OEE", "overall equipment effectiveness", False), ("scrap value", "scrap cost", False),
    ("days of supply", "inventory days", False), ("late lines", "past-due lines", False),
    ("credit notes", "customer credits", False), ("maintenance spend", "maintenance cost", False),
)
DOMAIN_MEASURES = {
    "operations": ["dock-to-stock time", "pick accuracy", "cycle count accuracy", "changeover time", "schedule adherence",
                   "takt attainment", "line stoppages", "work-in-progress days", "kanban misses", "shift output",
                   "material shortages", "rework hours", "throughput", "lead time to customer", "on-time start"],
    "production": ["yield loss", "batch size", "setup hours", "routing compliance", "planned hours", "actual hours",
                   "unplanned stops", "tool life", "parts per hour", "line efficiency", "labour productivity",
                   "material usage variance", "production order ageing", "confirmation lag", "scrap weight"],
    "quality": ["defects per million", "inspection pass rate", "supplier defect rate", "audit findings",
                "corrective actions open", "concession count", "hold release time", "calibration overdue",
                "nonconformance cost", "complaint closure time", "lot rejection rate", "test coverage"],
    "finance": ["accrual accuracy", "close duration", "cost centre variance", "capex spend", "depreciation",
                "intercompany balance", "unbilled revenue", "FX impact", "overhead absorption", "budget variance",
                "cash conversion cycle", "days payable outstanding", "bad debt", "write-offs", "inventory reserve"],
    "sales": ["quote conversion", "price per unit", "discount depth", "customer profitability", "order size",
              "backorder value", "lost sales", "new customer revenue", "sales per head", "rebate accrual",
              "contract coverage", "list price compliance", "pipeline value", "win rate"],
    "procurement": ["spend under contract", "PO cycle time", "supplier count by category", "maverick spend",
                    "invoice match rate", "price index", "supplier risk score", "lead time variance",
                    "single-source share", "payment terms", "receipt accuracy", "supplier quality score"],
    "logistics": ["freight per pallet", "truck fill", "carrier on-time pickup", "damage rate", "transit time",
                  "warehouse utilisation", "shipments per day", "detention cost", "export lead time", "parcel share"],
    "planning": ["plan stability", "safety stock coverage", "stock-out days", "MRP exceptions", "forecast bias",
                 "demand variability", "replenishment lead time", "plan attainment", "frozen-zone changes"],
    "people": ["absenteeism", "training hours", "time to hire", "temporary labour share", "span of control",
               "grievances", "internal fill rate", "overtime cost", "labour cost per hour"],
    "safety": ["near misses", "lost-time injuries", "safety observations", "permit compliance", "ergonomic cases"],
}
DIFFERS_MIX = (("formula", 52), ("filters", 18), ("time_basis", 10), ("grain", 8), ("calendar", 6), ("unit", 6))
N_LONG_TAIL_CONFLICTS = 181 - 1          # non-board conflicts besides the inbound homonym already in BOARD... see _specs
N_SINGLE = 936                           # concepts found with exactly one definition


def _variant(base: defs.Definition, attr: str, i: int) -> defs.Definition:
    if i == 0:
        return base
    if attr == "formula":
        return replace(base, formula=base.formula + f" * adj_{i}")
    if attr == "filters":
        return replace(base, filters=base.filters + (f"exclude segment {i}",))
    if attr == "grain":
        return replace(base, grain=["plant, month", "group, month", "line, week", "customer, month"][i % 4])
    if attr == "time_basis":
        return replace(base, time_basis=["posting date", "document date", "snapshot date", "period end"][i % 4])
    if attr == "calendar":
        return replace(base, calendar=["4-4-5", "fiscal (last Saturday)", "plant shift calendar"][i % 3])
    return replace(base, unit=["USD", "units", "per cent", "kg", "hours"][i % 5])


@functools.lru_cache(maxsize=1)
def _specs() -> tuple[tuple[Spec, ...], tuple[str, ...]]:
    """All conflicted concepts (board and long tail) and the single-definition concepts."""
    r = random.Random(SEED + 2)
    names = [f"{m} ({d})" if False else m for d, ms in DOMAIN_MEASURES.items() for m in ms]
    used = {s.concept for s in BOARD} | {a for a, b, _ in SYNONYM_PAIRS} | {b for a, b, _ in SYNONYM_PAIRS}
    pool = [n for n in names if n not in used]
    doms = {m: d for d, ms in DOMAIN_MEASURES.items() for m in ms}
    tail = []
    scopes = ("", " by plant", " by customer", " by division", " weekly", " by material", " by region",
              " by supplier", " month-to-date", " rolling 12 months")
    i = 0
    while len(tail) < 212 - len(BOARD):
        base = pool[i % len(pool)]
        name = base + scopes[(i // len(pool)) % len(scopes)]
        i += 1
        if name in used:
            continue
        used.add(name)
        attr = r.choices([a for a, _ in DIFFERS_MIX], [w for _, w in DIFFERS_MIX])[0]
        tail.append(Spec(name, doms[base], r.choice((2, 2, 2, 3, 3, 4)), attr,
                         holders=tuple(sorted(r.sample(("plants", "FP&A", "sales", "procurement", "quality",
                                                        "logistics", "planning", "HR", "Data Platform"), 2)))))
    # 14 conflicts nobody listed in November: the backlog (board) plus 13 in the tail, mostly non-formula
    quiet = [k for k, s in enumerate(tail) if s.differs != "formula"]
    loud = [k for k, s in enumerate(tail) if s.differs == "formula"]
    new_idx = set(r.sample(quiet, 9) + r.sample(loud, 4))
    tail = [replace(s, november=k not in new_idx) for k, s in enumerate(tail)]
    singles = []
    while len(singles) < N_SINGLE:
        base = pool[i % len(pool)]
        name = base + scopes[(i // len(pool)) % len(scopes)]
        i += 1
        if name not in used:
            used.add(name)
            singles.append(name)
    return tuple(BOARD) + tuple(tail), tuple(singles)


LABELS = {"on-time delivery": ("OTD %", "On Time Delivery", "on-time %", "delivery performance", "OTIF",
                               "on_time_flag")}


def _locations(src: str, concept: str, k: int) -> str:
    slug = concept.replace(" ", "_").replace(",", "").replace("(", "").replace(")", "")[:24]
    return {"report SQL": f"reports/{slug}_{k:02d}.sql", "BI semantic model": f"model:{k % 14 + 1:02d}/measure:{slug}",
            "spreadsheet": f"\\\\fs\\finance\\{slug}_{k:02d}.xlsx", "copilot log": f"copilot:jan-sample:{k:03d}",
            "contract or scorecard": f"contract:{k:02d}"}[src]


@functools.lru_cache(maxsize=1)
def instances() -> tuple[Instance, ...]:
    r = random.Random(SEED + 3)
    specs, singles = _specs()
    out: list[Instance] = []
    # on-time delivery: where each of the seven was found
    sql = Counter(x for x in lineage_handover()["assignment"].values() if x)
    otd_where = {"OTD-PLT": {"spreadsheet": 26, "report SQL": sql["OTD-PLT"]},
                 "OTD-ETL": {"report SQL": sql["OTD-ETL"], "copilot log": 23},
                 "OTD-ERP": {"report SQL": 11 + sql["OTD-ERP"]}, "OTD-BRD": {"BI semantic model": 3, "copilot log": 9},
                 "OTD-SLS": {"spreadsheet": 1, "report SQL": 1}, "OTD-CS": {"BI semantic model": 1, "report SQL": 2},
                 "OTD-CON": {"contract or scorecard": KEY_ACCOUNTS}}
    for rid, where in otd_where.items():
        d = RULES[rid].definition()
        for src, n in where.items():
            for k in range(n):
                out.append(Instance(r.choice(LABELS["on-time delivery"]), "on-time delivery", src,
                                    _locations(src, "on-time delivery " + rid, k), d))
    for s in specs[1:]:
        base = defs.Definition(concept=s.concept, definition_id=s.concept.upper()[:12], formula=f"agg({s.concept})",
                               grain="plant, month", time_basis="posting date", calendar="gregorian", unit="USD")
        for i in range(s.n_defs):
            d = replace(_variant(base, s.differs, i), definition_id=f"{s.concept[:16]}#{i + 1}")
            srcs = (("spreadsheet",) if not s.november and i == s.n_defs - 1 else
                    tuple(r.sample(SOURCES[:3], r.choice((1, 1, 2)))))
            for src in srcs:
                for k in range(r.choice((1, 1, 2, 3, 5))):
                    out.append(Instance(s.concept, s.concept, src, _locations(src, s.concept, k + 10 * i), d))
    for a, b, _ in SYNONYM_PAIRS:
        d = defs.Definition(concept=a, definition_id=a.upper()[:12], formula=f"agg({a})", grain="plant, month",
                            time_basis="posting date")
        for lab in (a, b):
            for k in range(r.choice((2, 3, 4))):
                out.append(Instance(lab, a, r.choice(SOURCES[:3]), _locations("report SQL", lab, k), d))
    for c in singles:
        d = defs.Definition(concept=c, definition_id=c.upper()[:12], formula=f"agg({c})", grain="plant, month",
                            time_basis="posting date")
        for k in range(r.choice((1, 1, 1, 2, 3, 4, 6))):
            out.append(Instance(c, c, r.choice(SOURCES[:3]), _locations(r.choice(SOURCES[:3]), c, k), d))
    return tuple(out)


def _sig(d: defs.Definition, attrs: tuple[str, ...]) -> tuple:
    n = d.normalised()
    return tuple((a, n[a]) for a in attrs)


def detect(insts=None, attrs: tuple[str, ...] = defs.COMPARED) -> dict:
    """Group instances by concept and report every concept with more than one distinct normalised definition."""
    insts = insts if insts is not None else instances()
    by = defaultdict(list)
    for x in insts:
        by[x.concept].append(x)
    conflicts = {}
    for c, xs in by.items():
        sigs = {}
        for x in xs:
            sigs.setdefault(_sig(x.definition, attrs), []).append(x)
        if len(sigs) > 1:
            reps = [v_[0].definition for v_ in sigs.values()]
            reps = [replace(d, concept=c) for d in reps]
            diffs = Counter()
            for i, a in enumerate(reps):
                for b in reps[i + 1:]:
                    diffs.update(k for k in defs.compare(a, b) if k in attrs)
            conflicts[c] = {"definitions": len(sigs), "instances": len(xs),
                            "sources": dict(sorted(Counter(x.source for x in xs).items())),
                            "differs_in": sorted(diffs)}
    return {"instances": len(insts), "concepts": len(by), "in_conflict": len(conflicts),
            "single_definition": len(by) - len(conflicts), "conflicts": conflicts,
            "instances_by_source": dict(sorted(Counter(x.source for x in insts).items()))}


def where_each_lives() -> dict:
    """Instances of each on-time definition by source kind (Figure 15.3)."""
    out = defaultdict(Counter)
    for x in instances():
        if x.concept == "on-time delivery":
            out[x.definition.definition_id][x.source] += 1
    return {k: dict(sorted(out[k].items())) for k in RULES}


def labels() -> dict:
    """Surface names that discovery mapped to one concept, and the synonyms it found."""
    insts = instances()
    otd = sorted({x.label for x in insts if x.concept == "on-time delivery"})
    syn = [(a, b) for a, b, _ in SYNONYM_PAIRS]
    return {"on_time_labels": otd, "synonym_pairs": len(syn), "first_synonyms": syn[:4]}


def november() -> dict:
    """The hand-built list of November 2026 against what discovery found."""
    specs, _ = _specs()
    found = detect()["conflicts"]
    nov = [s.concept for s in specs if s.november] + [a for a, b, _ in SYNONYM_PAIRS]
    nov_board = [s.concept for s in specs if s.november and s.board_pages] + [a for a, b, x in SYNONYM_PAIRS if x]
    confirmed = [c for c in nov if c in found]
    not_conflicts = [c for c in nov if c not in found]
    new = [c for c in found if c not in nov]
    new_specs = [s for s in specs if s.concept in new]
    return {"november_candidates": len(nov), "november_board": len(nov_board), "confirmed": len(confirmed),
            "not_conflicts": len(not_conflicts), "not_conflicts_were": "one definition under two names",
            "new": len(new), "new_board": [c for c in new if any(s.concept == c and s.board_pages for s in specs)],
            "new_by_attribute": dict(sorted(Counter(s.differs for s in new_specs).items())),
            "new_with_a_definition_only_in_spreadsheets": sum(
                1 for c in new if set(found[c]["sources"]) <= {"spreadsheet", "report SQL", "BI semantic model"}
                and found[c]["sources"].get("spreadsheet")),
            "in_conflict_now": len(found),
            "board_confirmed": sum(1 for c in nov_board if c in found),
            "board_now": sum(1 for s in specs if s.board_pages and s.concept in found)}


# ---------------------------------------------------------------------------
# 6. The register, ranked by board exposure
# ---------------------------------------------------------------------------
def _otd_money() -> float:
    return credits()["annualised_usd"] + BONUS_POOL_USD


BONUS_POOL_USD = 1_560_000.0      # plant managers' annual bonus pool weighted on OTD-PLT (Worked scenario input)


@functools.lru_cache(maxsize=1)
def register() -> list[dict]:
    specs, _ = _specs()
    found = detect()["conflicts"]
    sb = side_by_side()
    rows = []
    for s in specs:
        if s.concept not in found:
            continue
        f = found[s.concept]
        money = _otd_money() if s.concept == "on-time delivery" else s.money_usd
        rows.append({"concept": s.concept, "domain": s.domain, "definitions": f["definitions"],
                     "instances": f["instances"], "sources": f["sources"], "differs_in": f["differs_in"],
                     "holders": list(s.holders), "board_appearances": s.board_pages, "money_usd": round(money, 2),
                     "money_basis": s.money_basis,
                     "exposure": round(s.board_pages * money / 1e6, 2),
                     "moves": (f"{sb['lowest']}% to {sb['highest']}% for June 2027" if s.concept == "on-time delivery"
                               else "not yet computed"),
                     "owner": s.owner, "decides": s.owner or "the executive who names an owner",
                     "status": "found; every definition written up and confirmed by its holder"
                     if s.concept == "on-time delivery" else "found; written up",
                     "november": s.november, "note": s.note})
    rows.sort(key=lambda x: (-x["exposure"], -x["instances"], x["concept"]))
    for i, x in enumerate(rows, 1):
        x["rank"] = i
        x["id"] = f"CNF-{i:03d}"
    return rows


def register_summary() -> dict:
    rows = register()
    board = [x for x in rows if x["board_appearances"]]
    return {"in_conflict": len(rows), "in_board_pack": len(board),
            "board_appearances": sum(x["board_appearances"] for x in board),
            "board_with_owner": sum(1 for x in board if x["owner"]),
            "top_ten": [{k: x[k] for k in ("id", "concept", "definitions", "board_appearances", "money_usd",
                                          "exposure", "owner", "decides")} for x in rows[:10]],
            "by_usage_top_five": [x["concept"] for x in sorted(rows, key=lambda x: (-x["instances"], x["concept"]))[:5]]}


def inject_rank_by_usage() -> dict:
    """Rank by how many reports and sheets use a concept, the way most lists are built."""
    rows = register()
    by_use = sorted(rows, key=lambda x: (-x["instances"], x["concept"]))
    pos = {x["concept"]: i for i, x in enumerate(by_use, 1)}
    top_by_use = [x["concept"] for x in by_use[:10]]
    board_in_top = sum(1 for x in by_use[:10] if x["board_appearances"])
    return {"top_ten_by_usage": top_by_use, "board_pack_concepts_in_that_top_ten": board_in_top,
            "rank_by_usage_of_top_three_by_exposure": {x["concept"]: pos[x["concept"]] for x in rows[:3]},
            "order_backlog_rank_by_usage": pos["order backlog, month-end"]}


def inject_formula_only() -> dict:
    """Compare formula text only, the shortcut most detectors take."""
    full = detect()
    short = detect(attrs=("formula",))
    lost = sorted(set(full["conflicts"]) - set(short["conflicts"]))
    d = differences()
    return {"in_conflict_all_attributes": full["in_conflict"], "in_conflict_formula_only": short["in_conflict"],
            "missed": len(lost), "board_pack_missed": [c for c in lost if any(s.concept == c and s.board_pages
                                                                              for s in BOARD)],
            "on_time_definitions_seen": d["distinct_by_formula_only"],
            "on_time_definitions_present": d["distinct_by_all_attributes"],
            "merged_pair": d["pairs_differing_only_in_calendar"]}


def inject_resolve_by_majority() -> dict:
    """Pick the definition used by the most instances and switch every figure to it, before anyone decides."""
    insts = [x for x in instances() if x.concept == "on-time delivery"]
    use = Counter(x.definition.definition_id for x in insts)
    winner, n = use.most_common(1)[0]
    sb = {x["rule"]: x["pct"] for x in side_by_side()["rows"]}
    w = sb[winner]
    return {"winner": winner, "instances": n, "of": len(insts), "winner_pct": w,
            "figures_that_move": {k: round(w - p, 1) for k, p in sb.items() if k != winner},
            "board_figure_would_move_points": round(w - sb["OTD-BRD"], 1),
            "contract_lines_affected": credits()["key_account_lines"]}


# ---------------------------------------------------------------------------
# 7. The copilot's January answers, A4 and the Scoreboard
# ---------------------------------------------------------------------------
COPILOT_JAN_OTD = 41      # on-time questions in the 120 sampled in January (Chapter 8)


def copilot_sample() -> dict:
    r = random.Random(SEED + 4)
    kinds = ["read `fct_ship_line.on_time_flag` (OTD-ETL)"] * 23 + ["used the BI measure `OTD %` (OTD-BRD)"] * 9 + \
            ["wrote its own SQL from ship and promise dates, no calendar"] * 6 + ["declined to answer"] * 3
    r.shuffle(kinds)
    c = Counter(kinds)
    return {"sampled_in_january": 120, "on_time_questions": COPILOT_JAN_OTD, "by_route": dict(sorted(c.items())),
            "said_which_definition": 0}


def a4_after_discovery(names=None, registry=None) -> dict:
    names = dict(names or {})
    registry = dict(registry or {})
    names["on-time delivery"] = [r.rule_id for r in OTD]
    for r in OTD:
        registry[r.rule_id] = r.definition()
    a4 = next(a for a in v.AGENTS if a.agent_id == "A4")
    before = g.resolve("on-time delivery", {}, {})
    after = g.resolve("on-time delivery", names, registry)
    return {"agent": a4.agent_id, "name": a4.name, "before": f"concept:on-time delivery ({before.outcome})",
            "after": f"concept:on-time delivery ({after.outcome})", "reason": after.reason,
            "candidates": after.candidates, "can_start": False}


def scoreboard(graph=None, names=None, registry=None) -> dict:
    from . import observed as ob
    out = ob.scoreboard(graph, names, registry)
    s = register_summary()
    out["definitions_in_conflict"] = f"{s['in_conflict']} concepts ({s['in_board_pack']} in the board pack)"
    out["on_time_definitions"] = f"{len(OTD)} found, written up and confirmed by their holders; 0 approved"
    out["board_pack_conflicts_with_owner"] = f"{s['board_with_owner']} of {s['in_board_pack']}"
    out["a4_blockers"] = [a4_after_discovery()["after"]]
    out["first_resolution"] = f"on-time delivery, chaired by Walt Brubaker, {FIRST_RESOLUTION.isoformat()}"
    return out


def register_csv() -> str:
    cols = ["id", "rank", "concept", "domain", "definitions", "instances", "board_appearances", "money_usd",
            "exposure", "differs_in", "owner", "decides", "status", "november"]
    L = [",".join(cols)]
    for x in register():
        vals = []
        for c in cols:
            val = x[c]
            if isinstance(val, list):
                val = ";".join(val)
            val = "" if val is None else str(val)
            vals.append('"' + val.replace('"', "'") + '"' if ("," in val or ";" in val) else val)
        L.append(",".join(vals))
    return "\n".join(L) + "\n"


def register_markdown() -> str:
    s, sb, n = register_summary(), side_by_side(), november()
    L = ["# Conflict register, ranked by board exposure (halden-kit ch15)", "",
         "Worked scenario. Discovery Mon 28 June to Fri 9 July 2027. Exposure = board-pack appearances x money the "
         "figure moves or decides (US$ millions); a ranking index, not a forecast.", "",
         f"Concepts in conflict: {s['in_conflict']}; in the board pack: {s['in_board_pack']} "
         f"({s['board_appearances']} appearances). November list: {n['november_candidates']} candidates, "
         f"{n['confirmed']} confirmed, {n['not_conflicts']} one definition under two names, {n['new']} new.", "",
         "| ID | Concept | Definitions | Board appearances | Money (US$) | Exposure | Owner | Decides |",
         "|---|---|---|---|---|---|---|---|"]
    for x in s["top_ten"]:
        L.append(f"| {x['id']} | {x['concept']} | {x['definitions']} | {x['board_appearances']} | "
                 f"{x['money_usd']:,.0f} | {x['exposure']} | {x['owner'] or 'none'} | {x['decides']} |")
    L += ["", "## On-time delivery, June 2027, seven ways", "", "| Definition | Population | On time | % |",
          "|---|---|---|---|"]
    for x in sb["rows"]:
        L.append(f"| {x['rule']} {x['name']} | {x['population']} {x['unit']} | {x['on_time']} | {x['pct']} |")
    return "\n".join(L) + "\n"


def copperfield() -> dict:
    """Copperfield Dairy: one analyst, one ERP; the covenant figure's word 'inventory' found in four places."""
    found = [("ERP inventory valuation report", "owned stock at standard cost"),
             ("borrowing-base workbook", "owned stock less bill-and-hold"),
             ("bank portal template", "eligible inventory per the facility agreement"),
             ("monthly management pack", "owned stock at standard cost")]
    distinct = len({d for _, d in found})
    return {"places": len(found), "distinct_definitions": distinct, "found": found,
            "hours": 6, "decides": "Paul Brenner (CFO), with the facility agreement as the reference"}


def run_chapter(graph=None, names=None, registry=None) -> dict:
    return {"window": {"discovery": [d.isoformat() for d in DISCOVERY], "side_by_side": SIDE_BY_SIDE.isoformat(),
                       "handed_to_walt": HANDED_TO_WALT.isoformat(), "first_resolution": FIRST_RESOLUTION.isoformat()},
            "lineage_handover": {k: x for k, x in lineage_handover().items() if k != "assignment"},
            "axes": axes_table(), "side_by_side": side_by_side(), "differences": {
                k: x for k, x in differences().items() if k != "pairs"},
            "timeline": timeline(), "where_each_lives": where_each_lives(), "plant_targets": plant_targets(), "credits": credits(),
            "detect": {k: x for k, x in detect().items() if k != "conflicts"}, "labels": labels(),
            "november": november(), "register": register_summary(), "copilot": copilot_sample(),
            "a4": a4_after_discovery(), "copperfield": copperfield(),
            "scoreboard": scoreboard(graph, names, registry)}

"""Chapter 31: the semantic layer for twenty concepts (haldenkit.semantic_layer).

Chapter 15 ranked 212 concepts in conflict; Chapter 16 resolved the first (on-time delivery) into a semantic model. This module
takes the top twenty rows of that register through a resolution process and serves them through one interface:

* ``CONCEPTS``        the twenty, in register order, each with the six approved attributes (formula, filters, grain, time basis,
                      calendar, unit), a freshness limit and a lineage count (stated inputs)
* ``timeline``        twelve weekly sessions from Tue 14 Nov 2028 (two concepts a session, exposure order); owners nominated on stated
                      dates; first drafts checked by ``validate_record`` and returned if incomplete
* ``Layer.resolve``   one interface: approved record or a named refusal (no approved definition, ambiguous, retired name, not served);
                      the thesaurus (preferred, variant, related) feeds the lookup and never confers approval
* ``resolver_test``   240 seeded questions through three resolvers (exact name, thesaurus-nearest fail-open, thesaurus plus layer)
* ``query_log``       twelve weeks of queries by route; direct queries on a live concept counted as the leak
* ``board_coverage``  share of board-pack figures served through the layer, by pack month
* ``change_record``   the Chapter 30 decision record reused for a change to an approved definition
* ``copperfield``     six concepts, one analyst, nine workbooks
* ``inject_*``        three failure injections (direct-queries-open, thesaurus-as-definition, fail-open-on-missing)

Halden and Copperfield are Worked scenarios. No language model is called. Stated inputs: nomination dates, session capacity, route
volumes and adoption curves, the thesaurus terms, the draft defects. Everything else is computed.
"""
from __future__ import annotations

import datetime as dt
import functools
import random
import re
from collections import Counter, OrderedDict
from dataclasses import dataclass, field, replace

from . import conflicts as cf
from . import semantic_model as sm

SEED = 20261059
START = dt.date(2028, 11, 13)            # Monday, week 1
WEEKS = 12
SESSION_CAPACITY = 2                     # concepts decided in one weekly session (Tuesday)
PACKS = (dt.date(2028, 11, 16), dt.date(2028, 12, 21), dt.date(2029, 1, 18), dt.date(2029, 2, 15))   # third Thursdays
PACK_CUTOFF_DAYS = 7                     # a definition live at least a week before the pack is read by the pack build
SIX = ("formula", "filters", "grain", "time_basis", "calendar", "unit")

# rank: (name, formula, filters, grain, time_basis, calendar, unit, variants, related, freshness_h, edges, unresolved)
_RAW = {
    1: ("on-time delivery", "lines delivered complete by promised date / lines due", "customer holds excluded; Halden reissues keep original date", "order line", "delivery event date", "customer", "percent", ("on time delivery", "OTD (group)"), ("OTIF", "on-time dispatch"), 26, 19, 0),
    2: ("order backlog, month-end", "sum of open order-line value at last working day", "cancelled and on-hold-credit lines excluded", "order line", "month-end snapshot", "group", "US dollars", ("backlog", "open order book"), ("order intake", "backorder value by plant"), 26, 14, 0),
    3: ("inventory turns", "trailing-12-month cost of goods sold / average monthly inventory at standard", "consignment stock excluded", "plant-month", "posting date", "group", "turns a year", ("stock turns", "inventory turnover"), ("days inventory", "net working capital"), 26, 11, 0),
    4: ("gross margin by plant", "(net sales - standard cost of goods sold) / net sales", "intercompany sales excluded", "plant-month", "posting date", "group", "percent", ("plant gross margin", "GM by plant"), ("standard cost roll variance",), 26, 17, 0),
    5: ("excess and obsolete stock", "inventory value above the policy reserve basis", "quarter-end snapshot, after manual adjustments", "plant-material", "quarter-end snapshot", "group", "US dollars", ("E&O", "slow-moving stock"), ("inventory reserve",), 26, 12, 0),
    6: ("scrap rate", "scrapped quantity / quantity started", "rework not counted as scrap", "work order", "completion date", "plant", "percent", ("scrap %", "scrap percentage"), ("first-pass yield", "yield loss by plant"), 26, 9, 0),
    7: ("days sales outstanding", "open receivables / trailing-90-day sales x 90", "disputed invoices included", "customer-month", "invoice date", "group", "days", ("DSO", "receivable days"), ("days payable outstanding",), 26, 8, 0),
    8: ("recordable incident rate", "recordable cases x 200,000 / hours worked", "contractors excluded", "plant-month", "incident date", "plant", "cases per 200,000 hours", ("TRIR", "OSHA recordable rate"), ("lost-time injuries",), 74, 6, 0),
    9: ("first-pass yield", "units passing final test first time / units tested", "reworked units count as failures", "work order", "test date", "plant", "percent", ("FPY", "right first time"), ("scrap rate",), 26, 10, 0),
    10: ("capacity utilisation", "run hours / available hours", "planned maintenance excluded from available hours", "work centre-day", "shift date", "plant", "percent", ("utilisation", "plant utilisation"), ("machine downtime",), 26, 13, 0),
    11: ("headcount", "employees on payroll on the last day of the month", "contractors and agency staff excluded", "employee-month", "month-end snapshot", "group", "people", ("employee count", "staff numbers"), ("overtime hours",), 74, 7, 0),
    12: ("supplier lead time", "receipt date - purchase order date, median", "blanket orders excluded", "purchase order line", "receipt date", "plant", "calendar days", ("vendor lead time", "procurement lead time"), ("material availability",), 26, 12, 0),
    13: ("net working capital", "inventory + trade receivables - trade payables", "month-end balances", "legal entity-month", "month-end snapshot", "group", "US dollars", ("NWC", "working capital"), ("days sales outstanding",), 26, 15, 0),
    14: ("purchase price variance", "(actual price - standard price) x quantity received", "receipts valued at the line's currency rate", "purchase order line", "receipt date", "group", "US dollars", ("PPV", "price variance (purchasing)"), ("standard cost roll variance",), 26, 11, 0),
    15: ("price realisation", "(invoiced price - list price) / list price", "freight and tax excluded", "invoice line", "invoice date", "group", "percent", ("realised price", "price realization"), ("list price compliance",), 26, 10, 0),
    16: ("standard cost roll variance", "new standard cost - old standard cost, x on-hand quantity", "roll dates as recorded", "material-plant", "roll effective date", "group", "US dollars", ("cost roll variance", "standard cost change variance"), ("purchase price variance",), 26, 9, 0),
    17: ("order intake", "value of order lines entered in the period", "cancellations netted in the period entered", "order line", "order entry date", "group", "US dollars", ("bookings", "new orders"), ("order backlog, month-end",), 26, 8, 0),
    18: ("cost of poor quality", "scrap + rework + warranty + returns cost", "internal and external failure only", "plant-month", "posting date", "group", "US dollars", ("COPQ", "quality cost"), ("warranty claims", "scrap rate"), 26, 16, 0),
    19: ("warranty claims", "value of accepted claims in the period", "goodwill credits excluded", "claim", "claim acceptance date", "group", "US dollars", ("warranty cost", "claims under warranty"), ("cost of poor quality",), 74, 7, 0),
    20: ("freight cost per unit", "freight invoiced / units shipped", "inbound freight excluded", "shipment", "ship date", "group", "US dollars per unit", ("freight per unit", "shipping cost per unit"), ("expedite cost",), 26, 9, 0),
}
# owners nominated after the register: rank -> (person, week the nomination is made); None = nobody named within the twelve weeks
NOMINATED = {2: ("Michelle Tran", 3), 6: ("Marcus Odell", 3), 9: ("Marcus Odell", 4), 10: ("Marcus Odell", 4), 13: ("Steven Kaminski", 5),
             15: ("Michelle Tran", 6), 17: ("Michelle Tran", 6), 18: ("Steven Kaminski", 7), 20: ("Joanna Kessler", 8)}
UNNAMED = (8, 11, 19)
# week from which each concept's holders had confirmed their write-ups in writing (owned concepts) before nomination adds a week
READY = {3: 1, 4: 1, 5: 1, 7: 2, 12: 2, 14: 3, 16: 3}
# first drafts submitted with a defect (rank -> attribute left empty or a defect label); the validator returns them
DEFECTS = {5: ("calendar", ""), 9: ("unit", ""), 13: ("lineage", "unresolved"), 17: ("freshness", "none")}
AMBIGUOUS = {"margin": (4, 15), "variance": (14, 16), "yield": (9, "CNF-043"), "OTD": (1, "CNF-023"), "cost per unit": (20, "CNF-030")}
OUTSIDE = ("supplier on-time delivery (inbound)", "customer complaints rate", "forecast accuracy", "active customers", "returns rate",
           "energy per unit", "employee turnover", "expedite cost")
RETIRED_NAMES = {"OTD %": "retired name: the board measure was redefined by DR-CNF-001, use on-time delivery",
                 "fct_ship_line.on_time_flag": "retired name: the warehouse flag is no longer served"}


def concept_rows() -> list[dict]:
    reg = cf.register()[:20]
    return reg


@dataclass
class Record:
    rank: int
    cid: str
    name: str
    owner: str | None
    formula: str
    filters: str
    grain: str
    time_basis: str
    calendar: str
    unit: str
    freshness_h: int | str
    edges: int
    unresolved: int
    decision: str
    approved_on: str = ""
    review_on: str = ""


def _owner_at(rank: int, week: int, reg_owner):
    if reg_owner:
        return reg_owner
    if rank in NOMINATED and NOMINATED[rank][1] <= week:
        return NOMINATED[rank][0]
    return None


def draft_record(rank: int, week: int = 99, defective: bool = True) -> Record:
    reg = concept_rows()[rank - 1]
    r = _RAW[rank]
    rec = Record(rank, reg["id"], r[0], _owner_at(rank, week, reg["owner"]), r[1], r[2], r[3], r[4], r[5], r[6], r[9], r[10], r[11], f"DR-{reg['id']}")
    if defective and rank in DEFECTS:
        k, v = DEFECTS[rank]
        if k == "lineage":
            rec.unresolved = 3
        elif k == "freshness":
            rec.freshness_h = ""
        else:
            setattr(rec, k, v)
    return rec


def is_person(owner: str | None) -> bool:
    return bool(owner) and bool(re.match(r"^[A-Z][a-z]+( [A-Z][a-z]+)+$", owner)) and owner.split()[0] not in ("Plant", "Head", "Finance", "Data", "The")


def validate_record(rec: Record) -> list[str]:
    """Seven checks a record passes before a session may decide it."""
    e = []
    if not is_person(rec.owner):
        e.append("V1 owner is not a named person")
    for a in SIX:
        if not str(getattr(rec, a)).strip():
            e.append(f"V2 attribute {a} is empty")
    if not rec.decision:
        e.append("V3 no decision record cited")
    if rec.freshness_h in ("", None, "none"):
        e.append("V4 no freshness limit")
    if rec.edges <= 0:
        e.append("V5 no lineage attached")
    if rec.unresolved:
        e.append("V6 lineage has unresolved references")
    if rec.owner and rec.owner.lower() in ("", "tbd", "unassigned"):
        e.append("V7 placeholder owner")
    return e


@functools.lru_cache(maxsize=1)
def timeline() -> dict:
    live = {1: 0}                       # on-time delivery live from DR-CNF-001 (before week 1)
    returned: dict[int, list[str]] = {}
    decided_week: dict[int, int] = {}
    ready: dict[int, int] = {}
    for rk in range(2, 21):
        if rk in UNNAMED:
            continue
        rw = READY.get(rk)
        if rk in NOMINATED:
            rw = NOMINATED[rk][1] + 1
        ready[rk] = rw
    for wk in range(1, WEEKS + 1):
        pool = []
        for rk, rw in ready.items():
            if rk in live or rw > wk:
                continue
            rec = draft_record(rk, wk, defective=rk not in returned)
            errs = validate_record(rec)
            if errs:
                returned[rk] = errs
                ready[rk] = wk + 1      # fixed during the week, decided at the next session
                continue
            pool.append(rk)
        for rk in sorted(pool)[:SESSION_CAPACITY]:
            live[rk] = wk
            decided_week[rk] = wk
    weekly = []
    for wk in range(1, WEEKS + 1):
        weekly.append({"week": wk, "session": (START + dt.timedelta(days=7 * (wk - 1) + 1)).isoformat(),
                       "decided": sorted(rk for rk, w in live.items() if w == wk and rk != 1),
                       "live_after": sum(1 for w in live.values() if w <= wk)})
    return {"live": live, "returned": returned, "weekly": weekly, "ready": ready}


def live_concepts(week: int) -> set[int]:
    return {rk for rk, w in timeline()["live"].items() if w <= week}


def approved_record(rank: int) -> Record:
    wk = timeline()["live"][rank]
    rec = draft_record(rank, wk, defective=False)
    d = START + dt.timedelta(days=7 * (wk - 1) + 1) if wk else dt.date(2027, 8, 11)
    rec.approved_on = d.isoformat()
    rec.review_on = dt.date(d.year + 1, d.month, d.day).isoformat() if not (d.month == 2 and d.day == 29) else ""
    return rec


# ---------------------------------------------------------------------------
# The interface
# ---------------------------------------------------------------------------
def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t.strip().lower())


@functools.lru_cache(maxsize=1)
def thesaurus() -> dict:
    pref, var, rel = {}, {}, {}
    for rk, r in _RAW.items():
        pref[_norm(r[0])] = rk
        for v in r[7]:
            var.setdefault(_norm(v), []).append(rk)
        for v in r[8]:
            rel.setdefault(_norm(v), []).append(rk)
    return {"preferred": pref, "variant": var, "related": rel}


class Layer:
    """One interface. ``resolve`` returns an approved record or a named refusal. The thesaurus finds the concept; only an approved
    record answers. ``fail_open`` and ``thesaurus_confers`` exist for the injections."""

    def __init__(self, week: int = WEEKS, fail_open: bool = False, thesaurus_confers: bool = False):
        self.week, self.fail_open, self.confers = week, fail_open, thesaurus_confers
        self.live = live_concepts(week)

    def resolve(self, term: str) -> dict:
        t, th = _norm(term), thesaurus()
        for k, why in RETIRED_NAMES.items():
            if t == _norm(k):
                return {"outcome": "refused", "reason": "retired-name", "detail": why}
        for k, cands in AMBIGUOUS.items():
            if t == _norm(k):
                if self.fail_open:
                    return {"outcome": "resolved", "concept": cands[0], "via": "first-candidate"}
                return {"outcome": "refused", "reason": "ambiguous", "candidates": [c for c in cands]}
        rk = th["preferred"].get(t)
        via = "preferred"
        if rk is None and t in th["variant"]:
            rk, via = th["variant"][t][0], "variant"
        if rk is None and t in th["related"]:
            if self.confers:
                return {"outcome": "resolved", "concept": th["related"][t][0], "via": "related"}
            return {"outcome": "refused", "reason": "related-only", "suggest": [_RAW[c][0] for c in th["related"][t]]}
        if rk is None:
            if self.fail_open:
                return {"outcome": "resolved", "concept": "nearest-table", "via": "nearest"}
            return {"outcome": "refused", "reason": "no-approved-definition" if t in {_norm(x) for x in OUTSIDE} else "unknown-term"}
        if rk not in self.live:
            if self.fail_open:
                return {"outcome": "resolved", "concept": rk, "via": via + "-unapproved"}
            return {"outcome": "refused", "reason": "no-approved-definition", "concept": rk}
        return {"outcome": "resolved", "concept": rk, "via": via, "owner": approved_record(rk).owner}


# ---------------------------------------------------------------------------
# Resolver test
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def questions() -> list[dict]:
    rng = random.Random(SEED)
    th = thesaurus()
    live = live_concepts(WEEKS)
    qs = []
    liveranks = sorted(live)
    for _ in range(60):
        rk = rng.choice(liveranks)
        qs.append({"term": _RAW[rk][0], "kind": "preferred", "expect": ("resolved", rk)})
    vt = [(v, rk) for rk in liveranks for v in _RAW[rk][7]]
    for _ in range(80):
        v, rk = rng.choice(vt)
        qs.append({"term": v, "kind": "variant", "expect": ("resolved", rk)})
    named = set(th["preferred"]) | set(th["variant"])
    rt = [(v, rk) for rk in liveranks for v in _RAW[rk][8] if _norm(v) not in named]
    for _ in range(30):
        v, rk = rng.choice(rt)
        qs.append({"term": v, "kind": "related", "expect": ("refused", "related-only")})
    for _ in range(30):
        k = rng.choice(sorted(AMBIGUOUS))
        qs.append({"term": k, "kind": "ambiguous", "expect": ("refused", "ambiguous")})
    unapproved = [_RAW[rk][0] for rk in UNNAMED] + list(OUTSIDE)
    for _ in range(40):
        qs.append({"term": rng.choice(unapproved), "kind": "unapproved", "expect": ("refused", "no-approved-definition")})
    rng.shuffle(qs)
    return qs


def _tokens(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9&]+", s.lower()))


@functools.lru_cache(maxsize=1)
def _all_terms() -> list[tuple[str, int | str]]:
    out = []
    for rk, r in _RAW.items():
        out.append((r[0], rk))
        out += [(v, rk) for v in r[7]] + [(v, rk) for v in r[8]]
    for k, c in AMBIGUOUS.items():
        out.append((k, c[0]))
    for o in OUTSIDE:
        out.append((o, "outside"))
    return out


def resolve_exact(term: str, week: int = WEEKS) -> dict:
    t = _norm(term)
    rk = thesaurus()["preferred"].get(t)
    if rk is not None and rk in live_concepts(week):
        return {"outcome": "resolved", "concept": rk}
    return {"outcome": "refused", "reason": "not-a-preferred-name"}


def resolve_nearest(term: str) -> dict:
    """Thesaurus and nearest-match, fail open: the highest token overlap across every term of every concept, approved or not."""
    q = _tokens(term)
    best, bs = None, 0.0
    for name, rk in _all_terms():
        tk = _tokens(name)
        s = len(q & tk) / max(1, len(q | tk))
        if s > bs:
            best, bs = rk, s
    if best is None:
        return {"outcome": "resolved", "concept": "nearest-table"}
    return {"outcome": "resolved", "concept": best}


def _score(fn) -> dict:
    kinds = OrderedDict((k, Counter()) for k in ("preferred", "variant", "related", "ambiguous", "unapproved"))
    for q in questions():
        a = fn(q["term"])
        ex = q["expect"]
        if ex[0] == "resolved":
            if a["outcome"] == "resolved" and a["concept"] == ex[1]:
                r = "correct"
            elif a["outcome"] == "resolved":
                r = "wrong-resolution"
            else:
                r = "wrong-refusal"
        else:
            r = "correct" if a["outcome"] == "refused" else "wrong-resolution"
        kinds[q["kind"]][r] += 1
    tot = Counter()
    for c in kinds.values():
        tot.update(c)
    return {"by_kind": {k: dict(c) for k, c in kinds.items()}, "total": dict(tot)}


def resolver_test() -> dict:
    lay = Layer()
    return {"questions": len(questions()), "kinds": dict(Counter(q["kind"] for q in questions())),
            "exact_name": _score(resolve_exact), "thesaurus_nearest_fail_open": _score(resolve_nearest),
            "thesaurus_and_layer": _score(lay.resolve)}


# ---------------------------------------------------------------------------
# Query log: the leak
# ---------------------------------------------------------------------------
ROUTES = OrderedDict([("copilot", {"weekly": 1000, "touch": 0.45}), ("agents", {"weekly": 1500, "touch": 0.55}),
                      ("analyst SQL", {"weekly": 2000, "touch": 0.30}), ("workbooks", {"weekly": 500, "touch": 0.60})])


def adoption(route: str, week: int, direct_alert: bool = True) -> float:
    if route == "copilot":
        return [0.0, 0.90, 0.97, 0.99][week - 1] if week <= 4 else 1.0
    if route == "agents":
        return 0.0 if week <= 3 else (0.80 if week == 4 else (0.97 if week == 5 else 1.0))
    if route == "analyst SQL":
        a = 0.10 + 0.04 * (min(week, 8) - 1)
        if direct_alert and week >= 9:
            a = min(0.90, a + 0.08 * (week - 8))
        return round(a, 2)
    return 0.0 if week <= 4 else min(0.80, 0.10 * (week - 4))


@functools.lru_cache(maxsize=4)
def query_log(direct_open: bool = False) -> tuple:
    """direct_open=True: no gateway block on direct queries by agents (injection)."""
    rng = random.Random(SEED + 1)
    reg = concept_rows()
    weights = [r["board_appearances"] + r["instances"] for r in reg]
    rows = []
    for wk in range(1, WEEKS + 1):
        live = live_concepts(wk)
        for route, p in ROUTES.items():
            c = Counter()
            for _ in range(p["weekly"]):
                if rng.random() >= p["touch"]:
                    c["no concept"] += 1
                    continue
                rk = rng.choices(range(1, 21), weights)[0]
                if rk in live:
                    ad = adoption(route, wk)
                    if direct_open and route == "agents":
                        ad = min(ad, 0.5)
                    c["layer" if rng.random() < ad else "direct on live"] += 1
                else:
                    if route in ("copilot", "agents"):
                        c["refused, no approved definition"] += 1
                    else:
                        c["direct, no approved definition"] += 1
            rows.append({"week": wk, "route": route, **{k: c.get(k, 0) for k in ("layer", "direct on live", "refused, no approved definition", "direct, no approved definition", "no concept")}})
    return tuple(rows)


def leak_by_week(direct_open: bool = False) -> list[dict]:
    out = []
    for wk in range(1, WEEKS + 1):
        rs = [r for r in query_log(direct_open) if r["week"] == wk]
        lay = sum(r["layer"] for r in rs)
        d = sum(r["direct on live"] for r in rs)
        out.append({"week": wk, "live": len(live_concepts(wk)), "layer": lay, "direct_on_live": d,
                    "leak": round(d / (lay + d), 3) if lay + d else None,
                    "refused": sum(r["refused, no approved definition"] for r in rs)})
    return out


def refused_by_concept(week: int = WEEKS) -> dict:
    """Refusals of the copilot and agents on concepts with no approved definition, over the last four weeks, by concept."""
    rng = random.Random(SEED + 3)
    reg = concept_rows()
    weights = [r["board_appearances"] + r["instances"] for r in reg]
    live = live_concepts(week)
    c = Counter()
    n = sum(r["refused, no approved definition"] for r in query_log() if week - 3 <= r["week"] <= week)
    for _ in range(n):
        rk = rng.choices([i for i in range(1, 21) if i not in live], [weights[i - 1] for i in range(1, 21) if i not in live])[0]
        c[_RAW[rk][0]] += 1
    return {"window_weeks": [week - 3, week], "refusals": n, "by_concept": dict(c.most_common())}


def leak_by_route(week: int = WEEKS, direct_open: bool = False) -> dict:
    out = {}
    for r in query_log(direct_open):
        if r["week"] == week:
            tot = r["layer"] + r["direct on live"]
            out[r["route"]] = {"layer": r["layer"], "direct_on_live": r["direct on live"], "leak": round(r["direct on live"] / tot, 3) if tot else None,
                               "refused": r["refused, no approved definition"], "direct_no_definition": r["direct, no approved definition"]}
    return out


def direct_otd_spread() -> dict:
    sb = cf.side_by_side()
    return {"month": sb["month"], "lowest": sb["lowest"], "highest": sb["highest"], "spread_points": sb["spread_points"], "definitions": len(sb["rows"]),
            "board_figure_then": sb["board_figure"]}


# ---------------------------------------------------------------------------
# Board coverage
# ---------------------------------------------------------------------------
def board_coverage() -> list[dict]:
    reg = concept_rows()
    allboard = [x for x in cf.register() if x["board_appearances"]]
    total = sum(x["board_appearances"] for x in allboard)
    top = sum(r["board_appearances"] for r in reg)
    out = []
    for p in PACKS:
        cutoff = p - dt.timedelta(days=PACK_CUTOFF_DAYS)
        served = 0
        for rk, wk in timeline()["live"].items():
            d = START + dt.timedelta(days=7 * (wk - 1) + 1) if wk else dt.date(2027, 8, 11)
            if d <= cutoff:
                served += reg[rk - 1]["board_appearances"]
        out.append({"pack": p.isoformat(), "weekday": p.strftime("%A"), "served_appearances": served, "of_twenty": top, "of_all_board": total,
                    "share_of_all_board": round(served / total, 3), "share_of_twenty": round(served / top, 3)})
    return out


# ---------------------------------------------------------------------------
# Freshness at serve time (Chapter 23's rule: refuse for a consumer that declares a limit, caveat for one that is exploring)
# ---------------------------------------------------------------------------
def freshness_decision(rank: int, age_hours: float, consumer_declares_limit: bool) -> dict:
    rec = approved_record(rank)
    limit = rec.freshness_h
    if age_hours <= limit:
        return {"concept": rec.name, "limit_h": limit, "age_h": age_hours, "outcome": "serve"}
    return {"concept": rec.name, "limit_h": limit, "age_h": age_hours,
            "outcome": "refuse" if consumer_declares_limit else "serve with caveat",
            "caveat": f"source loaded {age_hours:g} hours ago against a limit of {limit}"}


def freshness_examples() -> list[dict]:
    return [freshness_decision(12, 20.5, True), freshness_decision(12, 31.0, False), freshness_decision(12, 31.0, True),
            freshness_decision(7, 27.0, True)]


# ---------------------------------------------------------------------------
# Definition change record (Chapter 30's record, reused)
# ---------------------------------------------------------------------------
@dataclass
class ChangeRecord:
    record_id: str
    concept: int
    attribute: str
    before: str
    after: str
    owner: str
    owner_signed: bool
    steward: str
    diff_shown: bool
    figures_moved: str
    seconds: float
    reason: str
    effective: str


def classify_change(before: Record, after: Record) -> str:
    ch = [a for a in SIX if getattr(before, a) != getattr(after, a)]
    if ch:
        return "semantic: " + ", ".join(ch)
    if (before.owner, before.freshness_h) != (after.owner, after.freshness_h):
        return "administrative"
    return "description"


def validate_change(c: ChangeRecord) -> list[str]:
    e = []
    if not c.diff_shown or c.seconds < 120:
        e.append("L1 diff not shown or dwell under 120 s")
    if not c.reason:
        e.append("L2 no reason")
    if not c.owner_signed or c.steward == c.owner:
        e.append("L3 owner has not signed apart from the steward")
    if not c.figures_moved:
        e.append("L4 no figures-moved statement")
    return e


def change_example() -> dict:
    before = approved_record(7)
    after = replace(before, filters="disputed invoices excluded")
    good = ChangeRecord("DR-CNF-007-c1", 7, "filters", before.filters, after.filters, "Steven Kaminski", True, "Kofi Mensah", True,
                        "before and after attached for the last month-end, computed by the layer", 214.0, "credit control reports disputed invoices separately", "2029-01-02")
    bad = replace(good, record_id="DR-CNF-007-c2", owner_signed=False, steward="Steven Kaminski", figures_moved="", seconds=40.0, diff_shown=False)
    return {"class": classify_change(before, after), "good_errors": validate_change(good), "bad_errors": validate_change(bad),
            "description_only": classify_change(before, replace(before, owner=before.owner)), "record": good.__dict__}


# ---------------------------------------------------------------------------
# Injections
# ---------------------------------------------------------------------------
def inject_direct_queries_open() -> dict:
    a, b = leak_by_route(WEEKS), leak_by_route(WEEKS, True)
    return {"leak_agents_with_block": a["agents"]["leak"], "leak_agents_open": b["agents"]["leak"],
            "weeks_to_zero_agent_leak_with_block": next(w["week"] for w in leak_by_week() if w["week"] >= 5 and leak_by_route(w["week"])["agents"]["leak"] == 0),
            "overall_leak_week12_block": next(w for w in leak_by_week() if w["week"] == WEEKS)["leak"],
            "overall_leak_week12_open": next(w for w in leak_by_week(True) if w["week"] == WEEKS)["leak"]}


def inject_thesaurus_as_definition() -> dict:
    lay = Layer(thesaurus_confers=True)
    wrong = [q for q in questions() if q["kind"] == "related" and lay.resolve(q["term"])["outcome"] == "resolved"]
    ok = [q for q in questions() if q["kind"] == "related" and Layer().resolve(q["term"])["outcome"] == "refused"]
    return {"related_questions": sum(1 for q in questions() if q["kind"] == "related"), "resolved_wrongly": len(wrong), "refused_in_the_layer": len(ok),
            "example": {"term": wrong[0]["term"], "resolved_to": _RAW[lay.resolve(wrong[0]["term"])["concept"]][0]}}


def inject_fail_open_on_missing() -> dict:
    lay = Layer(fail_open=True)
    qs = [q for q in questions() if q["kind"] in ("unapproved", "ambiguous")]
    resolved = [q for q in qs if lay.resolve(q["term"])["outcome"] == "resolved"]
    return {"questions": len(qs), "answered_with_no_approved_definition": len(resolved),
            "layer_refuses": sum(1 for q in qs if Layer().resolve(q["term"])["outcome"] == "refused")}


def injections() -> dict:
    return {"direct-queries-open": inject_direct_queries_open(), "thesaurus-as-definition": inject_thesaurus_as_definition(),
            "fail-open-on-missing": inject_fail_open_on_missing()}


# ---------------------------------------------------------------------------
# Seven definitions become one
# ---------------------------------------------------------------------------
def seven_to_one() -> dict:
    sb = cf.side_by_side()
    served = {m.measure_id: m for m in sm.MEASURES}
    rows = []
    for r in sb["rows"]:
        m = served[r["rule"]] if r["rule"] in served else served["OTD-GRP"]
        if r["rule"] == "OTD-BRD":
            fate, name, new = "redefined, served as on-time delivery (OTD-GRP)", "on-time delivery", sm.measure_score(served["OTD-GRP"])["pct"]
        else:
            fate = {"approved": "served under its own name", "local": "kept local, not served", "retired": "retired"}[m.status]
            name = m.name if m.status != "retired" else "(none)"
            new = sm.measure_score(m)["pct"] if m.status != "retired" else None
        rows.append({"rule": r["rule"], "was": r["pct"], "fate": fate, "served_name": name, "now": new})
    return {"month": sb["month"], "rows": rows, "names_served": sum(1 for m in sm.MEASURES if m.served),
            "served_for_bare_name": [m.measure_id for m in sm.MEASURES if m.served and m.name == "on-time delivery"]}


# ---------------------------------------------------------------------------
# Copperfield
# ---------------------------------------------------------------------------
def copperfield() -> dict:
    rng = random.Random(SEED + 2)
    concepts = ("inventory on hand (covenant figure)", "days sales outstanding", "milk solids yield", "on-time delivery to retailers", "gross margin by product", "scrap and waste")
    wbs = []
    for i in range(9):
        f = rng.randint(14, 40)
        direct = sum(rng.random() < 0.18 for _ in range(f))
        wbs.append({"workbook": f"W{i+1}", "formulas": f, "direct_refs": direct})
    tf, td = sum(w["formulas"] for w in wbs), sum(w["direct_refs"] for w in wbs)
    return {"owner": "Paul Brenner", "analyst": "Marta Kowalczyk", "concepts": len(concepts), "concept_names": concepts, "workbooks": len(wbs),
            "formulas": tf, "direct_refs": td, "direct_share": round(td / tf, 3), "after_views": 0,
            "minutes_per_month_upkeep": 60, "covenant_figure_view": "v_inventory_covenant"}


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------
def scoreboard() -> dict:
    t = timeline()
    return {"concepts_in_conflict": 212, "approved_before": 1, "approved_after": len(t["live"]), "no_approved_definition": 212 - len(t["live"]),
            "of_the_twenty_live": len(t["live"]), "of_the_twenty_waiting_for_an_owner": len(UNNAMED), "drafts_returned_by_validator": len(t["returned"]),
            "board_coverage_last_pack": board_coverage()[-1]["share_of_all_board"]}


def run_chapter() -> dict:
    t = timeline()
    return {"seed": SEED, "timeline": t["weekly"], "returned": {str(k): v for k, v in t["returned"].items()}, "resolver_test": resolver_test(),
            "leak_by_week": leak_by_week(), "leak_by_route": leak_by_route(), "refused_by_concept": refused_by_concept(), "board_coverage": board_coverage(), "otd_spread": direct_otd_spread(),
            "seven_to_one": seven_to_one(), "change": change_example(), "freshness": freshness_examples(), "copperfield": copperfield(), "scoreboard": scoreboard()}


def log_csv() -> str:
    import csv, io
    s = io.StringIO()
    w = csv.writer(s, lineterminator="\n")
    w.writerow(["week", "route", "layer", "direct_on_live", "refused_no_approved_definition", "direct_no_approved_definition", "no_concept"])
    for r in query_log():
        w.writerow([r["week"], r["route"], r["layer"], r["direct on live"], r["refused, no approved definition"], r["direct, no approved definition"], r["no concept"]])
    return s.getvalue()


def report_markdown() -> str:
    t = timeline()
    L = ["# Semantic layer report (halden-kit ch31; Worked scenario, seed %d)" % SEED, "", "| rank | concept | owner | live from week |", "|---|---|---|---|"]
    for rk in range(1, 21):
        if rk in t["live"]:
            rec = approved_record(rk)
            L.append(f"| {rec.cid} | {rec.name} | {rec.owner} | {t['live'][rk]} |")
        else:
            L.append(f"| {concept_rows()[rk-1]['id']} | {_RAW[rk][0]} | (none named) | not live |")
    return "\n".join(L) + "\n"

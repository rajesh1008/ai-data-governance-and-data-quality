"""Chapter 9: governance as a service. Central, federated and embedded responsibilities.

The Data Office runs services; the owners of the data take the decisions. This module holds:

* ``ACTIVITIES`` and ``place``          the operating-model matrix: which governance activities sit centrally, in the
                                          divisions (federated) or inside the teams that ship the data (embedded), by rule
* ``Service`` and ``PUBLISHED``         the governance service catalogue (definitions, access, exceptions, quality,
                                          lineage, inventory) with published service levels, and ``service_problems``
* ``DRAFT``                             Elena's first draft of 3 February 2027 and the problems internal audit found in it
* ``requests``                          the first four weeks of the service (8 February to 5 March 2027), seeded plus four
                                          hand-keyed requests, and ``service_report`` (levels met by stage and service)
* ``erlang_c`` and ``pooling``          what pooling stewards centrally buys against local knowledge (M/M/c queue model)
* ``PRODUCTS`` and ``raci_check``       a RACI for six Halden data products, one Accountable per decision, a person
* ``apply_february`` and ``scoreboard`` owners named through the service, and what moved
* ``copperfield``                       the one-analyst version
* injections: ``inject_team_decider``, ``inject_paused_clock``

No language model is called. Halden's people, requests, dates and counts are a Worked scenario (fictional company,
hand-keyed or seeded fixtures). The queue model is a model: exponential service times, stated assumptions.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import math
import random
import statistics as st
from dataclasses import dataclass, field

from . import claims as cl
from . import governance as g
from . import value as v
from .workflow_scoring import apply_week_one, is_person, signable, tickets

SEED = 20261028
PLACEMENTS = ("central", "federated", "embedded")
DIVISIONS = ("fasteners", "hydraulic components", "engineered assemblies")


# ---------------------------------------------------------------------------
# 1. The operating-model matrix
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Activity:
    aid: str
    name: str
    scope: str                 # group | division | team: how far the effect of the activity reaches
    changes_with: str          # policy | process | code: what has to change when the activity's answer changes
    needs_independence: bool   # must not be done by the people whose work it governs
    accountable: str           # the role that answers for the outcome (resolved to a person per asset or concept)


ACTIVITIES: tuple[Activity, ...] = (
    Activity("A01", "Set group standards: definition record, owner rule, service levels", "group", "policy", False, "Chief Data and Analytics Officer"),
    Activity("A02", "Keep the authority registry: who owns and stewards what", "group", "process", False, "Chief Data and Analytics Officer"),
    Activity("A03", "Run the request queues and their clocks", "group", "process", False, "Chief Data and Analytics Officer"),
    Activity("A04", "Settle a definition in conflict across divisions", "group", "policy", False, "concept owner named by the sponsor"),
    Activity("A05", "Classify sensitive data and set the indexing rule", "group", "policy", True, "Chief Privacy and Compliance Officer"),
    Activity("A06", "Approve a dated exception to a group standard", "group", "policy", True, "owner of the standard"),
    Activity("A07", "Measure the services and publish the monthly report", "group", "process", True, "Chief Data and Analytics Officer"),
    Activity("A08", "Discover and register assets (inventory)", "group", "code", False, "Chief Data and Analytics Officer"),
    Activity("A09", "Draft and maintain a division's definitions for its owner", "division", "process", False, "concept owner"),
    Activity("A10", "Steward local master data and plant conventions", "division", "process", False, "asset owner"),
    Activity("A11", "Triage quality findings on a division's data", "division", "process", False, "asset owner"),
    Activity("A12", "Approve corrections, per record", "division", "process", False, "asset owner"),
    Activity("A13", "Decide who may read a division's asset", "division", "process", False, "asset owner"),
    Activity("A14", "Write and run quality rules in the pipelines", "team", "code", False, "custodian"),
    Activity("A15", "Publish lineage from the code and keep it current", "team", "code", False, "custodian"),
    Activity("A16", "Change a schema or data contract", "team", "code", False, "asset owner"),
    Activity("A17", "Grant and revoke access in the gateway", "team", "code", False, "custodian"),
)


def place(a: Activity) -> tuple[str, str]:
    """The placement rule, applied in this order. Independence first; then reach; then what the answer lives in."""
    if a.needs_independence:
        return "central", "must not be done by the people whose work it governs"
    if a.scope == "group":
        return "central", "its effect reaches across divisions"
    if a.changes_with == "code":
        return "embedded", "the answer lives in code the team ships"
    return "federated", "needs a division's process knowledge"


def matrix(acts: tuple[Activity, ...] = ACTIVITIES) -> dict:
    rows = []
    for a in acts:
        p, why = place(a)
        rows.append({"aid": a.aid, "activity": a.name, "placement": p, "reason": why, "accountable": a.accountable})
    counts = {p: sum(1 for r in rows if r["placement"] == p) for p in PLACEMENTS}
    return {"rows": rows, "counts": counts,
            "decisions_held_by_data_office": [r["aid"] for r in rows if r["accountable"] == "Chief Data and Analytics Officer"
                                              and not _is_service_work(r["aid"])]}


def _is_service_work(aid: str) -> bool:
    """Activities that are the running of a service (standards, registry, queues, measurement, inventory)."""
    return aid in {"A01", "A02", "A03", "A07", "A08"}


# ---------------------------------------------------------------------------
# 2. The service catalogue
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Level:
    stage: str           # acknowledge | route | decide | publish
    working_days: int | None
    clock_starts: str    # the event that starts this stage's clock
    pauses_for: str = "requester only"


@dataclass(frozen=True)
class Service:
    sid: str
    name: str
    request: str           # what you can ask for
    who_may_ask: str
    service_owner: str     # the person who runs the service (the process, the queue, the clock)
    decides: str           # who takes the decision inside the service (a role resolved to a named person)
    output_record: str     # what the decision leaves behind
    levels: tuple[Level, ...]
    when_no_owner: str     # fail-closed rule when nobody is named
    counter_measure: str   # what is counted so that speed cannot be bought with quality
    placement: str


def _lv(*spec) -> tuple[Level, ...]:
    return tuple(Level(*s) for s in spec)


PUBLISHED: tuple[Service, ...] = (
    Service("S1", "Definitions", "a new definition, a change to one, or an answer to 'which definition applies here?'",
            "anyone at Halden, any agent's owner", "Elena Vasquez", "the concept owner",
            "definition record (six attributes, owner, approval date, review trigger)",
            _lv(("acknowledge", 1, "request received"), ("route", 2, "request received"),
                ("decide", 10, "routed to the named owner"), ("publish", 2, "decision recorded")),
            "escalate to the sponsor on day 2; withdraw the concept from agent use on day 10 if still unowned",
            "decisions reopened within 30 days", "central"),
    Service("S2", "Access", "read access to an asset, or a question about who has had it",
            "anyone at Halden; privacy and audit for questions about past access", "Ravi Sundaram", "the asset owner",
            "access decision with expiry, or the log extract that answers the question",
            _lv(("acknowledge", 1, "request received"), ("route", 1, "request received"),
                ("decide", 5, "routed to the named owner")),
            "refuse: no access to a sensitive asset that has no named owner", "grants revoked or found wrong at review",
            "embedded"),
    Service("S3", "Exceptions", "a dated departure from a definition or a control (for example a plant filter)",
            "an asset or concept owner", "Elena Vasquez", "the owner of the standard departed from",
            "exception record with reason, scope and expiry no later than 90 days",
            _lv(("acknowledge", 1, "request received"), ("route", 2, "request received"),
                ("decide", 5, "routed to the named owner")),
            "refuse: an exception needs a named owner of the standard", "exceptions renewed more than once", "central"),
    Service("S4", "Quality", "triage of a quality finding on governed data", "anyone; every quality agent",
            "Hannah Voss", "the asset owner's steward", "finding with triage decision; per-record correction approvals",
            _lv(("acknowledge", 1, "finding raised"), ("route", 1, "finding raised"),
                ("decide", 3, "routed to the named steward")),
            "quarantine the finding; no correction without a named steward", "corrections later reversed", "federated"),
    Service("S5", "Lineage", "where a figure comes from, and what changes if a table changes", "anyone",
            "Ravi Sundaram", "the custodian's engineer on duty",
            "answer with edge status (parsed, inferred, verified) and the source of the answer",
            _lv(("acknowledge", 1, "request received"), ("route", 1, "request received"),
                ("decide", 3, "routed to the engineer on duty")),
            "answer 'unresolved' rather than guess", "answers later found wrong", "embedded"),
    Service("S6", "Inventory", "register an asset, a document set or a service, and name its owner", "anyone",
            "Hannah Voss", "the owner who accepts it", "catalogue record with owner, steward, sensitivity and retention",
            _lv(("acknowledge", 1, "request received"), ("route", 2, "request received"),
                ("decide", 10, "routed to the candidate owner")),
            "flag unowned and keep out of every index on day 10", "records found incomplete at audit", "central"),
)

TEAM_WORDS = ("data office", "team", "committee", "council", "function", "department", "group", "engineering", "office")


def service_problems(s: Service) -> list[str]:
    out = []
    if not is_person(s.service_owner):
        out.append(f"{s.sid}: service owner '{s.service_owner}' is not a person")
    if any(w in s.decides.lower() for w in TEAM_WORDS):
        out.append(f"{s.sid}: the decision is taken by '{s.decides}', a group; the service would become the gatekeeper")
    if s.decides.lower().startswith("the data office") or s.decides == s.service_owner:
        out.append(f"{s.sid}: the person who runs the service also takes the decision")
    for lv in s.levels:
        if lv.working_days is None or lv.working_days <= 0:
            out.append(f"{s.sid}: stage '{lv.stage}' has no number of working days")
        if not lv.clock_starts:
            out.append(f"{s.sid}: stage '{lv.stage}' has no event that starts its clock")
        if lv.pauses_for != "requester only":
            out.append(f"{s.sid}: stage '{lv.stage}' clock pauses for '{lv.pauses_for}'; it may pause only for the requester")
    if not any(lv.stage == "decide" for lv in s.levels):
        out.append(f"{s.sid}: no service level for the decision itself")
    if not s.output_record:
        out.append(f"{s.sid}: the decision leaves no record")
    if not s.when_no_owner:
        out.append(f"{s.sid}: no rule for a request where nobody is named")
    if not s.counter_measure:
        out.append(f"{s.sid}: no counter-measure; speed could be bought with quality")
    if s.placement not in PLACEMENTS:
        out.append(f"{s.sid}: placement '{s.placement}' unknown")
    return out


def catalogue_problems(cat: tuple[Service, ...]) -> list[str]:
    out = [p for s in cat for p in service_problems(s)]
    names = {s.name for s in cat}
    for need in ("Definitions", "Access", "Exceptions", "Quality", "Lineage"):
        if need not in names:
            out.append(f"catalogue: no {need.lower()} service")
    return out


def _replace(cat, sid, **kw):
    return tuple(dataclasses.replace(s, **kw) if s.sid == sid else s for s in cat)


def _draft() -> tuple[Service, ...]:
    """Elena's first draft, Wednesday 3 February 2027, as internal audit read it on Thursday 4 February."""
    d = PUBLISHED
    s1 = next(s for s in d if s.sid == "S1")
    d = _replace(d, "S1", levels=_lv(("acknowledge", 1, "request received"), ("route", 2, "request received"),
                                     ("decide", 10, "", "owner unavailable"), ("publish", 2, "decision recorded")),
                 counter_measure="")
    d = _replace(d, "S3", decides="the Data Office", when_no_owner="")
    d = _replace(d, "S4", service_owner="Data Office quality team")
    assert s1.sid == "S1"
    return d


DRAFT = _draft()


def inject_team_decider(cat: tuple[Service, ...] = PUBLISHED, sid: str = "S1") -> tuple[Service, ...]:
    """Failure injection: the definitions service decides for the owner ('the Data Office approves definitions')."""
    return _replace(cat, sid, decides="the Data Office")


def inject_paused_clock(cat: tuple[Service, ...] = PUBLISHED, sid: str = "S1") -> tuple[Service, ...]:
    """Failure injection: the decision clock pauses while the owner is 'unavailable'."""
    s = next(x for x in cat if x.sid == sid)
    lv = tuple(dataclasses.replace(x, pauses_for="owner unavailable") if x.stage == "decide" else x for x in s.levels)
    return _replace(cat, sid, levels=lv)


# ---------------------------------------------------------------------------
# 3. Working days and the first four weeks of requests
# ---------------------------------------------------------------------------
START, CUTOFF = dt.date(2027, 2, 8), dt.date(2027, 3, 5)


def add_wd(d: dt.date, n: int) -> dt.date:
    while n > 0:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def wd_between(a: dt.date, b: dt.date) -> int:
    """Working days after ``a`` up to and including ``b`` (same day = 0). Weekends excluded; no holiday calendar."""
    n, d = 0, a
    while d < b:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def working_days(a: dt.date = START, b: dt.date = CUTOFF) -> list[dt.date]:
    out, d = [], a
    while d <= b:
        if d.weekday() < 5:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


@dataclass
class Request:
    rid: str
    sid: str
    received: dt.date
    division: str
    owner_known: bool
    acknowledged: dt.date | None = None
    routed: dt.date | None = None
    decided: dt.date | None = None
    published: dt.date | None = None
    outcome: str = "open"      # decided | refused in writing | to conflict process | withdrawn unowned | open
    subject: str = ""
    note: str = ""


# Worked scenario inputs for the generator (requests a week, share with nobody named, median working days to decide).
REQUEST_INPUTS = {
    "S1": dict(per_week=8, no_owner=0.40, decide_median=6.0, conflict=0.15, refuse=0.10),
    "S2": dict(per_week=6, no_owner=0.15, decide_median=2.5, conflict=0.0, refuse=0.20),
    "S3": dict(per_week=2, no_owner=0.10, decide_median=3.0, conflict=0.0, refuse=0.30),
    "S4": dict(per_week=6, no_owner=0.25, decide_median=1.5, conflict=0.0, refuse=0.05),
    "S5": dict(per_week=10, no_owner=0.0, decide_median=1.5, conflict=0.0, refuse=0.0),
    "S6": dict(per_week=4, no_owner=0.60, decide_median=5.0, conflict=0.0, refuse=0.05),
}
DIVISION_SHARE = {"fasteners": 0.45, "hydraulic components": 0.33, "engineered assemblies": 0.22}

# Hand-keyed requests (Worked scenario): these are the ones the chapter follows by name.
NOTABLE = (
    dict(sid="S1", received=dt.date(2027, 2, 8), division="group", owner_known=False,
         acknowledged=dt.date(2027, 2, 8), routed=dt.date(2027, 2, 22), decided=dt.date(2027, 3, 5),
         outcome="to conflict process", subject="on-time delivery: which of seven definitions the semantic layer serves",
         note="raised by Hannah Voss for arc 2; no owner; escalated to Carl Henriksen 9 Feb; Carl named Marcus Odell 18 Feb; "
              "Marcus accepted 22 Feb; written plan 5 Mar sends the seven definitions to the conflict process"),
    dict(sid="S2", received=dt.date(2027, 2, 8), division="group", owner_known=True,
         acknowledged=dt.date(2027, 2, 8), routed=dt.date(2027, 2, 9), decided=dt.date(2027, 2, 12),
         outcome="decided", subject="who has read the column profiles of three sensitive tables since 2023",
         note="raised by Ingrid Solberg; answered by Ravi Sundaram from the catalogue logs: 90 days kept; a profile view "
              "is logged as a view of the entry; nothing before 14 Nov 2026 can be known"),
    dict(sid="S6", received=dt.date(2027, 2, 9), division="group", owner_known=False,
         acknowledged=dt.date(2027, 2, 9), routed=dt.date(2027, 2, 10), decided=dt.date(2027, 2, 16),
         outcome="decided", subject="owner for the supplier master (dim_supplier)",
         note="Dorothy Ellery's question of 30 Dec; Joanna Kessler, Director of Procurement, accepted 16 Feb"),
    dict(sid="S6", received=dt.date(2027, 2, 9), division="group", owner_known=False,
         acknowledged=dt.date(2027, 2, 9), routed=dt.date(2027, 2, 18), decided=dt.date(2027, 2, 22),
         outcome="decided", subject="owner for fct_ship_line and ref_plant",
         note="named by Carl Henriksen with the on-time delivery concept; Marcus Odell accepted 22 Feb"),
)


def _gen(seed: int = SEED) -> list[Request]:
    rng = random.Random(seed)
    days = working_days()
    out: list[Request] = []
    divs, dw = zip(*DIVISION_SHARE.items())
    for sid, p in REQUEST_INPUTS.items():
        lam = p["per_week"] / 5
        for d in days:
            # Poisson arrivals by inversion: deterministic for the seed
            k, prod, lim = 0, rng.random(), math.exp(-lam)
            while prod > lim:
                k += 1
                prod *= rng.random()
            for _ in range(k):
                known = rng.random() >= p["no_owner"]
                r = Request("", sid, d, rng.choices(divs, dw)[0], known)
                r.acknowledged = add_wd(d, 0 if rng.random() < 0.7 else 1 if rng.random() < 0.85 else 2)
                if known:
                    r.routed = add_wd(r.acknowledged, 0 if rng.random() < 0.6 else 1 if rng.random() < 0.8 else 3)
                else:
                    wait = int(round(math.exp(rng.gauss(math.log(6), 0.5))))
                    if wait > 10:
                        r.routed = None
                        r.outcome = "withdrawn unowned"
                        r.decided = add_wd(d, 10)
                    else:
                        r.routed = add_wd(d, max(wait, 2))
                if r.routed:
                    dd = max(0, int(round(math.exp(rng.gauss(math.log(p["decide_median"]), 0.6)))))
                    r.decided = add_wd(r.routed, dd)
                    u = rng.random()
                    r.outcome = ("to conflict process" if u < p["conflict"] else
                                 "refused in writing" if u < p["conflict"] + p["refuse"] else "decided")
                    if sid == "S1" and r.outcome == "decided":
                        r.published = add_wd(r.decided, 1 if rng.random() < 0.8 else 3)
                out.append(r)
    return out


def requests(seed: int = SEED) -> list[Request]:
    """All requests received 8 Feb to 5 Mar 2027, as known at close of business on Friday 5 March.
    Events dated after the cut-off have not happened yet: the request is open at that stage."""
    rs = _gen(seed) + [Request("", **n) for n in NOTABLE]
    rs.sort(key=lambda r: (r.received, r.sid, 0 if r.subject else 1))
    count: dict[str, int] = {}
    prefix = {"S1": "DEF", "S2": "ACC", "S3": "EXC", "S4": "QLT", "S5": "LIN", "S6": "INV"}
    for r in rs:
        count[r.sid] = count.get(r.sid, 0) + 1
        r.rid = f"{prefix[r.sid]}-{count[r.sid]:03d}"
        for f in ("acknowledged", "routed", "decided", "published"):
            if getattr(r, f) and getattr(r, f) > CUTOFF:
                setattr(r, f, None)
        if r.decided is None and r.outcome != "open":
            r.outcome = "open"
            r.published = None
    return rs


def _stage_dates(r: Request, stage: str) -> tuple[dt.date | None, dt.date | None]:
    if stage == "acknowledge":
        return r.received, r.acknowledged
    if stage == "route":
        return r.received, r.routed
    if stage == "decide":
        return r.routed, (r.decided if r.outcome != "withdrawn unowned" else None)
    if stage == "publish":
        return (r.decided if r.outcome == "decided" else None), r.published
    raise ValueError(stage)


def stage_result(r: Request, lv: Level, as_of: dt.date = CUTOFF) -> str:
    """met | breached | open within level | open breached | not applicable"""
    start, end = _stage_dates(r, lv.stage)
    if lv.stage == "route" and r.outcome == "withdrawn unowned":
        return "breached"
    if start is None:
        return "not applicable"
    if end is None:
        return "open breached" if wd_between(start, as_of) > lv.working_days else "open within level"
    return "met" if wd_between(start, end) <= lv.working_days else "breached"


def service_report(rs: list[Request] | None = None, cat: tuple[Service, ...] = PUBLISHED) -> dict:
    rs = requests() if rs is None else rs
    out = {}
    for s in cat:
        mine = [r for r in rs if r.sid == s.sid]
        stages = {}
        for lv in s.levels:
            res = [stage_result(r, lv) for r in mine]
            counted = [x for x in res if x in ("met", "breached", "open breached")]
            stages[lv.stage] = {"level_working_days": lv.working_days,
                                "met": res.count("met"), "breached": res.count("breached"),
                                "open_breached": res.count("open breached"), "open_within": res.count("open within level"),
                                "met_pct": round(100 * res.count("met") / len(counted), 1) if counted else None}
        decided = [r for r in mine if r.routed and r.decided and r.outcome != "withdrawn unowned"]
        dd = sorted(wd_between(r.routed, r.decided) for r in decided)
        out[s.sid] = {"service": s.name, "requests": len(mine),
                      "no_owner_at_receipt": sum(1 for r in mine if not r.owner_known),
                      "outcomes": {o: sum(1 for r in mine if r.outcome == o) for o in
                                   ("decided", "refused in writing", "to conflict process", "withdrawn unowned", "open")},
                      "stages": stages,
                      "decide_median_wd": st.median(dd) if dd else None,
                      "decide_p90_wd": dd[min(len(dd) - 1, math.ceil(0.9 * len(dd)) - 1)] if dd else None}
    tot = len(rs)
    s1 = out["S1"]
    s1_dec = s1["stages"]["decide"]
    out_tot = {"requests": tot, "per_week": round(tot / 4, 1),
               "no_owner_at_receipt": sum(1 for r in rs if not r.owner_known),
               "no_owner_pct": round(100 * sum(1 for r in rs if not r.owner_known) / tot, 1),
               "withdrawn_unowned": sum(1 for r in rs if r.outcome == "withdrawn unowned"),
               "definitions_decide_met_pct": s1_dec["met_pct"],
               "definitions_decide_counted": s1_dec["met"] + s1_dec["breached"] + s1_dec["open_breached"]}
    # where the time goes: owner-known against no-owner definitions requests (working days received to decision)
    def _ttd(rr):
        x = [wd_between(r.received, r.decided) for r in rr if r.decided and r.outcome != "withdrawn unowned"]
        return st.median(x) if x else None
    d1 = [r for r in rs if r.sid == "S1"]
    out_tot["definitions_received_to_decision_median_wd"] = {
        "owner_known": _ttd([r for r in d1 if r.owner_known]), "no_owner": _ttd([r for r in d1 if not r.owner_known])}
    by_stage = {}
    for stg in ("acknowledge", "route", "decide", "publish"):
        m = b = 0
        for s in cat:
            st_ = out[s.sid]["stages"].get(stg)
            if st_:
                m += st_["met"]
                b += st_["breached"] + st_["open_breached"]
        by_stage[stg] = {"met": m, "breached_or_open_breached": b, "met_pct": round(100 * m / (m + b), 1) if m + b else None}
    out_tot["by_stage_all_services"] = by_stage
    return {"services": out, "totals": out_tot}


def weekly_open(rs: list[Request] | None = None, sid: str = "S1") -> list[dict]:
    """Open definitions requests at close of each Friday, split by whether an owner was named at receipt."""
    rs = requests() if rs is None else rs
    out = []
    for fri in [d for d in working_days() if d.weekday() == 4]:
        mine = [r for r in rs if r.sid == sid and r.received <= fri and (r.decided is None or r.decided > fri)]
        out.append({"friday": fri.isoformat(), "open": len(mine),
                    "of_which_no_owner_at_receipt": sum(1 for r in mine if not r.owner_known)})
    return out


# ---------------------------------------------------------------------------
# 4. Pooling against local knowledge (a queue model, not a measurement)
# ---------------------------------------------------------------------------
def erlang_c(c: int, a: float) -> float:
    """Probability that an arrival waits in an M/M/c queue with offered load a = lambda/mu (requires a < c)."""
    if a >= c:
        return 1.0
    s = sum(a ** k / math.factorial(k) for k in range(c))
    top = a ** c / math.factorial(c) * c / (c - a)
    return top / (s + top)


def mmc_time_in_system(lam: float, mu: float, c: int) -> float:
    """Mean time waiting plus being served, in the time unit of lam and mu. Infinite when utilisation >= 1."""
    a = lam / mu
    if a >= c:
        return math.inf
    return erlang_c(c, a) / (c * mu - lam) + 1 / mu


POOL_INPUTS = {"stewards": 3, "hours_per_steward_week": 12.0}


def _k_star_at(lam: float, mu: float, c: int, target_wd: float) -> float:
    """Largest slowdown k of central stewards at which the central pool still matches ``target_wd``."""
    lo, hi = 1.0, c * mu / lam
    if mmc_time_in_system(lam, mu, c) * 5 > target_wd:
        return 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if mmc_time_in_system(lam, mu / mid, c) * 5 < target_wd:
            lo = mid
        else:
            hi = mid
    return round(lo, 3)


def _wd(x: float):
    return "unbounded" if math.isinf(x) else round(x, 2)


def pooling(rs: list[Request] | None = None, inputs: dict = POOL_INPUTS, ks: tuple = None) -> dict:
    """Definitions work under three arrangements with the same total steward hours:
    central (one queue, c stewards, each request takes k times the local handling time),
    federated as found (one steward per division, demand split by the division shares in the log),
    federated with hours in proportion to demand.
    Handling time is the mean engineer hours on definition questions in the DPE-ASK queue (Chapter 5), the only
    measured handling time Halden has. Times are in working days (5 a week)."""
    rs = requests() if rs is None else rs
    d1 = [r for r in rs if r.sid == "S1"]
    lam = len(d1) / 4                                   # per week
    div_n = {d: sum(1 for r in d1 if r.division == d) for d in DIVISIONS}
    grp = len(d1) - sum(div_n.values())
    shares = {d: (div_n[d] + grp * div_n[d] / sum(div_n.values())) / len(d1) for d in DIVISIONS}
    h = st.mean(t.hours for t in tickets() if t.qtype == "definition")
    c, H = inputs["stewards"], inputs["hours_per_steward_week"]
    mu_local = H / h                                     # requests a week per steward
    fed = {d: mmc_time_in_system(lam * shares[d], mu_local, 1) * 5 for d in DIVISIONS}
    fed_mean = sum(shares[d] * fed[d] for d in DIVISIONS)
    prop = {d: mmc_time_in_system(lam * shares[d], mu_local * 3 * shares[d], 1) * 5 for d in DIVISIONS}
    prop_mean = sum(shares[d] * prop[d] for d in DIVISIONS)
    ks = ks or tuple(round(1 + 0.05 * i, 2) for i in range(0, 13))
    curve = [{"k": k, "central_wd": _wd(mmc_time_in_system(lam, mu_local / k, c) * 5)} for k in ks]
    # break-even k against federated as found and against proportional
    def k_star(target):
        lo, hi = 1.0, c * mu_local / lam
        if mmc_time_in_system(lam, mu_local, c) * 5 > target:
            return 1.0
        for _ in range(60):
            mid = (lo + hi) / 2
            if mmc_time_in_system(lam, mu_local / mid, c) * 5 < target:
                lo = mid
            else:
                hi = mid
        return round(lo, 3)
    return {"requests_4_weeks": len(d1), "per_week": round(lam, 2),
            "division_shares": {d: round(x, 3) for d, x in shares.items()},
            "handling_hours_mean": round(h, 2), "stewards": c, "hours_per_steward_week": H,
            "utilisation": round(lam / (c * mu_local), 3),
            "utilisation_by_division_as_found": {d: round(lam * shares[d] / mu_local, 3) for d in DIVISIONS},
            "federated_as_found_wd": {d: _wd(x) for d, x in fed.items()}, "federated_as_found_mean_wd": _wd(fed_mean),
            "federated_saturates_above_share": round(mu_local / lam, 3),
            "federated_proportional_mean_wd": round(prop_mean, 2),
            "central_k1_wd": round(mmc_time_in_system(lam, mu_local, c) * 5, 2),
            "central_curve": curve,
            "break_even_k_vs_as_found": k_star(fed_mean), "break_even_k_vs_proportional": k_star(prop_mean),
            "saturation_k": round(c * mu_local / lam, 3),
            "hours_per_steward_for_70pct": round(lam * h / (c * 0.70), 1),
            "central_k1_3_at_70pct_wd": _wd(mmc_time_in_system(lam, (lam * h / (c * 0.70)) / h / 1.3, c) * 5),
            "break_even_k_vs_proportional_at_70pct": _k_star_at(lam, (lam * h / (c * 0.70)) / h, c, sum(
                shares[d] * mmc_time_in_system(lam * shares[d], (lam * h / (c * 0.70)) / h * 3 * shares[d], 1) * 5
                for d in DIVISIONS)),
            "federated_proportional_at_70pct_mean_wd": _wd(sum(shares[d] * mmc_time_in_system(
                lam * shares[d], (lam * h / (c * 0.70)) / h * 3 * shares[d], 1) * 5 for d in DIVISIONS))}


# ---------------------------------------------------------------------------
# 5. RACI for data products
# ---------------------------------------------------------------------------
DECISIONS = ("define meaning", "change the definition", "change schema or contract", "grant access",
             "approve a correction", "approve an exception", "retire the product")
MEANING = {"define meaning", "change the definition"}


@dataclass(frozen=True)
class Product:
    pid: str
    name: str
    tables: tuple[str, ...]
    owner: str | None
    steward: str | None
    custodian: str
    sensitive: tuple[str, ...] = ()       # sources without a named owner that the product would read
    owner_since: str = ""


PRODUCTS_FEB: tuple[Product, ...] = (
    Product("P1", "Board inventory figure", ("rpt_board_inventory", "mart_inventory_net_by_plant", "wh_inv_snapshot_daily"),
            "Walt Brubaker", "Teresa Lund", "Data Platform Engineering", owner_since="2026-10-30"),
    Product("P2", "Quarter-end inventory staging", ("stg_inventory_q_end",), "Owen Brandt", None,
            "Data Platform Engineering", owner_since="2026-12-03"),
    Product("P3", "On-time delivery", ("fct_ship_line", "ref_plant"), "Marcus Odell", None,
            "Data Platform Engineering", owner_since="2027-02-22"),
    Product("P4", "Supplier master", ("dim_supplier",), "Joanna Kessler", None, "Data Platform Engineering",
            owner_since="2027-02-16"),
    Product("P5", "Copilot query log", ("copilot_query_log",), "Hannah Voss", "Hannah Voss", "Data Platform Engineering",
            owner_since="2026-11-30"),
    Product("P6", "Data assistant answers", ("catalogue entries and profiles",), "Carl Henriksen", None,
            "Data Platform Engineering", ("hr_comp_band", "hr_employee_master", "sd_contract_price"), "2027-02-01"),
)


def raci(p: Product) -> dict[str, dict[str, str]]:
    """Who is R, A, C and I for each decision on a data product. The owner is A for meaning, schema, access and
    retirement; the steward is A for per-record corrections when one is named (the owner otherwise); the owner of the
    standard is A for exceptions (here, the product owner, with the Data Office running the service)."""
    steward = p.steward or "(no steward named)"
    owner = p.owner or "(no owner)"
    rows = {}
    for d in DECISIONS:
        if d in MEANING:
            r = _roles((owner, "A"), (steward, "R"), ("Data Office", "C"), (p.custodian, "I"))
        elif d == "change schema or contract":
            r = _roles((owner, "A"), (p.custodian, "R"), (steward, "C"), ("Data Office", "I"))
        elif d == "grant access":
            r = _roles((owner, "A"), (p.custodian, "R"), ("Chief Privacy and Compliance Officer", "C"))
        elif d == "approve a correction":
            r = (_roles((p.steward, "A"), (p.custodian, "R"), (owner, "I")) if p.steward
                 else _roles((owner, "A"), (p.custodian, "R")))
        elif d == "approve an exception":
            r = _roles((owner, "A"), ("Data Office", "R"), ("Head of Internal Audit", "I"))
        else:   # retire the product
            r = _roles((owner, "A"), ("Data Office", "R"), (p.custodian, "C"))
        rows[d] = r
    return rows


def _roles(*pairs) -> dict[str, str]:
    """Build a role map; a person named twice (an owner who is also the steward) holds both letters."""
    out: dict[str, str] = {}
    for who, letter in pairs:
        out[who] = "".join(sorted(set(out.get(who, "") + letter), key="ARCI".index))
    return out
    return rows


def raci_check(p: Product) -> dict:
    problems = []
    rows = raci(p)
    for d, roles in rows.items():
        problems += g.raci_problems(f"{p.pid} {d}", roles)
        acc = [k for k, val in roles.items() if "A" in val]
        if acc and not is_person(acc[0]):
            problems.append(f"{p.pid} {d}: accountable '{acc[0]}' is not a named person")
        if d in MEANING and acc and acc[0] == p.custodian:
            problems.append(f"{p.pid} {d}: the custodian is accountable for meaning")
    if not p.steward:
        problems.append(f"{p.pid}: no steward named; the owner carries every review")
    for t in p.sensitive:
        problems.append(f"{p.pid}: reads sensitive source {t} with no named owner (Ingrid Solberg's rule)")
    return {"pid": p.pid, "product": p.name, "owner": p.owner, "steward": p.steward, "problems": problems,
            "accountable_person_on_every_decision": all(is_person(k) for roles in rows.values()
                                                        for k, val in roles.items() if "A" in val)}


def raci_summary(products: tuple[Product, ...] = PRODUCTS_FEB) -> dict:
    checks = [raci_check(p) for p in products]
    return {"products": len(products), "decisions_per_product": len(DECISIONS),
            "rows": len(products) * len(DECISIONS),
            "products_with_a_person_accountable_everywhere": sum(c["accountable_person_on_every_decision"] for c in checks),
            "products_without_steward": [c["pid"] for c in checks if not c["steward"]],
            "products_clean": [c["pid"] for c in checks if not c["problems"]],
            "checks": checks}


# ---------------------------------------------------------------------------
# 6. What moved: owners named through the service
# ---------------------------------------------------------------------------
FEBRUARY_NAMES = (
    ("dim_supplier", "Joanna Kessler", "2027-02-16"),
    ("fct_ship_line", "Marcus Odell", "2027-02-22"),
    ("ref_plant", "Marcus Odell", "2027-02-22"),
)


def apply_february(assets: dict[str, g.Asset] | None = None) -> dict[str, g.Asset]:
    out = dict(apply_week_one() if assets is None else assets)
    for table, owner, _ in FEBRUARY_NAMES:
        base = out.get(table) or g.Asset(table, None, None, g.DPE)
        out[table] = dataclasses.replace(base, owner=owner)
    return out


SERVICE_CLAIM = dict(
    claim_id="EV-SVC",
    text="By 30 June 2027 at least 80% of definition requests that reach a named owner are decided within ten "
         "working days, and fewer than one request in ten arrives for a concept with no owner",
    value="80% within ten working days; under 10% unowned", unit_as_stated="definition requests, Q2 2027",
    given_by="Elena Vasquez", party="data office", about="programme",
    next_event="service log for April to June 2027 counted by internal audit", next_event_owner="Patrick Mulcahy")


def ledger_with_service_claim():
    led = cl.ledger_at("2026-12-31")
    led["EV-SVC"] = cl.Claim(**SERVICE_CLAIM)
    return led


def scoreboard(graph=None, names=None, registry=None) -> dict:
    before = apply_week_one()
    after = apply_february(before)
    out = {"datasets_signable_before": f"{signable(before)['count']} of {signable(before)['of']}",
           "datasets_signable_after": f"{signable(after)['count']} of {signable(after)['of']}",
           "newly_signable": sorted(set(signable(after)["datasets"]) - set(signable(before)["datasets"]))}
    if graph is not None:
        r0 = v.readiness(v.AGENTS, names, registry, before, graph)
        r1 = v.readiness(v.AGENTS, names, registry, after, graph)
        out["agents_able_to_start_before"] = f"{r0['can_start']} of {r0['total']}"
        out["agents_able_to_start_after"] = f"{r1['can_start']} of {r1['total']}"
        out["a4_blockers_after"] = next(a["blockers"] for a in r1["agents"] if a["agent"] == "A4")
    led = ledger_with_service_claim()
    out["claims_by_status"] = cl.status_counts(led)
    out["claims_total"] = len(led)
    out["claims_tested_on_halden_or_better"] = sum(1 for c in led.values() if cl.rank(c.status) >= 2)
    return out


# ---------------------------------------------------------------------------
# 7. Copperfield Dairy: one analyst, three services
# ---------------------------------------------------------------------------
COPPERFIELD_DRAFT: tuple[Service, ...] = (
    Service("C1", "Definitions", "a change to the covenant inventory definition", "the controller, the CFO, the bank's analyst",
            "Marta Kowalczyk", "the CFO", "definition sheet in the covenant workbook, signed",
            _lv(("acknowledge", 1, "request received"), ("decide", 5, "sent to the CFO")),
            "the certificate goes out on the last approved definition", "certificates restated", "central"),
    Service("C2", "Access", "read access to the covenant workbook", "anyone", "Marta Kowalczyk", "the controller",
            "access list in the workbook properties",
            _lv(("acknowledge", 1, "request received"), ("decide", 2, "sent to the controller")),
            "refuse", "grants found wrong at the quarterly review", "central"),
    Service("C3", "Exceptions", "a one-month departure, for example bill-and-hold stock", "Marta Kowalczyk",
            "Marta Kowalczyk", "Marta Kowalczyk", "exception line on the certificate working paper",
            _lv(("acknowledge", 1, "request received"), ("decide", 2, "request received")),
            "refuse", "exceptions repeated in consecutive months", "central"),
)


def copperfield() -> dict:
    draft = catalogue_problems(COPPERFIELD_DRAFT)
    fixed = _replace(COPPERFIELD_DRAFT, "C3", decides="the controller")
    return {"draft_problems": [p for p in draft if not p.startswith("catalogue:")],
            "missing_services": [p for p in draft if p.startswith("catalogue:")],
            "after_fix": [p for p in catalogue_problems(fixed) if not p.startswith("catalogue:")]}


# ---------------------------------------------------------------------------
# 8. The chapter
# ---------------------------------------------------------------------------
def catalogue_table(cat: tuple[Service, ...] = PUBLISHED) -> list[dict]:
    return [{"sid": s.sid, "service": s.name, "service_owner": s.service_owner, "decides": s.decides,
             "levels": {lv.stage: lv.working_days for lv in s.levels}, "placement": s.placement,
             "when_no_owner": s.when_no_owner, "counter_measure": s.counter_measure, "output_record": s.output_record}
            for s in cat]


def catalogue_markdown(cat: tuple[Service, ...] = PUBLISHED) -> str:
    lines = ["# Halden governance service catalogue (published Monday 8 February 2027)", "",
             "Worked scenario, halden-kit v0.1.0. The Data Office runs each service; the named owner takes the decision.",
             "Service levels are in working days; a clock pauses only while waiting for the requester.", ""]
    for s in cat:
        lines += [f"## {s.sid} {s.name}", "", f"- You can ask for: {s.request}", f"- Who may ask: {s.who_may_ask}",
                  f"- Runs the service: {s.service_owner}", f"- Takes the decision: {s.decides}",
                  f"- Leaves behind: {s.output_record}",
                  "- Levels: " + "; ".join(f"{lv.stage} {lv.working_days} from {lv.clock_starts or '(no start)'}"
                                          for lv in s.levels),
                  f"- When nobody is named: {s.when_no_owner or '(none)'}",
                  f"- Counted against speed: {s.counter_measure or '(none)'}", f"- Placement: {s.placement}", ""]
    probs = catalogue_problems(cat)
    lines += ["## Check", ""] + ([f"- {p}" for p in probs] or ["- no problems found"]) + [""]
    return "\n".join(lines)


def run_chapter(graph=None, names=None, registry=None) -> dict:
    rs = requests()
    rep = service_report(rs)
    return {
        "matrix": matrix(),
        "catalogue": catalogue_table(),
        "draft_problems": catalogue_problems(DRAFT),
        "published_problems": catalogue_problems(PUBLISHED),
        "injection": {"team_decider": [p for p in catalogue_problems(inject_team_decider()) if p.startswith("S1")],
                      "paused_clock": [p for p in catalogue_problems(inject_paused_clock()) if p.startswith("S1")]},
        "service_report": rep,
        "weekly_open_definitions": weekly_open(rs),
        "notable": [{"rid": r.rid, "service": r.sid, "received": r.received.isoformat(), "subject": r.subject,
                     "outcome": r.outcome, "note": r.note,
                     "received_to_decision_wd": wd_between(r.received, r.decided) if r.decided else None}
                    for r in rs if r.subject],
        "pooling": pooling(rs),
        "raci": raci_summary(),
        "scoreboard": scoreboard(graph, names, registry),
        "copperfield": copperfield(),
    }

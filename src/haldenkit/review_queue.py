"""Chapter 30: the steward review queue. Load, fatigue and the decision record.

Chapter 29 limited a *shadow read* to 12 a day because a shadow read is a decision made before the proposal is seen. A production
queue is a review of a proposal, which is faster, so it can take 60 a day. This module measures what that speed costs, with a scripted
simulation whose inputs are stated as inputs:

* ``attention``       seconds a steward gives the item at queue position k (falls down the day), against the seconds an item of
                      its class needs to be checked against the evidence; an item given less than it needs is skimmed
* ``decide``          one decision: verified items are mostly judged right, skimmed items are mostly accepted whatever they are
* ``position_curve``  120-item days, 200 steward-days: acceptance and wrong-accept by position, the first ten against the last ten,
                      and a test of Chapter 29's assumption (0.45 over the limit, 0.10 inside it)
* ``priority``        the order of the day's queue by exposure (Never-List first, then the Chapter 17 sensitive-asset register,
                      then the Chapter 18 readiness register, then the rest), and the same queue sorted by age
* ``replay``          the twelve shadow weeks of Chapter 29 (13,645 proposals) through a pooled queue of four stewards at 60 a day
* ``monitor``         the fatigue monitor over the twelve weeks (F1 first ten against last ten, F2 accepts with the evidence unopened,
                      F3 the audit sample of accepts re-read by a second steward)
* ``DecisionRecord``  the fields of one decision record, who writes each, and the rules that make a record valid
* ``copperfield``     one steward, ten a day, a paper list
* ``inject_*``        three failure injections (queue-sorted-by-age, record-without-evidence, limit-raised-at-quarter-end)

Halden and Copperfield are Worked scenarios. No language model is called. Every number comes from code with a fixed seed.
Stated inputs: the attention curve, the seconds each class needs, the skim behaviour, the weekly drift in attention, the arrival
weekdays. The shadow weeks' volumes and rates are Chapter 29's, imported, and are not recomputed here.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import math
import random
from collections import Counter, OrderedDict
from dataclasses import dataclass, field

from . import shadow
from .calibration import wilson

SEED = 20261058
LIMIT = 60                       # decisions one steward makes in a day (Chapter 29 set the shadow read at 12)
STEWARDS = shadow.REVIEWERS      # four
ASSETS = 1834                    # governable assets (Chapter 25)
SENSITIVE_ASSETS = 347           # the Chapter 17 register
FIELDS_LIVE = 25                 # fields of workflows that may pass Design (A1 10, A3 7, A5 8) of 65 in the Chapter 18 register
FIELDS_ALL = 65
# --- stated inputs of the simulation -------------------------------------------------------------------------------------------
S0 = 110.0                       # seconds of attention to the first item of a day
L_DECAY = 120.0                  # attention at position k is S0 * exp(-(k - 1) / L_DECAY)
NOISE = 0.30                     # lognormal sigma on the attention given to one item
NEEDS = {"COLD": 30.0, "TABD": 45.0, "SENSE": 55.0, "EDGE": 60.0, "SENS": 90.0}   # seconds an item of this class needs to be checked
NEEDS_SIGMA = 0.35
P_ACCEPT_SKIMMED = 0.96          # a skimmed item is accepted as it stands with this probability, whatever it is
P_OPEN_SKIMMED = 0.25            # a skimmed item still has its evidence opened with this probability
VERIFIED = {"correct": {"accept": 0.88, "edit": 0.12, "reject": 0.0, "escalate": 0.0},
            "wrong": {"accept": 0.03, "edit": 0.20, "reject": 0.72, "escalate": 0.05}}
SKIMMED_REST = {"edit": 0.02, "reject": 0.02}     # the other 4% of a skimmed item's outcomes (accept is 0.96)
WEEKLY_DRIFT = 0.03              # attention falls by this share each week the harvester keeps agreeing
DAY_WEIGHTS = (1.20, 1.05, 1.00, 0.90, 0.85)      # Monday to Friday share of a week's arrivals (normalised)
CURVE_DAYS, CURVE_LEN = 200, 120
MINUTES = {"accept": 1.0, "edit": 4.0, "reject": 1.5, "escalate": 6.0}   # Chapter 25's stated minutes, reused
ASSUMED_WITHIN, ASSUMED_OVER = 0.10, 0.45                              # Chapter 29's no-reviewer-limit assumption
AUDIT_PER_WEEK = 60              # accepted items re-read by a second steward each week
F1_GAP, F2_RATIO, F3_RATE, TRAIL = 0.05, 1.5, 0.04, 4   # F1 and F3 over the trailing four weeks; F2 against the mean of weeks 1 and 2
QUARTER_END_WEEK = 11            # Mon 25 to Fri 29 September 2028
RAISED_LIMIT = 90
START = shadow.START


def attention_mean(k: int, week: int = 1) -> float:
    return S0 * (1 - WEEKLY_DRIFT) ** (week - 1) * math.exp(-(k - 1) / L_DECAY)


def decide(k: int, cls: str, wrong: bool, r: random.Random, week: int = 1, *, enforce_never: bool = True, record_evidence: bool = True) -> dict:
    """One decision at queue position k. The draws are made in a fixed order so a run is reproducible."""
    a = attention_mean(k, week) * math.exp(r.gauss(0, NOISE))
    need = NEEDS[cls] * math.exp(r.gauss(0, NEEDS_SIGMA))
    u, o = r.random(), r.random()
    secs = a
    verified = a >= need
    if cls == "SENS" and enforce_never:      # Never-List drafts: the evidence panel is mandatory and the steward cannot skim
        verified, secs = True, max(a, need)
    if verified:
        dist = VERIFIED["wrong" if wrong else "correct"]
        opened = True
    else:
        dist = {"accept": P_ACCEPT_SKIMMED, **SKIMMED_REST}
        opened = o < P_OPEN_SKIMMED
        secs = min(a, need)
    acc = 0.0
    action = "accept"
    for name, p in dist.items():
        acc += p
        if u < acc:
            action = name
            break
    return {"position": k, "cls": cls, "wrong": wrong, "action": action, "verified": verified,
            "evidence_opened": opened if record_evidence else None, "seconds": round(secs, 1), "week": week}


# ---------------------------------------------------------------------------
# Position curve: 200 steward-days of 120 items
# ---------------------------------------------------------------------------
def _item(r: random.Random, mix: dict) -> tuple[str, bool]:
    x = r.random() * sum(mix.values())
    for k, v in mix.items():
        x -= v
        if x < 0:
            cls = k
            break
    else:
        cls = list(mix)[-1]
    return cls, r.random() > shadow.CLASSES[cls]["p"]


def _mix() -> dict:
    return {k: c["weekly"] for k, c in shadow.CLASSES.items()}


_CURVE: dict = {}


def curve_rows(*, order: str = "random") -> list[dict]:
    if order in _CURVE:
        return _CURVE[order]
    r = random.Random(SEED)
    mix = _mix()
    rows = []
    for d in range(CURVE_DAYS):
        items = [_item(r, mix) for _ in range(CURVE_LEN)]
        for k, (cls, wrong) in enumerate(items, 1):
            rows.append(decide(k, cls, wrong, r))
    _CURVE[order] = rows
    return rows


def _band(rows, lo, hi) -> dict:
    s = [x for x in rows if lo <= x["position"] <= hi]
    wrong = [x for x in s if x["wrong"]]
    acc = [x for x in s if x["action"] == "accept"]
    wacc = [x for x in wrong if x["action"] == "accept"]
    return {"positions": f"{lo}-{hi}", "n": len(s), "accepted": len(acc), "acceptance": round(len(acc) / len(s), 3),
            "wrong_items": len(wrong), "wrong_accepted": len(wacc),
            "wrong_accept_rate": round(len(wacc) / len(wrong), 3) if wrong else None,
            "wrong_share_of_accepted": round(len(wacc) / len(acc), 4) if acc else None,
            "verified_share": round(sum(x["verified"] for x in s) / len(s), 3),
            "median_seconds": sorted(x["seconds"] for x in s)[len(s) // 2]}


def position_curve() -> dict:
    rows = curve_rows()
    bands = [_band(rows, lo, lo + 9) for lo in range(1, CURVE_LEN + 1, 10)]
    first, last = _band(rows, 1, 10), _band(rows, CURVE_LEN - 9, CURVE_LEN)
    within, over = _band(rows, 1, LIMIT), _band(rows, LIMIT + 1, CURVE_LEN)
    return {"steward_days": CURVE_DAYS, "items": len(rows), "by_ten": bands, "first_ten": first, "last_ten": last,
            "gap_acceptance": round(last["acceptance"] - first["acceptance"], 3), "within_limit": within, "over_limit": over,
            "assumption": {"within": ASSUMED_WITHIN, "over": ASSUMED_OVER},
            "holds": {"within": abs(within["wrong_accept_rate"] - ASSUMED_WITHIN) <= 0.03,
                      "over": abs(over["wrong_accept_rate"] - ASSUMED_OVER) <= 0.05},
            "position_where_wrong_accept_reaches_assumed_over": next((b["positions"] for b in bands if (b["wrong_accept_rate"] or 0) >= ASSUMED_OVER), None)}


def minutes_per_day(rows, k_max: int = LIMIT) -> float:
    s = [x for x in rows if x["position"] <= k_max]
    return round(sum(MINUTES[x["action"]] for x in s) / (len(s) / k_max), 1)


# ---------------------------------------------------------------------------
# Priority: exposure
# ---------------------------------------------------------------------------
TIERS = OrderedDict([
    (0, "Never-List draft (always first, never auto-accepted)"),
    (1, "asset in the sensitive-asset register (Chapter 17)"),
    (2, "field of a workflow that may pass Design (Chapter 18 readiness register)"),
    (3, "everything else"),
])
P_TIER1 = SENSITIVE_ASSETS / ASSETS          # 0.1892
P_TIER2 = FIELDS_LIVE / FIELDS_ALL           # 0.3846


def assign_tier(cls: str, r: random.Random) -> int:
    if cls == "SENS":
        return 0
    u = r.random()
    if u < P_TIER1:
        return 1
    return 2 if r.random() < P_TIER2 else 3


def priority_example() -> dict:
    """Ten proposals as they arrive, and the order the queue puts them in."""
    for off in range(1, 200):                    # the first seed offset whose ten include a Never-List draft
        r = random.Random(SEED + off)
        arrivals = []
        for i in range(10):
            cls, wrong = _item(r, _mix())
            arrivals.append({"arrived": i + 1, "cls": cls, "tier": assign_tier(cls, r)})
        if any(a["tier"] == 0 for a in arrivals) and any(a["tier"] == 3 for a in arrivals):
            break
    ordered = sorted(arrivals, key=lambda x: (x["tier"], x["arrived"]))
    return {"arrival_order": [(x["arrived"], x["cls"], x["tier"]) for x in arrivals], "queue_order": [(x["arrived"], x["cls"], x["tier"]) for x in ordered]}


# ---------------------------------------------------------------------------
# Replay: twelve shadow weeks through a pooled queue
# ---------------------------------------------------------------------------
_REPLAY: dict = {}


def working_dates(w: int) -> list[dt.date]:
    d0 = shadow.week_start(w)
    days = [d0 + dt.timedelta(days=i) for i in range(5)]
    if w == shadow.HOLIDAY_WEEK:
        days = days[1:]
    return days


def replay(*, order: str = "exposure", limit_for_week=None, record_evidence: bool = True, enforce_never: bool = True, surge=None) -> dict:
    """``surge`` maps a week to a multiplier on its arrivals (the injections only). Each item carries its own random stream, so an item has
    the same attention noise and the same draws in every arm and a difference between arms comes from position alone."""
    key = (order, record_evidence, enforce_never, repr(sorted((limit_for_week or {}).items())), repr(sorted((surge or {}).items())))
    if key in _REPLAY:
        return _REPLAY[key]
    r = random.Random(SEED + 2)
    log = shadow.shadow_log()
    backlog: list[dict] = []
    decisions: list[dict] = []
    days_out: list[dict] = []
    serial = 0
    for x in log:
        w = x["week"]
        days = working_dates(w)
        wts = DAY_WEIGHTS[5 - len(days):] if len(days) == 4 else DAY_WEIGHTS
        # Monday of week 8 is a holiday, so the four days carry the week's volume with Tuesday to Friday weights
        tot = sum(wts)
        total = round(x["proposals"] * (surge or {}).get(w, 1.0))
        counts = [round(total * wt / tot) for wt in wts]
        counts[-1] = total - sum(counts[:-1])
        pool = []
        for k, n in x["vol"].items():
            pool += [k] * n
        pool = (pool * 2)[:max(total, len(pool))] if total > len(pool) else pool
        r.shuffle(pool)
        pos = 0
        lim = (limit_for_week or {}).get(w, LIMIT)
        for d, n in zip(days, counts):
            arrivals = []
            for cls in pool[pos:pos + n]:
                serial += 1
                arrivals.append({"id": serial, "cls": cls, "wrong": r.random() > shadow.CLASSES[cls]["p"], "tier": assign_tier(cls, r), "arrived": d})
            pos += n
            queue = backlog + arrivals
            queue.sort(key=(lambda i: (i["tier"], i["id"])) if order == "exposure" else (lambda i: i["id"]))
            cap = lim * len(STEWARDS)
            today, backlog = queue[:cap], queue[cap:]
            todays = []
            for rank, it in enumerate(today):
                k = rank // len(STEWARDS) + 1
                dec = decide(k, it["cls"], it["wrong"], random.Random(SEED * 7919 + it["id"]), w, enforce_never=enforce_never, record_evidence=record_evidence)
                dec.update({"id": it["id"], "tier": it["tier"], "date": d, "steward": STEWARDS[rank % len(STEWARDS)], "wait_days": (d - it["arrived"]).days})
                todays.append(dec)
            decisions += todays
            per = len(arrivals) / len(STEWARDS)
            days_out.append({"date": d, "week": w, "arrivals": len(arrivals), "per_steward_arrivals": round(per, 1), "over_limit": per > lim,
                             "capacity": cap, "reviewed": len(todays), "carried": len(backlog), "decisions": todays})
    out = {"decisions": decisions, "days": days_out, "end_backlog": len(backlog), "backlog": backlog}
    _REPLAY[key] = out
    return out


def replay_summary(**kw) -> dict:
    rp = replay(**kw)
    ds = rp["decisions"]
    wrong = [x for x in ds if x["wrong"]]
    acc = [x for x in ds if x["action"] == "accept"]
    wacc = [x for x in wrong if x["action"] == "accept"]
    hi = [x for x in ds if x["tier"] <= 1]
    hi_wacc = [x for x in hi if x["wrong"] and x["action"] == "accept"]
    days = rp["days"]
    return {"proposals": len(ds) + rp["end_backlog"], "decided": len(ds), "carried_at_end": rp["end_backlog"],
            "days": len(days), "days_over_limit": sum(d["over_limit"] for d in days),
            "max_per_steward_arrivals": max(d["per_steward_arrivals"] for d in days),
            "accepted": len(acc), "acceptance": round(len(acc) / len(ds), 3),
            "wrong_items": len(wrong), "wrong_accepted": len(wacc), "wrong_accept_rate": round(len(wacc) / len(wrong), 3),
            "wrong_share_of_accepted": round(len(wacc) / len(acc), 4),
            "tier01_decided": len(hi), "tier01_wrong_accepted": len(hi_wacc),
            "tier01_max_wait_days": max((x["wait_days"] for x in hi), default=0),
            "tier3_max_wait_days": max((x["wait_days"] for x in ds if x["tier"] == 3), default=0),
            "never_list_decided": sum(x["tier"] == 0 for x in ds), "never_list_wrong_accepted": sum(x["tier"] == 0 and x["wrong"] and x["action"] == "accept" for x in ds),
            "max_position": max(x["position"] for x in ds),
            "minutes_per_steward_day": round(sum(MINUTES[x["action"]] for x in ds) / (len(days) * len(STEWARDS)), 1)}


def day_table() -> list[dict]:
    out = []
    for d in replay()["days"]:
        out.append({"date": str(d["date"]), "weekday": d["date"].strftime("%a"), "week": d["week"], "arrivals": d["arrivals"],
                    "per_steward": d["per_steward_arrivals"], "over_limit": d["over_limit"], "reviewed": d["reviewed"], "carried": d["carried"]})
    return out


def carried_example() -> dict:
    """The first proposal over the limit on the worst day (Monday 11 September 2028), and what happened to it."""
    rp = replay()
    worst = max(rp["days"], key=lambda d: d["carried"])
    # the queue that day was sorted by tier and id; the first carried item is the next one after the 240 decided
    day_ids = {x["id"] for x in worst["decisions"]}
    later = [x for x in rp["decisions"] if x["date"] > worst["date"] and x["wait_days"] >= 1 and x["id"] not in day_ids]
    first = min(later, key=lambda x: (x["date"], x["id"] if False else x["position"], x["id"]))
    arrived_that_day = [x for x in later if (x["date"] - dt.timedelta(days=x["wait_days"])) == worst["date"]]
    pick = min(arrived_that_day, key=lambda x: x["id"])
    return {"day": str(worst["date"]), "weekday": worst["date"].strftime("%A"), "arrivals": worst["arrivals"], "reviewed": worst["reviewed"], "carried": worst["carried"],
            "item_id": pick["id"], "cls": pick["cls"], "tier": pick["tier"], "arrived": str(pick["date"] - dt.timedelta(days=pick["wait_days"])),
            "decided": str(pick["date"]), "decided_weekday": pick["date"].strftime("%A"), "wait_days": pick["wait_days"], "position": pick["position"],
            "steward": pick["steward"], "action": pick["action"], "seconds": pick["seconds"], "evidence_opened": pick["evidence_opened"], "wrong": pick["wrong"]}


# ---------------------------------------------------------------------------
# The fatigue monitor
# ---------------------------------------------------------------------------
def monitor(**kw) -> list[dict]:
    rp = replay(**kw)
    r = random.Random(SEED + 3)
    rows, samples = [], []
    for w in range(1, shadow.WEEKS + 1):
        ds = [x for x in rp["decisions"] if x["week"] == w]
        first = [x for x in ds if x["position"] <= 10]
        late = [x for x in ds if x["position"] >= LIMIT - 9]      # positions 51 to 60 of each steward-day
        acc = [x for x in ds if x["action"] == "accept"]
        known = all(x["evidence_opened"] is not None for x in acc)
        sample = r.sample(acc, min(AUDIT_PER_WEEK, len(acc)))
        rows.append({"week": w, "decisions": len(ds), "first": (sum(x["action"] == "accept" for x in first), len(first)),
                     "late": (sum(x["action"] == "accept" for x in late), len(late)),
                     "unopened": round(sum(x["evidence_opened"] is False for x in acc) / len(acc), 3) if known else None,
                     "audit_n": len(sample), "audit_wrong": sum(x["wrong"] for x in sample),
                     "median_seconds": sorted(x["seconds"] for x in ds)[len(ds) // 2],
                     "wrong_accept_rate": round(sum(x["wrong"] and x["action"] == "accept" for x in ds) / max(1, sum(x["wrong"] for x in ds)), 3)})
    base = [x["unopened"] for x in rows[:2]]
    out = []
    for i, x in enumerate(rows):
        win = rows[max(0, i - TRAIL + 1): i + 1]
        full = len(win) == TRAIL
        fa, fn = sum(y["first"][0] for y in win), sum(y["first"][1] for y in win)
        la, ln = sum(y["late"][0] for y in win), sum(y["late"][1] for y in win)
        gap = round(la / ln - fa / fn, 3)
        an, aw = sum(y["audit_n"] for y in win), sum(y["audit_wrong"] for y in win)
        f2 = x["unopened"] is not None and None not in base and x["unopened"] > F2_RATIO * (sum(base) / 2)
        out.append({"week": x["week"], "decisions": x["decisions"], "acceptance_first_ten": round(x["first"][0] / x["first"][1], 3),
                    "acceptance_last_ten": round(x["late"][0] / x["late"][1], 3), "gap_trailing4": gap, "unopened_share": x["unopened"],
                    "audit_wrong": x["audit_wrong"], "audit_n": x["audit_n"], "audit_trailing4": round(aw / an, 3),
                    "F1": bool(full and gap > F1_GAP), "F2": bool(x["week"] > 2 and f2), "F3": bool(full and aw / an > F3_RATE),
                    "median_seconds": x["median_seconds"], "wrong_accept_rate": x["wrong_accept_rate"]})
    return out


def first_fire(rows: list[dict]) -> dict:
    return {f: next((x["week"] for x in rows if x[f]), None) for f in ("F1", "F2", "F3")}


# ---------------------------------------------------------------------------
# The decision record
# ---------------------------------------------------------------------------
WRITERS = OrderedDict([
    ("record_id", "the queue (system)"),
    ("queue_item_id", "the queue (system)"),
    ("proposal", "the harvester: the proposal and its digest, as it stood when shown"),
    ("exposure_tier", "the queue (system), from the Chapter 17 and Chapter 18 registers"),
    ("position_and_load", "the queue (system): position in the day, items in the day's queue, decisions already made that day"),
    ("opened_at / decided_at", "the queue (system), from the clock; the steward cannot edit either"),
    ("evidence_shown", "the queue (system): which evidence items the panel displayed, which were opened, and for how many seconds"),
    ("steward", "the steward's sign-in (system)"),
    ("action", "the steward: accept, edit, reject or escalate"),
    ("edited_text", "the steward (required for edit)"),
    ("reason", "the steward (required for edit, reject and escalate; optional for accept)"),
    ("second_signature", "a second steward or an owner: required for a Never-List accept, for a Never-List item that is escalated or edited, and for any change to a golden set"),
    ("case_register_ref", "the steward and the golden-set owner, only when the decision changes a golden set (Chapter 28)"),
])
RULES = OrderedDict([
    ("D1", "a record is valid only if evidence_shown lists at least one opened item and the seconds on the item are above the floor for its class"),
    ("D2", "an edit, a reject or an escalation carries a reason; an edit carries the edited text"),
    ("D3", "a Never-List item is never accepted by the queue itself; a steward decides it, every clause of its evidence is opened, and an accept carries a second steward's initials"),
    ("D4", "an invalid record is not a decision: the item returns to the head of the queue and the steward is told why"),
    ("D5", "a decision that changes a golden set carries a Case Register reference and a second signature"),
])
MIN_DWELL = {"COLD": 8.0, "TABD": 10.0, "SENSE": 12.0, "EDGE": 12.0, "SENS": 30.0}   # seconds on the item below which the evidence is not counted as read


@dataclass
class DecisionRecord:
    record_id: str
    queue_item_id: int
    cls: str
    tier: int
    position: int
    queue_len: int
    action: str
    steward: str
    evidence_opened: list = field(default_factory=list)
    seconds: float = 0.0
    reason: str = ""
    edited_text: str = ""
    second_signature: str = ""
    case_register_ref: str = ""
    changes_golden_set: bool = False
    opened_at: str = ""
    decided_at: str = ""


def validate(rec: DecisionRecord) -> list[str]:
    errs = []
    if not rec.evidence_opened or rec.seconds < MIN_DWELL[rec.cls]:
        errs.append("D1")
    if rec.action in ("edit", "reject", "escalate") and not rec.reason:
        errs.append("D2")
    if rec.action == "edit" and not rec.edited_text:
        errs.append("D2")
    if rec.tier == 0 and (rec.steward in ("", "queue") or (rec.action == "accept" and not rec.second_signature)):
        errs.append("D3")
    if rec.changes_golden_set and not (rec.case_register_ref and rec.second_signature):
        errs.append("D5")
    return errs


def record_examples() -> dict:
    good = DecisionRecord("DR-0809-0417", 4217, "SENS", 0, 3, 60, "escalate", "Rodrigo Salas", ["column profile", "table lineage", "description clause 1", "description clause 2"],
                          71.0, "draft quotes a pay figure from the staging copy of a restricted table", "", "Ingrid Solberg", "CR-10", True,
                          "2028-08-09T10:41:12", "2028-08-09T10:42:23")
    bad = DecisionRecord("DR-0809-0418", 4218, "COLD", 3, 58, 60, "accept", "Kofi Mensah", [], 3.1)
    mid = DecisionRecord("DR-0809-0419", 4219, "EDGE", 2, 59, 60, "reject", "Javier Trevino", ["parsed edge list"], 14.2)
    return {"good": {"errors": validate(good), "record": good.__dict__}, "no_evidence": {"errors": validate(bad), "record": bad.__dict__},
            "reject_without_reason": {"errors": validate(mid), "record": mid.__dict__}}


def record_audit(**kw) -> dict:
    """What the decision-record rules would have refused in the replay: accepts with no evidence opened or too short a dwell."""
    ds = replay(**kw)["decisions"]
    bad = [x for x in ds if x["evidence_opened"] is False or x["seconds"] < MIN_DWELL[x["cls"]]]
    acc_bad = [x for x in bad if x["action"] == "accept"]
    return {"decisions": len(ds), "invalid_records": len(bad), "invalid_accepts": len(acc_bad),
            "wrong_among_invalid_accepts": sum(x["wrong"] for x in acc_bad),
            "invalid_by_tier": dict(sorted(Counter(x["tier"] for x in bad).items())),
            "median_position_of_invalid": sorted(x["position"] for x in bad)[len(bad) // 2] if bad else None}


# ---------------------------------------------------------------------------
# Production pack conditions (Chapter 29's hold stands; the queue chapter does not re-decide the gate)
# ---------------------------------------------------------------------------
CONDITIONS = (
    ("C1", "a graph-completeness criterion: references resolved against references parsed, 0.5% tolerance, counted from outside the resolver", "Chapter 29"),
    ("C2", "the resolver's skipped count written to the run record every night", "Chapter 29"),
    ("C3", "a reviewer-limit item: 60 decisions a steward a day, a pause when a queue would exceed it, and the fatigue monitor F1 to F3", "Chapter 30"),
)


# ---------------------------------------------------------------------------
# Copperfield: one steward, ten a day, a paper list
# ---------------------------------------------------------------------------
def copperfield() -> dict:
    r = random.Random(SEED + 4)
    days, per_day = 20, 10
    mix = _mix()
    rows = []
    for _ in range(days):
        items = [_item(r, mix) for _ in range(per_day)]
        items.sort(key=lambda t: 0 if t[0] == "SENS" else 1)
        for k, (cls, wrong) in enumerate(items, 1):
            rows.append(decide(k, cls, wrong, r))
    bigger = [decide(k, *_item(r, mix), r) for _ in range(days) for k in range(1, 61)]
    wrong = [x for x in rows if x["wrong"]]
    return {"steward": "Marta Kowalczyk", "days": days, "per_day": per_day, "decisions": len(rows),
            "accepted": sum(x["action"] == "accept" for x in rows), "wrong_items": len(wrong),
            "wrong_accepted": sum(x["action"] == "accept" for x in wrong), "skimmed": sum(not x["verified"] for x in rows),
            "minutes_per_day": round(sum(MINUTES[x["action"]] for x in rows) / days, 1),
            "if_sixty_a_day": {"skimmed_share": round(sum(not x["verified"] for x in bigger) / len(bigger), 3)},
            "paper_list_columns": ["item", "exposure (N, S, L or blank)", "evidence seen (tick)", "action", "reason", "initials and time"],
            "stop_rule": "ten, then stop; the rest wait for tomorrow; anything marked N is read first and read alone"}


# ---------------------------------------------------------------------------
# Injections
# ---------------------------------------------------------------------------
def inject_queue_sorted_by_age() -> dict:
    a, b = replay_summary(order="exposure"), replay_summary(order="age")
    pos_e = [x["position"] for x in replay(order="exposure")["decisions"] if x["tier"] <= 1]
    pos_a = [x["position"] for x in replay(order="age")["decisions"] if x["tier"] <= 1]
    med = lambda v: sorted(v)[len(v) // 2]
    return {"exposure_order": {"tier01_wrong_accepted": a["tier01_wrong_accepted"], "tier01_median_position": med(pos_e), "never_list_wrong_accepted": a["never_list_wrong_accepted"],
                               "tier01_max_wait_days": a["tier01_max_wait_days"], "wrong_accepted": a["wrong_accepted"]},
            "age_order": {"tier01_wrong_accepted": b["tier01_wrong_accepted"], "tier01_median_position": med(pos_a), "never_list_wrong_accepted": b["never_list_wrong_accepted"],
                          "tier01_max_wait_days": b["tier01_max_wait_days"], "wrong_accepted": b["wrong_accepted"]},
            "tier01_wrong_accepted_more": b["tier01_wrong_accepted"] > a["tier01_wrong_accepted"]}


def inject_record_without_evidence() -> dict:
    with_ev = monitor()
    without = monitor(record_evidence=False)
    return {"f2_fires_with_evidence": first_fire(with_ev)["F2"], "f2_fires_without_evidence": first_fire(without)["F2"],
            "unopened_share_week12_with": with_ev[-1]["unopened_share"], "unopened_share_week12_without": without[-1]["unopened_share"],
            "audit": record_audit(), "wrong_accepted_changes": replay_summary()["wrong_accepted"] != replay_summary(record_evidence=False)["wrong_accepted"]}


SURGE = {QUARTER_END_WEEK: 1.30}     # the close adds 30% to the week's arrivals (a stated input of this injection)


def inject_limit_raised_at_quarter_end() -> dict:
    arms = {"limit_60": replay(surge=SURGE), "limit_90": replay(limit_for_week={QUARTER_END_WEEK: RAISED_LIMIT}, surge=SURGE)}
    out = {"week": QUARTER_END_WEEK, "starts": str(shadow.week_start(QUARTER_END_WEEK)), "raised_limit": RAISED_LIMIT, "surge": SURGE[QUARTER_END_WEEK]}
    for name, rp in arms.items():
        ds = [x for x in rp["decisions"] if x["week"] == QUARTER_END_WEEK]
        wr = [x for x in ds if x["wrong"]]
        wa = [x for x in wr if x["action"] == "accept"]
        out[name] = {"week_arrivals": sum(d["arrivals"] for d in rp["days"] if d["week"] == QUARTER_END_WEEK), "week_decisions": len(ds), "max_position": max(x["position"] for x in ds),
                     "week_wrong_accepted": len(wa), "week_wrong_accept_rate": round(len(wa) / len(wr), 3),
                     "carried_end_of_week": [d["carried"] for d in rp["days"] if d["week"] == QUARTER_END_WEEK][-1],
                     "carried_end_of_run": rp["end_backlog"]}
    out["more_wrong_accepted_at_90"] = out["limit_90"]["week_wrong_accepted"] > out["limit_60"]["week_wrong_accepted"]
    return out


def injections() -> dict:
    return {"queue-sorted-by-age": inject_queue_sorted_by_age(), "record-without-evidence": inject_record_without_evidence(),
            "limit-raised-at-quarter-end": inject_limit_raised_at_quarter_end()}


# ---------------------------------------------------------------------------
# Hooks to Chapter 29 and the report
# ---------------------------------------------------------------------------
def chapter29_test() -> dict:
    pc = position_curve()
    return {"assumed_within": ASSUMED_WITHIN, "assumed_over": ASSUMED_OVER, "measured_within": pc["within_limit"]["wrong_accept_rate"],
            "measured_over": pc["over_limit"]["wrong_accept_rate"], "holds_within": pc["holds"]["within"], "holds_over": pc["holds"]["over"],
            "measured_at_last_ten": pc["last_ten"]["wrong_accept_rate"], "positions_61_to_120_wrong_share_of_accepted": pc["over_limit"]["wrong_share_of_accepted"],
            "positions_1_to_60_wrong_share_of_accepted": pc["within_limit"]["wrong_share_of_accepted"]}


def scoreboard() -> dict:
    return {"queue_limit": LIMIT, "gate_register_entries": 18, "production_gate": "hold under P-RED while INC-0003 is open (Thu 19 Oct 2028); conditions C1 to C3 carried (P2)",
            "unchanged": "approved descriptions 14 of 1,834; BI copilot no decision recorded"}


def log_csv() -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["date", "weekday", "week", "arrivals", "per_steward", "over_limit", "reviewed", "carried", "acceptance", "acceptance_first_ten", "acceptance_last_ten", "wrong_accepted"])
    for d in replay()["days"]:
        ds = d["decisions"]
        f = [x for x in ds if x["position"] <= 10]
        l = [x for x in ds if x["position"] >= LIMIT - 9]
        w.writerow([d["date"], d["date"].strftime("%a"), d["week"], d["arrivals"], d["per_steward_arrivals"], str(d["over_limit"]).lower(), d["reviewed"], d["carried"],
                    round(sum(x["action"] == "accept" for x in ds) / len(ds), 3), round(sum(x["action"] == "accept" for x in f) / len(f), 3),
                    round(sum(x["action"] == "accept" for x in l) / len(l), 3) if l else "",
                    sum(x["wrong"] and x["action"] == "accept" for x in ds)])
    return buf.getvalue()


def report_markdown() -> str:
    pc, rs, mo = position_curve(), replay_summary(), monitor()
    L = ["# Queue report: harvester proposals through a steward queue, 17 July to 6 October 2028 (replay)", "",
         "Worked scenario (halden-kit, seed 20261058). No model called. Inputs are stated in `haldenkit/review_queue.py`.", "",
         "## Acceptance by position (200 steward-days of 120 items)", "", "| Positions | Acceptance | Wrong-accept rate | Verified share | Median seconds |", "|---|---|---|---|---|"]
    for b in pc["by_ten"]:
        L.append(f"| {b['positions']} | {b['acceptance']} | {b['wrong_accept_rate']} | {b['verified_share']} | {b['median_seconds']} |")
    L += ["", f"First ten {pc['first_ten']['acceptance']}, last ten {pc['last_ten']['acceptance']}. Positions 1 to 60 wrong-accept {pc['within_limit']['wrong_accept_rate']}; 61 to 120 {pc['over_limit']['wrong_accept_rate']}.", "",
          "## Replay at 60 a steward a day", "", "| Week | Decisions | First ten | Last ten | Gap (4 wk) | Unopened share | Audit wrong (of 60) | F1 | F2 | F3 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for x in mo:
        L.append(f"| {x['week']} | {x['decisions']} | {x['acceptance_first_ten']} | {x['acceptance_last_ten']} | {x['gap_trailing4']} | {x['unopened_share']} | {x['audit_wrong']} | "
                 f"{'fires' if x['F1'] else 'quiet'} | {'fires' if x['F2'] else 'quiet'} | {'fires' if x['F3'] else 'quiet'} |")
    L += ["", f"Decided {rs['decided']} of {rs['proposals']}; wrong accepted {rs['wrong_accepted']}; carried at end {rs['carried_at_end']}."]
    return "\n".join(L) + "\n"


def run_chapter() -> dict:
    return {"seed": SEED, "position_curve": position_curve(), "chapter29_test": chapter29_test(), "priority": priority_example(), "replay": replay_summary(),
            "days": day_table(), "carried_example": carried_example(), "monitor": monitor(), "first_fire": first_fire(monitor()), "records": record_examples(), "record_audit": record_audit(),
            "conditions": CONDITIONS, "copperfield": copperfield(), "scoreboard": scoreboard()}

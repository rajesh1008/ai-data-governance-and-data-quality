"""Chapter 27: confidence, calibration and fail-closed action.

A score is a claim about accuracy until it has been measured against what stewards and traces decided. This module measures it.

* ``reliability``, ``expected_calibration_error``  reliability bins and expected calibration error (ECE); kept from the first
                              version of the module, now used by everything below
* ``items``                   1,200 scored proposals of the Build-environment edge proposer (a seeded stand-in, never a language
                              model) in three classes: dynamic SQL in stored procedures (480: 300 configuration-table cases
                              and 180 parameter cases, 40 and 24 procedures at 7.5 instances each), static SQL the parser could
                              not finish (420) and BI model definitions (300); each with the steward's decision on evidence
* ``overstatement``           mean score against observed precision above a score, with the Wilson interval
* ``min_items``              the smallest class that can hold a band: one stray error must not remove it
* ``breakeven_precision``     the precision at which a batch confirmation costs the same as individual review, from stated costs
* ``bands``                   the three routing bands per class, cut-offs derived from the measured curve (never chosen by feel)
* ``risk_coverage``           selective abstention: risk against coverage
* ``route_item``              the fail-closed rule: a missing, stale, out-of-range or unmeasured-class score goes to the slower route
* ``drift_check``             the trigger for re-measuring; drift is not monitored here beyond it
* ``copperfield``             a few dozen items cannot support a cut-off
* ``inject_*``                three failure injections (trust-the-score, one-curve-for-all-classes, fail-open-on-missing)

Halden and Copperfield are Worked scenarios. The outcomes are generated from stated class curves (``GENERATING``), so the kit's
exactness shows that the method is implemented, not that real proposers behave this way. No inferred edge is ever counted in
coverage or published by a band: a band only chooses how a proposal is put to a person.
"""
from __future__ import annotations

import datetime as dt
import functools
import math
import random
from collections import OrderedDict
from dataclasses import dataclass

SEED = 20261055
CLASSES = OrderedDict([("DSQL", "dynamic SQL in stored procedures"), ("STAT", "static SQL the parser could not finish"),
                       ("BI", "BI model definitions")])
SIZES = {"DSQL": 480, "STAT": 420, "BI": 300}
SUBCLASS_SIZES = {"CONFIG": 300, "PARAM": 180}          # 40 and 24 procedures (Chapter 13) at 7.5 instances each
ORIGINAL_FAST_FLOOR = 0.85                              # the first Build-pack design: pre-ticked at or above this score, every class
MEASURED_ON = dt.date(2028, 5, 16)                      # Tue: the calibration set is scored
WITHDRAWN_ON = dt.date(2028, 5, 18)                     # Thu: the fast band is withdrawn for the dynamic SQL class
MAX_AGE_DAYS = 31                                       # a curve older than this is stale (monthly report, Chapter 14, LIN-014)
Z = 1.96

# Stated costs, minutes of a person's time (assumptions; the confirm, reject and park minutes are Chapter 25's)
CONFIRM_MIN, REJECT_MIN, PARK_MIN = 5.0, 3.0, 1.0
BATCH_MIN = 0.5            # one proposal confirmed inside a batch with its evidence attached
WRONG_IN_BATCH_MIN = 30.0  # found by the next capture (15), retracted and re-verified (10), consumers told (5)
MISSED_TRUE_MIN = 8.0      # a true edge nobody was shown must be found later by an owner's trace request

# How the fixtures were generated: score distribution (Beta shape on 0.30 to 0.99) and the probability the steward confirms.
GENERATING = {
    "DSQL": {"beta": (3.2, 1.3), "below_085": "score - 0.03", "at_or_above_085": "CONFIG 0.46, PARAM 0.80"},
    "STAT": {"beta": (2.6, 1.6), "rule": "score + 0.01"},
    "BI": {"beta": (3.0, 1.2), "rule": "score + 0.03"},
}


# ---------------------------------------------------------------------------
# Reliability bins and ECE (kept from the first version)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Bin:
    lo: float
    hi: float
    n: int
    mean_confidence: float
    observed_rate: float


def reliability(scores: list[float], outcomes: list[int], bins: int = 10) -> list[Bin]:
    if len(scores) != len(outcomes):
        raise ValueError("scores and outcomes differ in length")
    out = []
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, s in enumerate(scores) if (lo <= s < hi) or (b == bins - 1 and s == 1.0)]
        if idx:
            out.append(Bin(lo, hi, len(idx), sum(scores[i] for i in idx) / len(idx),
                           sum(outcomes[i] for i in idx) / len(idx)))
    return out


def expected_calibration_error(scores: list[float], outcomes: list[int], bins: int = 10) -> float:
    n = len(scores)
    return sum(b.n / n * abs(b.mean_confidence - b.observed_rate) for b in reliability(scores, outcomes, bins))


def route(score: float, *, auto: float, review: float, fail_closed: bool = False) -> str:
    """Three routing bands. A fail-closed item never auto-actions, whatever its score."""
    if fail_closed:
        return "steward_review" if score >= review else "escalate"
    if score >= auto:
        return "auto_action"
    if score >= review:
        return "steward_review"
    return "escalate"


def wilson(k: int, n: int, z: float = Z) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (max(0.0, round((c - h) / d, 3)), min(1.0, round((c + h) / d, 3)))


# ---------------------------------------------------------------------------
# The fixtures
# ---------------------------------------------------------------------------
def _score(r: random.Random, beta: tuple[float, float]) -> float:
    return round(0.30 + 0.69 * r.betavariate(*beta), 2)


def _p_true(cls: str, sub: str | None, s: float) -> float:
    if cls == "STAT":
        return min(0.99, s + 0.01)
    if cls == "BI":
        return min(0.995, s + 0.03)
    if s < ORIGINAL_FAST_FLOOR:
        return max(0.02, s - 0.03)
    return 0.46 if sub == "CONFIG" else 0.80


@functools.lru_cache(maxsize=1)
def _items() -> tuple:
    out = []
    for k, cls in enumerate(CLASSES):
        r = random.Random(SEED + k)
        subs = (["CONFIG"] * SUBCLASS_SIZES["CONFIG"] + ["PARAM"] * SUBCLASS_SIZES["PARAM"]) if cls == "DSQL" else [None] * SIZES[cls]
        r.shuffle(subs)
        for j, sub in enumerate(subs):
            s = _score(r, GENERATING[cls]["beta"])
            ok = int(r.random() < _p_true(cls, sub, s))
            out.append({"id": f"{cls}-{j + 1:03d}", "cls": cls, "sub": sub, "score": s, "outcome": ok, "status": "inferred"})
    return tuple(out)


def items(cls: str | None = None) -> list[dict]:
    return [dict(i) for i in _items() if cls is None or i["cls"] == cls]


def curve(cls: str | None = None, bins: int = 10) -> list[dict]:
    its = items(cls)
    return [{"lo": round(b.lo, 2), "hi": round(b.hi, 2), "n": b.n, "mean_score": round(b.mean_confidence, 3),
             "observed": round(b.observed_rate, 3)}
            for b in reliability([i["score"] for i in its], [i["outcome"] for i in its], bins)]


def ece(cls: str | None = None) -> float:
    its = items(cls)
    return round(expected_calibration_error([i["score"] for i in its], [i["outcome"] for i in its]), 4)


def overstatement(cls: str | None = None, at: float = ORIGINAL_FAST_FLOOR) -> dict:
    """Items scoring at or above ``at``: the mean score against the share the steward confirmed, with the Wilson interval.
    A score is overstated when its mean lies above the interval."""
    its = [i for i in items(cls) if i["score"] >= at]
    n = len(its)
    k = sum(i["outcome"] for i in its)
    lo, hi = wilson(k, n)
    mean = round(sum(i["score"] for i in its) / n, 3) if n else None
    return {"at": at, "n": n, "confirmed": k, "mean_score": mean, "observed": round(k / n, 3) if n else None,
            "wilson_95": (lo, hi), "overstated": bool(n and mean > hi)}


def subclass_overstatement(at: float = ORIGINAL_FAST_FLOOR) -> dict:
    out = {}
    for sub in SUBCLASS_SIZES:
        its = [i for i in items("DSQL") if i["sub"] == sub]
        hi_ = [i for i in its if i["score"] >= at]
        k = sum(i["outcome"] for i in hi_)
        out[sub] = {"items": len(its), "procedures": 40 if sub == "CONFIG" else 24, "n_at_or_above": len(hi_), "confirmed": k,
                    "observed": round(k / len(hi_), 3), "wilson_95": wilson(k, len(hi_)),
                    "mean_score": round(sum(i["score"] for i in hi_) / len(hi_), 3)}
    return out


# ---------------------------------------------------------------------------
# Costs and the bands
# ---------------------------------------------------------------------------
def breakeven_precision(wrong_min: float | None = None) -> float:
    """The precision above which confirming a proposal inside a batch costs less than reviewing it alone.
    Batch: BATCH_MIN when right, WRONG_IN_BATCH_MIN when wrong. Review alone: CONFIRM_MIN when right, REJECT_MIN when wrong.
    p * (CONFIRM - BATCH) > (1 - p) * (WRONG_IN_BATCH - REJECT)."""
    gain, loss = CONFIRM_MIN - BATCH_MIN, (WRONG_IN_BATCH_MIN if wrong_min is None else wrong_min) - REJECT_MIN
    return round(loss / (loss + gain), 4)


def review_precision() -> float:
    """The precision above which showing a proposal to a steward costs less than not showing it.
    Shown: CONFIRM when right, REJECT when wrong. Not shown: a true edge costs MISSED_TRUE_MIN later, a false one costs nothing."""
    return round(REJECT_MIN / (MISSED_TRUE_MIN - CONFIRM_MIN + REJECT_MIN), 4)


def min_items_perfect(wrong_min: float | None = None) -> int:
    """Fewest items at which even a perfect record clears the break-even with its Wilson lower bound: n / (n + z^2) >= p."""
    p = breakeven_precision(wrong_min)
    return math.ceil(Z * Z * p / (1 - p))


def min_items(wrong_min: float | None = None) -> int:
    """Fewest items at which a class with one stray error still clears the break-even: the one-miss rule. A band that disappears
    when one proposal in a class is wrong would be set by luck."""
    p = breakeven_precision(wrong_min)
    n = min_items_perfect(wrong_min)
    while wilson(n - 1, n)[0] < p:
        n += 1
    return n


def _fast_floor(its: list[dict], p: float, n_min: int) -> dict | None:
    for g in [round(0.30 + 0.01 * i, 2) for i in range(70)]:
        sel = [i for i in its if i["score"] >= g]
        k = sum(i["outcome"] for i in sel)
        if len(sel) >= n_min and wilson(k, len(sel))[0] >= p:
            return {"floor": g, "n": len(sel), "confirmed": k, "observed": round(k / len(sel), 3), "wilson_95": wilson(k, len(sel))}
    return None


def _review_floor(its: list[dict], p: float) -> float:
    """Walk the 0.1-wide bins from the top; the floor is the lower edge of the last bin whose observed rate is still at p or above."""
    floor = 1.0
    for lo in [0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3]:
        sel = [i for i in its if lo <= i["score"] < lo + 0.1 or (lo == 0.9 and i["score"] >= 0.9)]
        if not sel or sum(i["outcome"] for i in sel) / len(sel) < p:
            break
        floor = lo
    return round(floor, 2)


def bands(cls: str | None = None, wrong_min: float | None = None) -> dict:
    """Three routing bands. fast: pre-ticked for a batch confirmation with the evidence already attached; review: the steward
    decides each proposal alone and asks for the trace; abstain: the proposal is not shown and the file stays unresolved."""
    p_fast, p_rev, n_min = breakeven_precision(wrong_min), review_precision(), min_items(wrong_min)
    its = items(cls)
    f = _fast_floor(its, p_fast, n_min)
    rf = _review_floor(its, p_rev)
    n = len(its)
    n_fast = sum(1 for i in its if f and i["score"] >= f["floor"])
    n_rev = sum(1 for i in its if i["score"] >= rf) - n_fast
    return {"class": cls or "all", "items": n, "p_fast": p_fast, "p_review": p_rev, "n_min": n_min,
            "fast": f, "review_floor": rf, "in_fast": n_fast, "in_review": n_rev, "abstain": n - n_fast - n_rev,
            "wrong_in_fast": sum(1 for i in its if f and i["score"] >= f["floor"] and not i["outcome"])}


def all_bands(wrong_min: float | None = None) -> OrderedDict:
    return OrderedDict((c, bands(c, wrong_min)) for c in CLASSES)


def sensitivity(wrong_mins: tuple = (15.0, 30.0, 60.0, 120.0)) -> list[dict]:
    """How the floors move when the cost of a wrong proposal in a batch is changed. Nothing else is changed."""
    out = []
    for w in wrong_mins:
        b = all_bands(w)
        out.append({"wrong_in_batch_min": w, "break_even": breakeven_precision(w), "n_min": min_items(w),
                    "floors": {c: (b[c]["fast"]["floor"] if b[c]["fast"] else None) for c in CLASSES},
                    "in_fast": sum(x["in_fast"] for x in b.values()), "wrong_in_fast": sum(x["wrong_in_fast"] for x in b.values())})
    return out


def band_totals() -> dict:
    tb = all_bands()
    n = sum(b["items"] for b in tb.values())
    out = {k: sum(b[f"in_{k}"] if k != "abstain" else b["abstain"] for b in tb.values()) for k in ("fast", "review", "abstain")}
    return out | {"items": n, "pct": {k: round(100 * v / n, 1) for k, v in out.items()},
                  "wrong_in_fast": sum(b["wrong_in_fast"] for b in tb.values())}


def best_lower_bound(cls: str) -> dict:
    """The most any floor could offer: the highest Wilson lower bound over every floor that leaves at least min_items() proposals."""
    its = items(cls)
    best = None
    for g in [round(0.30 + 0.01 * i, 2) for i in range(70)]:
        sel = [i for i in its if i["score"] >= g]
        if len(sel) < min_items():
            continue
        lo = wilson(sum(i["outcome"] for i in sel), len(sel))[0]
        if best is None or lo > best["wilson_low"]:
            best = {"floor": g, "n": len(sel), "wilson_low": lo}
    return best


def design_minutes() -> dict:
    """Steward and owner minutes for the 1,200 proposals under three designs. Right = the steward would confirm, wrong = reject.
    review_all: every proposal alone (5 right, 3 wrong). first_design: at or above 0.85 in a batch (0.5 right, 30 wrong), the rest alone.
    calibrated: the bands of ``bands`` (abstained proposals cost the 8 minutes a missed true edge costs later, and nothing if false)."""
    its = items()
    tb = all_bands()

    def alone(i):
        return CONFIRM_MIN if i["outcome"] else REJECT_MIN

    def batch(i):
        return BATCH_MIN if i["outcome"] else WRONG_IN_BATCH_MIN
    review_all = sum(alone(i) for i in its)
    first = sum(batch(i) if i["score"] >= ORIGINAL_FAST_FLOOR else alone(i) for i in its)
    calibrated = 0.0
    for i in its:
        b = band_of(i["score"], i["cls"], tb)
        calibrated += batch(i) if b == "fast" else alone(i) if b == "review" else (MISSED_TRUE_MIN if i["outcome"] else 0.0)
    return {"review_all": round(review_all, 1), "first_design": round(first, 1), "calibrated": round(calibrated, 1),
            "calibrated_saves_vs_review_all": round(review_all - calibrated, 1), "first_design_costs_vs_review_all": round(first - review_all, 1)}


def band_of(score: float, cls: str, table: dict | None = None) -> str:
    b = (table or all_bands())[cls]
    if b["fast"] and score >= b["fast"]["floor"]:
        return "fast"
    return "review" if score >= b["review_floor"] else "abstain"


# ---------------------------------------------------------------------------
# Selective abstention: risk against coverage
# ---------------------------------------------------------------------------
def risk_coverage(cls: str | None = None, points: tuple = (1.0, 0.8, 0.6, 0.4, 0.2)) -> list[dict]:
    its = sorted(items(cls), key=lambda i: (-i["score"], i["id"]))
    n = len(its)
    out = []
    for c in points:
        m = max(1, round(c * n))
        sel = its[:m]
        wrong = sum(1 - i["outcome"] for i in sel)
        out.append({"coverage": c, "answered": m, "wrong": wrong, "risk": round(wrong / m, 3), "min_score": sel[-1]["score"]})
    return out


def coverage_at(threshold: float, cls: str | None = None) -> float:
    its = items(cls)
    return round(sum(1 for i in its if i["score"] >= threshold) / len(its), 3)


def abstain_by_class() -> dict:
    """The score does not rank the configuration-table cases: their evidence is not in the file. Declining them by class."""
    its = items("DSQL")
    keep = [i for i in its if i["sub"] == "PARAM"]
    base = round(sum(1 - i["outcome"] for i in its) / len(its), 3)
    after = round(sum(1 - i["outcome"] for i in keep) / len(keep), 3)
    top = [i for i in its if i["score"] >= ORIGINAL_FAST_FLOOR]
    top_keep = [i for i in top if i["sub"] == "PARAM"]
    return {"items": len(its), "declined": len(its) - len(keep), "answered": len(keep), "risk_before": base, "risk_after": after,
            "share_of_all_proposals_declined": round((len(its) - len(keep)) / len(items()), 3),
            "top_band_risk_before": round(sum(1 - i["outcome"] for i in top) / len(top), 3),
            "top_band_risk_after": round(sum(1 - i["outcome"] for i in top_keep) / len(top_keep), 3)}


# ---------------------------------------------------------------------------
# The fail-closed rule
# ---------------------------------------------------------------------------
ROUTES_BY_SPEED = ("abstain", "review", "fast")      # slowest first


def route_item(score, cls: str, *, age_days: int = 0, table: dict | None = None) -> tuple[str, str]:
    """The route and the reason. A score that is missing, not a number from 0 to 1, from a curve older than MAX_AGE_DAYS or from a
    class with no measured curve is treated as unreadable: the item goes to steward review, never to the fast band. A readable
    score is routed by its band, and a class with no fast floor has no fast band."""
    table = table or all_bands()
    if score is None or (isinstance(score, float) and math.isnan(score)):
        return "review", "missing"
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0.0 <= score <= 1.0:
        return "review", "out of range"
    if cls not in table:
        return "review", "unmeasured class"
    if age_days > MAX_AGE_DAYS:
        return "review", "stale calibration"
    return band_of(float(score), cls, table), "ok"


def defect_feed() -> list[dict]:
    """120 scores that arrive unreadable: 30 missing, 20 out of range, 30 against a stale curve, 40 from a class never measured.
    Each row is a real item with its outcome, so what a fail-open reading would have done can be counted."""
    r = random.Random(SEED + 9)
    pool = [i for i in items() if i["score"] >= 0.9]          # the items a careless reading would most want to hurry
    r.shuffle(pool)
    rows = []
    kinds = [("missing", 30), ("out of range", 20), ("stale calibration", 30), ("unmeasured class", 40)]
    k = 0
    for kind, n in kinds:
        for _ in range(n):
            it = dict(pool[k]); k += 1
            it["defect"] = kind
            if kind == "missing":
                it["given"] = None
            elif kind == "out of range":
                it["given"] = r.choice([1.2, 87, -0.1, 95, 1.01])
            else:
                it["given"] = it["score"]
            it["age_days"] = 40 if kind == "stale calibration" else 0
            it["given_cls"] = "ETLB" if kind == "unmeasured class" else it["cls"]
            rows.append(it)
    return rows


def fail_closed_summary() -> dict:
    table = all_bands()
    by = {}
    for it in defect_feed():
        route, why = route_item(it["given"], it["given_cls"], age_days=it["age_days"], table=table)
        d = by.setdefault(it["defect"], {"n": 0, "review": 0, "fast": 0, "abstain": 0, "reason_matches": 0})
        d["n"] += 1; d[route] += 1; d["reason_matches"] += int(why == it["defect"])
    return {"rows": sum(v["n"] for v in by.values()), "by_defect": by,
            "any_fast": any(v["fast"] for v in by.values())}


# ---------------------------------------------------------------------------
# Drift: recalibration on a schedule, and the trigger for re-measuring sooner
# ---------------------------------------------------------------------------
def month_two(shift: float = 0.18, n: int = 150) -> list[dict]:
    """A second month of BI-definition proposals after the BI tool's update changed how a definition text is written: the scores keep
    their distribution; the share the steward confirms falls by ``shift`` at every score."""
    r = random.Random(SEED + 11)
    out = []
    for j in range(n):
        s = _score(r, GENERATING["BI"]["beta"])
        out.append({"id": f"BI2-{j + 1:03d}", "cls": "BI", "score": s, "outcome": int(r.random() < max(0.02, _p_true("BI", None, s) - shift))})
    return out


def drift_check(cls: str, window: list[dict], table: dict | None = None) -> dict:
    """Fire when the fast band's observed precision in the window lies clearly below the break-even: its Wilson upper bound is under it."""
    b = (table or all_bands())[cls]
    if not b["fast"]:
        return {"class": cls, "fires": False, "reason": "no fast band to check"}
    sel = [i for i in window if i["score"] >= b["fast"]["floor"]]
    k = sum(i["outcome"] for i in sel)
    lo, hi = wilson(k, len(sel))
    fires = len(sel) > 0 and hi < b["p_fast"]
    return {"class": cls, "fast_floor": b["fast"]["floor"], "n_in_fast": len(sel), "confirmed": k,
            "observed": round(k / len(sel), 3) if sel else None, "wilson_95": (lo, hi), "break_even": b["p_fast"], "fires": fires,
            "action": "fast band suspended for the class, items route to review, re-measure" if fires else "none"}


# ---------------------------------------------------------------------------
# The score-emitting steps and who has enough outcomes
# ---------------------------------------------------------------------------
def score_emitters() -> list[dict]:
    n_min = min_items()
    rows = [
        {"step": "edge proposer", "arc": "harvester", "scores_emitted": True, "outcomes_recorded": len(items()), "classes": 3,
         "smallest_class": min(SIZES.values())},
        {"step": "drafter's sense choice (HV20)", "arc": "harvester", "scores_emitted": True, "outcomes_recorded": 25, "classes": 1,
         "smallest_class": 25},
        {"step": "quality agents' triage hint", "arc": "quality agents", "scores_emitted": True, "outcomes_recorded": 0, "classes": 1,
         "smallest_class": 0},
        {"step": "data assistant's answer choice", "arc": "data assistant", "scores_emitted": False, "outcomes_recorded": 0, "classes": 0,
         "smallest_class": 0},
    ]
    for r in rows:
        r["bands_may_be_set"] = r["scores_emitted"] and r["smallest_class"] >= n_min
        r["route_today"] = "bands from the measured curve" if r["bands_may_be_set"] else "steward review for every item (or no score exists)"
    return rows


# ---------------------------------------------------------------------------
# Copperfield: a few dozen items
# ---------------------------------------------------------------------------
CF_ITEMS = 31      # Worked scenario: proposals Marta Kowalczyk was shown for her workbook's formula cells over two months


@functools.lru_cache(maxsize=1)
def _cf_items() -> tuple:
    """Her decisions on evidence, generated from a calibrated proposer (the share confirmed equals the score); seed + 7."""
    r = random.Random(SEED + 7)
    out = []
    for j in range(CF_ITEMS):
        s = _score(r, GENERATING["BI"]["beta"])
        out.append({"id": f"CF-{j + 1:02d}", "cls": "CF", "score": s, "outcome": int(r.random() < s)})
    return tuple(out)


def copperfield() -> dict:
    its = [dict(i) for i in _cf_items()]
    n = len(its)
    k = sum(i["outcome"] for i in its)
    lo, hi = wilson(k, n)
    p = breakeven_precision()
    perfect = wilson(n, n)[0]
    f = _fast_floor(its, p, min_items())
    top = [i for i in its if i["score"] >= 0.8]
    kt = sum(i["outcome"] for i in top)
    return {"items": n, "confirmed": k, "observed": round(k / n, 3), "wilson_95": (lo, hi), "break_even": p, "n_min": min_items(), "n_min_perfect": min_items_perfect(),
            "items_at_or_above_0_80": len(top), "confirmed_at_or_above_0_80": kt, "wilson_95_at_or_above_0_80": wilson(kt, len(top)),
            "lower_bound_if_all_right": perfect, "cut_off_found": f, "cut_off_possible": f is not None,
            "perfect_record_clears_break_even": perfect >= p, "routes": {"review": n}, "review_minutes": round(n * CONFIRM_MIN, 1),
            "bands": "none: every item goes to Marta Kowalczyk"}


# ---------------------------------------------------------------------------
# Injections
# ---------------------------------------------------------------------------
def inject_trust_the_score() -> dict:
    """The Build pack's first setting: pre-ticked at or above 0.85 in every class."""
    out = {}
    tb = all_bands()
    for c in CLASSES:
        its = items(c)
        sel = [i for i in its if i["score"] >= ORIGINAL_FAST_FLOOR]
        cal = [i for i in its if tb[c]["fast"] and i["score"] >= tb[c]["fast"]["floor"]]
        out[c] = {"pre_ticked": len(sel), "wrong": sum(1 - i["outcome"] for i in sel),
                  "calibrated_pre_ticked": len(cal), "calibrated_wrong": sum(1 - i["outcome"] for i in cal)}
    out["total"] = {k: sum(out[c][k] for c in CLASSES) for k in out["DSQL"]}
    out["minutes_to_retract_wrong"] = round(out["total"]["wrong"] * WRONG_IN_BATCH_MIN, 1)
    return out


def inject_one_curve_for_all() -> dict:
    """One pooled curve, one floor."""
    its = items()
    p, n_min = breakeven_precision(), min_items()
    pooled = _fast_floor(its, p, n_min)
    ov = overstatement(None)
    if pooled is None:
        eligible = {c: tb["in_fast"] for c, tb in all_bands().items()}
        return {"pooled_floor": None, "pooled_overstatement_at_085": ov,
                "outcome": "the pooled curve clears no floor, so every class loses its fast band",
                "fast_items_lost": sum(eligible.values()), "minutes_lost": round(sum(eligible.values()) * (CONFIRM_MIN - BATCH_MIN), 1),
                "classes_that_lose_a_deserved_band": [c for c, v in all_bands().items() if v["fast"]]}
    sel = [i for i in its if i["score"] >= pooled["floor"]]
    d = [i for i in sel if i["cls"] == "DSQL"]
    return {"pooled_floor": pooled, "pooled_overstatement_at_085": ov, "dsql_items_in_fast": len(d),
            "dsql_wrong_in_fast": sum(1 - i["outcome"] for i in d)}


def inject_fail_open_on_missing() -> dict:
    """A reader that treats a missing score as 1.0, clips an out-of-range score to 1.0, ignores a stale curve and borrows the pooled
    curve for a class it has never measured."""
    rows = defect_feed()
    fast = [i for i in rows if True]      # every defect row goes to the fast band under the injection
    return {"rows": len(rows), "reach_fast": len(fast), "wrong": sum(1 - i["outcome"] for i in fast),
            "minutes_to_retract": round(sum(1 - i["outcome"] for i in fast) * WRONG_IN_BATCH_MIN, 1),
            "by_defect": {k: {"n": sum(1 for i in rows if i["defect"] == k),
                              "wrong": sum(1 - i["outcome"] for i in rows if i["defect"] == k)}
                          for k in ("missing", "out of range", "stale calibration", "unmeasured class")}}


def injections() -> dict:
    return {"trust-the-score": inject_trust_the_score(), "one-curve-for-all-classes": inject_one_curve_for_all(),
            "fail-open-on-missing": inject_fail_open_on_missing()}


# ---------------------------------------------------------------------------
# Scoreboard, files, chapter run
# ---------------------------------------------------------------------------
def scoreboard() -> dict:
    tb = all_bands()
    before = sum(1 for i in items() if i["score"] >= ORIGINAL_FAST_FLOOR)
    after = sum(b["in_fast"] for b in tb.values())
    return {"inferred_edges_eligible_for_the_fast_band": {"first_design": before, "after_calibration": after,
                                                          "withdrawn_class": "DSQL", "withdrawn_on": WITHDRAWN_ON.isoformat()},
            "classes_with_a_measured_curve": 3, "score_emitting_steps_with_bands": sum(1 for r in score_emitters() if r["bands_may_be_set"]),
            "score_emitting_steps": 4, "edges_published_by_a_band": 0, "inferred_edges_counted": 0,
            "fail_closed_defect_rows_reaching_fast": sum(v["fast"] for v in fail_closed_summary()["by_defect"].values()),
            "calibration_measured_on": MEASURED_ON.isoformat()}


def routing_csv() -> str:
    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["class", "items", "break_even_fast", "fast_floor", "fast_n", "fast_wilson_low", "review_floor", "in_fast", "in_review", "abstain", "wrong_in_fast"])
    for c, b in all_bands().items():
        f = b["fast"]
        w.writerow([c, b["items"], b["p_fast"], f["floor"] if f else "none", f["n"] if f else 0, f["wilson_95"][0] if f else "", b["review_floor"],
                    b["in_fast"], b["in_review"], b["abstain"], b["wrong_in_fast"]])
    return buf.getvalue()


def report_markdown() -> str:
    L = ["# Calibration report: edge proposer (Build environment)", "",
         f"Scored {MEASURED_ON.isoformat()} against the steward's decision on evidence (code or trace). Worked scenario, seed {SEED}. "
         f"Break-even precision for a batch confirmation {breakeven_precision()}; for showing an item at all {review_precision()}; "
         f"smallest class that can hold a band {min_items()} items.", "",
         "| Class | Items | ECE | Mean score at or above 0.85 | Observed | Wilson 95% | Overstated |", "|---|---|---|---|---|---|---|"]
    for c in CLASSES:
        o = overstatement(c)
        L.append(f"| {c} | {len(items(c))} | {ece(c)} | {o['mean_score']} | {o['observed']} | {o['wilson_95'][0]} to {o['wilson_95'][1]} | {'yes' if o['overstated'] else 'no'} |")
    L += ["", "| Class | Fast floor | Review floor | In fast | In review | Abstain |", "|---|---|---|---|---|---|"]
    for c, b in all_bands().items():
        L.append(f"| {c} | {b['fast']['floor'] if b['fast'] else 'none'} | {b['review_floor']} | {b['in_fast']} | {b['in_review']} | {b['abstain']} |")
    L += ["", "No edge is published by a band and none is counted in coverage; a band only chooses how a proposal is put to a person."]
    return "\n".join(L) + "\n"


def run_chapter() -> dict:
    tb = all_bands()
    return {"seed": SEED, "items": len(items()), "classes": {c: len(items(c)) for c in CLASSES},
            "ece": {c: ece(c) for c in CLASSES} | {"all": ece(None)},
            "curve": {c: curve(c) for c in CLASSES},
            "overstatement_at_085": {c: overstatement(c) for c in CLASSES} | {"all": overstatement(None)},
            "dsql_subclasses": subclass_overstatement(),
            "costs": {"break_even_fast": breakeven_precision(), "break_even_review": review_precision(), "n_min": min_items()},
            "bands": {c: b for c, b in tb.items()},
            "band_totals": band_totals(),
            "best_lower_bound": {c: best_lower_bound(c) for c in CLASSES},
            "design_minutes": design_minutes(),
            "sensitivity": sensitivity(),
            "risk_coverage": {c: risk_coverage(c) for c in CLASSES},
            "abstain_by_class": abstain_by_class(),
            "fail_closed": fail_closed_summary(),
            "drift": drift_check("BI", month_two()),
            "score_emitters": score_emitters(),
            "copperfield": copperfield(), "scoreboard": scoreboard()}

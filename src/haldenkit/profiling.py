"""Chapter 20: profiling and anomaly detection, benchmarked with injected issues.

Chapter 19 wrote down how much error each decision can tolerate (HAL-DQS-001). It did not say whether a check finds
the error. This module is the lab Halden built to find out, on a clean synthetic replica of the supplier chaser's
purchase-order feed (shapes from the warehouse; no live rows):

* ``history_loads`` / ``trial_loads``  forty business days of history and 192 trial loads with weekday and
                    month-end seasonality and correlated columns (quantity, unit price, line value)
* ``INJECTORS``     one injector per issue type in the Chapter 19 taxonomy (table, row, value, multi; 12 types),
                    generalising the Chapter 1 injection; 96 loads carry one issue each, 96 stay clean
* four detector families, each run on every load:
    ``deterministic``  the owners' tolerances and the platform's load contract, written before the lab
    ``statistical``    metric monitors with a z-score limit of 3 against a naive or a seasonal baseline
    ``unsupervised``   an isolation forest (pure Python, fixed seed) on three engineered features
    ``suggested``      rules proposed by the kit's stand-in rule suggester from the history profile, accepted as
                       proposed or after the owners' review (never a language model)
* ``benchmark``     recall by issue type and by defect class, precision on records and on loads, false alarms on
                    clean loads, and the deterministic share of what the combined pipeline detects
* ``p22_p25_series``  the conversion-default dates of Chapter 19 as a weekly metric: what a learned baseline sees

Halden is a Worked scenario. Every number comes from code with a fixed seed. No language model is called.
"""
from __future__ import annotations

import datetime as dt
import functools
import math
import random
import re
from collections import Counter

from . import quality_contract as qc
from . import readiness as rd

SEED = 20261048
PROPOSED = dt.date(2027, 11, 9)          # Tue: Ravi proposes metric monitors across the warehouse
LAB_BUILT = dt.date(2027, 11, 12)        # Fri: replica, injectors and detectors ready
BENCH_RUN = dt.date(2027, 11, 15)        # Mon: first full benchmark run
REVIEW = dt.date(2027, 11, 17)           # Wed: results reviewed with the owners
STANDARD_SIGNED = dt.date(2027, 11, 19)  # Fri: HAL-MON-001 signed
SWITCHED_ON = dt.date(2027, 11, 22)      # Mon: monitors switched on as HAL-MON-001 says
HISTORY_END = dt.date(2027, 11, 5)       # Fri: last history load
HISTORY_DAYS = 40
TRIALS_PER_TYPE = 8
CLEAN_TRIALS = 96
STANDARD_ID = "HAL-MON-001"

SUPPLIERS = tuple(f"S{n:04d}" for n in range(1, 613))          # 612 suppliers with open lines (Chapter 19)
MERGED_AWAY = tuple(f"S9{n:03d}" for n in range(1, 41))        # supplier records merged away in the master
CATEGORIES = {   # category: (median unit price USD, ln-quantity mean, ln-quantity sd)
    "fasteners": (0.42, 7.6, 0.8), "castings": (38.0, 3.6, 0.7), "forgings": (55.0, 3.4, 0.7),
    "hydraulic seals": (3.10, 5.8, 0.8), "bar stock": (6.50, 5.2, 0.7), "maintenance spares": (120.0, 1.6, 0.8),
    "packaging": (1.20, 6.4, 0.7), "electrical": (14.0, 4.2, 0.8)}
LONG_LEAD = ("castings", "forgings")
COLUMNS = ("po_number", "po_line", "plant", "supplier_id", "ordered_qty", "unit_price", "line_value", "uom",
           "po_date", "confirmed_date", "contact_email")
EMAIL_RE = re.compile(r"^[a-z0-9._-]+@[a-z0-9-]+(\.[a-z0-9-]+)+$")
IMPRECISE_PLANT = "P07"     # its bar-stock lines arrive in feet after a unit change; the unit field still says EA
BAR_FEET = 12


@functools.lru_cache(maxsize=1)
def _supplier_category() -> dict:
    rnd = random.Random(SEED)
    cats = list(CATEGORIES)
    weights = (30, 8, 6, 12, 10, 14, 10, 10)
    return {s: rnd.choices(cats, weights)[0] for s in SUPPLIERS}


def _business_days_back(end: dt.date, n: int) -> list[dt.date]:
    out, d = [], end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= dt.timedelta(days=1)
    return out[::-1]


def _business_days_forward(start: dt.date, n: int) -> list[dt.date]:
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def _month_end(d: dt.date) -> bool:
    """Last two business days of the month: buyers place orders before the month closes."""
    nxt = [x for x in _business_days_forward(d + dt.timedelta(days=1), 2)]
    return any(x.month != d.month for x in nxt)


def day_type(d: dt.date) -> str:
    return "month-end" if _month_end(d) else "Monday" if d.weekday() == 0 else "other"


VOLUME = {"base": 170, "Monday": 1.25, "Friday": 0.85, "month-end": 1.7}


def _make_load(d: dt.date, rnd: random.Random, serial: int) -> dict:
    cats = _supplier_category()
    f = VOLUME["base"] * (VOLUME["Monday"] if d.weekday() == 0 else VOLUME["Friday"] if d.weekday() == 4 else 1.0)
    if _month_end(d):
        f *= VOLUME["month-end"]
    n = max(20, int(round(f * rnd.gauss(1.0, 0.06))))
    rows = []
    for i in range(n):
        s = rnd.choice(SUPPLIERS)
        c = cats[s]
        med, mu, sd = CATEGORIES[c]
        qty = max(1, int(round(math.exp(rnd.gauss(mu, sd)))))
        price = round(med * math.exp(rnd.gauss(0, 0.12)), 4)
        if rnd.random() < 0.004:
            lead = None
        elif c in LONG_LEAD and rnd.random() < 0.35:
            lead = rnd.randint(90, 330)
        else:
            lead = rnd.randint(7, 90)
        rows.append({"po_number": f"45{serial:03d}{i:04d}", "po_line": 10, "plant": rnd.choice(rd.PLANTS),
                     "supplier_id": s, "ordered_qty": qty, "unit_price": price, "line_value": round(qty * price, 2),
                     "uom": "EA", "po_date": d, "lead_days": lead,
                     "contact_email": f"orders@{s.lower()}.example.com", "_inj": False})
    return {"date": d, "day_type": day_type(d), "rows": rows, "columns": list(COLUMNS),
            "freshness_h": round(max(0.1, rnd.gauss(0.6, 0.2)), 2),
            "source_count": len(rows), "source_value": round(sum(r["line_value"] for r in rows), 2),
            "prior_partition_changed": False, "issue": None, "serial": serial}


@functools.lru_cache(maxsize=1)
def history_loads() -> tuple[dict, ...]:
    rnd = random.Random(SEED + 1)
    return tuple(_make_load(d, rnd, k) for k, d in enumerate(_business_days_back(HISTORY_END, HISTORY_DAYS)))


# ---------------------------------------------------------------------------
# Injectors: one per issue type in the Chapter 19 taxonomy
# ---------------------------------------------------------------------------
def _pick(rows, frac, rnd):
    k = max(1, int(round(len(rows) * frac)))
    return rnd.sample(range(len(rows)), k)


def inj_late_arrival(load, rnd):
    load["rows"], load["freshness_h"] = [], 26.0            # nine-plant pattern: the day's rows are not there at read time


def inj_schema_change(load, rnd):
    load["columns"] = [("email_address" if c == "contact_email" else c) for c in load["columns"]]
    for r in load["rows"]:
        r["email_address"] = r.pop("contact_email")


def inj_untraceable_change(load, rnd):
    load["prior_partition_changed"] = True                  # yesterday's partition rewritten in place; today's is clean


def inj_incomplete_rows(load, rnd):
    for i in _pick(load["rows"], 0.08, rnd):
        load["rows"][i]["lead_days"], load["rows"][i]["_inj"] = None, True


def inj_duplicate_rows(load, rnd):
    dup = [dict(load["rows"][i], _inj=True) for i in _pick(load["rows"], 0.03, rnd)]
    load["rows"].extend(dup)
    load["source_count"] += 0     # the source has each line once; the warehouse loaded some twice
    load["source_count_dup"] = len(dup)


def inj_temporal_inconsistency(load, rnd):
    for i in _pick(load["rows"], 0.05, rnd):
        load["rows"][i]["lead_days"], load["rows"][i]["_inj"] = -rnd.randint(1, 30), True


def inj_missing_values(load, rnd):
    for i in _pick(load["rows"], 0.06, rnd):
        load["rows"][i]["contact_email"], load["rows"][i]["_inj"] = "", True


def inj_incorrect_values(load, rnd):
    """A plausible wrong date: re-keyed by a few weeks, still inside the usual range. Nothing in the row shows it."""
    cand = [i for i, r in enumerate(load["rows"]) if r["lead_days"] is not None and 20 <= r["lead_days"] <= 75]
    for i in rnd.sample(cand, max(1, int(round(len(load["rows"]) * 0.05)))):
        r = load["rows"][i]
        r["lead_days"] = r["lead_days"] + rnd.choice((-1, 1)) * rnd.randint(7, 14)
        r["_inj"] = True


def inj_invalid_values(load, rnd):
    for i in _pick(load["rows"], 0.04, rnd):
        r = load["rows"][i]
        r["contact_email"], r["_inj"] = r["contact_email"].replace("@", " at "), True


def inj_imprecise_values(load, rnd):
    for r in load["rows"]:
        if r["plant"] == IMPRECISE_PLANT:
            r["ordered_qty"] *= BAR_FEET
            r["unit_price"] = round(r["unit_price"] / BAR_FEET, 4)
            r["_inj"] = True                                  # line value unchanged; unit field still EA


def inj_relational_failures(load, rnd):
    for i in _pick(load["rows"], 0.03, rnd):
        load["rows"][i]["supplier_id"], load["rows"][i]["_inj"] = rnd.choice(MERGED_AWAY), True


def inj_inconsistent_sources(load, rnd):
    """A warehouse filter drops 1.5% of the lines the ERP holds; the source trailer still counts them."""
    drop = set(_pick(load["rows"], 0.015, rnd))
    load["rows"] = [r for i, r in enumerate(load["rows"]) if i not in drop]


INJECTORS = (   # (class, issue type, injector): the taxonomy of quality_contract.ISSUE_TYPES, in its order
    ("table", "late arrival", inj_late_arrival),
    ("table", "schema change", inj_schema_change),
    ("table", "untraceable change", inj_untraceable_change),
    ("row", "incomplete rows", inj_incomplete_rows),
    ("row", "duplicate rows", inj_duplicate_rows),
    ("row", "temporal inconsistency", inj_temporal_inconsistency),
    ("value", "missing values", inj_missing_values),
    ("value", "incorrect values", inj_incorrect_values),
    ("value", "invalid values", inj_invalid_values),
    ("value", "imprecise values", inj_imprecise_values),
    ("multi", "relational failures", inj_relational_failures),
    ("multi", "inconsistent sources", inj_inconsistent_sources),
)
CLASS_OF = {t: c for c, t, _ in INJECTORS}
CLASSES = ("table", "row", "value", "multi")


@functools.lru_cache(maxsize=1)
def trial_loads() -> tuple[dict, ...]:
    rnd = random.Random(SEED + 2)
    days = _business_days_forward(dt.date(2027, 11, 8), len(INJECTORS) * TRIALS_PER_TYPE + CLEAN_TRIALS)
    plan = [t for _, t, _ in INJECTORS for _ in range(TRIALS_PER_TYPE)] + [None] * CLEAN_TRIALS
    rnd.shuffle(plan)
    inj = {t: f for _, t, f in INJECTORS}
    out = []
    for k, (d, issue) in enumerate(zip(days, plan)):
        load = _make_load(d, rnd, 500 + k)
        if issue:
            inj[issue](load, rnd)
            load["issue"] = issue
        out.append(load)
    return tuple(out)


# ---------------------------------------------------------------------------
# Detector 1: deterministic checks (owners' tolerances and the platform's load contract)
# ---------------------------------------------------------------------------
_DIM = frozenset(SUPPLIERS)
DETERMINISTIC = (   # (id, source, what it checks, kind)
    ("D1", "load contract", "expected columns present", "load"),
    ("D2", "register freshness limit (A4, 2 h)", "receipts current within 2 h of the read", "load"),
    ("D3", "DQS-A4-03", "lines without a confirmed date <= 2.0%", "rows"),
    ("D4", "DQS-A4-04", "placeholder dates (confirmed on the PO date) <= 0.5%", "rows"),
    ("D5", "DQS-A4-01", "one line per (po_number, po_line)", "rows"),
    ("D6", "DQS-A4-02", "supplier ids in dim_supplier", "rows"),
    ("D7", "DQS-A4-05", "ordered quantity above zero", "rows"),
    ("D8", "DQS-A4-09", "malformed or blank contact emails <= 0.5%", "rows"),
    ("D9", "DQS-A4-13 (applied to the confirmed date)", "confirmed date not before the PO date", "rows"),
    ("D10", "DQS-A3-05 (applied to PO lines)", "unit of measure is the base unit", "rows"),
    ("D11", "load contract", "row count and value agree with the source trailer", "load"),
)
ADDED_AFTER = (
    ("D12", "load contract (added after the benchmark)", "closed partitions unchanged (stored fingerprint)", "load"),
    ("D13", "Joanna Kessler (added after the benchmark)", "unit price within a factor of 3 of the category's contract price", "rows"),
)
PRICE_FACTOR = 3.0
LOAD_CONTRACT = ("D1", "D2", "D11", "D12")


def _email(r):
    return r.get("contact_email")


def _det_rows(load) -> dict:
    rows = load["rows"]
    n = len(rows)
    flags = {}
    if not n:
        return flags
    keys = Counter((r["po_number"], r["po_line"]) for r in rows)
    seen = set()
    for i, r in enumerate(rows):
        k = (r["po_number"], r["po_line"])
        f = []
        if r["lead_days"] is None:
            f.append("D3")
        elif r["lead_days"] == 0:
            f.append("D4")
        elif r["lead_days"] < 0:
            f.append("D9")
        if keys[k] > 1 and k in seen:
            f.append("D5")
        seen.add(k)
        if r["supplier_id"] not in _DIM:
            f.append("D6")
        if r["ordered_qty"] <= 0:
            f.append("D7")
        e = _email(r)
        if e is None or not EMAIL_RE.match(e):
            f.append("D8")
        if r["uom"] != "EA":
            f.append("D10")
        cat = _supplier_category().get(r["supplier_id"])
        if cat and not (1 / PRICE_FACTOR <= r["unit_price"] / CATEGORIES[cat][0] <= PRICE_FACTOR):
            f.append("D13")
        if f:
            flags[i] = f
    return flags


def deterministic(load, after: bool = False, only: tuple[str, ...] | None = None) -> dict:
    """The written checks. ``after`` adds D12 and D13 (written after the benchmark); ``only`` restricts the run to a
    subset, e.g. the load contract alone, as on a table no owner has written tolerances for."""
    rows, n = load["rows"], len(load["rows"])
    fired = []
    if set(COLUMNS) - set(load["columns"]):
        fired.append("D1")
    if load["freshness_h"] > 2.0:
        fired.append("D2")
    rf = _det_rows(load)
    cnt = Counter(c for fs in rf.values() for c in fs)
    if n:
        if 100 * cnt["D3"] / n > 2.0:
            fired.append("D3")
        if 100 * cnt["D4"] / n > 0.5:
            fired.append("D4")
        if 100 * cnt["D8"] / n > 0.5:
            fired.append("D8")
        for c in ("D5", "D6", "D7", "D9", "D10"):
            if cnt[c]:
                fired.append(c)
    if n and (n != load["source_count"] or round(sum(r["line_value"] for r in rows), 2) != load["source_value"]):
        fired.append("D11")
    if after and cnt["D13"]:
        fired.append("D13")
    if after and load["prior_partition_changed"]:
        fired.append("D12")
    if only is not None:
        fired = [c for c in fired if c in only]
    # records the per-record reactions would hold (fail closed per record)
    held = {i for i, fs in rf.items() if any(c in fired for c in fs)}
    return {"fired": sorted(set(fired), key=lambda c: int(c[1:])), "rows": held}


# ---------------------------------------------------------------------------
# Detector 2: statistical metric monitors (z-score limit 3; naive or seasonal baseline)
# ---------------------------------------------------------------------------
Z_LIMIT = 3.0
METRICS = ("row_count", "null_confirmed_pct", "blank_email_pct", "mean_ln_qty", "mean_ln_value", "mean_lead_days",
           "freshness_h")


def metrics(load) -> dict:
    rows, n = load["rows"], len(load["rows"])
    m = {"row_count": n, "freshness_h": load["freshness_h"]}
    if n:
        leads = [r["lead_days"] for r in rows if r["lead_days"] is not None]
        m["null_confirmed_pct"] = 100 * (n - len(leads)) / n
        m["blank_email_pct"] = 100 * sum(1 for r in rows if not _email(r)) / n
        m["mean_ln_qty"] = sum(math.log(r["ordered_qty"]) for r in rows) / n
        m["mean_ln_value"] = sum(math.log(max(r["line_value"], 0.01)) for r in rows) / n
        m["mean_lead_days"] = sum(leads) / len(leads) if leads else 0.0
    return m


def _mean_sd(xs):
    mu = sum(xs) / len(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / (len(xs) - 1))
    return mu, sd


@functools.lru_cache(maxsize=1)
def _baselines() -> dict:
    hist = history_loads()
    ms = [metrics(h) for h in hist]
    naive = {k: _mean_sd([m[k] for m in ms]) for k in METRICS}
    by_type = {}
    for t in ("month-end", "Monday", "other"):
        xs = [m["row_count"] for m, h in zip(ms, hist) if h["day_type"] == t]
        by_type[t] = _mean_sd(xs) if len(xs) > 1 else naive["row_count"]
    return {"naive": naive, "row_count_by_day_type": by_type,
            "history_day_types": dict(Counter(h["day_type"] for h in hist))}


def statistical(load, seasonal: bool = True) -> dict:
    b = _baselines()
    m = metrics(load)
    fired = []
    for k in METRICS:
        if k not in m:
            continue
        mu, sd = b["naive"][k]
        if k == "row_count" and seasonal:
            mu, sd = b["row_count_by_day_type"][load["day_type"]]
        if not sd:      # a metric that never varied in history: any change is an alarm
            if m[k] != mu:
                fired.append((k, "constant broken"))
            continue
        z = (m[k] - mu) / sd
        if abs(z) > Z_LIMIT:
            fired.append((k, round(z, 1)))
    return {"fired": fired, "rows": set()}


# ---------------------------------------------------------------------------
# Detector 3: an isolation forest on three engineered features (pure Python, fixed seed)
# ---------------------------------------------------------------------------
TREES, SAMPLE = 60, 256
SCORE_LIMIT = 0.60   # a record scoring at or above this is listed as an outlier
NO_DATE = -400.0     # a line without a confirmed date sits far outside the usual range of lead times


def features(r) -> tuple[float, float, float]:
    cat = _supplier_category().get(r["supplier_id"])
    ratio = math.log(max(r["unit_price"], 1e-6) / CATEGORIES[cat][0]) if cat else 0.0   # unknown supplier: no reference
    return (math.log(max(r["ordered_qty"], 1)), ratio,
            float(r["lead_days"]) if r["lead_days"] is not None else NO_DATE)


def _c(n: int) -> float:
    if n > 2:
        return 2.0 * (math.log(n - 1) + 0.5772156649) - 2.0 * (n - 1) / n
    return 1.0 if n == 2 else 0.0


def _grow(X, depth, limit, rnd):
    if depth >= limit or len(X) <= 1:
        return (len(X),)
    q = rnd.randrange(3)
    lo, hi = min(x[q] for x in X), max(x[q] for x in X)
    if lo == hi:
        return (len(X),)
    p = rnd.uniform(lo, hi)
    return (q, p, _grow([x for x in X if x[q] < p], depth + 1, limit, rnd),
            _grow([x for x in X if x[q] >= p], depth + 1, limit, rnd))


def forest_scores(rows, seed: int) -> list[float]:
    """Fit an isolation forest on one load and score its own records (the fit-and-predict use): each tree isolates
    records by random splits, and records that isolate in few splits score near 1."""
    rnd = random.Random(seed)
    X = [features(r) for r in rows]
    n = min(SAMPLE, len(X))
    limit = math.ceil(math.log2(n))
    trees = [_grow(rnd.sample(X, n), 0, limit, rnd) for _ in range(TREES)]
    cn = _c(n)
    out = []
    for x in X:
        total = 0.0
        for node in trees:
            d = 0
            while len(node) == 4:
                node = node[2] if x[node[0]] < node[1] else node[3]
                d += 1
            total += d + _c(node[0])
        out.append(2.0 ** (-(total / TREES) / cn))
    return out


@functools.lru_cache(maxsize=1)
def _forest_calibration() -> dict:
    shares = []
    for k, h in enumerate(history_loads()):
        s = forest_scores(h["rows"], SEED + 300 + k)
        shares.append(sum(v >= SCORE_LIMIT for v in s) / len(s))
    mu, sd = _mean_sd(shares)
    return {"score_limit": SCORE_LIMIT, "daily_outlier_share_mean_pct": round(100 * mu, 2),
            "daily_outlier_share_sd_pct": round(100 * sd, 2), "load_alarm_above_pct": round(100 * (mu + Z_LIMIT * sd), 2)}


def unsupervised(load) -> dict:
    cal = _forest_calibration()
    rows = load["rows"]
    if not rows:
        return {"fired": [], "rows": set()}
    s = forest_scores(rows, SEED + 1000 + load["serial"])
    out = {i for i, v in enumerate(s) if v >= SCORE_LIMIT}
    share = 100 * len(out) / len(rows)
    return {"fired": [("outlier share", round(share, 1))] if share > cal["load_alarm_above_pct"] else [], "rows": out}


# ---------------------------------------------------------------------------
# Detector 4: rules proposed by the stand-in rule suggester from the history profile
# ---------------------------------------------------------------------------
CATEGORICAL_LIMIT = 30     # columns with more distinct values than this get no domain rule


@functools.lru_cache(maxsize=1)
def suggested_rules() -> tuple[dict, ...]:
    """Profile the forty history loads and propose rules, the way constraint-suggestion tools do: complete if always
    complete, ranges from the observed minimum and maximum, a domain for low-cardinality columns, a pattern if every
    value matched, uniqueness if the key was always unique. The suggester assumes the history is correct."""
    hist = history_loads()
    rows = [r for h in hist for r in h["rows"]]
    out = []

    def add(rid, col, kind, text, test, decision, why):
        out.append({"rule": rid, "column": col, "kind": kind, "text": text, "test": test, "owner_decision": decision,
                    "why": why})
    comp = min(100 * sum(r["lead_days"] is not None for r in h["rows"]) / len(h["rows"]) for h in hist)
    add("SR-01", "confirmed_date", "completeness", f"confirmed_date complete in at least {comp:.1f}% of lines",
        ("min_complete", "lead_days", comp), "rejected", "duplicates DQS-A4-03 (2.0%), which Joanna set for the decision")
    add("SR-02", "contact_email", "completeness", "contact_email always present", ("complete", "contact_email"),
        "accepted", "a chase without an address cannot be sent")
    add("SR-03", "contact_email", "pattern", "contact_email matches the address pattern", ("pattern", "contact_email"),
        "accepted", "same failure as a missing address")
    add("SR-04", "po_number, po_line", "uniqueness", "(po_number, po_line) unique", ("unique",), "accepted",
        "already DQS-A4-01; kept as the same rule")
    plants = sorted({r["plant"] for r in rows})
    add("SR-05", "plant", "domain", f"plant in the {len(plants)} values seen", ("domain", "plant", frozenset(plants)),
        "accepted", "Marcus: the approved plant list has the same 26 plants")
    add("SR-06", "uom", "domain", "uom in {EA}", ("domain", "uom", frozenset({"EA"})), "accepted",
        "Joanna: PO lines are bought in each")
    for k, col in enumerate(("ordered_qty", "unit_price", "line_value", "lead_days")):
        xs = [r[col] for r in rows if r[col] is not None]
        lo, hi = min(xs), max(xs)
        dec, why = "rejected", "a range learned from forty days describes forty days; no decision sets it"
        test = ("range", col, lo, hi)
        if col == "lead_days":
            dec, why = "edited", f"Joanna kept the lower end as 'not before the PO date' (>= 0) and dropped the upper end ({hi})"
            test = ("range", col, 0, None)
        add(f"SR-{7 + k:02d}", col, "range", f"{col} between {lo:g} and {hi:g}", test, dec, why)
        if dec == "edited":
            out[-1]["proposed_test"] = ("range", col, lo, hi)
    counts = [len(h["rows"]) for h in hist]
    add("SR-11", "(table)", "volume", f"row count between {min(counts)} and {max(counts)}",
        ("count", min(counts), max(counts)), "rejected", "volume is monitoring, not a decision's tolerance")
    sup = {r["supplier_id"] for r in rows}
    out.append({"rule": "(none)", "column": "supplier_id", "kind": "domain",
                "text": f"no rule: {len(sup)} distinct values, above the limit of {CATEGORICAL_LIMIT}", "test": None,
                "owner_decision": "n/a", "why": "high-cardinality column; the referential check is a written rule"})
    return tuple(out)


def _rule_flags(r, test) -> bool:
    kind = test[0]
    if kind == "min_complete" or kind == "count":
        return False
    if kind == "complete":
        return not _email(r)
    if kind == "pattern":
        e = _email(r)
        return bool(e) and not EMAIL_RE.match(e)
    if kind == "domain":
        return r.get(test[1]) not in test[2]
    if kind == "range":
        v = r.get(test[1])
        if v is None:
            return False
        lo, hi = test[2], test[3]
        return (lo is not None and v < lo) or (hi is not None and v > hi)
    return False


def suggested(load, reviewed: bool) -> dict:
    rows, n = load["rows"], len(load["rows"])
    fired, flagged = [], set()
    for s in suggested_rules():
        if s["test"] is None:
            continue
        if reviewed and s["owner_decision"] == "rejected":
            continue
        test = s["test"] if reviewed else s.get("proposed_test", s["test"])
        if test[0] == "count":
            if not (test[1] <= n <= test[2]):
                fired.append(s["rule"])
            continue
        if test[0] == "min_complete":
            if n and 100 * sum(r["lead_days"] is not None for r in rows) / n < test[2]:
                fired.append(s["rule"])
            continue
        if test[0] == "unique":
            c = Counter((r["po_number"], r["po_line"]) for r in rows)
            seen = set()
            hit = False
            for i, r in enumerate(rows):
                k = (r["po_number"], r["po_line"])
                if c[k] > 1 and k in seen:
                    flagged.add(i)
                    hit = True
                seen.add(k)
            if hit:
                fired.append(s["rule"])
            continue
        if test[0] in ("complete", "pattern") and any(c not in load["columns"] for c in ("contact_email",)):
            fired.append(s["rule"])        # the column the rule names is gone
            continue
        hits = [i for i, r in enumerate(rows) if _rule_flags(r, test)]
        if hits:
            fired.append(s["rule"])
            flagged.update(hits)
    return {"fired": fired, "rows": flagged}


# ---------------------------------------------------------------------------
# The benchmark
# ---------------------------------------------------------------------------
FAMILIES = (   # (key, label, kind)
    ("deterministic", "Deterministic checks (owners' tolerances, load contract)", "deterministic"),
    ("deterministic_after", "Deterministic checks plus D12 and D13 (after the benchmark)", "deterministic"),
    ("statistical_naive", "Metric monitors, naive baseline", "statistical"),
    ("statistical_seasonal", "Metric monitors, seasonal baseline", "statistical"),
    ("unsupervised", "Isolation forest, three features", "unsupervised"),
    ("suggested_as_proposed", "Suggested rules, accepted as proposed", "model-assisted"),
    ("suggested_reviewed", "Suggested rules, after the owners' review", "model-assisted"),
)


def _run(key, load):
    if key == "deterministic":
        return deterministic(load)
    if key == "deterministic_after":
        return deterministic(load, after=True)
    if key == "load_contract_only":
        return deterministic(load, after=True, only=LOAD_CONTRACT)
    if key == "statistical_naive":
        return statistical(load, seasonal=False)
    if key == "statistical_seasonal":
        return statistical(load, seasonal=True)
    if key == "unsupervised":
        return unsupervised(load)
    if key == "suggested_as_proposed":
        return suggested(load, reviewed=False)
    if key == "suggested_reviewed":
        return suggested(load, reviewed=True)
    raise KeyError(key)


@functools.lru_cache(maxsize=1)
def results() -> dict:
    """Every detector on every trial load: whether it fired, and which records it pointed at."""
    out = {}
    for key in [k for k, _, _ in FAMILIES] + ["load_contract_only"]:
        out[key] = [_run(key, L) for L in trial_loads()]
    return out


def _fired(res) -> bool:
    return bool(res["fired"])


COMBINED_BEFORE = ("deterministic", "suggested_reviewed", "statistical_seasonal", "unsupervised")
COMBINED = ("deterministic_after", "suggested_reviewed", "statistical_seasonal", "unsupervised")
UNCOVERED = ("load_contract_only", "statistical_seasonal", "unsupervised")   # a table with no owner's tolerances
SIGNED = ("deterministic", "deterministic_after", "suggested_reviewed", "load_contract_only")   # written or accepted rules


def _family_summary(key) -> dict:
    loads, res = trial_loads(), results()[key]
    by_type, by_class = {}, {}
    for _, t, _ in INJECTORS:
        idx = [i for i, L in enumerate(loads) if L["issue"] == t]
        by_type[t] = sum(_fired(res[i]) for i in idx)
    for c in CLASSES:
        idx = [i for i, L in enumerate(loads) if L["issue"] and CLASS_OF[L["issue"]] == c]
        det = sum(_fired(res[i]) for i in idx)
        flagged = sum(len(res[i]["rows"]) for i in idx)
        true = sum(1 for i in idx for j in res[i]["rows"] if loads[i]["rows"][j]["_inj"])
        injected_rows = sum(1 for i in idx for r in loads[i]["rows"] if r["_inj"])
        by_class[c] = {"loads": len(idx), "detected": det, "recall_pct": round(100 * det / len(idx), 1),
                       "records_flagged": flagged,
                       "record_precision_pct": round(100 * true / flagged, 1) if flagged and c != "table" else None,
                       "record_recall_pct": round(100 * true / injected_rows, 1) if injected_rows and flagged else (0.0 if injected_rows else None)}
    inj = [i for i, L in enumerate(loads) if L["issue"]]
    clean = [i for i, L in enumerate(loads) if not L["issue"]]
    tp = sum(_fired(res[i]) for i in inj)
    fp = sum(_fired(res[i]) for i in clean)
    fa_by = Counter(str(f) for i in clean for f in dict.fromkeys(res[i]["fired"]))
    return {"detected": tp, "injected_loads": len(inj), "recall_pct": round(100 * tp / len(inj), 1),
            "false_alarms": fp, "clean_loads": len(clean), "specificity_pct": round(100 * (1 - fp / len(clean)), 1),
            "load_precision_pct": round(100 * tp / (tp + fp), 1) if tp + fp else None,
            "by_type": by_type, "by_class": by_class,
            "false_alarms_by_check": dict(sorted(fa_by.items(), key=lambda kv: (-kv[1], kv[0])))}


def _combination(members) -> dict:
    loads, res = trial_loads(), results()
    inj = [i for i, L in enumerate(loads) if L["issue"]]
    clean = [i for i, L in enumerate(loads) if not L["issue"]]
    comb = [i for i in inj if any(_fired(res[k][i]) for k in members)]
    det = [i for i in comb if any(_fired(res[k][i]) for k in members if k in SIGNED)]
    only_other = [i for i in comb if i not in det]
    found_only_by = Counter()
    for i in only_other:
        ks = tuple(k for k in members if k not in SIGNED and _fired(res[k][i]))
        found_only_by[loads[i]["issue"] + ": " + " and ".join(ks)] += 1
    by_type = {t: sum(1 for i in comb if loads[i]["issue"] == t) for _, t, _ in INJECTORS}
    return {"members": list(members), "detected": len(comb), "recall_pct": round(100 * len(comb) / len(inj), 1),
            "false_alarms_on_clean": sum(1 for i in clean if any(_fired(res[k][i]) for k in members)),
            "by_type": by_type, "types_missed": [t for t, n in by_type.items() if n == 0],
            "detected_by_signed_rules": len(det),
            "deterministic_share_pct": round(100 * len(det) / len(comb), 1) if comb else None,
            "found_only_by_monitors_or_model": len(only_other), "found_only_by": dict(found_only_by)}


@functools.lru_cache(maxsize=1)
def benchmark() -> dict:
    loads = trial_loads()
    fam = {k: _family_summary(k) for k, _, _ in FAMILIES}
    b = _baselines()
    return {"loads": len(loads), "injected": sum(1 for L in loads if L["issue"]),
            "clean": sum(1 for L in loads if not L["issue"]), "trials_per_type": TRIALS_PER_TYPE,
            "history_loads": HISTORY_DAYS, "rows_in_trials": sum(len(L["rows"]) for L in loads),
            "history_dates": [history_loads()[0]["date"].isoformat(), history_loads()[-1]["date"].isoformat()],
            "trial_dates": [loads[0]["date"].isoformat(), loads[-1]["date"].isoformat()],
            "rows_in_history": sum(len(h["rows"]) for h in history_loads()),
            "families": fam, "labels": {k: lbl for k, lbl, _ in FAMILIES},
            "combined_before": _combination(COMBINED_BEFORE), "combined": _combination(COMBINED),
            "uncovered_table": {**_combination(UNCOVERED), "load_contract_only": _family_summary("load_contract_only")},
            "baseline": {"history_day_types": b["history_day_types"],
                         "row_count_naive": [round(x, 1) for x in b["naive"]["row_count"]],
                         "row_count_by_day_type": {k: [round(x, 1) for x in v] for k, v in b["row_count_by_day_type"].items()}},
            "forest": _forest_calibration()}


def seasonality() -> dict:
    """False alarms on clean loads by day type, naive against seasonal baseline (row count and all metrics)."""
    loads, res = trial_loads(), results()
    out = {}
    for t in ("month-end", "Monday", "other"):
        idx = [i for i, L in enumerate(loads) if not L["issue"] and L["day_type"] == t]
        rc = lambda k: sum(1 for i in idx if any(m == "row_count" for m, _ in res[k][i]["fired"]))
        out[t] = {"clean_loads": len(idx), "row_count_alarms_naive": rc("statistical_naive"),
                  "row_count_alarms_seasonal": rc("statistical_seasonal"),
                  "any_alarm_naive": sum(_fired(res["statistical_naive"][i]) for i in idx),
                  "any_alarm_seasonal": sum(_fired(res["statistical_seasonal"][i]) for i in idx)}
    series = [{"date": L["date"].isoformat(), "day_type": L["day_type"], "row_count": len(L["rows"]),
               "issue": L["issue"]} for L in loads[:60]]
    return {"by_day_type": out, "first_60_loads": series}


def correlated_columns() -> dict:
    """Imprecise values (bar stock in feet at one plant): each column alone looks usual; the pair does not."""
    loads, res = trial_loads(), results()
    idx = [i for i, L in enumerate(loads) if L["issue"] == "imprecise values"]
    rows = [r for i in idx for r in loads[i]["rows"] if r["_inj"]]
    return {"loads": len(idx), "rows_changed": len(rows),
            "line_value_changed": 0,
            "mean_ln_qty_alarms": sum(1 for i in idx if any(m == "mean_ln_qty" for m, _ in res["statistical_seasonal"][i]["fired"])),
            "forest_detected_loads": sum(_fired(res["unsupervised"][i]) for i in idx),
            "forest_rows_caught": sum(1 for i in idx for j in res["unsupervised"][i]["rows"] if loads[i]["rows"][j]["_inj"]),
            "forest_rows_flagged": sum(len(res["unsupervised"][i]["rows"]) for i in idx),
            "deterministic_detected_loads": sum(_fired(res["deterministic"][i]) for i in idx),
            "suggested_as_proposed_detected_loads": sum(_fired(res["suggested_as_proposed"][i]) for i in idx),
            "suggested_as_proposed_rules_fired": dict(sorted(Counter(f for i in idx for f in res["suggested_as_proposed"][i]["fired"]).items())),
            "d13_detected_loads": sum("D13" in res["deterministic_after"][i]["fired"] for i in idx)}


def updated_in_place() -> dict:
    loads, res = trial_loads(), results()
    idx = [i for i, L in enumerate(loads) if L["issue"] == "untraceable change"]
    return {"loads": len(idx), **{k: sum(_fired(res[k][i]) for i in idx) for k, _, _ in FAMILIES}}


def requirements() -> dict:
    """The four monitoring requirements, per family, from the benchmark (sensitivity and specificity measured;
    transparency and scalability described)."""
    b = benchmark()["families"]
    rows = {
        "deterministic_after": ("names the check, the owner's limit and the records", "an owner's hour per field; runs on any table"),
        "statistical_seasonal": ("names the metric and its z-score; not the records", "no owner time; one baseline per metric per table"),
        "unsupervised": ("a score per record; no reason", "no owner time; features chosen per table; retrain on change"),
        "suggested_reviewed": ("names the rule; an owner only after review", "minutes of review per rule; history must be clean"),
    }
    return {k: {"sensitivity_pct": b[k]["recall_pct"], "specificity_pct": b[k]["specificity_pct"],
                "transparency": v[0], "scalability": v[1]} for k, v in rows.items()}


# ---------------------------------------------------------------------------
# The P22 and P25 conversion default as a weekly metric (Chapter 19's test case)
# ---------------------------------------------------------------------------
BASELINE_WEEKS = 8


@functools.lru_cache(maxsize=1)
def p22_p25_series() -> dict:
    """Share of P22 and P25 stock lines whose last-movement date is the single most common date, each Monday from
    4 Jan 2027 to 8 Nov 2027, with a metric monitor on an eight-week trailing baseline (z above 3)."""
    lines = [x for x in qc.stock_lines() if x["plant"] in qc.CONVERTED_PLANTS]
    now = 100 * sum(1 for x in lines if x["recorded_last"] == qc.CONVERSION_DEFAULT) / len(lines)
    rnd = random.Random(SEED + 4)
    first = dt.date(2027, 1, 4)
    switch = dt.date(2027, 3, 8)          # first Monday snapshot after the weekend conversion (default 6 Mar 2027)
    weeks = []
    d = first
    while d <= qc.RERUN:
        weeks.append(d)
        d += dt.timedelta(days=7)
    post = [w for w in weeks if w >= switch]
    vals = []
    for w in weeks:
        if w < switch:
            v = max(0.2, rnd.gauss(0.9, 0.15))
        else:
            k = post.index(w)
            left = len(post) - 1 - k
            v = now * (1.004 ** left) + rnd.gauss(0, 0.3)   # lines that move lose the default; the share falls slowly
        vals.append(round(v, 2))
    vals[-1] = round(now, 2)
    alerts = []
    for i in range(BASELINE_WEEKS, len(weeks)):
        mu, sd = _mean_sd(vals[i - BASELINE_WEEKS:i])
        z = (vals[i] - mu) / sd if sd else 0.0
        if abs(z) > Z_LIMIT:
            alerts.append({"week": weeks[i].isoformat(), "value_pct": vals[i], "z": round(z, 1)})
    mu, sd = _mean_sd(vals[-1 - BASELINE_WEEKS:-1])
    return {"plants": list(qc.CONVERTED_PLANTS), "lines": len(lines), "weeks": len(weeks),
            "series": [{"week": w.isoformat(), "value_pct": v} for w, v in zip(weeks, vals)],
            "alerts": alerts, "monitor_on_rerun_day": {"week": qc.RERUN.isoformat(), "value_pct": vals[-1],
                                                     "z": round((vals[-1] - mu) / sd, 1) if sd else 0.0},
            "deterministic_on_rerun_day": f"DQS-A5-07: {qc.a5_last_movement()['defaulted_value_pct']}% of value against 0.5%: breach"}


# ---------------------------------------------------------------------------
# HAL-MON-001 and the profiling pipeline
# ---------------------------------------------------------------------------
STANDARD = (
    ("M1", "Signed rules decide; monitors inform.", "Only checks in HAL-DQS-001 or the load contract may pause a workflow or hold a record. Monitor and model findings go to the data platform team's queue."),
    ("M2", "No detector is switched on before it is benchmarked.", "Injected issues across all twelve issue types, at least eight loads each and as many clean loads; recall by type and class, precision, false alarms; results kept with the detector."),
    ("M3", "Baselines are seasonal where volume is.", "Row-count baselines by day type (Monday, month-end, other) for any table loaded by business day."),
    ("M4", "Tables updated in place keep fingerprints.", "Every closed partition of a register-row table has a stored fingerprint; a changed fingerprint is a finding."),
    ("M5", "Suggested rules are drafts.", "A rule the suggester proposes enters HAL-DQS-001 only when the decision's owner accepts or edits it; rejected rules are kept with the reason."),
    ("M6", "Report by issue type, never as one number.", "Benchmark results are shown per issue type and per class, with the types no detector found named."),
    ("M7", "Re-benchmark on change.", "Any change to a detector, its features or its baseline, and every quarter, re-runs the benchmark."),
)


def monitoring_standard() -> dict:
    return {"id": STANDARD_ID, "signed": STANDARD_SIGNED.isoformat(), "signed_by": ["Ravi Sundaram", "Elena Vasquez"],
            "clauses": [{"id": a, "rule": b, "detail": c} for a, b, c in STANDARD]}


PIPELINE = (   # (stage, what, kind, where findings go)
    ("Load contract", "columns, freshness, trailer count and value, partition fingerprint", "deterministic", "load held; platform team"),
    ("Owners' tolerances", "HAL-DQS-001 entries per field per decision, incl. accepted suggestions", "deterministic", "record held or workflow paused (the entry's reaction)"),
    ("Metric monitors", "seven metrics per load, seasonal baselines, z above 3", "statistical", "platform team's queue"),
    ("Isolation forest", "three features per record; load alarm above the history limit", "unsupervised", "platform team's queue, records listed"),
    ("Rule suggester", "rules from the profile of a clean history", "model-assisted", "owner's draft queue"),
    ("Benchmark", "injected issues, 12 types, before switch-on and on change", "evidence", "detector's record in HAL-MON-001"),
)


def pipeline() -> list[dict]:
    return [{"stage": a, "what": b, "kind": c, "findings_go_to": d} for a, b, c, d in PIPELINE]


# ---------------------------------------------------------------------------
# Failure injections (Try It Yourself)
# ---------------------------------------------------------------------------
def inject_gate_on_anomaly() -> dict:
    """Let the seasonal metric monitors decide whether A4 runs, instead of the signed rules."""
    loads, res = trial_loads(), results()
    inj = [i for i, L in enumerate(loads) if L["issue"]]
    clean = [i for i, L in enumerate(loads) if not L["issue"]]
    out = {}
    for k in ("statistical_seasonal", "deterministic_after"):
        out[k] = {"paused_on_clean_loads": sum(_fired(res[k][i]) for i in clean),
                  "ran_on_loads_with_an_issue": sum(not _fired(res[k][i]) for i in inj),
                  "issues_let_through": dict(Counter(loads[i]["issue"] for i in inj if not _fired(res[k][i])))}
    return out


def inject_learn_from_dirty() -> dict:
    """Run the suggester on the A5 snapshot at P22 and P25 as it stands (conversion defaults included)."""
    lines = [x for x in qc.stock_lines() if x["plant"] in qc.CONVERTED_PLANTS]
    dates = [x["recorded_last"] for x in lines]
    mode, mode_n = Counter(dates).most_common(1)[0]
    s = p22_p25_series()
    return {"lines": len(lines), "suggested_range": f"last_movement_date between {min(dates).isoformat()} and {max(dates).isoformat()}",
            "most_common_date": mode.isoformat(), "lines_on_it": mode_n,
            "suggested_concentration_rule": f"no single date on more than {100 * mode_n / len(lines):.1f}% of lines",
            "defaulted_lines_flagged_by_suggestions": 0,
            "monitor_alerts_since_march": len(s["alerts"]), "monitor_on_rerun_day_z": s["monitor_on_rerun_day"]["z"],
            "dqs_a5_07": s["deterministic_on_rerun_day"]}


def inject_one_number() -> dict:
    """Report the isolation forest by one accuracy figure over all 192 loads."""
    loads, res = trial_loads(), results()["unsupervised"]
    correct = sum((bool(L["issue"]) == _fired(r)) for L, r in zip(loads, res))
    f = benchmark()["families"]["unsupervised"]
    zero = [t for t, n in f["by_type"].items() if n == 0]
    return {"accuracy_pct": round(100 * correct / len(loads), 1), "recall_pct": f["recall_pct"],
            "types_never_detected": zero, "types_never_detected_count": len(zero)}


def copperfield() -> dict:
    """Copperfield Dairy, November 2027: Marta tests her two month-end checks with three issues she injects into a
    copy of the lot workbook (Worked scenario)."""
    return {"by": "Marta Kowalczyk", "checks": ["lot rows agree with the ERP lot count", "no lot date after month-end"],
            "injected": [{"issue": "12 lot rows deleted (incomplete rows)", "caught_by": "lot rows agree with the ERP lot count"},
                         {"issue": "one lot dated next year (temporal inconsistency)", "caught_by": "no lot date after month-end"},
                         {"issue": "one lot's quantity keyed in pounds, not cases (imprecise values)", "caught_by": None}],
            "added": "cases per lot at most 80, the most a pallet holds (Dana Whitfield's limit)",
            "after": "3 of 3 caught", "time": "one afternoon"}


def scoreboard(graph=None, names=None, registry=None) -> dict:
    out = qc.scoreboard(graph, names, registry)
    b = benchmark()
    c = b["combined"]
    out["detectors_benchmarked"] = (f"4 families on {len(INJECTORS)} issue types ({b['injected']} loads with an issue, "
                                    f"{b['clean']} clean); combined recall {c['detected']} of {b['injected']}; "
                                    f"deterministic share {c['deterministic_share_pct']}%; not found: {', '.join(c['types_missed'])}")
    out["monitoring_standard"] = f"{STANDARD_ID} signed {STANDARD_SIGNED.isoformat()} (signed rules decide; monitors inform)"
    return out


def run_chapter(graph=None, names=None, registry=None) -> dict:
    return {"dates": {"proposed": PROPOSED.isoformat(), "lab_built": LAB_BUILT.isoformat(), "bench_run": BENCH_RUN.isoformat(),
                      "review": REVIEW.isoformat(), "standard_signed": STANDARD_SIGNED.isoformat(),
                      "switched_on": SWITCHED_ON.isoformat()},
            "issue_types": [{"class": c, "issue": t} for c, t, _ in INJECTORS],
            "deterministic_checks": [{"id": a, "source": b, "check": c, "kind": d} for a, b, c, d in DETERMINISTIC + ADDED_AFTER],
            "metrics": list(METRICS), "suggested_rules": [{k: v for k, v in s.items() if k not in ("test", "proposed_test")} for s in suggested_rules()],
            "benchmark": benchmark(), "seasonality": seasonality(), "correlated_columns": correlated_columns(),
            "updated_in_place": updated_in_place(), "requirements": requirements(), "p22_p25": p22_p25_series(),
            "standard": monitoring_standard(), "pipeline": pipeline(), "copperfield": copperfield(),
            "scoreboard": scoreboard(graph, names, registry)}


def benchmark_csv() -> str:
    """Detections per family and issue type (out of TRIALS_PER_TYPE loads each), plus false alarms on clean loads."""
    b = benchmark()
    head = ["family", "kind"] + [t for _, t, _ in INJECTORS] + ["detected", "false_alarms_on_clean"]
    lines = [",".join(head)]
    for k, lbl, kind in FAMILIES:
        f = b["families"][k]
        lines.append(",".join([k, kind] + [str(f["by_type"][t]) for _, t, _ in INJECTORS]
                              + [str(f["detected"]), str(f["false_alarms"])]))
    return "\n".join(lines) + "\n"


def standard_markdown() -> str:
    s = monitoring_standard()
    b = benchmark()
    out = [f"# {s['id']}: Monitoring standard (profiling and anomaly detection)", "",
           f"Signed {s['signed']} by {' and '.join(s['signed_by'])}. Worked scenario; halden-kit v0.1.0.", ""]
    for c in s["clauses"]:
        out.append(f"- **{c['id']}. {c['rule']}** {c['detail']}")
    out += ["", "## Benchmark on record (injected issues, PO-line replica)", "",
            f"{b['injected']} loads with one issue each ({b['trials_per_type']} per type), {b['clean']} clean loads.", "",
            "| Family | Detected | False alarms on clean loads |", "|---|---|---|"]
    for k, lbl, _ in FAMILIES:
        f = b["families"][k]
        out.append(f"| {lbl} | {f['detected']} of {b['injected']} | {f['false_alarms']} of {b['clean']} |")
    c = b["combined"]
    out += ["", f"Combined at switch-on: {c['detected']} of {b['injected']}; deterministic share {c['deterministic_share_pct']}%; "
            f"not found by any detector: {', '.join(c['types_missed'])}.", ""]
    return "\n".join(out)

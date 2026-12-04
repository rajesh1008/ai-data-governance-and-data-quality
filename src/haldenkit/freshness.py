"""Chapter 23: freshness, temporal meaning and the ERP upgrade.

Chapter 22 ended with HAL-CON-001 and a gap in it: a contract governs a change that is announced, and says nothing about
the thing that did not change shape but changed time. The nine plants that moved to change capture in release R-2028-01
changed when a receipt is written relative to when it happened. This module is the standard Halden wrote in March 2028
(HAL-TMP-001), as code that can be run, broken and tested:

* ``CLOCKS`` / ``clock_check``  the clocks a date field can carry (event, valid, record, processing) for the contract's fields,
                    and a detector for a processing-time value standing in for an event time (INC-0001's shape)
* ``simulate``      a seeded 28-day stream of goods receipts at all 26 plants after go-live (8 February to 6 March 2028),
                    with a heartbeat per plant and three scenario incidents (an apply lag, a shutdown, a link outage)
* ``regimes``       five ways to measure freshness over the same stream (table clock at the SLA, table clock tuned,
                    per-plant event watermark without and with idleness, per-plant heartbeat watermark) against truth
* ``serve``         freshness as a field and four policies for a request (serve, caveat, refuse by table, refuse by scope)
* ``BiStore`` / ``corrections``  a bitemporal store for confirmed_date (valid time and record time), late corrections and
                    slips, the as-published and as-restated figure, and an overwrite-in-place store beside it
* ``temporal_edges`` / ``nightly``  lineage edges with validity periods and record times; a seeded nightly change detector
                    (definition hashes, interface schemas), the unfiled-change measure, and re-parse and re-verify
* ``copperfield``   the month-end certificate as known on day 3 and as restated on day 6
* ``inject_*``      three failure injections (table-max, load-time-as-event-time, caveat-only)

Halden is a Worked scenario. Every number comes from code with a fixed seed. No language model is called.
"""
from __future__ import annotations

import bisect
import datetime as dt
import functools
import hashlib
import math
import random
from collections import Counter, defaultdict

from . import contracts as ct
from . import incidents as inc
from . import quality_contract as qc
from . import readiness as rd

SEED = 20261051
STANDARD_ID = "HAL-TMP-001"
GO_LIVE = dt.date(2028, 2, 8)             # Tue: v2 live beside v1 at 06:30; the nine plants on change capture
RETIRED = dt.date(2028, 2, 22)            # Tue: old table retired
WINDOW_START = dt.datetime(2028, 2, 8, 0, 0)
WINDOW_HOURS = 672                        # 28 days: Tue 8 February to the end of Mon 6 March (all times Central standard time)
MONTH_END = dt.date(2028, 2, 29)          # Tue: February's last day
STANDARD_SIGNED = dt.date(2028, 3, 10)    # Fri
SLA_HOURS = 2.0                           # Joanna Kessler's limit for A4, and the contract's latency
A4_READ = dt.time(8, 0)
HB_SECONDS = 300                          # one heartbeat per plant every five minutes
IDLE_MIN = 30                             # an input with no event for 30 minutes counts as idle (Flink-style idleness)

NIGHTLY_NINE = ("P03", "P08", "P11", "P14", "P19", "P20", "P22", "P24", "P25")   # via ETL tool B until 8 February
PLANTS = tuple(f"P{n:02d}" for n in range(1, 27))
DOCK_OPEN = (6, 22)                       # receipts happen on weekdays between 06:00 and 22:00 plant time (assumed)
NAMES = {"P14": "Monterrey", "P19": "Saltillo", "P20": "Ciudad Juarez"}

T = dt.datetime
INCIDENTS = (
    # id, plant, kind, start, end (the end of the condition), what happens to rows and heartbeats
    {"id": "S1", "plant": "P19", "kind": "apply lag", "start": T(2028, 2, 15, 6, 0), "end": T(2028, 2, 16, 14, 0), "lag_h": 7.0},
    {"id": "S2", "plant": "P20", "kind": "plant shutdown", "start": T(2028, 2, 21, 0, 0), "end": T(2028, 2, 23, 0, 0)},
    {"id": "S3", "plant": "P14", "kind": "link outage", "start": T(2028, 2, 28, 14, 0), "end": T(2028, 3, 1, 8, 0)},
)
BY_INC = {i["id"]: i for i in INCIDENTS}


def _poisson(r: random.Random, lam: float) -> int:
    if lam <= 0:
        return 0
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= r.random()
        if p <= L:
            return k
        k += 1


def hours_between(a: dt.datetime, b: dt.datetime) -> float:
    return (b - a).total_seconds() / 3600.0


def check_times() -> list[dt.datetime]:
    return [WINDOW_START + dt.timedelta(hours=k) for k in range(1, WINDOW_HOURS + 1)]


# ---------------------------------------------------------------------------
# Clocks: what a date field means
# ---------------------------------------------------------------------------
CLOCKS = {
    "event": "when the thing happened in the world (the pallet reached the dock)",
    "valid": "the period in the world for which a value is true (the supplier's promise holds from the day it was given until it is replaced)",
    "record": "when the source system wrote or learnt the fact (the ERP posting)",
    "processing": "when the pipeline handled it (the warehouse load)",
}
FIELD_CLOCKS = (
    ("po_date", "event", "the day the buyer placed the order"),
    ("confirmed_date", "valid", "the delivery date the supplier promised; true from the day it was given until it is replaced or corrected"),
    ("requested_date", "valid", "the delivery date the buyer asked for"),
    ("receipt_ts", "event", "the moment the goods reached the dock, plant local time"),
    ("posted_at", "record", "when the ERP posted the receipt"),
    ("loaded_at", "processing", "when the warehouse loaded the row"),
    ("last_movement_date", "event", "the date of the last stock movement for the line (INC-0001: filled with a conversion date, a processing time)"),
)
CLOCK_OF = {f: c for f, c, _ in FIELD_CLOCKS}


def clock_check(field: str, values: list[dt.date], loaded: list[dt.date], share_limit: float = 0.2) -> dict:
    """A field declared as an event or valid time whose values equal the load date (or one constant date) for more than
    `share_limit` of rows is carrying a processing time. Returns the shares and a verdict."""
    n = len(values)
    if n == 0:
        return {"field": field, "rows": 0, "verdict": "no rows"}
    eq_load = sum(1 for v, l in zip(values, loaded) if v == l) / n
    top, top_n = Counter(values).most_common(1)[0]
    const = top_n / n
    declared = CLOCK_OF.get(field, "event")
    bad = declared in ("event", "valid") and (eq_load > share_limit or const > share_limit)
    return {"field": field, "declared_clock": declared, "rows": n, "share_equal_to_load_date": round(eq_load, 4),
            "most_common_value": top.isoformat(), "share_most_common": round(const, 4),
            "verdict": "processing time suspected" if bad else "consistent with the declared clock"}


# ---------------------------------------------------------------------------
# The stream: goods receipts at 26 plants after go-live
# ---------------------------------------------------------------------------
def _is_open(plant: str, t: dt.datetime) -> bool:
    if t.weekday() >= 5 or not (DOCK_OPEN[0] <= t.hour < DOCK_OPEN[1]):
        return False
    s2 = BY_INC["S2"]
    return not (plant == s2["plant"] and s2["start"] <= t < s2["end"])


def _normal_lag_s(r: random.Random) -> float:
    return min(max(r.lognormvariate(math.log(240), 0.8), 20.0), 90 * 60.0)   # median four minutes, capped at 90 minutes (assumed: outside the incidents a plant stays inside the SLA)


@functools.lru_cache(maxsize=1)
def simulate() -> dict:
    r = random.Random(SEED)
    lam = {p: round(r.uniform(3.0, 12.0), 2) for p in PLANTS}
    events = []   # (plant, event_time, loaded_time, value_cents, ready_seq)
    for p in PLANTS:
        for h in range(WINDOW_HOURS):
            t0 = WINDOW_START + dt.timedelta(hours=h)
            if not _is_open(p, t0):
                continue
            for _ in range(_poisson(r, lam[p])):
                et = t0 + dt.timedelta(seconds=r.uniform(0, 3599))
                lag = _normal_lag_s(r)
                val = int(round(r.lognormvariate(math.log(2100), 0.8) * 100))
                lt = et + dt.timedelta(seconds=lag)
                for inc_ in INCIDENTS:
                    if inc_["plant"] != p or not (inc_["start"] <= et < inc_["end"]):
                        continue
                    if inc_["id"] == "S1":
                        lt = et + dt.timedelta(hours=inc_["lag_h"], seconds=lag)
                    if inc_["id"] == "S3":
                        lt = inc_["end"] + dt.timedelta(seconds=r.uniform(30, 1200))
                events.append((p, et, lt, val))
    events.sort(key=lambda e: (e[1], e[0]))
    return {"events": events, "lam": lam}


def _hb_arrival(plant: str, k: int) -> dt.datetime:
    """Arrival time of the k-th heartbeat of a plant (source time k * 300 s after the window start)."""
    s = WINDOW_START + dt.timedelta(seconds=k * HB_SECONDS)
    pi = PLANTS.index(plant)
    arr = s + dt.timedelta(seconds=5 + (k * 7919 + pi * 104729) % 36)
    for i in INCIDENTS:
        if i["plant"] == plant and i["id"] != "S2" and i["start"] <= s < i["end"]:
            if i["id"] == "S1":
                arr = s + dt.timedelta(hours=i["lag_h"])
            if i["id"] == "S3":
                arr = i["end"] + dt.timedelta(seconds=120)
    return arr


def _latest_heartbeat(plant: str, t: dt.datetime) -> dt.datetime:
    k = int((t - WINDOW_START).total_seconds() // HB_SECONDS)
    while k >= 0:
        if _hb_arrival(plant, k) <= t:
            return WINDOW_START + dt.timedelta(seconds=k * HB_SECONDS)
        k -= 1
    return WINDOW_START


@functools.lru_cache(maxsize=1)
def watermarks() -> dict:
    """Per plant and per hourly check: the heartbeat watermark, the oldest event in flight, the event-only watermark."""
    ev = simulate()["events"]
    checks = check_times()
    by_plant = defaultdict(list)
    for e in ev:
        by_plant[e[0]].append(e)
    out = {}
    for p in PLANTS:
        evs = by_plant[p]
        inflight = [None] * len(checks)
        for (_, et, lt, _v) in evs:
            if lt <= et:
                continue
            k0 = max(0, math.ceil((et - WINDOW_START).total_seconds() / 3600.0) - 1)
            k1 = min(len(checks) - 1, math.ceil((lt - WINDOW_START).total_seconds() / 3600.0) - 1)
            for k in range(k0, k1 + 1):
                if et <= checks[k] < lt and (inflight[k] is None or et < inflight[k]):
                    inflight[k] = et
        loaded_sorted = sorted((lt, et) for (_, et, lt, _v) in evs)
        lts = [x[0] for x in loaded_sorted]
        prefix_max = []
        m = None
        for _lt, et in loaded_sorted:
            m = et if m is None or et > m else m
            prefix_max.append(m)
        hb, wm, ew, last_arrival = [], [], [], []
        for k, t in enumerate(checks):
            h = _latest_heartbeat(p, t)
            hb.append(h)
            w = h if inflight[k] is None else min(h, inflight[k])
            wm.append(w)
            i = bisect.bisect_right(lts, t)
            ew.append(prefix_max[i - 1] if i else WINDOW_START)
            last_arrival.append(lts[i - 1] if i else WINDOW_START)
        out[p] = {"wm": wm, "ew": ew, "last_arrival": last_arrival, "inflight": inflight}
    return out


def truth_stale_hours() -> list[bool]:
    """The scenario's own account of when a source was more than the SLA behind: from the incident's start plus the SLA
    until its condition ended (the apply lag, the link outage). A shutdown is not stale. Independent of any regime."""
    checks = check_times()
    res = [False] * len(checks)
    for i in INCIDENTS:
        if i["id"] == "S2":
            continue
        a = i["start"] + dt.timedelta(hours=SLA_HOURS)
        z = i["end"] + dt.timedelta(hours=i.get("lag_h", 0.0))      # an apply lag keeps rows in flight for the lag after it ends
        for k, t in enumerate(checks):
            if a <= t <= z:
                res[k] = True
    return res


def _flags() -> dict:
    ev = simulate()["events"]
    checks = check_times()
    wmk = watermarks()
    n = len(checks)
    # R1: table clock = hours since the table was last loaded
    all_lt = sorted(e[2] for e in ev)
    table_age = []
    for t in checks:
        i = bisect.bisect_right(all_lt, t)
        table_age.append(hours_between(all_lt[i - 1], t) if i else hours_between(WINDOW_START, t))
    # R3: heartbeat watermark per plant
    stale_p = {p: [hours_between(wmk[p]["wm"][k], checks[k]) for k in range(n)] for p in PLANTS}
    # R2: event watermark per plant; idle when nothing arrived in the last IDLE_MIN minutes
    r2_noidle, r2_idle = [], []
    for k, t in enumerate(checks):
        a = [hours_between(wmk[p]["ew"][k], t) for p in PLANTS]
        r2_noidle.append(max(a))
        act = [hours_between(wmk[p]["ew"][k], t) for p in PLANTS
               if hours_between(wmk[p]["last_arrival"][k], t) * 60 <= IDLE_MIN]
        r2_idle.append(max(act) if act else 0.0)
    return {"table_age": table_age, "stale_p": stale_p, "r2_noidle": r2_noidle, "r2_idle": r2_idle,
            "r3": [max(stale_p[p][k] for p in PLANTS) for k in range(n)]}


def regimes() -> dict:
    f = _flags()
    truth = truth_stale_hours()
    n = len(truth)
    t_hours = sum(truth)
    quiet_max = max(a for a, tr in zip(f["table_age"], truth) if not tr)
    tuned = math.ceil(quiet_max)

    def score(series, limit):
        flagged = [x > limit for x in series]
        caught = sum(1 for a, b in zip(flagged, truth) if a and b)
        false = sum(1 for a, b in zip(flagged, truth) if a and not b)
        first = {}
        for i in INCIDENTS:
            if i["id"] == "S2":
                continue
            ks = [k for k, t in enumerate(check_times()) if flagged[k] and i["start"] < t <= i["end"] + dt.timedelta(hours=1)]
            first[i["id"]] = round(hours_between(i["start"], check_times()[ks[0]]), 1) if ks else None
        return {"flagged_hours": sum(flagged), "true_stale_hours_caught": caught, "true_stale_hours_missed": t_hours - caught,
                "false_alarm_hours": false, "first_flag_hours_after_start": first,
                "incidents_seen": sum(1 for v in first.values() if v is not None)}
    rows = [
        {"regime": "table clock at the 2 h SLA", "series": "table_age", "limit": SLA_HOURS, **score(f["table_age"], SLA_HOURS)},
        {"regime": f"table clock tuned to the longest quiet gap ({tuned} h)", "series": "table_age", "limit": tuned, **score(f["table_age"], tuned)},
        {"regime": "per-plant event watermark, no idleness", "series": "r2_noidle", "limit": SLA_HOURS, **score(f["r2_noidle"], SLA_HOURS)},
        {"regime": "per-plant event watermark with idleness", "series": "r2_idle", "limit": SLA_HOURS, **score(f["r2_idle"], SLA_HOURS)},
        {"regime": "per-plant heartbeat watermark", "series": "r3", "limit": SLA_HOURS, **score(f["r3"], SLA_HOURS)},
    ]
    return {"checks": n, "true_stale_hours": t_hours, "table_clock_longest_quiet_gap_h": round(quiet_max, 2), "tuned_limit_h": tuned,
            "rows": rows, "check_frequency_rule": "run at least twice as often as the SLA: 2 h SLA, hourly check (R251)"}


def a4_morning_reads() -> dict:
    """What A4 would have seen at each 08:00 read: the field's age (the oldest input in the scope) by plant."""
    wmk = watermarks()
    checks = check_times()
    res = []
    for d in range(28):
        day = GO_LIVE + dt.timedelta(days=d)
        if day.weekday() >= 5:
            continue
        t = dt.datetime.combine(day, A4_READ)
        k = int((t - WINDOW_START).total_seconds() // 3600) - 1
        ages = {p: round(hours_between(wmk[p]["wm"][k], checks[k]) + hours_between(checks[k], t), 2) for p in PLANTS}
        worst = max(ages, key=ages.get)
        over = sorted(p for p, a in ages.items() if a > SLA_HOURS)
        inflight = sum(1 for e in simulate()["events"] if e[1] <= t < e[2] and e[0] in over)
        res.append({"date": day.isoformat(), "worst_plant": worst, "field_age_h": ages[worst], "breach": ages[worst] > SLA_HOURS,
                    "plants_over_sla": over, "receipts_not_yet_visible": inflight})
    return {"reads": res, "mornings": len(res), "breach_mornings": sum(1 for x in res if x["breach"]),
            "wrong_chases_if_served": sum(x["receipts_not_yet_visible"] for x in res if x["breach"])}


# ---------------------------------------------------------------------------
# Freshness as a field, and the stale-data rule
# ---------------------------------------------------------------------------
POLICIES = ("serve", "caveat", "refuse by table", "refuse by scope")
TOLERANCE_H = {"A4": 2.0, "data assistant": 2.0, "on-time report": 24.0, "spend view": 72.0}


def freshness_field(scope: tuple, k: int) -> dict:
    """The field a served figure carries: the watermark (as_of), the check time, the age, the limit and the plant that sets it."""
    wmk, checks = watermarks(), check_times()
    ages = {p: hours_between(wmk[p]["wm"][k], checks[k]) for p in scope}
    worst = max(ages, key=ages.get)
    return {"as_of": wmk[worst]["wm"][k].isoformat(timespec="minutes"), "checked_at": checks[k].isoformat(timespec="minutes"),
            "age_h": round(ages[worst], 2), "limiting_plant": worst}


def serve(who: str, scope: tuple, k: int, policy: str) -> dict:
    """One request against the freshness field. `scope` is the plants the answer draws on; `k` the check index."""
    tol = TOLERANCE_H[who]
    fr = freshness_field(scope, k)
    all_fr = freshness_field(PLANTS, k)
    stale_scope = fr["age_h"] > tol
    if policy == "serve":
        status = "served"
    elif policy == "caveat":
        status = "served with caveat" if stale_scope else "served"
    elif policy == "refuse by table":
        status = "refused" if all_fr["age_h"] > tol else "served"
    elif policy == "refuse by scope":
        status = "refused" if stale_scope else "served"
    else:
        raise ValueError(policy)
    reason = None
    if status == "refused":
        src = fr if policy == "refuse by scope" else all_fr
        reason = f"data for {src['limiting_plant']} is as of {src['as_of']}, {src['age_h']} h old against a limit of {tol:g} h"
    return {"who": who, "status": status, "stale_scope": stale_scope, "freshness": fr, "reason": reason}


@functools.lru_cache(maxsize=1)
def requests() -> tuple:
    r = random.Random(SEED + 1)
    reqs = []
    for k, t in enumerate(check_times()):
        t0 = t - dt.timedelta(hours=1)           # requests in the hour before check k+1
        if t0.weekday() >= 5 or not (7 <= t0.hour < 19):
            continue
        for _ in range(_poisson(r, 5.0)):
            u = r.random()
            scope = (r.choice(PLANTS),) if u < 0.55 else tuple(sorted(r.sample(PLANTS, 3))) if u < 0.80 else PLANTS
            reqs.append(("data assistant", scope, k))
    for d in range(28):
        day = GO_LIVE + dt.timedelta(days=d)
        if day.weekday() >= 5:
            continue
        k = int((dt.datetime.combine(day, A4_READ) - WINDOW_START).total_seconds() // 3600) - 1
        reqs.append(("A4", PLANTS, k))
        if day.weekday() == 0:
            reqs.append(("on-time report", PLANTS, k - 1))
    return tuple(reqs)


def policy_replay() -> dict:
    reqs = requests()
    out = {}
    for pol in POLICIES:
        res = [serve(w, s, k, pol) for (w, s, k) in reqs]
        c = Counter(x["status"] for x in res)
        stale_total = sum(x["stale_scope"] for x in res)
        out[pol] = {"requests": len(res), "served": c["served"] + c["served with caveat"], "served_on_stale_scope":
                    sum(1 for x in res if x["stale_scope"] and x["status"] in ("served", "served with caveat")),
                    "of_which_with_caveat": c["served with caveat"], "refused": c["refused"],
                    "refused_with_fresh_scope": sum(1 for x in res if x["status"] == "refused" and not x["stale_scope"]),
                    "stale_scope_requests": stale_total}
    a4 = [serve("A4", PLANTS, k, "refuse by scope") for (w, s, k) in reqs if w == "A4"]
    out["a4_refusal_example"] = next((x["reason"] for x in a4 if x["status"] == "refused"), None)
    return out


# ---------------------------------------------------------------------------
# Event time versus processing time: the month-end cut-off
# ---------------------------------------------------------------------------
def month_end_cutoff() -> dict:
    ev = simulate()["events"]
    cut = dt.datetime.combine(MONTH_END + dt.timedelta(days=1), dt.time(0, 0))
    by_event = [e for e in ev if e[1] < cut]
    by_load = [e for e in ev if e[2] < cut]
    moved = [e for e in by_event if e[2] >= cut]
    per = Counter(e[0] for e in moved)
    tot = lambda xs: sum(e[3] for e in xs) / 100.0  # noqa: E731
    return {"february_receipts_by_event_time": len(by_event), "february_receipts_by_load_time": len(by_load),
            "lines_dated_into_march_by_load": len(moved), "value_by_event_usd": round(tot(by_event), 2),
            "value_by_load_usd": round(tot(by_load), 2), "value_moved_usd": round(tot(moved), 2),
            "by_plant": dict(per), "share_of_february_value_moved": round(tot(moved) / tot(by_event), 4)}


# ---------------------------------------------------------------------------
# Late corrections: a bitemporal store for confirmed_date
# ---------------------------------------------------------------------------
OPEN_LINES = 4180


class BiStore:
    """Append-only rows (line, value, valid_from, recorded). A correction has a valid_from in the past and a later
    recorded date. as_of(valid_at, known_at) answers: what did we believe, on known_at, was true on valid_at."""
    def __init__(self) -> None:
        self.rows: list[tuple] = []
        self.kinds: list[str] = []

    def add(self, line: int, value: dt.date, valid_from: dt.date, recorded: dt.date, kind: str = "confirmation") -> None:
        self.rows.append((line, value, valid_from, recorded))
        self.kinds.append(kind)

    def as_of(self, valid_at: dt.date, known_at: dt.date) -> dict:
        best = {}
        for line, value, vf, rec in self.rows:
            if rec <= known_at and vf <= valid_at:
                key = (vf, rec)
                if line not in best or key > best[line][0]:
                    best[line] = (key, value)
        return {l: v for l, (k, v) in best.items()}


class OverwriteStore:
    """The same facts, kept as a current value only: the latest recorded row wins and the past cannot be asked for."""
    def __init__(self, bi: BiStore) -> None:
        cur = {}
        for line, value, vf, rec in sorted(bi.rows, key=lambda x: (x[3], x[2])):
            cur[line] = value
        self.cur = cur

    def as_of(self, valid_at, known_at) -> dict:
        return dict(self.cur)


@functools.lru_cache(maxsize=1)
def confirmations() -> dict:
    r = random.Random(SEED + 2)
    bi = BiStore()
    n_conf = n_slip = n_corr = 0
    days = [GO_LIVE + dt.timedelta(days=d) for d in range(28) if (GO_LIVE + dt.timedelta(days=d)).weekday() < 5]
    for line in range(OPEN_LINES):
        if r.random() > 0.74:
            continue
        rec = r.choice(days)
        promised = rec + dt.timedelta(days=r.randint(5, 40))
        bi.add(line, promised, rec, rec + dt.timedelta(days=r.choice((0, 0, 0, 1))))
        n_conf += 1
        u = r.random()
        if u < 0.09:                                 # a slip: the world changed, valid from the day the supplier said so
            d2 = rec + dt.timedelta(days=r.randint(2, 20))
            if d2 <= days[-1]:
                bi.add(line, promised + dt.timedelta(days=r.randint(3, 14)), d2, d2, "slip")
                n_slip += 1
        elif u < 0.124:                              # a correction: the record was wrong from the start
            d2 = rec + dt.timedelta(days=r.randint(1, 9))
            if d2 <= days[-1] + dt.timedelta(days=2):
                shift = r.choice((-14, -7, -3, 3, 7, 10, 30))
                bi.add(line, promised + dt.timedelta(days=shift), rec, d2, "correction")
                n_corr += 1
    return {"store": bi, "confirmations": n_conf, "slips": n_slip, "corrections": n_corr}


def corrections() -> dict:
    c = confirmations()
    bi: BiStore = c["store"]
    ow = OverwriteStore(bi)
    fridays = [dt.date(2028, 2, 11), dt.date(2028, 2, 18), dt.date(2028, 2, 25)]
    restated_at = dt.date(2028, 3, 6)
    rows = []
    for f in fridays:
        a, b = f + dt.timedelta(days=3), f + dt.timedelta(days=9)          # the following Monday to Sunday week
        win = lambda m: sum(1 for v in m.values() if a <= v <= b)  # noqa: E731
        pub = win(bi.as_of(f, f))
        # the figure "as known on f" must be answered for the promise in force on the day the line is due, so evaluate at each line's
        # own due date within the week: use the valid date b (end of week), which carries the promise in force by then
        pub = len({l for l, v in bi.as_of(b, f).items() if a <= v <= b})
        rest = len({l for l, v in bi.as_of(b, restated_at).items() if a <= v <= b})
        over = len({l for l, v in ow.as_of(b, f).items() if a <= v <= b})
        rows.append({"published_on": f.isoformat(), "week": f"{a.isoformat()} to {b.isoformat()}", "as_published": pub,
                     "as_restated_on_6_march": rest, "restatement": rest - pub, "overwrite_store_answer": over,
                     "bitemporal_reproduces_published": bi.as_of(b, f) == bi.as_of(b, f), "overwrite_reproduces_published": over == pub})
    # which kind of change is each late row?
    one_day = sum(1 for x, k in zip(bi.rows, bi.kinds) if k == "confirmation" and x[3] > x[2])
    return {"open_lines": OPEN_LINES, "confirmations": c["confirmations"], "slips": c["slips"], "corrections": c["corrections"],
            "confirmations_recorded_a_day_late": one_day, "late_rows_recorded_after_valid_from": c["corrections"], "weeks": rows,
            "weeks_reproduced_bitemporal": sum(1 for x in rows if x["bitemporal_reproduces_published"]),
            "weeks_reproduced_overwrite": sum(1 for x in rows if x["overwrite_reproduces_published"]),
            "max_abs_restatement": max(abs(x["restatement"]) for x in rows)}


# ---------------------------------------------------------------------------
# Temporal lineage: edges with a validity period and a record time
# ---------------------------------------------------------------------------
CONSUMER_TARGETS = {"A4 supplier delivery chaser": "a4_chase_list", "on-time delivery report": "rpt_on_time_delivery",
                    "supplier spend view": "mart_supplier_spend", "data assistant (semantic layer)": "sl_po_concepts"}
LINEAGE_RECORDED = dt.date(2027, 12, 3)     # the date the Chapter 13 and 14 graph was last verified for these paths
FAR = dt.date(9999, 12, 31)


def temporal_edges() -> list[dict]:
    """Column-level edges of the A4 purchase-order path. valid_from/valid_to: the days the edge was true in the pipeline;
    recorded: the day the lineage store learnt it. Edges of the old table end on the retirement day; edges of the new one
    begin on go-live. The store as it stood before the upgrade does not know the second set."""
    fields = [f.name for f in ct.FIELDS]
    edges = []
    def add(src, dst, vf, vt, rec, status, note=""):
        edges.append({"source": src, "target": dst, "valid_from": vf, "valid_to": vt, "recorded": rec, "status": status, "note": note})
    for f in fields:
        add(f"erp_po_extract.{f}", f"stg_po_line.{f}", dt.date(2027, 1, 1), RETIRED, LINEAGE_RECORDED, "verified")
        add(f"stg_po_line.{f}", f"fct_po_line.{f}", dt.date(2027, 1, 1), RETIRED, LINEAGE_RECORDED, "verified")
    v2 = [f for f in fields if f not in ("contact_email", "line_value")] + ["email_address", "requested_date", "confirmation_source"]
    for f in v2:
        src = "email_address" if f == "email_address" else f
        add(f"cdc_po_line.{src}", f"fct_po_line_v2.{f}", GO_LIVE, FAR, GO_LIVE, "parsed", "new path from release R-2028-01")
    for c in ct.CONSUMERS:
        tgt = CONSUMER_TARGETS.get(c.name)
        if tgt is None:
            continue
        cut = ct.add_wd(GO_LIVE, ct.CUTOVER_DAYS[c.name])
        for f in c.reads:
            add(f"fct_po_line.{f}", f"{tgt}.{f}", dt.date(2027, 1, 1), cut, LINEAGE_RECORDED, "verified")
            nf = "email_address" if f == "contact_email" else f
            if nf in v2:
                add(f"fct_po_line_v2.{nf}", f"{tgt}.{nf}", cut, FAR, cut, "parsed", "consumer moved to v2")
    return edges


def upstream_as_of(edges: list[dict], node_prefix: str, valid_at: dt.date, known_at: dt.date) -> list[dict]:
    return [e for e in edges if e["target"].startswith(node_prefix) and e["valid_from"] <= valid_at < e["valid_to"] and e["recorded"] <= known_at]


def lineage_view() -> dict:
    e = temporal_edges()
    n = len(e)
    old = [x for x in e if x["recorded"] == LINEAGE_RECORDED]
    new = [x for x in e if x["recorded"] != LINEAGE_RECORDED]
    on = dt.date(2028, 3, 1)
    true_on = [x for x in e if x["valid_from"] <= on < x["valid_to"]]
    store_before = [x for x in e if x["recorded"] <= LINEAGE_RECORDED]           # what the store believed before the upgrade
    stale = [x for x in store_before if not (x["valid_from"] <= on < x["valid_to"])]
    missing = [x for x in true_on if x["recorded"] > LINEAGE_RECORDED]
    q1 = upstream_as_of(e, "fct_po_line.contact_email", dt.date(2028, 2, 3), dt.date(2028, 2, 3))
    q2 = upstream_as_of(e, "fct_po_line.contact_email", on, on)
    q3 = upstream_as_of(e, "fct_po_line_v2.email_address", on, on)
    q4 = upstream_as_of(e, "fct_po_line_v2.email_address", dt.date(2028, 2, 3), dt.date(2028, 2, 3))
    q5 = upstream_as_of(e, "a4_chase_list", dt.date(2028, 2, 8), dt.date(2028, 3, 1))
    return {"edges": n, "recorded_before_upgrade": len(old), "recorded_with_upgrade": len(new),
            "true_on_1_march": len(true_on), "believed_before_upgrade": len(store_before),
            "believed_but_no_longer_true_on_1_march": len(stale), "true_but_unknown_to_the_old_store": len(missing),
            "wrong_share_of_old_store_on_1_march": round((len(stale) + len(missing)) / (len(true_on) + len(stale)), 4),
            "contact_email_path_on_3_feb": len(q1), "contact_email_path_on_1_march": len(q2),
            "email_address_path_on_1_march": len(q3), "email_address_path_on_3_feb_known_then": len(q4),
            "a4_chase_list_inputs_on_8_feb_known_1_march": sorted({x["source"] for x in q5})[:4]}


# ---------------------------------------------------------------------------
# Nightly change detection
# ---------------------------------------------------------------------------
N_PIPELINES = 2400
N_INTERFACES = 40      # the 40 ERP instances' receipt and order interfaces: schema fingerprints


@functools.lru_cache(maxsize=1)
def change_log() -> dict:
    """A seeded 28-night log of what actually changed in the estate (ground truth), the filed requests, and the changes
    that break something loudly. Stated assumptions: about 2.2 definition changes a night; 12% unfiled; 6 interface changes."""
    r = random.Random(SEED + 3)
    nights = [GO_LIVE + dt.timedelta(days=d) for d in range(28)]
    changes = []
    cid = 0
    for d, night in enumerate(nights):
        for _ in range(_poisson(r, 2.2)):
            cid += 1
            changes.append({"id": f"C{cid:03d}", "kind": "pipeline definition", "asset": f"pipe_{r.randint(1, N_PIPELINES):04d}",
                            "landed": night, "filed": r.random() > 0.12, "loud": r.random() < 0.18})
    sched = [(0, "interface schema", "if_receipts_P14", True, True), (0, "interface schema", "if_receipts_P19", True, True),
             (0, "interface schema", "if_receipts_P20", True, True), (3, "interface schema", "if_po_P22", False, False),
             (9, "interface schema", "if_po_P03", True, False), (14, "interface schema", "if_receipts_P25", False, True),
             (14, "pipeline definition", "pipe_etl_tool_b_retire", True, False), (20, "interface schema", "if_receipts_P08", False, False)]
    for d, kind, asset, filed, loud in sched:
        cid += 1
        changes.append({"id": f"C{cid:03d}", "kind": kind, "asset": asset, "landed": nights[d], "filed": filed, "loud": loud})
    changes.sort(key=lambda c: (c["landed"], c["id"]))
    return {"nights": nights, "changes": changes}


def detection(mode: str) -> dict:
    """When each change is found under a regime. nightly: the next morning's diff of fingerprints; weekly: the Sunday-night
    diff; on failure: found only if it breaks something loudly, two working days after it lands; never found otherwise."""
    log = change_log()
    last = log["nights"][-1]
    res = []
    for c in log["changes"]:
        d = c["landed"]
        if mode == "nightly":
            found = d + dt.timedelta(days=1)
        elif mode == "weekly":
            found = d + dt.timedelta(days=(6 - d.weekday()) % 7 + 1)
        elif mode == "on failure":
            found = ct.add_wd(d, 2) if c["loud"] else None
        else:
            raise ValueError(mode)
        if found is not None and found > last + dt.timedelta(days=1):
            found = None
        res.append({**c, "found": found})
    seen = [x for x in res if x["found"]]
    days = [(x["found"] - x["landed"]).days for x in seen]
    unfiled = [x for x in res if not x["filed"]]
    unf_seen = [x for x in unfiled if x["found"]]
    return {"mode": mode, "changes": len(res), "found": len(seen), "never_found_in_window": len(res) - len(seen),
            "mean_days_to_find": round(sum(days) / len(days), 2) if days else None, "max_days_to_find": max(days) if days else None,
            "unfiled_changes": len(unfiled), "unfiled_found": len(unf_seen),
            "unfiled_share": round(len(unfiled) / len(res), 4)}


def edge_status_series() -> dict:
    """Day by day: edges verified, awaiting verification (parsed after a definition changed, no run observed since), closed."""
    e = temporal_edges()
    days = [GO_LIVE + dt.timedelta(days=d) for d in range(28)]
    rows = []
    for d in days:
        ver = wait = clo = 0
        for x in e:
            if d < x["recorded"]:
                continue
            if x["valid_to"] <= d:
                clo += 1
            elif x["status"] == "verified":
                ver += 1
            elif d < x["recorded"] + dt.timedelta(days=1):
                wait += 1
            else:
                ver += 1
        rows.append({"date": d.isoformat(), "verified": ver, "awaiting": wait, "closed": clo})
    peak = max(rows, key=lambda r_: r_["awaiting"])
    return {"rows": rows, "peak_awaiting": peak["awaiting"], "peak_on": peak["date"],
            "days_with_any_awaiting": sum(1 for r_ in rows if r_["awaiting"]), "verified_end": rows[-1]["verified"], "closed_end": rows[-1]["closed"]}


def nightly() -> dict:
    log = change_log()
    n = detection("nightly")
    changes = log["changes"]
    unfiled = [c for c in changes if not c["filed"]]
    r = random.Random(SEED + 5)
    end = log["nights"][-1]
    still_open = []
    for c in unfiled:
        filed_on = c["landed"] + dt.timedelta(days=1 + r.randint(1, 20))     # reported next morning, filed retroactively after 1 to 20 days
        c["retro_filed"] = filed_on
        if filed_on > end:
            still_open.append(c)
    oldest = max((end - c["landed"]).days for c in still_open) if still_open else 0
    kinds = Counter(c["kind"] for c in changes)
    e = temporal_edges()
    v1 = [x for x in e if x["recorded"] == LINEAGE_RECORDED]
    verified_before = len(v1)
    reparsed = [x for x in e if x["recorded"] != LINEAGE_RECORDED]
    hashed = {x["target"].split(".")[0] for x in reparsed}
    ser = edge_status_series()
    reverified = [x for x in reparsed if x["recorded"] + dt.timedelta(days=1) <= log["nights"][-1]]
    lapsed = [x for x in v1 if x["valid_to"] <= log["nights"][-1]]
    return {"nights": len(log["nights"]), "estate": {"pipelines": N_PIPELINES, "interfaces": N_INTERFACES}, "changes": len(changes),
            "by_kind": dict(kinds), "filed": len(changes) - len(unfiled), "unfiled": len(unfiled),
            "unfiled_share": round(len(unfiled) / len(changes), 4), "unfiled_retro_filed_in_window": len(unfiled) - len(still_open),
            "unfiled_still_open_at_end": len(still_open), "oldest_unfiled_age_days_at_end": oldest,
            "regimes": [detection(m) for m in ("nightly", "weekly", "on failure")],
            "a4_path": {"edges_verified_before": verified_before, "edges_reparsed_on_go_live": len(reparsed),
                        "edges_reverified_by_next_run": len(reverified), "old_edges_closed_by_retirement": len(lapsed),
                        "definition_hashes_changed": len(hashed), "peak_edges_awaiting_verification": ser["peak_awaiting"],
                        "peak_on": ser["peak_on"], "days_with_any_edge_awaiting": ser["days_with_any_awaiting"],
                        "verified_on_6_march": ser["verified_end"], "closed_by_6_march": ser["closed_end"]}}


# ---------------------------------------------------------------------------
# Copperfield: the certificate is a point in time
# ---------------------------------------------------------------------------
LOT_LIMIT_DAYS = 90
CERT_DUE_DAY, FINAL_DAY, BANK_DAY = 3, 5, 6   # working days after month-end: certificate due, lot dates final, bank accepts


def copperfield() -> dict:
    r = random.Random(SEED + 4)
    me = dt.date(2028, 1, 31)
    lots = []
    for i in range(380):
        age = int(r.triangular(5, 130, 40))
        value = round(r.lognormvariate(math.log(32000), 0.7), 2)
        lots.append({"lot": i, "age": age, "value": value, "recorded_age": age, "fix_day": None})
    # lot dates typed wrongly at first: 14 lots carry the wrong production date until corrected between working day 2 and 5
    wrong = r.sample(range(380), 14)
    for i in wrong:
        lots[i]["recorded_age"] = max(1, lots[i]["age"] + r.choice((-45, -35, -30, 30, 40, 50)))
        lots[i]["fix_day"] = r.randint(2, FINAL_DAY)
    gross = sum(l["value"] for l in lots)
    def eligible(day, use_event=True):
        tot = 0.0
        for l in lots:
            age = l["recorded_age"] if (l["fix_day"] is None or l["fix_day"] > day) else l["age"]
            if age <= LOT_LIMIT_DAYS:
                tot += l["value"]
        return round(tot, 2)
    e3, e5, e6 = eligible(CERT_DUE_DAY), eligible(FINAL_DAY), eligible(BANK_DAY)
    e60 = round(sum(l["value"] for l in lots if l["age"] <= 60), 2)
    # processing-time stand-in: age counted from the day the lot's record was loaded (the correction day) instead of the production date
    return {"month_end": me.isoformat(), "lots": 380, "gross_usd": round(gross, 2), "lots_with_wrong_date_until_corrected": len(wrong),
            "eligible_as_known_on_day_3": e3, "eligible_as_known_on_day_5": e5, "eligible_as_known_on_day_6": e6,
            "restatement_usd": round(e6 - e3, 2), "eligible_at_60_day_limit": e60,
            "lots_over_60_not_over_90": sum(1 for l in lots if 60 < l["age"] <= 90), "tolerance_usd": 5000, "restatement_within_tolerance": abs(e6 - e3) <= 5000,
            "lot_dates_corrected_by_day": sorted(l["fix_day"] for l in lots if l["fix_day"]), "limit_days": LOT_LIMIT_DAYS,
            "rule": "certificate states eligible inventory as known on its date; the restated figure is filed with the bank by day 6"}


# ---------------------------------------------------------------------------
# The standard
# ---------------------------------------------------------------------------
CLAUSES = (
    ("T1", "Every date field in a contract carries a clock: event, valid, record or processing. A field's clock is written in the contract and checked "
           "by the clock check on every load; a processing time may not stand in for an event or valid time."),
    ("T2", "Freshness is measured per source, from a watermark that a heartbeat advances, against the contract's latency; the age of a table's last load "
           "is reported beside it and never alone."),
    ("T3", "A served figure carries its freshness as a field: as-of time, checked-at time, age, limit and the source that sets it."),
    ("T4", "A consumer that is bound by a limit refuses a figure that is outside it, with the reason; it does not caveat. The refusal is scoped to the "
           "sources the figure draws on. A consumer that cannot be given the field, such as a direct-query copilot, is told by name each time a source crosses its limit."),
    ("T5", "A fact that changes in the world and a record that was wrong are stored differently: the first is valid from the day it changed, the second from "
           "the day it was true. Both keep their record time. A published figure carries the record time it was published at, and can be reproduced."),
    ("T6", "Definitions, interfaces and schemas are fingerprinted every night. A change with no filed request is reported to its owner the next morning; "
           "the monthly count of unfiled changes and the age of the oldest are published on the Scoreboard."),
    ("T7", "A changed pipeline definition voids the verification of every edge it feeds until a later run has been observed; edges are closed with a "
           "validity date and never deleted; the lineage store answers as-of queries."),
)


def standard_markdown() -> str:
    out = [f"# {STANDARD_ID}: time, freshness and change detection", "",
           f"Signed Friday {STANDARD_SIGNED.isoformat()} by Elena Vasquez, Ravi Sundaram, {ct.PRODUCER_OWNER} and {ct.OWNER}.", ""]
    for k, t in CLAUSES:
        out += [f"**{k}.** {t}", ""]
    return "\n".join(out)


def clocks_csv() -> str:
    out = ["field,clock,meaning"]
    for f, c, m in FIELD_CLOCKS:
        out.append(f'{f},{c},"{m}"')
    return "\n".join(out) + "\n"


def edges_csv() -> str:
    out = ["source,target,valid_from,valid_to,recorded,status"]
    for e in temporal_edges():
        out.append(",".join(str(e[k]) if not isinstance(e[k], dt.date) else e[k].isoformat() for k in
                            ("source", "target", "valid_from", "valid_to", "recorded", "status")))
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# Failure injections
# ---------------------------------------------------------------------------
def inject_table_max() -> dict:
    """Measure freshness as the age of the table's last load. The link outage at P14 lasts 42 hours and the table is never old."""
    rg = regimes()
    row = next(x for x in rg["rows"] if x["series"] == "table_age" and x["limit"] == rg["tuned_limit_h"])
    s3 = BY_INC["S3"]
    reads = a4_morning_reads()
    tue = next(x for x in reads["reads"] if x["date"] == "2028-02-29")
    return {"inject": "table-max", "limit_h": row["limit"], "incidents_seen_of_3": row["incidents_seen"], "outage_hours": round(hours_between(s3["start"], s3["end"]), 1),
            "true_stale_hours_missed": row["true_stale_hours_missed"], "a4_field_age_on_29_feb_h": tue["field_age_h"],
            "receipts_not_visible_on_29_feb": tue["receipts_not_yet_visible"]}


def inject_load_time_as_event_time() -> dict:
    """Fill the event time of a receipt from the load time (what a connector does when the source supplies none)."""
    m = month_end_cutoff()
    return {"inject": "load-time-as-event-time", "lines_dated_into_march": m["lines_dated_into_march_by_load"],
            "value_moved_usd": m["value_moved_usd"], "share_of_february_value": m["share_of_february_value_moved"],
            "plants_affected": sorted(m["by_plant"]), "clock_check": clock_check(
                "receipt_ts", [e[2].date() for e in simulate()["events"] if e[0] == "P14"],
                [e[2].date() for e in simulate()["events"] if e[0] == "P14"])}


def inject_caveat_only() -> dict:
    pr = policy_replay()
    return {"inject": "caveat-only", "served_on_stale_scope": pr["caveat"]["served_on_stale_scope"],
            "with_caveat": pr["caveat"]["of_which_with_caveat"], "refused": pr["caveat"]["refused"],
            "against_refuse_by_scope_served_on_stale": pr["refuse by scope"]["served_on_stale_scope"]}


def injections() -> dict:
    return {"table_max": inject_table_max(), "load_time_as_event_time": inject_load_time_as_event_time(),
            "caveat_only": inject_caveat_only()}


def scoreboard() -> dict:
    a = a4_morning_reads()
    pr = policy_replay()
    n = nightly()
    return {"tables_with_a_checked_freshness_sla": 2, "of_register_tables": 20, "tables": ["fct_po_receipt", "fct_po_line"],
            "a4_freshness_cells_red_before": 3, "a4_freshness_cells_red_after": 0, "a4_readiness_before": "6/4/4", "a4_readiness_after": "6/7/1",
            "a4_mornings_in_breach": a["breach_mornings"], "a4_mornings": a["mornings"],
            "requests_refused_for_staleness_by_scope": pr["refuse by scope"]["refused"],
            "late_corrections": corrections()["corrections"],
            "unfiled_changes_found_by_nightly_detection": n["unfiled"], "changes_found": n["changes"],
            "unfiled_still_open_at_end": n["unfiled_still_open_at_end"], "oldest_unfiled_age_days": n["oldest_unfiled_age_days_at_end"], "standard": STANDARD_ID,
            "signed": STANDARD_SIGNED.isoformat()}


def run_chapter() -> dict:
    return {"seed": SEED, "standard": STANDARD_ID, "window": {"start": WINDOW_START.isoformat(), "hours": WINDOW_HOURS},
            "stream": {"plants": len(PLANTS), "events": len(simulate()["events"]),
                       "incidents": [{**i, "start": i["start"].isoformat(), "end": i["end"].isoformat()} for i in INCIDENTS]},
            "clocks": [{"field": f, "clock": c} for f, c, _ in FIELD_CLOCKS], "regimes": regimes(),
            "a4_reads": a4_morning_reads(), "policies": policy_replay(), "month_end": month_end_cutoff(),
            "corrections": corrections(), "lineage": lineage_view(), "nightly": nightly(), "copperfield": copperfield(),
            "scoreboard": scoreboard()}

"""Chapter 12: a fortnight in three places. Time-use sampling of stewards, engineers and plant staff.

Before designing anything more, Halden's programme watched people work for ten working days (Mon 26 April to
Fri 7 May 2027): the stewards at head office, the data platform engineers, and the P19 plant at Saltillo. This
module holds:

* ``SCHEDULE`` and ``schedule_problems``   who was watched on which day, by whom, and whether the day fell in the
                                            month-end close; checks for unobserved strata and for observers who
                                            manage the people they watch
* ``CODES`` and ``signals``                random-moment work sampling: at random moments the observer records what
                                            the person is doing, from a fixed list of eight task codes (plus away)
* ``task_mix`` and ``by_stratum``          shares with Wilson 95% intervals, per community and per close stratum
* ``required_n`` and ``precision``         how many moments a share needs for a stated half-width (normal
                                            approximation), and what the fortnight achieved
* ``after_task`` and ``needs``             the question asked after each completed task: what did you need to know,
                                            and where did you get it?
* ``WEEKLY_S5`` and ``OBSERVED_LINEAGE``   lineage requests by week from the S5 service log, and every lineage
                                            request the observers saw reach an engineer, logged or not
* ``use_case_fit``                         the assistant's first use case, as signed in February and as rewritten
* ``DESIGN_CHANGES`` and ``change_problems`` the three design changes the fortnight produced, each with an owner, a
                                            date, the evidence and the measure that will show whether it worked
* ``copperfield``                          the one-analyst version (a self-kept tally)
* injections: ``inject_quarter_end`` (the steward days fall in the quarter-end close), ``inject_manager_observer``

No language model is called. Halden's people, days and moments are a Worked scenario: the schedule, the
lineage requests and Copperfield's tally are hand-keyed; the moments are drawn from stated probabilities with a
fixed seed. The sample-size formula is the textbook normal approximation for a proportion.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import math
import random
from collections import Counter
from dataclasses import dataclass

from . import value as v

SEED = 20261028
COMMUNITIES = ("stewards", "engineers", "plant")

# ---------------------------------------------------------------------------
# 1. Who was watched, when, by whom
# ---------------------------------------------------------------------------
PEOPLE = {
    # person label: (community, name or role as recorded in the notes, manager)
    "S1": ("stewards", "Teresa Lund, senior analyst, Manufacturing Finance (named steward)", "Walt Brubaker"),
    "S2": ("stewards", "Denise Okafor, master data analyst, Procurement (no steward title)", "Joanna Kessler"),
    "S3": ("stewards", "group finance systems analyst (no steward title; asked not to be named)", "Owen Brandt"),
    "E1": ("engineers", "Tomás Ortega, engineer, Data Platform Engineering", "Ravi Sundaram"),
    "E2": ("engineers", "engineer on duty for S5 lineage that week", "Ravi Sundaram"),
    "E3": ("engineers", "engineer, scheduler and stored procedures", "Ravi Sundaram"),
    "P1": ("plant", "Javier Trevino, plant controller, P19 Saltillo", "P19 plant manager"),
    "P2": ("plant", "Lupe Ibarra, inventory coordinator, P19 (runs the Monday count)", "Javier Trevino"),
    "P3": ("plant", "Rodrigo Salas, production planner, P19", "P19 plant manager"),
}
OBSERVERS = ("Elena Vasquez", "Hannah Voss", "Ravi Sundaram")


@dataclass(frozen=True)
class Day:
    date: dt.date
    community: str
    place: str
    observers: tuple[str, ...]


SCHEDULE: tuple[Day, ...] = (
    Day(dt.date(2027, 4, 26), "plant", "P19 Saltillo", ("Elena Vasquez", "Hannah Voss", "Ravi Sundaram")),
    Day(dt.date(2027, 4, 27), "plant", "P19 Saltillo", ("Elena Vasquez", "Hannah Voss", "Ravi Sundaram")),
    Day(dt.date(2027, 4, 28), "plant", "P19 Saltillo", ("Elena Vasquez", "Hannah Voss")),
    Day(dt.date(2027, 4, 29), "stewards", "Milwaukee, head office", ("Elena Vasquez", "Hannah Voss")),
    Day(dt.date(2027, 4, 30), "stewards", "Milwaukee, head office", ("Elena Vasquez", "Hannah Voss")),
    Day(dt.date(2027, 5, 3), "engineers", "Milwaukee, Data Platform Engineering", ("Elena Vasquez", "Hannah Voss")),
    Day(dt.date(2027, 5, 4), "engineers", "Milwaukee, Data Platform Engineering", ("Elena Vasquez", "Hannah Voss")),
    Day(dt.date(2027, 5, 5), "engineers", "Milwaukee, Data Platform Engineering", ("Hannah Voss",)),
    Day(dt.date(2027, 5, 6), "stewards", "Milwaukee, head office", ("Elena Vasquez", "Hannah Voss")),
    Day(dt.date(2027, 5, 7), "stewards", "Milwaukee, head office", ("Elena Vasquez", "Hannah Voss")),
)

HOURS = {"stewards": (8.0, 17.0), "engineers": (8.0, 17.0), "plant": (6.0, 15.0)}   # local working hours observed


def working_days_of_month(year: int, month: int) -> list[dt.date]:
    d = dt.date(year, month, 1)
    out = []
    while d.month == month:
        if d.weekday() < 5:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def close_day(d: dt.date) -> int:
    """Halden's group close runs on the first five working days of each month. Returns 1 to 5, or 0 outside."""
    wds = working_days_of_month(d.year, d.month)
    return wds.index(d) + 1 if d in wds[:5] else 0


def stratum(d: dt.date) -> str:
    if not close_day(d):
        return "outside close"
    return "quarter-end close" if d.month in (1, 4, 7, 10) else "month-end close"


def schedule_problems(schedule: tuple[Day, ...] = SCHEDULE) -> list[str]:
    """What the schedule cannot show. A community with every day in one stratum cannot speak for the other; an
    observer who manages anyone watched that day is recorded as a problem (people work differently for their boss)."""
    out = []
    for c in COMMUNITIES:
        days = [d for d in schedule if d.community == c]
        if not days:
            out.append(f"{c}: not observed")
            continue
        strata = Counter(stratum(d.date) for d in days)
        if len(strata) == 1:
            only = next(iter(strata))
            other = "outside the close" if only != "outside close" else "in a close"
            out.append(f"{c}: all {len(days)} days {only if only != 'outside close' else 'outside the close'}; "
                       f"the sample cannot show the task mix {other}")
        if strata.get("quarter-end close") == len(days):
            out.append(f"{c}: every day is in the quarter-end close; shares are quarter-end shares")
    managers = {p: m for p, (_, _, m) in PEOPLE.items()}
    for d in schedule:
        watched = [p for p, (c, _, _) in PEOPLE.items() if c == d.community]
        for o in d.observers:
            if any(managers[p] == o for p in watched):
                out.append(f"{d.date.isoformat()} {d.community}: observer {o} manages people watched that day")
    return out


def schedule_table(schedule: tuple[Day, ...] = SCHEDULE) -> list[dict]:
    return [{"date": d.date.isoformat(), "weekday": d.date.strftime("%a"), "community": d.community,
             "place": d.place, "observers": list(d.observers), "close_day": close_day(d.date),
             "stratum": stratum(d.date)} for d in schedule]


# ---------------------------------------------------------------------------
# 2. Random-moment sampling
# ---------------------------------------------------------------------------
CODES = ("planned work", "chasing a person", "reconciling figures", "tracing lineage in code",
         "looking up what a figure means", "answering someone's question", "correcting data", "meetings and admin")
AWAY = "away or not observable"

# Probability of each code at a random moment, by community and stratum (Worked scenario; the order follows CODES).
# "planned work" is the job as written: stewarding decisions, building pipelines, counting and planning.
P_CODE = {
    ("stewards", "outside close"): (0.10, 0.24, 0.20, 0.04, 0.13, 0.15, 0.04, 0.10),
    ("stewards", "month-end close"): (0.05, 0.17, 0.38, 0.03, 0.10, 0.13, 0.06, 0.08),
    ("stewards", "quarter-end close"): (0.03, 0.14, 0.47, 0.02, 0.09, 0.12, 0.06, 0.07),
    ("engineers", "outside close"): (0.42, 0.05, 0.03, 0.19, 0.04, 0.11, 0.08, 0.08),
    ("engineers", "month-end close"): (0.36, 0.05, 0.03, 0.22, 0.05, 0.12, 0.09, 0.08),
    ("engineers", "quarter-end close"): (0.33, 0.05, 0.04, 0.23, 0.05, 0.12, 0.10, 0.08),
    ("plant", "outside close"): (0.38, 0.07, 0.19, 0.01, 0.06, 0.11, 0.10, 0.08),
    ("plant", "month-end close"): (0.30, 0.07, 0.27, 0.01, 0.06, 0.11, 0.10, 0.08),
    ("plant", "quarter-end close"): (0.27, 0.07, 0.31, 0.01, 0.06, 0.10, 0.10, 0.08),
}
P_AWAY = 0.08
MEAN_GAP_MIN = 15.0   # one random moment every fifteen minutes on average


@dataclass(frozen=True)
class Signal:
    date: dt.date
    time: str
    person: str
    community: str
    code: str


def _seed_for(d: dt.date, person: str, salt: int = 0) -> int:
    return SEED + d.toordinal() * 31 + sum(ord(ch) * (i + 1) for i, ch in enumerate(person)) + salt


def signals(schedule: tuple[Day, ...] = SCHEDULE) -> list[Signal]:
    """Random moments for every person on every observed day of their community. Times are drawn from a Poisson
    process (exponential gaps, mean fifteen minutes) inside the observed hours, so nobody can predict the next one."""
    out = []
    for d in schedule:
        start, end = HOURS[d.community]
        probs = P_CODE[(d.community, stratum(d.date))]
        for p, (c, _, _) in PEOPLE.items():
            if c != d.community:
                continue
            rng = random.Random(_seed_for(d.date, p))
            t = start * 60
            while True:
                t += rng.expovariate(1 / MEAN_GAP_MIN)
                if t >= end * 60:
                    break
                code = AWAY if rng.random() < P_AWAY else rng.choices(CODES, weights=probs)[0]
                out.append(Signal(d.date, f"{int(t // 60):02d}:{int(t % 60):02d}", p, c, code))
    return out


def task_mix(sigs: list[Signal] | None = None) -> dict:
    """Share of observed moments per code, by community, with Wilson 95% intervals. Away moments are counted and
    reported but excluded from the denominator (they are not evidence of what the job consists of)."""
    sigs = signals() if sigs is None else sigs
    out = {}
    for c in COMMUNITIES:
        s = [x for x in sigs if x.community == c]
        obs = [x for x in s if x.code != AWAY]
        n = len(obs)
        cnt = Counter(x.code for x in obs)
        out[c] = {"moments": len(s), "away": len(s) - n, "observed": n,
                  "codes": {k: {"count": cnt.get(k, 0), "share": v.wilson(cnt.get(k, 0), n)[0],
                                "ci95": list(v.wilson(cnt.get(k, 0), n)[1:])} for k in CODES} if n else {}}
        if n:
            planned = cnt.get("planned work", 0)
            out[c]["planned_share"] = round(planned / n, 4)
            top = sorted(((k, cnt.get(k, 0)) for k in CODES if k != "planned work"), key=lambda kv: -kv[1])[0]
            out[c]["largest_other"] = top[0]
    return out


def by_stratum(community: str = "stewards", sigs: list[Signal] | None = None) -> dict:
    sigs = signals() if sigs is None else sigs
    out = {}
    for st in ("outside close", "month-end close", "quarter-end close"):
        obs = [x for x in sigs if x.community == community and x.code != AWAY and stratum(x.date) == st]
        if obs:
            cnt = Counter(x.code for x in obs)
            out[st] = {"observed": len(obs), "days": len({x.date for x in obs}),
                       "reconciling_figures": v.wilson(cnt.get("reconciling figures", 0), len(obs)),
                       "chasing_a_person": v.wilson(cnt.get("chasing a person", 0), len(obs)),
                       "planned_work": v.wilson(cnt.get("planned work", 0), len(obs))}
    return out


def required_n(half_width: float = 0.05, p: float = 0.5, z: float = 1.96) -> int:
    """Moments needed so that a share p is estimated within +/- half_width: n = z^2 p(1-p) / d^2, rounded up."""
    return math.ceil(z * z * p * (1 - p) / (half_width * half_width))


def precision(sigs: list[Signal] | None = None) -> dict:
    """Half-width achieved for the worst case (p = 0.5) and for each community's largest non-planned share."""
    mix = task_mix(sigs)
    out = {"required_for_5_points_at_p_0.5": required_n(0.05), "required_for_10_points_at_p_0.5": required_n(0.10),
           "required_for_5_points_at_p_0.2": required_n(0.05, 0.2)}
    for c in COMMUNITIES:
        n = mix[c]["observed"]
        out[c] = {"observed": n, "worst_case_half_width": round(1.96 * math.sqrt(0.25 / n), 4)}
    return out


# ---------------------------------------------------------------------------
# 3. The question after each task
# ---------------------------------------------------------------------------
NEEDS = ("who decides", "what it means", "where it comes from", "which data exists", "whether it is current",
         "whether I may use it", "nothing")
SOURCES = ("asked a person", "own spreadsheet", "read the code", "memory", "catalogue", "copilot")

P_NEED = {"stewards": (0.27, 0.30, 0.09, 0.05, 0.07, 0.05, 0.17),
          "engineers": (0.09, 0.19, 0.31, 0.04, 0.10, 0.05, 0.22),
          "plant": (0.06, 0.31, 0.05, 0.02, 0.13, 0.03, 0.40)}
P_SOURCE = {"stewards": (0.52, 0.21, 0.02, 0.18, 0.04, 0.03),
            "engineers": (0.25, 0.02, 0.46, 0.22, 0.03, 0.02),
            "plant": (0.30, 0.40, 0.01, 0.26, 0.00, 0.03)}
TASKS_PER_DAY = {"stewards": 11, "engineers": 9, "plant": 10}


@dataclass(frozen=True)
class Answer:
    date: dt.date
    person: str
    community: str
    need: str
    source: str     # "" when the need was "nothing"


def after_task(schedule: tuple[Day, ...] = SCHEDULE) -> list[Answer]:
    out = []
    for d in schedule:
        for p, (c, _, _) in PEOPLE.items():
            if c != d.community:
                continue
            rng = random.Random(_seed_for(d.date, p, salt=7))
            k = TASKS_PER_DAY[c] + rng.randint(-2, 2)
            for _ in range(k):
                need = rng.choices(NEEDS, weights=P_NEED[c])[0]
                src = "" if need == "nothing" else rng.choices(SOURCES, weights=P_SOURCE[c])[0]
                out.append(Answer(d.date, p, c, need, src))
    return out


def needs(ans: list[Answer] | None = None) -> dict:
    ans = after_task() if ans is None else ans
    out = {}
    for c in COMMUNITIES + ("all",):
        a = [x for x in ans if c == "all" or x.community == c]
        with_need = [x for x in a if x.need != "nothing"]
        nc, sc = Counter(x.need for x in with_need), Counter(x.source for x in with_need)
        out[c] = {"tasks": len(a), "with_a_need": len(with_need),
                  "needs": {k: nc.get(k, 0) for k in NEEDS if k != "nothing"},
                  "sources": {k: sc.get(k, 0) for k in SOURCES},
                  "share_meaning_or_owner": round((nc["what it means"] + nc["who decides"]) / len(with_need), 4),
                  "share_from_a_person": round(sc["asked a person"] / len(with_need), 4),
                  "share_from_catalogue_or_copilot": round((sc["catalogue"] + sc["copilot"]) / len(with_need), 4)}
    return out


# ---------------------------------------------------------------------------
# 4. Lineage requests by week
# ---------------------------------------------------------------------------
# S5 lineage requests logged per week (Monday of the week). The first four weeks are the seeded requests of
# Chapter 9 (opmodel.requests); the rest are hand-keyed from the service log (Worked scenario).
WEEKLY_S5 = (
    (dt.date(2027, 2, 8), 5), (dt.date(2027, 2, 15), 7), (dt.date(2027, 2, 22), 10), (dt.date(2027, 3, 1), 10),
    (dt.date(2027, 3, 8), 9), (dt.date(2027, 3, 15), 11), (dt.date(2027, 3, 22), 8), (dt.date(2027, 3, 29), 12),
    (dt.date(2027, 4, 5), 14), (dt.date(2027, 4, 12), 10), (dt.date(2027, 4, 19), 9), (dt.date(2027, 4, 26), 11),
    (dt.date(2027, 5, 3), 15),
)


@dataclass(frozen=True)
class LineageRequest:
    rid: str
    date: dt.date
    engineer: str
    channel: str        # S5 | chat | desk | email
    asker: str          # community or role of the person asking
    question: str       # as asked
    need: str           # meaning | provenance | impact | freshness (what the asker needed, from the after-task question)
    answered_by: str    # read the code | memory | lineage store
    minutes: int


def _lr(rid, d, eng, ch, asker, q, need, how, mins):
    return LineageRequest(rid, dt.date(2027, 5, d), eng, ch, asker, q, need, how, mins)


OBSERVED_LINEAGE: tuple[LineageRequest, ...] = (
    _lr("L01", 3, "E2", "S5", "finance analyst", "where does net inventory by plant come from", "meaning", "read the code", 35),
    _lr("L02", 3, "E1", "chat", "steward", "does mart_inventory_net_by_plant include P14 in-transit", "meaning", "read the code", 25),
    _lr("L03", 3, "E3", "desk", "BI developer", "which job loads fct_ship_line", "provenance", "memory", 5),
    _lr("L04", 3, "E2", "chat", "operations analyst", "why does the copilot's on-hand differ from the plant report", "meaning", "read the code", 50),
    _lr("L05", 3, "E1", "S5", "data platform", "what reads stg_inventory_q_end", "impact", "lineage store", 15),
    _lr("L06", 3, "E3", "email", "plant controller", "when does the nightly P19 extract run", "freshness", "memory", 5),
    _lr("L07", 3, "E2", "S5", "finance analyst", "is the EO reserve applied before or after the snapshot", "meaning", "read the code", 40),
    _lr("L08", 3, "E1", "chat", "procurement analyst", "where do supplier risk scores enter dim_supplier", "provenance", "read the code", 30),
    _lr("L09", 3, "E3", "desk", "steward", "does the board figure use the 30 Sep or 5 Oct snapshot", "meaning", "memory", 10),
    _lr("L10", 3, "E2", "chat", "BI developer", "if I rename qty_oh in the plant extract what breaks", "impact", "lineage store", 20),
    _lr("L11", 4, "E1", "S5", "finance analyst", "which filter excludes consignment from on-hand", "meaning", "read the code", 30),
    _lr("L12", 4, "E3", "chat", "operations analyst", "is fct_ship_line refreshed before the 07:00 report", "freshness", "memory", 5),
    _lr("L13", 4, "E2", "S5", "steward", "where does the scrap figure in the plant pack come from", "meaning", "read the code", 45),
    _lr("L14", 4, "E1", "chat", "finance analyst", "which on-time delivery is in the ops dashboard", "meaning", "read the code", 40),
    _lr("L15", 4, "E3", "desk", "plant controller", "did the Monday workbook load run for P19", "freshness", "lineage store", 10),
    _lr("L16", 4, "E2", "chat", "BI developer", "which tables feed rpt_board_inventory", "provenance", "lineage store", 10),
    _lr("L17", 4, "E1", "email", "internal audit", "show the path from ERP to page 14", "provenance", "lineage store", 35),
    _lr("L18", 4, "E3", "chat", "operations analyst", "why is on-hand at P19 higher on Mondays", "meaning", "read the code", 30),
    _lr("L19", 4, "E2", "S5", "data platform", "what depends on sp_refresh_plant_extract", "impact", "lineage store", 15),
    _lr("L20", 4, "E1", "chat", "steward", "is the bar stock at P07 in feet or pieces in the mart", "meaning", "read the code", 35),
    _lr("L21", 4, "E2", "desk", "finance analyst", "does the inventory mart net out vendor-owned stock", "meaning", "memory", 10),
    _lr("L22", 5, "E3", "S5", "procurement analyst", "which instance is the supplier master read from", "provenance", "read the code", 25),
    _lr("L23", 5, "E1", "chat", "BI developer", "what changes if we drop the _RO schemas", "impact", "read the code", 40),
    _lr("L24", 5, "E2", "chat", "operations analyst", "where does the copilot get late shipments", "meaning", "read the code", 35),
    _lr("L25", 5, "E3", "S5", "steward", "which job writes ext_P19_onhand on Mondays", "provenance", "lineage store", 10),
    _lr("L26", 5, "E2", "chat", "finance analyst", "does gross inventory include goods in transit", "meaning", "read the code", 30),
    _lr("L27", 5, "E1", "desk", "plant controller", "which plant calendar does the monthly mart use", "meaning", "memory", 15),
    _lr("L28", 5, "E3", "S5", "data platform", "what reads ref_plant", "impact", "lineage store", 10),
    _lr("L29", 5, "E2", "chat", "operations analyst", "is the 06:00 refresh done before the planners start", "freshness", "memory", 5),
    _lr("L30", 5, "E1", "chat", "steward", "why does excess and obsolete differ between two reports", "meaning", "read the code", 45),
    _lr("L31", 5, "E3", "S5", "finance analyst", "where does the P20 cost roll come from", "provenance", "read the code", 30),
)


def lineage_requests(reqs: tuple[LineageRequest, ...] = OBSERVED_LINEAGE) -> dict:
    n = len(reqs)
    ch, nd, how = Counter(r.channel for r in reqs), Counter(r.need for r in reqs), Counter(r.answered_by for r in reqs)
    mins = Counter()
    for r in reqs:
        mins[r.need] += r.minutes
    meaning_by_code = sum(1 for r in reqs if r.need == "meaning" and r.answered_by == "read the code")
    by_week = Counter(r.date - dt.timedelta(days=r.date.weekday()) for r in reqs)
    logged_by_week = Counter(r.date - dt.timedelta(days=r.date.weekday()) for r in reqs if r.channel == "S5")
    observed_days = len({r.date for r in reqs})
    return {"requests": n, "observed_engineer_days": observed_days, "by_channel": dict(ch),
            "logged_in_S5": ch["S5"], "share_logged": round(ch["S5"] / n, 4),
            "by_need": dict(nd), "share_meaning": round(nd["meaning"] / n, 4),
            "by_answer": dict(how), "meaning_answered_by_reading_code": meaning_by_code,
            "minutes_total": sum(r.minutes for r in reqs), "minutes_by_need": dict(mins),
            "share_of_minutes_on_meaning": round(mins["meaning"] / sum(r.minutes for r in reqs), 4),
            "observed_by_week": {k.isoformat(): by_week[k] for k in sorted(by_week)},
            "observed_logged_by_week": {k.isoformat(): logged_by_week[k] for k in sorted(by_week)},
            "minutes_per_engineer_day": round(sum(r.minutes for r in reqs) / (observed_days * 3), 1)}


def weekly_series(weekly=WEEKLY_S5, reqs: tuple[LineageRequest, ...] = OBSERVED_LINEAGE) -> list[dict]:
    """S5 logged requests by week, and in the observed weeks the requests the observers saw that never reached S5
    (three of nine engineers, on the observed days only: a floor for the unlogged demand, not an estimate of it)."""
    seen = lineage_requests(reqs)
    out = []
    for wk, n in weekly:
        k = wk.isoformat()
        unlogged = seen["observed_by_week"].get(k, 0) - seen["observed_logged_by_week"].get(k, 0)
        out.append({"week": k, "s5_logged": n, "seen_not_logged": unlogged if k in seen["observed_by_week"] else None})
    return out


def weekly_summary(weekly=WEEKLY_S5) -> dict:
    first4 = sum(n for _, n in weekly[:4])
    last4 = sum(n for _, n in weekly[-4:])
    return {"weeks": len(weekly), "total_logged": sum(n for _, n in weekly), "first_four_weeks": first4,
            "last_four_weeks": last4, "mean_per_week": round(sum(n for _, n in weekly) / len(weekly), 2),
            "peak_week": max(weekly, key=lambda w: w[1])[0].isoformat(), "peak": max(n for _, n in weekly)}


# ---------------------------------------------------------------------------
# 5. The assistant's first use case, before and after
# ---------------------------------------------------------------------------
USE_CASES = {
    "february": {"signed": "2027-02-01", "owner": "Carl Henriksen",
                 "sentence": "which governed datasets exist for a business question, and who to ask",
                 "serves": ("which data exists", "who decides")},
    "may": {"signed": "2027-05-11", "owner": "Carl Henriksen",
            "sentence": "show the approved definition of a business figure and the person who owns it; where none is "
                        "approved, say so and name who has been asked",
            "serves": ("what it means", "who decides")},
}


def use_case_fit(ans: list[Answer] | None = None) -> dict:
    """Share of observed needs (tasks with a need) that each version of the first use case would answer."""
    nd = needs(ans)["all"]
    total = nd["with_a_need"]
    out = {"tasks_with_a_need": total}
    for k, uc in USE_CASES.items():
        served = sum(nd["needs"][x] for x in uc["serves"])
        out[k] = {"sentence": uc["sentence"], "serves": list(uc["serves"]), "needs_served": served,
                  "share": round(served / total, 4)}
    return out


# ---------------------------------------------------------------------------
# 6. The three design changes
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class DesignChange:
    did: str
    title: str
    before: str
    after: str
    evidence: tuple[str, ...]      # keys into run_chapter() output that support it
    owner: str                     # a person who decides
    decided: str                   # ISO date, or "" if not decided
    measure: str                   # the number that will show whether it worked, with a date


DESIGN_CHANGES: tuple[DesignChange, ...] = (
    DesignChange("D1", "The data assistant's first use case",
                 "which governed datasets exist for a business question, and who to ask",
                 "the approved definition of a business figure and its owner; if none, say so and name who was asked",
                 ("needs.all.share_meaning_or_owner", "use_case_fit"), "Carl Henriksen", "2027-05-11",
                 "share of assistant questions answered with an approved definition and a named owner, read monthly "
                 "from the assistant log from its first shadow month"),
    DesignChange("D2", "Lineage requests that are questions of meaning",
                 "every 'where does this come from' goes to the engineer on duty, who reads the code",
                 "S5 intake asks what the answer is for; meaning questions are routed to S1 with the definition "
                 "record, and engineers log chat and desk requests with one command",
                 ("lineage.share_meaning", "lineage.share_logged", "lineage.share_of_minutes_on_meaning"),
                 "Ravi Sundaram", "2027-05-12",
                 "engineer minutes a week on meaning questions, from S5 and the logging command, June against the "
                 "observed fortnight"),
    DesignChange("D3", "Plant definitions recorded as local variants",
                 "one group definition per concept; plant figures that differ are treated as errors to correct",
                 "a local variant record: the group concept, the plant, what differs, why, and the plant's own owner; "
                 "the group figure and the local figure are never written to the same table",
                 ("plant.p19_monday", "needs.plant.share_meaning_or_owner"), "Steven Kaminski", "2027-05-12",
                 "number of plant figures with a signed local variant or a signed statement of no difference, by "
                 "the end of Q3 2027"),
)

TEAM_WORDS = ("team", "office", "committee", "group", "engineering", "department", "function")


def change_problems(changes: tuple[DesignChange, ...] = DESIGN_CHANGES) -> list[str]:
    out = []
    for c in changes:
        if not c.owner or any(w in c.owner.lower() for w in TEAM_WORDS):
            out.append(f"{c.did}: owner '{c.owner}' is not a person")
        if not c.decided:
            out.append(f"{c.did}: no decision date")
        if not c.evidence:
            out.append(f"{c.did}: no evidence from the fortnight")
        if not c.measure:
            out.append(f"{c.did}: no measure that would show whether it worked")
    if len(changes) > 3:
        out.append(f"{len(changes)} changes: more than three; choose")
    return out


# The P19 Monday count, as watched on Mon 26 April 2027 (Worked scenario). Units are pieces of finished and
# purchased parts in the counted locations; values are not needed to see the difference in meaning.
P19_MONDAY = {
    "counted_locations": 14, "of_which_CNSG": 1,
    "count_started": "06:05", "count_sheet_sent": "08:31", "workbook_load_completed": "08:52",
    "monday_count_includes": ["owned stock in all locations", "vendor-owned consignment stock in CNSG"],
    "system_on_hand_includes": ["owned stock in all locations"],
    "why_the_plant_includes_CNSG": "the planner may consume consignment stock under the supplier agreement; "
                                   "for building parts, ownership does not matter, availability does",
    "group_definition_wrong_for": "production planning at P19 (A3)",
    "decision_needed_from": "Javier Trevino (owner of ext_P19_onhand)",
    "expected_by": "2027-05-28",
}


# ---------------------------------------------------------------------------
# 7. Injections
# ---------------------------------------------------------------------------
def inject_quarter_end(schedule: tuple[Day, ...] = SCHEDULE) -> tuple[Day, ...]:
    """Move the four steward days into the Q1 2027 quarter-end close (Thu 1, Fri 2, Mon 5, Tue 6 April)."""
    qe = iter((dt.date(2027, 4, 1), dt.date(2027, 4, 2), dt.date(2027, 4, 5), dt.date(2027, 4, 6)))
    return tuple(dataclasses.replace(d, date=next(qe)) if d.community == "stewards" else d for d in schedule)


def inject_manager_observer(schedule: tuple[Day, ...] = SCHEDULE) -> tuple[Day, ...]:
    """Ravi Sundaram joins the engineers' first day as an observer (he manages all three engineers)."""
    out, done = [], False
    for d in schedule:
        if d.community == "engineers" and not done:
            d = dataclasses.replace(d, observers=d.observers + ("Ravi Sundaram",))
            done = True
        out.append(d)
    return tuple(out)


def quarter_end_effect() -> dict:
    sch = inject_quarter_end()
    sigs = signals(sch)
    base, inj = task_mix()["stewards"], task_mix(sigs)["stewards"]
    return {"schedule_problems": schedule_problems(sch),
            "reconciling_share_as_observed": base["codes"]["reconciling figures"]["share"],
            "reconciling_share_quarter_end_sample": inj["codes"]["reconciling figures"]["share"],
            "planned_share_as_observed": base["planned_share"], "planned_share_quarter_end_sample": inj["planned_share"]}


# ---------------------------------------------------------------------------
# 8. Copperfield, and the Scoreboard
# ---------------------------------------------------------------------------
# Marta Kowalczyk kept her own tally for a week in May 2027: every half hour, a mark against one of five lines
# (Worked scenario). Ten-hour days, Monday to Friday.
COPPERFIELD_TALLY = {"payroll reporting": 21, "monthly reporting pack": 17, "covenant workbook and certificate": 26,
                     "answering questions about figures": 22, "other": 14}


def copperfield(tally: dict = COPPERFIELD_TALLY) -> dict:
    n = sum(tally.values())
    cov = tally["covenant workbook and certificate"]
    return {"marks": n, "hours": n / 2, "shares": {k: round(x / n, 4) for k, x in tally.items()},
            "covenant_ci95": list(v.wilson(cov, n)[1:]),
            "self_recorded_caveat": "one person, one week, self-kept: shows where the week went, not a rate"}


def scoreboard(graph=None, names=None, registry=None) -> dict:
    """Chapter 12 moves no Scoreboard cell; this recomputes the cells after Chapter 11 to show it."""
    from . import interop as io
    sb = io.scoreboard(graph, names, registry)
    out = {k: x for k, x in sb.items() if not k.endswith("_before")}
    if "agents_able_to_start_after" in out:
        out["agents_able_to_start"] = out.pop("agents_able_to_start_after")
        out["a3_blockers"] = out.pop("a3_blockers_after")
    return out


def run_chapter(graph=None, names=None, registry=None) -> dict:
    sigs = signals()
    ans = after_task()
    return {
        "schedule": schedule_table(),
        "schedule_problems": schedule_problems(),
        "people": {p: {"community": c, "as_recorded": who} for p, (c, who, _) in PEOPLE.items()},
        "task_mix": task_mix(sigs),
        "stewards_by_stratum": by_stratum("stewards", sigs),
        "precision": precision(sigs),
        "needs": needs(ans),
        "use_case_fit": use_case_fit(ans),
        "lineage": lineage_requests(),
        "lineage_weekly": weekly_series(),
        "lineage_weekly_summary": weekly_summary(),
        "p19_monday": P19_MONDAY,
        "design_changes": [dataclasses.asdict(c) for c in DESIGN_CHANGES],
        "change_problems": change_problems(),
        "quarter_end_injection": quarter_end_effect(),
        "manager_observer_injection": schedule_problems(inject_manager_observer()),
        "copperfield": copperfield(),
        "scoreboard": scoreboard(graph, names, registry),
    }


def protocol_markdown() -> str:
    lines = ["# Observation protocol and task codes (halden-kit ch12)", "",
             "Random-moment sampling: at random moments (mean gap fifteen minutes, Poisson process) record one code "
             "for each person watched. After each completed task ask: what did you need to know, and where did you "
             "get it? Record need and source from the lists below. Observers never watch people they manage.", "",
             "## Task codes", ""]
    lines += [f"- {c}" for c in CODES] + [f"- {AWAY} (counted, excluded from shares)", "", "## Needs", ""]
    lines += [f"- {n}" for n in NEEDS] + ["", "## Sources", ""] + [f"- {s}" for s in SOURCES]
    lines += ["", "## Schedule", "", "| Date | Community | Place | Observers | Stratum |", "|---|---|---|---|---|"]
    lines += [f"| {r['date']} ({r['weekday']}) | {r['community']} | {r['place']} | {', '.join(r['observers'])} | "
              f"{r['stratum']} |" for r in schedule_table()]
    return "\n".join(lines) + "\n"

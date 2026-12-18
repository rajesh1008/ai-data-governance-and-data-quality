"""Chapter 58: the outcome ledger beside the roadmap (Worked scenario; no language model is called).

DRAFT KIT (run69 worker, 11 Dec 2026 UTC): the ledger reads the twenty-four roadmap items of Chapter 57 (haldenkit.roadmap)
and places beside each its outcome: the working day it was delivered (or that it is still open), the slip in working days
against the plan, and the quarter it falls in. Slips are drawn from a seeded generator (seed 20261086) and are scenario
inputs, not findings. Story frame settled (run70, owner decision 1 as delegated): keep the dates; the book runs from the
committee of Thu 22 Oct 2026 (2026-Q4) to the board of Thu 18 May 2034 (2034-Q2), thirty-one calendar quarters counted
inclusively. GATE_HISTORY is a hard-coded copy of the gate register count as recorded in the style sheet's Scoreboard lines
(no generator, no invented values); only counts and dates the style sheet records are listed.

Rules (HAL-OUT-001, provisional): O1 every planned item has a ledger row (no silent drops); O2 the plan column is the plan as
signed on Wed 25 May 2033 and is never rewritten to the actual; O3 a benefit is counted no earlier than the quarter its item
was delivered. Three failure injections: silent-drop, hindsight-replan, benefit-before-delivery.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import random
from collections import OrderedDict

from . import roadmap as rm

SEED = 20261086
AS_OF = dt.date(2026, 12, 12)
STANDARD = "HAL-OUT-001"
SIGNED = rm.SIGNED
REVIEW = rm.END                       # Thu 18 May 2034: the post-investment review at the May board
OPEN_P = 0.08                         # chance an item is still open at the review (scenario input)
MAX_SLIP = 15                         # working days


def add_workdays(d: dt.date, n: int) -> dt.date:
    while n > 0:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def quarter(d: dt.date) -> str:
    return f"{d.year}-Q{(d.month - 1) // 3 + 1}"


def ledger(seed: int = SEED) -> list:
    r = random.Random(seed)
    rows = []
    done = {}
    for x in rm.items():
        u = r.random()
        slip = r.choice([0, 0, 0, 1, 2, 3, 5, 8, 10, MAX_SLIP])
        if x["id"] == "R01":           # the signature itself happened on the planned day (Ch57)
            u, slip = 1.0, 0
        actual = None if (u < OPEN_P and x["due"] < REVIEW) else add_workdays(x["due"], slip)
        deps = [done[d] for d in x["depends"] if d in done]
        if actual is not None and any(v is None for v in deps):
            actual = None                       # an item cannot be delivered before an item it depends on
        elif actual is not None and deps and max(deps) > actual:
            actual = max(deps)                  # delivered on the day its last dependency was delivered
        if actual is not None and actual > REVIEW:
            actual = None
        rows.append(dict(id=x["id"], title=x["title"], owner=x["owner"], gate=x["gate"], planned=x["due"], actual=actual,
                         slip=None if actual is None else rm.workdays(x["due"], actual), quarter=quarter(x["due"]),
                         delivered_quarter=None if actual is None else quarter(actual)))
        done[x["id"]] = actual
    return rows


def check(rows: list, plan: list | None = None) -> list:
    plan = plan or rm.items()
    e = []
    ids = {r["id"] for r in rows}
    for x in plan:
        if x["id"] not in ids:
            e.append(f"O1 {x['id']}: planned item has no ledger row")
    pd = {x["id"]: x["due"] for x in plan}
    for r in rows:
        if r["id"] in pd and r["planned"] != pd[r["id"]]:
            e.append(f"O2 {r['id']}: plan column {r['planned']} differs from the signed plan {pd[r['id']]}")
        if r.get("benefit_quarter") and (r["delivered_quarter"] is None or r["benefit_quarter"] < r["delivered_quarter"]):
            e.append(f"O3 {r['id']}: benefit counted in {r['benefit_quarter']} before delivery")
    return e


def by_quarter(rows: list | None = None) -> "OrderedDict[str, dict]":
    rows = rows or ledger()
    out = OrderedDict()
    for q in sorted({r["quarter"] for r in rows}):
        rs = [r for r in rows if r["quarter"] == q]
        done = [r for r in rs if r["actual"] is not None]
        out[q] = dict(planned=len(rs), on_time=sum(1 for r in done if r["slip"] == 0), late=sum(1 for r in done if r["slip"] > 0),
                      open=len(rs) - len(done), mean_slip=round(sum(r["slip"] for r in done) / len(done), 2) if done else None)
    return out


def gates_run(rows: list | None = None) -> dict:
    rows = rows or ledger()
    g = [r for r in rows if r["gate"]]
    run = sorted(r["gate"] for r in g if r["actual"] is not None)
    return dict(planned=sorted(r["gate"] for r in g), run=run, register_at_review=rm.REGISTER_NOW + len(run))


def summary(rows: list | None = None) -> dict:
    rows = rows or ledger()
    done = [r for r in rows if r["actual"] is not None]
    return dict(items=len(rows), delivered=len(done), on_time=sum(1 for r in done if r["slip"] == 0),
                late=sum(1 for r in done if r["slip"] > 0), open=len(rows) - len(done),
                max_slip=max((r["slip"] for r in done), default=0), errors=len(check(rows)), **gates_run(rows))


def inject_silent_drop() -> list:
    rows = ledger()
    return check([r for r in rows if r["actual"] is not None])


def inject_hindsight_replan() -> list:
    rows = [dict(r) for r in ledger()]
    for r in rows:
        if r["actual"] is not None and r["slip"]:
            r["planned"] = r["actual"]
    return check(rows)


def inject_benefit_before_delivery() -> list:
    rows = [dict(r) for r in ledger()]
    for r in rows:
        r["benefit_quarter"] = r["quarter"]          # benefit booked in the planned quarter, not the delivered one
    return check(rows)


INJECTIONS = {"silent-drop": inject_silent_drop, "hindsight-replan": inject_hindsight_replan,
              "benefit-before-delivery": inject_benefit_before_delivery}


def ledger_csv() -> str:
    b = io.StringIO()
    w = csv.writer(b)
    w.writerow(["id", "title", "owner", "gate", "planned", "actual", "slip_workdays", "quarter"])
    for r in ledger():
        w.writerow([r["id"], r["title"], r["owner"], r["gate"] or "", r["planned"].isoformat(),
                    r["actual"].isoformat() if r["actual"] else "OPEN", "" if r["slip"] is None else r["slip"], r["quarter"]])
    return b.getvalue()


def report_markdown() -> str:
    s = summary()
    lines = [f"# Outcome ledger ({STANDARD}, provisional; seed {SEED})", "",
             f"Items {s['items']}, delivered {s['delivered']} (on time {s['on_time']}, late {s['late']}), open {s['open']}, "
             f"largest slip {s['max_slip']} working days; gates planned {s['planned']}, run {s['run']}; register at review {s['register_at_review']}.", "",
             "| Quarter | Planned | On time | Late | Open | Mean slip |", "|---|---|---|---|---|---|"]
    for q, v in by_quarter().items():
        lines.append(f"| {q} | {v['planned']} | {v['on_time']} | {v['late']} | {v['open']} | {v['mean_slip']} |")
    return "\n".join(lines) + "\n"


STORY_START = dt.date(2026, 10, 22)
STORY_END = dt.date(2034, 5, 18)


def quarters_spanned(a: dt.date = STORY_START, b: dt.date = STORY_END) -> int:
    """Calendar quarters touched, counted inclusively (2026-Q4 .. 2034-Q2 = 31)."""
    return (b.year - a.year) * 4 + (b.month - 1) // 3 - (a.month - 1) // 3 + 1


# (chapter, gate register entries after the chapter, falls after the chapter or None, anchor date recorded or None)
# Source: 02-manuscript/style-sheet.md Scoreboard lines; falls recorded only where the line states them.
GATE_HISTORY = [
    (24, 12, None, None),                        # "12 gate decisions in the first session"
    (25, 15, None, dt.date(2028, 4, 13)),        # entries 13 to 15; 14 and 15 Thu 13 Apr 2028
    (29, 18, None, None),                        # entries 16 (pass), 17 (pass), 18 (refused, rule X-INC)
    (30, 18, None, None),                        # "the gate register stays at 18 entries"
    (32, 18, 3, None),
    (33, 18, 3, None),
    (34, 19, 3, None),
    (35, 20, 4, None),
    (36, 21, None, dt.date(2029, 11, 1)),        # entry 21, Build gate, Thu 1 Nov 2029
    (37, 22, None, dt.date(2029, 12, 20)),       # entry 22, Build gate, Thu 20 Dec 2029
    (38, 23, 5, None),
    (39, 24, 5, None),
    (40, 25, 5, dt.date(2030, 6, 27)),           # entry 25, Build gate, Thu 27 Jun 2030
    (41, 26, 5, None),
    (42, 27, 5, None),
    (43, 28, 5, None),
    (44, 29, 5, None),
    (45, 30, 5, None),
    (46, 31, 5, None),
    (47, 32, 5, None),
    (48, 35, 6, None),
    (49, 36, 6, None),
    (50, 37, 6, None),
    (51, 37, 6, None),
    (54, 37, 6, None),
    (55, 38, 6, dt.date(2033, 4, 21)),           # entry 38, HAL-ASR-001, from Thu 21 Apr 2033
    (56, 39, 6, dt.date(2033, 5, 6)),            # entry 39, the paper builder, signed Fri 6 May 2033
    (57, 39, 6, None),                           # 44 planned by May 2034; planned gates are not entries
]


def check_gate_history(h: list | None = None) -> list:
    h = GATE_HISTORY if h is None else h
    errs = []
    for (c0, g0, f0, d0), (c1, g1, f1, d1) in zip(h, h[1:]):
        if c1 <= c0:
            errs.append(f"chapter order {c0} -> {c1}")
        if g1 < g0:
            errs.append(f"register shrank at ch{c1}: {g0} -> {g1}")
        if f0 is not None and f1 is not None and f1 < f0:
            errs.append(f"falls shrank at ch{c1}")
    dated = [d for *_, d in h if d is not None]
    if dated != sorted(dated):
        errs.append("anchor dates out of order")
    if h and h[-1][1] != 39:
        errs.append(f"register at Ch57 is {h[-1][1]}, style sheet says 39")
    return errs


def gate_history_markdown() -> str:
    lines = ["| After chapter | Gate entries | Falls | Dated anchor |", "|---|---|---|---|"]
    for c, g, f, d in GATE_HISTORY:
        lines.append(f"| {c} | {g} | {'' if f is None else f} | {d.strftime('%a %d %b %Y') if d else ''} |")
    return "\n".join(lines) + "\n"


def run_chapter(inject: str | None = None) -> dict:
    out = dict(standard=STANDARD, seed=SEED, review=REVIEW.isoformat(), summary=summary(), quarters=by_quarter(),
               story_quarters=quarters_spanned(), gate_history_errors=check_gate_history(),
               gate_history_last=GATE_HISTORY[-1][:3])
    if inject in INJECTIONS:
        out["inject"] = inject
        out["errors"] = INJECTIONS[inject]()
    return out

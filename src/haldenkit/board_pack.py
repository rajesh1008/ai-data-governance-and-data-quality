"""Chapter 56: the board pack, six pages with every number carrying its claim status, gate status, owner and baseline
(Worked scenario; no language model is called).

Chapter 55 built the assurance pack for one board figure. Dorothy Ellery asked for the other eleven beside every number of the
board pack itself. This module holds the number register behind the Data Office paper of the May 2033 board meeting: thirty
number lines (the twelve board figures on page 1 and eighteen supporting lines on pages 2 to 6), each with a claim status (the
five words of Chapter 7, or "Record" for a reading from a system of record), a gate status, a named owner and a baseline with
its date and source. The builder (HAL-BRD-001) refuses a line with a blank field, an adjective for a status, a team for an owner,
a baseline that moved without an event, a derived number stronger than its weakest input, and any page over its line budget.
A deterministic audit of the February 2033 paper (83 numbers on 19 pages) gives the "before". Three failure injections.

Values, dates, owners and baselines are stated inputs of a Worked scenario. Counts, derived values, statuses of derived lines,
layout and schedules are computed. Seed 20261084.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import math
import random
import textwrap
from collections import Counter, OrderedDict

from . import assurance_pack as ap

SEED = 20261084
AS_OF = dt.date(2026, 12, 12)
D = dt.date
FEB_PACK_SENT = D(2033, 2, 17)       # Thu: the February Data Office paper goes out (the audit committee sits the same day)
FEB_BOARD = D(2033, 2, 24)           # Thu
DOROTHY_ASKED = ap.COMMITTEE         # Thu 21 Apr 2033 (Chapter 55)
AUDIT_START = D(2033, 4, 25)         # Mon: Elena Vasquez and Kofi Mensah count the numbers in the February paper
AUDIT_DONE = D(2033, 4, 27)          # Wed
AUDIT_REPORTED = D(2033, 4, 28)      # Thu
DESIGN = D(2033, 5, 2)               # Mon: design session
STANDARD_SIGNED = D(2033, 5, 6)      # Fri: HAL-BRD-001 signed; gate register entry 39
FROZEN = D(2033, 5, 10)              # Tue 09:00
READ_DAY = D(2033, 5, 11)            # Wed: Sana Iqbal reads the pack against the registers
PACK_SENT = D(2033, 5, 12)           # Thu
BOARD = D(2033, 5, 19)               # Thu
BOARD_AUG = D(2033, 8, 18)           # Thu
BOARD_NOV = D(2033, 11, 17)          # Thu
STANDARD = "HAL-BRD-001"
PAGE_LINE_BUDGET = 46
CONDITION_OPENED = D(2033, 4, 21)    # Thu: entry 38 opens the HAL-ASR-001 condition on every board figure
CONDITION_LIMIT = D(2033, 10, 21)    # Fri: six months after it opened (rule B4)
PAGES = 6

STATUS_ORDER = ["Claimed", "Demonstrated on vendor data", "Tested on our metadata and lineage", "Measured in shadow", "Measured in production"]
RECORD = "Record"
GATE_CLASSES = {"PC": "Production passed; HAL-ASR-001 pack complete", "PO": "Production passed; HAL-ASR-001 condition open",
                "PG": "Production passed; no condition open", "NG": "No gate"}
PEOPLE = {"Walt Brubaker", "Marcus Odell", "Steven Kaminski", "Elena Vasquez", "Hannah Voss", "Mei Tanaka", "Patrick Mulcahy",
          "Teresa Lund", "Ravi Sundaram", "Kofi Mensah"}

# the eleven packs still to build: id -> (due date, builder-days stated, kind)
PACK_PLAN = OrderedDict([
    ("B03", (D(2033, 6, 3), 2.5, "full")), ("B04", (D(2033, 6, 17), 3.0, "full")), ("B05", (D(2033, 6, 17), 0.5, "derivation")),
    ("B02", (D(2033, 7, 1), 2.0, "full")), ("B10", (D(2033, 7, 15), 1.5, "full")), ("B12", (D(2033, 7, 29), 0.5, "count")),
    ("B06", (D(2033, 9, 9), 0.5, "count")), ("B07", (D(2033, 9, 9), 0.5, "count")), ("B08", (D(2033, 9, 23), 1.0, "count")),
    ("B09", (D(2033, 10, 7), 0.5, "count")), ("B11", (D(2033, 10, 21), 1.0, "full"))])

# the number register behind the May 2033 paper. Fields: id, page, board figure?, wording, value, unit, kind, status, parent, gate class,
# gate text, owner, baseline value, baseline date, baseline source, as at, input statuses (for a derived line), numeric value
L = []


def _l(id, page, board, wording, value, unit, kind, status, parent, gate, gtext, owner, base, bdate, bsrc, as_at, inputs=(), num=None):
    L.append(dict(id=id, page=page, board=board, wording=wording, value=value, unit=unit, kind=kind, status=status, parent=parent, gate=gate,
                  gate_text=gtext, owner=owner, baseline=base, baseline_date=bdate, baseline_source=bsrc, as_at=as_at, inputs=list(inputs), num=num))


MP, MS, MT, MC = "Measured in production", "Measured in shadow", "Tested on our metadata and lineage", "Claimed"
PO = lambda b: f"Production; condition open, pack due {PACK_PLAN[b][0].strftime('%a')} {PACK_PLAN[b][0].day} {PACK_PLAN[b][0].strftime('%b')}"
_l("B01", 1, True, "Group net inventory at the quarter end", "$793,861,423.60", "US$", "Record", RECORD, None, "PC", "Production; pack complete (entry 38)",
   "Walt Brubaker", "$779,418,265.30", "2032-12-31", "close of Q4 2032, February paper p. 6", "2033-03-31", num=793_861_423.60)
_l("B02", 1, True, "On-time delivery, plant dispatch definition (OTD-PLT)", "87.6%", "share of lines", "Record", RECORD, None, "PO", PO("B02"),
   "Marcus Odell", "87.1%", "2032-12-31", "Q4 2032, February paper p. 9", "2033-03-31", num=87.6)
_l("B03", 1, True, "Run cost, twelve months to 28 February 2033", "$2,726,786.63", "US$ a year", "Claim", MP, None, "PO", PO("B03"),
   "Steven Kaminski", "$2,900,000.00", "2032-03-05", "budget set with HAL-COST-001", "2033-02-28", num=2_726_786.63)
_l("B04", 1, True, "Graded value base, a year", "$3,349,950.00", "US$ a year", "Claim", MC, None, "PO", PO("B04"),
   "Steven Kaminski", "$489,036.16", "2026-12-09", "accepted map (Chapter 7)", "2033-02-28", num=3_349_950.00)
_l("B05", 1, True, "Surplus of value over run cost at the base case", "$623,163.37", "US$ a year", "Claim", MC, None, "PO", PO("B05"),
   "Steven Kaminski", "$0.00", "2032-04-19", "break-even, worth-it test (Chapter 50)", "2033-02-28", inputs=[MP, MC], num=623_163.37)
_l("B06", 1, True, "Governed data products", "35", "products", "Record", RECORD, None, "PO", PO("B06"),
   "Elena Vasquez", "38", "2032-04-19", "before the worth-it test (Chapter 50)", "2033-03-31", num=35)
_l("B07", 1, True, "Falls recorded", "6", "falls", "Record", RECORD, None, "PO", PO("B07"),
   "Elena Vasquez", "1", "2026-12-31", "the Claim-Status Ledger (Chapter 7)", "2033-03-31", num=6)
_l("B08", 1, True, "Regular users of the governed answers (3 of the last 4 weeks)", "156 of 288 (54.2%)", "people", "Record", RECORD, None, "PO", PO("B08"),
   "Elena Vasquez", "140 of 288 (48.6%)", "2033-01-02", "week 52 of 2032 (Chapter 54)", "2033-03-20", num=156)
_l("B09", 1, True, "Agent identities with an attestation overdue", "1 of 14", "identities", "Record", RECORD, None, "PO", PO("B09"),
   "Elena Vasquez", "3 of 14", "2032-10-22", "census (Chapter 53)", "2033-03-25", num=1)
_l("B10", 1, True, "OWASP agentic entries with tests", "7 covered, 2 partial, 1 gap", "entries", "Claim", MT, None, "PO", PO("B10"),
   "Hannah Voss", "none; first reading", "2033-04-21", "committee of Thu 21 Apr 2033", "2033-04-04", num=7)
_l("B11", 1, True, "Model cost per successful harvester draft (W1)", "$0.0528", "US$ a draft", "Claim", MP, None, "PO", PO("B11"),
   "Mei Tanaka", "none; first year", "2033-02-28", "year to 28 Feb 2033 (Chapter 50)", "2033-02-28", num=0.0528)
_l("B12", 1, True, "Time for a third person to reproduce a board figure", "3 min 58 s", "elapsed", "Record", RECORD, None, "PO", PO("B12"),
   "Patrick Mulcahy", "3 days, 3 people", "2026-10-22", "the October 2026 trace (Chapter 1)", "2033-04-21", num=238)
# page 2: money
_l("S01", 2, False, "People's share of the run cost", "49.8%", "share", "Claim", MP, "B03", "PO", PO("B03"), "Steven Kaminski", "none; first year", "2033-02-28", "cost ledger v2 (Chapter 50)", "2033-02-28", num=49.8)
_l("S02", 2, False, "Model calls in the run cost", "$93,266.63", "US$ a year", "Claim", MP, "B03", "PO", PO("B03"), "Mei Tanaka", "$106,500.00", "2032-01-29", "twelve months of the first account cap ($8,875 a month)", "2033-02-28", num=93_266.63)
_l("S03", 2, False, "Cost held back as shared, not spread to a product", "$465,000.00", "US$ a year", "Claim", MP, "B03", "PO", PO("B03"), "Steven Kaminski", "none; first year", "2033-02-28", "allocation by measured driver (Chapter 50)", "2033-02-28", num=465_000.00)
_l("S04", 2, False, "Saving from running the work in-house, against Latticework's last invoices", "$637,893.37", "US$ a year", "Claim", MC, "B05", "PO", PO("B05"), "Steven Kaminski", "$0.00", "2032-04-19", "no saving assumed, worth-it test", "2033-02-28", inputs=[RECORD, MP, MC], num=637_893.37)
# page 3: records behind the inventory figure
_l("S05", 3, False, "Excess-and-obsolete reserve inside the inventory figure", "$39,201,358.25", "US$", "Claim", MC, "B01", "PC", "Production; pack complete (entry 38)", "Walt Brubaker", "$38,114,902.40", "2032-12-31", "close of Q4 2032, FIN-POL-07", "2033-04-06", num=39_201_358.25)
_l("S06", 3, False, "Quality checks passing on the frozen inputs", "12 of 12", "checks", "Record", RECORD, "B01", "PC", "Production; pack complete (entry 38)", "Teresa Lund", "none; first reading", "2033-04-12", "the freeze of Tue 12 Apr 2033", "2033-04-12", num=12)
_l("S07", 3, False, "Consigned stock held out of ownership at P19", "$1,228,719.82", "US$", "Record", RECORD, "B01", "PC", "Production; pack complete (entry 38)", "Walt Brubaker", "none; first reading", "2033-04-12", "the freeze of Tue 12 Apr 2033", "2033-03-31", num=1_228_719.82)
_l("S08", 3, False, "Column edges parsed for the inventory figure, unresolved", "22, 0 unresolved", "edges", "Record", RECORD, "B01", "PC", "Production; pack complete (entry 38)", "Ravi Sundaram", "19, 1 unresolved", "2026-10-22", "the October 2026 trace (Chapter 1)", "2033-04-12", num=22)
# page 4: use and people
_l("S09", 4, False, "Governed answers overridden by the person asking", "16.4%", "share of calls", "Record", RECORD, "B08", "PO", PO("B08"), "Elena Vasquez", "none; first year", "2033-01-02", "the year to 2 Jan 2033 (Chapter 54)", "2033-01-02", num=16.4)
_l("S10", 4, False, "Teams with no regular user", "1 of 7", "teams", "Record", RECORD, "B08", "PO", PO("B08"), "Elena Vasquez", "1 of 7", "2033-01-02", "week 52 of 2032 (Chapter 54)", "2033-03-20", num=1)
_l("S11", 4, False, "Duties with no doer or only one doer for more than 90 days", "0 of 30", "duties", "Record", RECORD, None, "NG", "No gate: a count from the duty register", "Elena Vasquez", "12 of 30", "2032-10-22", "census (Chapter 53)", "2033-01-28", num=0)
# page 5: agents and tests
_l("S12", 5, False, "Registered agent tools refused at the gateway", "9 of 38", "tools", "Record", RECORD, "B10", "PO", PO("B10"), "Ravi Sundaram", "9 of 38", "2032-10-22", "census (Chapter 53)", "2033-03-25", num=9)
_l("S13", 5, False, "Adversarial tests passed behind the agents", "378 of 380", "tests", "Claim", MT, "B10", "PO", PO("B10"), "Hannah Voss", "370 of 372", "2033-02-03", "release test report of Thu 3 Feb 2033", "2033-04-04", num=378)
_l("S14", 5, False, "Board figures with an assurance pack", "1 of 12", "figures", "Record", RECORD, None, "NG", "No gate: a count from the pack register", "Elena Vasquez", "0 of 12", "2033-03-31", "before the committee of Thu 21 Apr 2033", "2033-05-10", num=1)
_l("S15", 5, False, "Open HAL-ASR-001 conditions on board figures", "11", "conditions", "Record", RECORD, None, "NG", "No gate: a count from the gate register", "Kofi Mensah", "12", "2033-04-21", "entry 38 at 09:30, before the reproduction", "2033-05-10", num=11)
# page 6: the pack itself
_l("S16", 6, False, "Gate register entries", "39", "entries", "Record", RECORD, None, "NG", "No gate: a count from the gate register", "Elena Vasquez", "38", "2033-04-21", "entry 38, Thu 21 Apr 2033", "2033-05-06", num=39)
_l("S17", 6, False, "Numbers printed in the Data Office paper", "30", "numbers", "Record", RECORD, None, "PG", "Production; builder gated (entry 39)", "Kofi Mensah", "83", "2033-02-17", "the February paper, 19 pages", "2033-05-10", num=30)
_l("S18", 6, False, "Days from the quarter end to the paper going out", "42", "days", "Record", RECORD, None, "PG", "Production; builder gated (entry 39)", "Kofi Mensah", "48", "2033-02-17", "the February paper, quarter end 31 Dec 2032", "2033-05-12", num=42)
LINES = L

# the February 2033 paper, audited
FEB_PAGES = [2, 5, 4, 3, 6, 4, 5, 3, 6, 4, 5, 4, 6, 3, 5, 4, 5, 4, 5]
FEB_COUNTS = dict(numbers=83, owner=29, baseline=24, status=8, gate=3, all_four=0, repeated=34, reworded=6, baseline_moved=9)
FEB_DISPOSITION = dict(carried=30, merged=24, cut=29)
FEB_CUT_REASONS = OrderedDict([("no owner could be named", 14), ("no baseline could be found", 9), ("decoration or duplicate in another unit", 6)])


def _weakest(sts):
    claims = [s for s in sts if s != RECORD]
    if not claims:
        return RECORD
    return min(claims, key=STATUS_ORDER.index)


def feb_paper() -> list:
    rng = random.Random(SEED)
    rows = []
    for pg, n in enumerate(FEB_PAGES, 1):
        for k in range(n):
            rows.append(dict(n=len(rows) + 1, page=pg, owner=False, baseline=False, status=False, gate=False, repeated=False, reworded=False,
                             moved=False, disposition=None, reason=None))
    idx = list(range(len(rows)))
    for key, cnt in (("owner", FEB_COUNTS["owner"]), ("baseline", FEB_COUNTS["baseline"]), ("status", FEB_COUNTS["status"]), ("gate", FEB_COUNTS["gate"])):
        for i in rng.sample(idx, cnt):
            rows[i][key] = True
    while any(r["owner"] and r["baseline"] and r["status"] and r["gate"] for r in rows):
        for r in rows:
            r["status"] = r["gate"] = False
        for key in ("status", "gate"):
            for i in rng.sample([i for i in idx if not rows[i]["baseline"] or not rows[i]["owner"]], FEB_COUNTS[key]):
                rows[i][key] = True
    for i in rng.sample(idx, FEB_COUNTS["repeated"]):
        rows[i]["repeated"] = True
    for i in rng.sample([i for i in idx if rows[i]["repeated"]], FEB_COUNTS["reworded"]):
        rows[i]["reworded"] = True
    for i in rng.sample([i for i in idx if rows[i]["baseline"]], FEB_COUNTS["baseline_moved"]):
        rows[i]["moved"] = True
    free_owner = [i for i in idx if not rows[i]["owner"]]; rng.shuffle(free_owner)
    cut_owner = free_owner[:14]
    free_base = [i for i in idx if not rows[i]["baseline"] and i not in cut_owner]; rng.shuffle(free_base)
    cut_base = free_base[:9]
    rest = [i for i in idx if i not in cut_owner and i not in cut_base]; rng.shuffle(rest)
    cut_misc = rest[:6]; rest = rest[6:]
    merged = rest[:24]; carried = rest[24:]
    for i in cut_owner: rows[i]["disposition"], rows[i]["reason"] = "cut", "no owner could be named"
    for i in cut_base: rows[i]["disposition"], rows[i]["reason"] = "cut", "no baseline could be found"
    for i in cut_misc: rows[i]["disposition"], rows[i]["reason"] = "cut", "decoration or duplicate in another unit"
    for i in merged: rows[i]["disposition"] = "merged"
    for i in carried: rows[i]["disposition"] = "carried"
    return rows


def feb_audit() -> dict:
    r = feb_paper()
    byp = [sum(1 for x in r if x["page"] == p) for p in range(1, len(FEB_PAGES) + 1)]
    return dict(paper_sent=FEB_PACK_SENT.isoformat(), pages=len(FEB_PAGES), numbers=len(r), owner=sum(x["owner"] for x in r),
                baseline=sum(x["baseline"] for x in r), status=sum(x["status"] for x in r), gate=sum(x["gate"] for x in r),
                all_four=sum(1 for x in r if x["owner"] and x["baseline"] and x["status"] and x["gate"]),
                repeated=sum(x["repeated"] for x in r), reworded=sum(x["reworded"] for x in r), baseline_moved=sum(x["moved"] for x in r),
                carried=sum(1 for x in r if x["disposition"] == "carried"), merged=sum(1 for x in r if x["disposition"] == "merged"),
                cut=sum(1 for x in r if x["disposition"] == "cut"), cut_reasons=dict(Counter(x["reason"] for x in r if x["reason"])), by_page=byp,
                any_field=sum(1 for x in r if x["owner"] or x["baseline"] or x["status"] or x["gate"]))


# ---- the builder
def check_line(l: dict) -> list:
    e = []
    for f in ("status", "gate_text", "owner", "baseline", "baseline_date", "baseline_source", "as_at", "value", "wording"):
        if not l.get(f):
            e.append(f"{l['id']}: blank {f}")
    if l["status"] and l["status"] != RECORD and l["status"] not in STATUS_ORDER:
        e.append(f"{l['id']}: status '{l['status']}' is not one of the five words or Record")
    if l["owner"] and l["owner"] not in PEOPLE:
        e.append(f"{l['id']}: owner '{l['owner']}' is not a named person")
    if l["gate"] not in GATE_CLASSES:
        e.append(f"{l['id']}: gate class missing")
    if l["inputs"]:
        w = _weakest(l["inputs"])
        if l["status"] != w:
            e.append(f"{l['id']}: derived line prints '{l['status']}', its weakest input is '{w}'")
    return e


def check_baselines(lines: list, previous: dict) -> list:
    """previous: id -> (baseline, baseline_date). A baseline that differs from the last pack needs a recorded event."""
    e = []
    for l in lines:
        p = previous.get(l["id"])
        if p and (l["baseline"], l["baseline_date"]) != p and not l.get("baseline_event"):
            e.append(f"{l['id']}: baseline changed from {p[0]} ({p[1]}) to {l['baseline']} ({l['baseline_date']}) with no recorded event")
    return e


COLS = dict(wording=40, status=17, gate=30, owner=15, baseline=36)


def row_height(l: dict) -> int:
    def h(s, w): return max(1, len(textwrap.wrap(str(s), w)))
    return max(h(f"{l['wording']}: {l['value']}", COLS["wording"]), h(l["status"], COLS["status"]), h(l["gate_text"], COLS["gate"]),
               h(l["owner"], COLS["owner"]), h(f"{l['baseline']}, {l['baseline_date']}, {l['baseline_source']}", COLS["baseline"])) + 1


PAGE_FURNITURE = {1: 6, 2: 6, 3: 6, 4: 6, 5: 6, 6: 6}      # title, column heads, as-at line, owner line, foot rule
PAGE_TEXT = {1: 0, 2: 14, 3: 14, 4: 14, 5: 14, 6: 12}      # lines of chart and prose the page also holds (stated)


def layout(lines: list | None = None) -> dict:
    ls = lines if lines is not None else LINES
    used = {p: PAGE_FURNITURE[p] + PAGE_TEXT[p] for p in range(1, PAGES + 1)}
    for l in ls:
        used[l["page"]] = used.get(l["page"], 0) + row_height(l)
    return dict(pages=max(used), budget=PAGE_LINE_BUDGET, lines_used=used, fits=all(v <= PAGE_LINE_BUDGET for v in used.values()))


def build(lines: list | None = None, previous: dict | None = None) -> dict:
    ls = lines if lines is not None else LINES
    errs = [x for l in ls for x in check_line(l)]
    byid = {l["id"]: l for l in ls}
    for l in ls:
        par = byid.get(l["parent"]) if l.get("parent") else None
        if par is not None and l["gate"] != par["gate"]:
            errs.append(f"{l['id']}: gate class {l['gate']} differs from its parent {par['id']} ({par['gate']})")
    errs += check_baselines(ls, previous if previous is not None else previous_pack_baselines())
    lay = layout(ls)
    if not lay["fits"]:
        errs.append("page over its line budget")
    return dict(lines=len(ls), refused=errs, layout=lay, printed=not errs)


def previous_pack_baselines() -> dict:
    """What the last pack printed as baselines for lines that existed then (the February paper, for the lines carried forward)."""
    return {l["id"]: (l["baseline"], l["baseline_date"]) for l in LINES if l["id"] in ("B01", "B02", "B03", "B06", "B07", "S17", "S18")}


def gate_summary(lines: list | None = None) -> dict:
    ls = lines if lines is not None else LINES
    c = Counter(l["gate"] for l in ls)
    return dict(pack_complete=c["PC"], condition_open=c["PO"], production_no_condition=c["PG"], no_gate=c["NG"],
                board_open=sum(1 for l in ls if l["board"] and l["gate"] == "PO"))


def status_summary(lines: list | None = None, board_only: bool = False) -> dict:
    ls = [l for l in (lines if lines is not None else LINES) if l["board"] or not board_only]
    c = Counter(l["status"] for l in ls)
    return {k: c.get(k, 0) for k in [RECORD] + STATUS_ORDER[::-1]}


def baseline_summary(lines: list | None = None) -> dict:
    ls = lines if lines is not None else LINES
    first = sum(1 for l in ls if l["baseline"].startswith("none"))
    return dict(with_baseline=len(ls) - first, first_reading=first)


def owners() -> dict:
    c = Counter(l["owner"] for l in LINES)
    return dict(c.most_common())


def schedule() -> dict:
    rows = []
    for b, (due, days, kind) in PACK_PLAN.items():
        l = next(x for x in LINES if x["id"] == b)
        board = BOARD_AUG if due < D(2033, 8, 12) else BOARD_NOV
        rows.append(dict(id=b, figure=l["wording"], owner=l["owner"], due=due.isoformat(), weekday=due.strftime("%a"), days=days, kind=kind, board=board.isoformat()))
    aug = sum(1 for r in rows if r["board"] == BOARD_AUG.isoformat())
    return dict(rows=rows, total_days=sum(r["days"] for r in rows), august=aug, november=len(rows) - aug,
                open_at_may=len(rows), open_at_august=len(rows) - aug, open_at_november=0,
                last_due=max(r["due"] for r in rows), limit=CONDITION_LIMIT.isoformat(), all_within_limit=all(r["due"] <= CONDITION_LIMIT.isoformat() for r in rows))


# ---- derived money lines
def money() -> dict:
    cost, value = 2_726_786.63, 3_349_950.00
    low, high = 2_513_911.30, 3_055_834.62
    budget = 2_900_000.00
    return dict(run_cost=cost, value_base=value, surplus=round(value - cost, 2), budget=budget, under_budget_usd=round(budget - cost, 2),
                under_budget_pct=round(100 * (budget - cost) / budget, 1), range_low=low, range_high=high,
                under_high_pct=round(100 * (high - cost) / high, 1), accepted_map=489_036.16,
                value_vs_map=round(value / 489_036.16, 1), latticework=1_597_200.00, halden_like_for_like=959_306.63,
                saving=round(1_597_200.00 - 959_306.63, 2), model_calls=93_266.63, model_share=round(100 * 93_266.63 / cost, 1))


def deltas() -> dict:
    """The differences the prose quotes, each from a register value and its baseline."""
    g = {l["id"]: l for l in LINES}
    m = money()
    return dict(inventory_change_usd=round(g["B01"]["num"] - 779_418_265.30, 2), inventory_change_pct=round(100 * (g["B01"]["num"] - 779_418_265.30) / 779_418_265.30, 2),
                otd_points=round(87.6 - 87.1, 1), cost_under_budget_usd=m["under_budget_usd"], cost_under_budget_pct=m["under_budget_pct"],
                value_vs_accepted_map_times=m["value_vs_map"], products_change=35 - 38, falls_change=6 - 1,
                regular_users_points=round(100 * 156 / 288 - 100 * 140 / 288, 1), regular_users_share_pct=round(100 * 156 / 288, 1),
                attestations_overdue_change=1 - 3, trace_seconds=238, trace_baseline_person_seconds=3 * 3 * 8 * 3600,
                reserve_share_of_owned_pct=round(100 * 39_201_358.25 / ap.figure()["owned_gross_usd"], 1),
                numbers_cut_pct=round(100 * (83 - 30) / 83, 1), pages_cut_pct=round(100 * (19 - 6) / 19, 1))


def board_summary() -> dict:
    b = [l for l in LINES if l["board"]]
    inv = next(l for l in LINES if l["id"] == "B01")
    return dict(board_lines=len(b), supporting_lines=len(LINES) - len(b), lines=len(LINES), records=sum(1 for l in b if l["kind"] == "Record"),
                claims=sum(1 for l in b if l["kind"] == "Claim"), board_status=status_summary(board_only=True), all_status=status_summary(),
                gates=gate_summary(), baselines=baseline_summary(), inventory_change_usd=round(inv["num"] - 779_418_265.30, 2),
                inventory_change_pct=round(100 * (inv["num"] - 779_418_265.30) / 779_418_265.30, 2))


# ---- reading of the pack by a third person
READ = OrderedDict([
    ("R1", ("Open the register row for each of the 30 lines and compare the four fields", 1260, 1020)),
    ("R2", ("Recompute the two derived lines from their inputs (B05, S04)", 240, 150)),
    ("R3", ("Compare every baseline with the last pack's and the register's event log", 420, 300)),
    ("R4", ("Count the open conditions against the gate register (11) and the pack register (1 of 12)", 180, 90)),
    ("R5", ("Count the pages and check each against its line budget", 60, 40))])


def reading() -> dict:
    d = sum(v[1] for v in READ.values()); c = sum(v[2] for v in READ.values())
    return dict(steps=[dict(id=k, what=v[0], first_s=v[1], second_s=v[2]) for k, v in READ.items()], first_s=d, second_s=c,
                first=f"{d // 60} min {d % 60:02d} s", second=f"{c // 60} min {c % 60:02d} s", reader="Sana Iqbal", lines=len(LINES))


def feb_effort() -> dict:
    return dict(feb_working_days=11, may_working_days=3, feb_sources="eleven Data Office sheets and two decks",
                may_sources="the number register and the pack register")


# ---- failure injections
def inject_derived_best() -> dict:
    ls = [dict(l) for l in LINES]
    for l in ls:
        if l["inputs"]:
            l["status"] = max([s for s in l["inputs"] if s != RECORD], key=STATUS_ORDER.index)
    r = build(ls)
    ok = status_summary(LINES)
    bad = status_summary(ls)
    return dict(injection="derived-inherits-best", refused=r["refused"], claimed_before=ok[MC], claimed_after=bad[MC],
                measured_in_production_before=ok[MP], measured_in_production_after=bad[MP], derived_lines=[l["id"] for l in ls if l["inputs"]])


def inject_moved_baseline() -> dict:
    ls = [dict(l) for l in LINES]
    b03 = next(l for l in ls if l["id"] == "B03")
    b03["baseline"], b03["baseline_date"] = "$3,055,834.62", "2032-03-05"
    m = money()
    r = build(ls)
    return dict(injection="moved-baseline", refused=r["refused"], under_baseline_printed_pct=m["under_high_pct"], under_baseline_true_pct=m["under_budget_pct"],
                moved_to="the high end of the scenario range", moved_from="the budget set with HAL-COST-001")


def inject_blank_is_green() -> dict:
    ls = [dict(l) for l in LINES]
    for l in ls:
        if l["id"] in ("S14", "S15", "S16"):
            l["gate_text"] = ""
    r = build(ls)
    # the renderer that treats a blank cell as "passed" counts them as Production passed
    blank = sum(1 for l in ls if not l["gate_text"])
    g = gate_summary(LINES)
    return dict(injection="blank-gate-is-green", refused=r["refused"], blank_cells=blank, passed_before=g["pack_complete"] + g["production_no_condition"],
                passed_if_blank_is_green=g["pack_complete"] + g["production_no_condition"] + blank, open_conditions=g["condition_open"])


def injections() -> dict:
    return {"derived-inherits-best": inject_derived_best(), "moved-baseline": inject_moved_baseline(), "blank-gate-is-green": inject_blank_is_green()}


def scoreboard() -> dict:
    s = status_summary(board_only=True)
    return {"falls_recorded": 6, "gate_register_entries": 39, "governed_products": 35,
            "board_figures_with_an_assurance_pack": "1 of 12", "open_conditions_on_board_figures": gate_summary()["board_open"],
            "numbers_in_the_data_office_paper": f"{len(LINES)} (February: {FEB_COUNTS['numbers']})",
            "numbers_with_all_four_fields": f"{len(LINES)} of {len(LINES)} (February: 0 of {FEB_COUNTS['numbers']})",
            "board_figures_claimed": f"{s[MC]} of 12", "days_from_quarter_end_to_paper": (PACK_SENT - ap.QUARTER_END).days,
            "reading_time": reading()["first"]}


TIMELINE = [
    (FEB_PACK_SENT, "February Data Office paper goes out: 19 pages, 83 numbers"),
    (FEB_BOARD, "Board meets on the February paper"),
    (DOROTHY_ASKED, "Audit committee: Dorothy Ellery asks for the other eleven beside every number of the board pack"),
    (AUDIT_START, "Elena Vasquez and Kofi Mensah start counting the numbers in the February paper"),
    (AUDIT_DONE, "Count finished; every number sorted as carried, merged or cut"),
    (AUDIT_REPORTED, "Count reported to Dorothy Ellery and Steven Kaminski"),
    (DESIGN, "Design session: the four fields, the five statuses, the page budget"),
    (STANDARD_SIGNED, "HAL-BRD-001 signed; gate register entry 39 for the board pack builder"),
    (FROZEN, "Register frozen at 09:00; builder run, thirty lines printed"),
    (READ_DAY, "Sana Iqbal reads the pack against the registers"),
    (PACK_SENT, "Pack goes to the board, 42 days after the quarter end"),
    (BOARD, "Board meeting"),
    (D(2033, 5, 27), "OWASP ASI07 tests due (Chapter 55)"),
    (D(2033, 6, 3), "First of the eleven packs due (run cost, B03)"),
    (D(2033, 8, 18), "Board: five conditions still open"),
    (D(2033, 10, 21), "Last of the eleven packs due (W1 cost per draft, B11)"),
    (BOARD_NOV, "Board: no open condition expected")]


def timeline() -> list:
    return [{"date": d.isoformat(), "event": e} for d, e in TIMELINE]


RULES = OrderedDict([
    ("B1", "Every number has four fields: a claim status, a gate status, a named owner and a baseline with its date and source. The builder prints nothing with a blank."),
    ("B2", "The status is one of the five words of the ledger, or Record for a reading from a system of record. No adjective is a status."),
    ("B3", "A derived number takes the weakest status of its inputs; a number built from records only is a record."),
    ("B4", "A gate cell says what the gate is: pack complete, condition open with a due date no more than six months after it opened, or no gate with the reason. A blank is refused, never read as a pass."),
    ("B5", "A baseline is fixed when a line is first printed and moves only with a recorded event: date, owner, reason. The old baseline prints beside the new one for one more pack."),
    ("B6", "The owner is a named person, the one who answers for the number at the board."),
    ("B7", "Six pages, forty-six lines a page. A number that does not fit is cut or moved to the register, never set smaller."),
    ("B8", "Numbers are printed from the register. Nothing is typed into the pack."),
])

NARRATIVE = {
    "dorothy_request_words": "the other eleven, beside every number, and not twelve packs",
    "dorothy_rule_2026": "she would read the page before every committee meeting until the column of Claimed was shorter than the column of everything else",
    "feb_paper_pages": 19, "feb_paper_numbers": 83, "feb_build_days": 11, "may_build_days": 3,
    "design_session_hours": 2, "design_attendees": "Elena Vasquez, Kofi Mensah, Steven Kaminski, Walt Brubaker, Patrick Mulcahy, Teresa Lund",
    "standard_signers": "Elena Vasquez, Steven Kaminski and Patrick Mulcahy",
    "reader": "Sana Iqbal", "pencil": "Dorothy prints the pack and reads it with a pencil",
    "carl_cut": "three of Carl Henriksen's numbers were cut, all from the operations update",
    "graham": "Graham Ostrow, a non-executive director who joined the board in January 2033",
    "claimed_rule": "the Claimed column on page 1 is two lines of twelve",
    "builder": "Kofi Mensah builds the pack for Steven Kaminski",
    "dorothy_ticks": "29 ticks in February (the owner count), 30 in May; she reads from the back with a pencil",
    "kofi_calls": "Kofi rang 4 people during the February count; 11 working days then, 3 for May",
    "design_chose": "Dorothy chose not to attend the 2 hour session on Mon 2 May; Patrick carried her request",
    "steven_check_minutes": 22,
    "carl_detail": "two with no baseline (first reading in June), one ownerless vendor-dashboard figure",
    "first_read": "Wed 11 May: Sana found two register errors (gate class on S12 and S13, one baseline date); Kofi then added the parent-gate check",
    "condition_limit": "six months, Fri 21 Oct 2033",
    "register_owner": "Kofi keeps the register in the pipeline repository, changed by pull request",
    "census_path": "P25, the board pack builder, failed open in the 2030 census (Chapter 46)",
}


def run_chapter() -> dict:
    return {"seed": SEED, "as_of": AS_OF.isoformat(), "february": feb_audit(), "summary": board_summary(), "deltas": deltas(), "build": build(), "layout": layout(),
            "schedule": schedule(), "money": money(), "reading": reading(), "injections": injections(), "scoreboard": scoreboard(),
            "timeline": timeline(), "rules": dict(RULES), "narrative": NARRATIVE}


def register_csv(inject: str | None = None) -> str:
    out = io.StringIO(); w = csv.writer(out, lineterminator="\n")
    w.writerow(["id", "page", "board", "wording", "value", "kind", "status", "gate", "owner", "baseline", "baseline_date", "baseline_source", "as_at"])
    for l in LINES:
        w.writerow([l["id"], l["page"], int(l["board"]), l["wording"], l["value"], l["kind"], l["status"], l["gate_text"], l["owner"],
                    l["baseline"], l["baseline_date"], l["baseline_source"], l["as_at"]])
    return out.getvalue()


def report_markdown() -> str:
    b = build(); s = board_summary(); f = feb_audit()
    out = [f"# Board pack, May 2033 (halden-kit ch56, Worked scenario)", "", f"Seed {SEED}. No language model is called. Standard {STANDARD}.", "",
           f"- Numbers printed: {len(LINES)} on {PAGES} pages (February paper: {f['numbers']} on {f['pages']} pages, {f['all_four']} with all four fields)",
           f"- Builder: {'printed' if b['printed'] else 'refused ' + str(len(b['refused'])) + ' lines'}",
           f"- Board figures: {s['board_lines']}; open HAL-ASR-001 conditions: {s['gates']['board_open']}",
           "", "| Id | Page | Wording | Value | Status | Gate | Owner | Baseline |", "|---|---|---|---|---|---|---|---|"]
    out += [f"| {l['id']} | {l['page']} | {l['wording']} | {l['value']} | {l['status']} | {l['gate_text']} | {l['owner']} | {l['baseline']} ({l['baseline_date']}) |" for l in LINES]
    return "\n".join(out) + "\n"


def log_csv(inject: str | None = None) -> str:
    return register_csv(inject)

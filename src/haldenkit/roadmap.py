"""Chapter 57: the twelve-month roadmap, the gate register projected forward with the first thirty days in detail
(Worked scenario; no language model is called).

Chapter 56 closed on a minute that ends on a date: the eleven assurance packs still owed fall due between Friday 3 June and
Friday 21 October 2033. This module turns the dates in that minute, the planned gate register entries and the board calendar
into a roadmap of twenty-four items for the twelve months from Monday 23 May 2033 to the board of Thursday 18 May 2034. Every
item has a named owner, a start and due date, builder-days, its dependencies and, for an item that is a gate, what stops if the
gate fails. The checker (HAL-RMP-001) refuses an item with a team for an owner, a due date before a dependency's due date, a
gate with no stop rule, a weekend date, and a month whose builder-days exceed the stated capacity. Three failure injections.

Owners, dates, builder-days and capacity are stated inputs of a Worked scenario. Slack, dependents, monthly load, counts and
the projected register are computed. Seed 20261085.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import random
from collections import OrderedDict

from . import board_pack as bp

SEED = 20261085
AS_OF = dt.date(2026, 12, 12)
D = dt.date
STANDARD = "HAL-RMP-001"
BOARD_MAY = bp.BOARD                  # Thu 19 May 2033
START = D(2033, 5, 23)                # Mon: day 1 of the roadmap
DAY30 = START + dt.timedelta(days=29) # Tue 21 Jun 2033: day 30
SIGNED = D(2033, 5, 25)               # Wed: Steven Kaminski signs HAL-RMP-001 and the roadmap
BOARDS = [bp.BOARD_AUG, bp.BOARD_NOV, D(2034, 2, 16), D(2034, 5, 18)]   # all Thursdays
END = BOARDS[-1]
CAPACITY = 8.5                        # builder-days a month: Kofi Mensah 1.5 days a week plus Sana Iqbal half a day a week, about 4.3 weeks a month, rounded down
REGISTER_NOW = 39
PEOPLE = bp.PEOPLE | {"Sana Iqbal"}

PACK_OWNER = {r["id"]: r["owner"] for r in bp.schedule()["rows"]}

# id, title, owner, start, due, builder-days, depends, gate entry (planned) or None, what stops if it fails
ITEMS = [
    ("R01", "Roadmap and HAL-RMP-001 signed", "Steven Kaminski", D(2033, 5, 23), D(2033, 5, 25), 0.5, (), None, ""),
    ("R02", "OWASP ASI07 tests run and recorded", "Hannah Voss", D(2033, 5, 23), D(2033, 5, 27), 2.0, (), None, ""),
    ("R03", "Per-product statuses for the value base", "Ravi Sundaram", D(2033, 5, 24), D(2033, 6, 1), 1.5, (), None, ""),
    ("R04", "Pack B03, run cost", PACK_OWNER["B03"], D(2033, 5, 23), D(2033, 6, 3), 2.5, (), None, ""),
    ("R05", "Series extract for lines with four or more points", "Kofi Mensah", D(2033, 6, 6), D(2033, 6, 10), 1.0, (), None, ""),
    ("R06", "Gate 40: paper builder re-gated with the parent-gate check", "Teresa Lund", D(2033, 6, 8), D(2033, 6, 15), 1.0, ("R05",), 40,
     "the August paper is built from the register by hand and every page carries a notice that the builder is not gated"),
    ("R07", "Pack B04, value base", PACK_OWNER["B04"], D(2033, 5, 26), D(2033, 6, 17), 3.0, ("R03",), None, ""),
    ("R08", "Pack B05, surplus (derivation)", PACK_OWNER["B05"], D(2033, 6, 16), D(2033, 6, 17), 0.5, ("R04", "R07"), None, ""),
    ("R09", "Day-30 review with Patrick Mulcahy", "Elena Vasquez", D(2033, 6, 21), D(2033, 6, 21), 0.5, ("R01", "R02", "R04", "R06", "R08"), None, ""),
    ("R10", "Pack B02, on-time delivery", PACK_OWNER["B02"], D(2033, 6, 27), D(2033, 7, 1), 2.0, (), None, ""),
    ("R11", "Gate 41: ASI07 controls in production", "Hannah Voss", D(2033, 6, 27), D(2033, 7, 8), 1.5, ("R02",), 41,
     "the two agent workflows stay in shadow and B10 prints with its condition open past its due date"),
    ("R12", "Pack B10, OWASP mapping", PACK_OWNER["B10"], D(2033, 7, 4), D(2033, 7, 15), 1.5, ("R02", "R11"), None, ""),
    ("R13", "Pack B12, trace time (count)", PACK_OWNER["B12"], D(2033, 7, 25), D(2033, 7, 29), 0.5, (), None, ""),
    ("R14", "Gate 42: series builder for the August paper", "Kofi Mensah", D(2033, 7, 18), D(2033, 8, 5), 2.0, ("R05", "R06"), 42,
     "the August paper prints two points, as May did, and says so on page 1"),
    ("R15", "August paper sent", "Steven Kaminski", D(2033, 8, 8), D(2033, 8, 11), 1.0, ("R06", "R10", "R12", "R13", "R14"), None, ""),
    ("R16", "Packs B06 and B07 (counts)", PACK_OWNER["B06"], D(2033, 9, 5), D(2033, 9, 9), 1.0, (), None, ""),
    ("R17", "Pack B08 (count)", PACK_OWNER["B08"], D(2033, 9, 19), D(2033, 9, 23), 1.0, (), None, ""),
    ("R18", "Pack B09 (count)", PACK_OWNER["B09"], D(2033, 10, 3), D(2033, 10, 7), 0.5, (), None, ""),
    ("R19", "Pack B11, W1 cost per draft", PACK_OWNER["B11"], D(2033, 10, 10), D(2033, 10, 21), 1.0, ("R04",), None, ""),
    ("R20", "November paper sent", "Steven Kaminski", D(2033, 11, 7), D(2033, 11, 10), 1.0, ("R16", "R17", "R18", "R19"), None, ""),
    ("R21", "Gate 43: census of paths re-run", "Teresa Lund", D(2034, 1, 2), D(2034, 1, 13), 3.0, ("R06",), 43,
     "no new path enters production until the census closes; open findings go to the February paper"),
    ("R22", "February paper sent", "Steven Kaminski", D(2034, 2, 6), D(2034, 2, 9), 1.0, ("R21",), None, ""),
    ("R23", "Gate 44: entries 1 to 20 re-certified", "Patrick Mulcahy", D(2034, 3, 6), D(2034, 3, 24), 4.0, ("R21",), 44,
     "an entry not re-certified is marked lapsed in the register and its product prints as Production passed, lapsed"),
    ("R24", "May 2034 paper and roadmap for year two", "Elena Vasquez", D(2034, 5, 1), D(2034, 5, 11), 1.5, ("R22", "R23"), None, ""),
]


def items(src=None) -> list:
    src = ITEMS if src is None else src
    return [dict(id=i, title=t, owner=o, start=s, due=d, days=b, depends=list(dep), gate=g, stops=st) for i, t, o, s, d, b, dep, g, st in src]


def workdays(a: dt.date, b: dt.date) -> int:
    """Working days strictly after a up to and including b (negative if b is before a)."""
    if b < a:
        return -workdays(b, a)
    return sum(1 for k in range(1, (b - a).days + 1) if (a + dt.timedelta(days=k)).weekday() < 5)


def horizon(d: dt.date) -> str:
    if d <= DAY30:
        return "First 30 days"
    for b, name in zip(BOARDS, ["To the August board", "To the November board", "To the February board", "To the May board"]):
        if d <= b:
            return name
    return "After"


def check(its: list | None = None, capacity: float = CAPACITY) -> list:
    its = items() if its is None else its
    by = {x["id"]: x for x in its}
    e = []
    for x in its:
        if x["owner"] not in PEOPLE:
            e.append(f"{x['id']}: owner '{x['owner']}' is not a named person")
        for f in ("start", "due"):
            if x[f].weekday() >= 5:
                e.append(f"{x['id']}: {f} {x[f].isoformat()} falls on a {x[f].strftime('%A')}")
        if x["due"] < x["start"]:
            e.append(f"{x['id']}: due before it starts")
        for d in x["depends"]:
            if d not in by:
                e.append(f"{x['id']}: depends on unknown item {d}")
            elif by[d]["due"] > x["due"]:
                e.append(f"{x['id']}: due {x['due'].isoformat()} before its dependency {d} ({by[d]['due'].isoformat()})")
        if x["gate"] and not x["stops"]:
            e.append(f"{x['id']}: gate {x['gate']} has no rule for what stops if it fails")
        if x["days"] <= 0:
            e.append(f"{x['id']}: no builder-days")
    for m, v in load(its).items():
        if v > capacity:
            e.append(f"{m}: {v:.1f} builder-days booked against a capacity of {capacity:.1f}")
    return e


def load(its: list | None = None) -> "OrderedDict[str, float]":
    """Builder-days spread evenly over the working days of each item, summed by calendar month."""
    its = items() if its is None else its
    out = OrderedDict()
    for x in sorted(its, key=lambda y: y["start"]):
        days = [x["start"] + dt.timedelta(days=k) for k in range((x["due"] - x["start"]).days + 1)]
        days = [d for d in days if d.weekday() < 5] or [x["due"]]
        for d in days:
            k = d.strftime("%Y-%m")
            out[k] = out.get(k, 0.0) + x["days"] / len(days)
    return OrderedDict((k, round(v, 2)) for k, v in sorted(out.items()))


def dependents(iid: str, its: list | None = None) -> list:
    its = items() if its is None else its
    found, frontier = [], [iid]
    while frontier:
        cur = frontier.pop()
        for x in its:
            if cur in x["depends"] and x["id"] not in found:
                found.append(x["id"]); frontier.append(x["id"])
    return sorted(found)


def slack(its: list | None = None) -> dict:
    """Working days between the latest dependency's due date and the item's due date."""
    its = items() if its is None else its
    by = {x["id"]: x for x in its}
    return {x["id"]: min(workdays(by[d]["due"], x["due"]) for d in x["depends"]) for x in its if x["depends"]}


def first30() -> list:
    s = slack()
    return [dict(id=x["id"], title=x["title"], owner=x["owner"], start=x["start"].isoformat(), due=x["due"].isoformat(),
                 weekday=x["due"].strftime("%a"), day=(x["due"] - START).days + 1, days=x["days"], depends=x["depends"],
                 slack=s.get(x["id"]), gate=x["gate"], stops=x["stops"], dependents=dependents(x["id"]))
            for x in items() if x["due"] <= DAY30]


def register_projection() -> list:
    rows, n = [], REGISTER_NOW
    for x in sorted(items(), key=lambda y: y["due"]):
        if x["gate"]:
            n += 1
            assert n == x["gate"]
            rows.append(dict(entry=x["gate"], item=x["id"], title=x["title"], owner=x["owner"], due=x["due"].isoformat(),
                             weekday=x["due"].strftime("%a"), horizon=horizon(x["due"]), stops=x["stops"], dependents=dependents(x["id"])))
    return rows


def horizons() -> "OrderedDict[str, dict]":
    out = OrderedDict()
    for x in items():
        h = horizon(x["due"])
        o = out.setdefault(h, dict(items=0, days=0.0, gates=0))
        o["items"] += 1; o["days"] = round(o["days"] + x["days"], 2); o["gates"] += 1 if x["gate"] else 0
    return out


def conditions_open() -> list:
    """Open HAL-ASR-001 conditions on board figures at each board date, from the pack items."""
    due = [x["due"] for x in items() if x["title"].startswith("Pack")]
    n_packs = {"R16": 2}
    rows = []
    for b in [BOARD_MAY] + BOARDS:
        closed = sum(n_packs.get(x["id"], 1) for x in items() if x["title"].startswith("Pack") and x["due"] <= b)
        rows.append(dict(board=b.isoformat(), weekday=b.strftime("%a"), open=11 - closed))
    return rows


def summary() -> dict:
    its = items(); f = first30()
    return dict(items=len(its), gates=sum(1 for x in its if x["gate"]), builder_days=round(sum(x["days"] for x in its), 1),
                first30_items=len(f), first30_days=round(sum(x["days"] for x in f), 1), first30_gates=sum(1 for x in f if x["gate"]),
                owners=len({x["owner"] for x in its}), start=START.isoformat(), day30=DAY30.isoformat(), end=END.isoformat(),
                register_now=REGISTER_NOW, register_projected=REGISTER_NOW + len(register_projection()),
                peak_month=max(load().items(), key=lambda kv: kv[1]), capacity=CAPACITY, refused=check(),
                tightest=sorted(slack().items(), key=lambda kv: kv[1])[:3], most_dependents=max(((x["id"], len(dependents(x["id"]))) for x in its), key=lambda kv: kv[1]))


# ---- failure injections
def _mut(iid, **kw):
    its = items()
    for x in its:
        if x["id"] == iid:
            x.update(kw)
    return its


def inject_dependency_after() -> dict:
    """R03 (per-product statuses) slips to Fri 24 Jun; the value-base pack R07 keeps its date of Fri 17 Jun."""
    its = _mut("R03", due=D(2033, 6, 24))
    naive_ok = True   # a plan that lists dates without checking dependencies prints it
    return dict(item="R03", new_due="2033-06-24", naive_printed=naive_ok, refused=[e for e in check(its) if "dependency" in e],
                slack_R07=slack(its)["R07"], dependents=dependents("R03", its))


def inject_no_stop_rule() -> dict:
    """Gate 40 is planned with a date and an owner but no rule for what stops if it fails."""
    its = _mut("R06", stops="")
    return dict(item="R06", gate=40, refused=[e for e in check(its) if "no rule" in e], dependents=dependents("R06", its))


def inject_capacity_blind() -> dict:
    """B02 is pulled forward into June to look ahead of plan: start Mon 6 Jun, due Fri 17 Jun."""
    its = _mut("R10", start=D(2033, 6, 6), due=D(2033, 6, 17))
    return dict(item="R10", june_before=load()["2033-06"], june_after=load(its)["2033-06"], capacity=CAPACITY,
                refused=[e for e in check(its) if "capacity" in e])


def injections() -> dict:
    return {"dependency-after": inject_dependency_after(), "no-stop-rule": inject_no_stop_rule(), "capacity-blind": inject_capacity_blind()}


def scoreboard() -> dict:
    s = summary()
    return {"falls_recorded": 6, "gate_register_entries": REGISTER_NOW, "gate_register_entries_planned_by_may_2034": s["register_projected"],
            "governed_products": 35, "board_figures_with_an_assurance_pack": "1 of 12", "open_conditions_on_board_figures": 11,
            "roadmap_items": s["items"], "first_thirty_days": f"{s['first30_items']} items, {s['first30_days']} builder-days",
            "items_refused_by_the_checker": len(s["refused"])}


RULES = OrderedDict([
    ("M1", "Every item has one named owner, a start date, a due date and builder-days. No team owns an item."),
    ("M2", "Dates are working days. A date on a weekend is refused."),
    ("M3", "An item is due on or after every item it depends on. The checker refuses the reverse, whatever the item's priority."),
    ("M4", "A gate item says what stops if the gate fails, in one sentence a director could act on."),
    ("M5", "No month carries more builder-days than the stated capacity. Pulling work forward is a change to the roadmap, not a gain."),
    ("M6", "The first thirty days are planned to the day; the rest to the board date by which it must be done."),
    ("M7", "The roadmap is re-run at each board date from the register. Nothing is typed into it."),
])

NARRATIVE = {
    "venue": "the Data Office room on the fourth floor at Milwaukee",
    "first_meeting": "Mon 23 May 2033, 08:30, Elena Vasquez, Steven Kaminski, Kofi Mensah, Hannah Voss, Teresa Lund, Ravi Sundaram",
    "wall": "a strip of brown paper, 4.2 metres, one column per week from 23 May 2033 to 18 May 2034",
    "dorothy_line": "Dorothy asked for a page she could hold beside the minute",
    "capacity_basis": "Kofi Mensah 1.5 days a week and Sana Iqbal half a day a week, about 8.5 builder-days a month",
    "steven_signs": "Wed 25 May 2033",
    "graham_question": "Graham Ostrow asked what would stop if a gate failed, and the first draft could not say",
    "patrick_review": "Tue 21 Jun 2033, day 30, in Patrick Mulcahy's office",
    "signed_time": "16:10 on Wed 25 May 2033; Steven initialled the nine first-thirty-day cards and wrote 'to the board' across the other fifteen",
    "covering_note": "one page, five paragraphs, sent to Dorothy Ellery and Graham Ostrow Thu 26 May 2033; Dorothy replied through Patrick Mon 30 May asking for the 'not yet owned' sheet",
    "not_yet_owned": "a second vendor review; automating the pack builder's evidence collection",
    "first_file": "Kofi's first file had June over capacity (B04 starting in June, B02 starting Mon 20 Jun); Elena moved B04 to start Thu 26 May and B02 to start Mon 27 Jun",
}


def run_chapter() -> dict:
    return {"seed": SEED, "as_of": AS_OF.isoformat(), "summary": summary(), "first30": first30(), "register": register_projection(),
            "horizons": horizons(), "load": load(), "conditions": conditions_open(), "injections": injections(),
            "scoreboard": scoreboard(), "rules": dict(RULES), "narrative": NARRATIVE}


def roadmap_csv(inject: str | None = None) -> str:
    out = io.StringIO(); w = csv.writer(out, lineterminator="\n")
    w.writerow(["id", "title", "owner", "start", "due", "builder_days", "depends", "gate", "stops"])
    for x in items():
        w.writerow([x["id"], x["title"], x["owner"], x["start"], x["due"], x["days"], " ".join(x["depends"]), x["gate"] or "", x["stops"]])
    return out.getvalue()


def report_markdown() -> str:
    s = summary()
    out = [f"# Twelve-month roadmap (halden-kit ch57, Worked scenario)", "", f"Seed {SEED}. No language model is called. Standard {STANDARD}.", "",
           f"- Items: {s['items']} ({s['gates']} gates), {s['builder_days']} builder-days, {s['start']} to {s['end']}",
           f"- First 30 days: {s['first30_items']} items, {s['first30_days']} builder-days", f"- Checker: {'clean' if not s['refused'] else s['refused']}",
           "", "| Id | Item | Owner | Due | Builder-days | Depends |", "|---|---|---|---|---|---|"]
    out += [f"| {x['id']} | {x['title']} | {x['owner']} | {x['due']} | {x['days']} | {' '.join(x['depends'])} |" for x in items()]
    return "\n".join(out) + "\n"

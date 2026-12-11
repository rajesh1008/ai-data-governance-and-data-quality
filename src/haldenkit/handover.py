"""Chapter 49: after the vendor leaves, managed service or hand-over (Worked scenario; no language model is called).

Chapter 48 ended at the board of Thu 20 Nov 2031, where Dorothy Ellery asked who would run what Latticework Data had built
and run once its contract ended on Wed 31 Dec 2031. This module holds what Halden used to answer her: the fourteen items of the
Hand-Over Board, the five proofs an item needs before it counts as Halden's, the board replayed on days 0, 30, 60 and 90, the
duties found by reading the vendor's schedules and tickets, the asset register, the ticket history and the incident classes,
the on-call arithmetic, the runbook and its cold reads, the refresh calendar, the eight hand-over clauses, the rule that
chooses between a managed service and ownership, Copperfield's one page and three failure injections.

Item counts, ticket counts, dates and test results are stated inputs for a Worked scenario, not measurements of Halden, of
Latticework or of any product. Seed 20261077.
"""
from __future__ import annotations

import datetime as dt
from collections import Counter, OrderedDict

SEED = 20261077
STANDARD = "HAL-HO-001"
BOARD = dt.date(2031, 11, 20)            # Thu: Dorothy Ellery asks who will run what Latticework built
DECISION = dt.date(2031, 11, 28)         # Fri: the decision paper signed (Elena Vasquez, Carl Henriksen, Steven Kaminski)
DAY1 = dt.date(2031, 12, 1)              # Mon: day 1 of the ninety days
ADDENDUM = dt.date(2031, 12, 5)          # Fri: hand-over addendum signed (Joanna Kessler; Greg Pilling for Latticework)
INVENTORY_DONE = dt.date(2031, 12, 10)   # Wed: inventory complete; the gap on H05 found
NEXT_BOARD = dt.date(2031, 12, 18)       # Thu: the next board
LW_ENDS = dt.date(2031, 12, 31)          # Wed: Latticework's contract ends; its on-call ends 17:00; Halden's rota starts
INC0007 = dt.date(2032, 1, 5)            # Mon 03:12: the harvest hangs on a stale lock file; year-end close working day 2
DAY90 = dt.date(2032, 2, 28)             # Sat: day 90; tail support ends
GATE36 = dt.date(2032, 2, 27)            # Fri: gate 36 (Production gate, change of operator)
FIRST_LIVE_REFRESH = dt.date(2032, 3, 16)  # Tue: first Halden-run threshold review
STANDARD_DRAFTED = dt.date(2031, 11, 24)   # Mon: HAL-HO-001 drafted at the inventory workshop
RUNBOOK_DRAFT = dt.date(2031, 12, 11)      # Fri: Latticework's first draft of the runbook (94 steps)
TICKET_READ = (dt.date(2031, 12, 15), dt.date(2031, 12, 19))   # Mon to Fri: the 47 vendor-only tickets read with Latticework's engineers
MANAGED_TERM_MONTHS = 12                   # H06's statement of work, from Thu 1 Jan 2032


def day_no(d: dt.date) -> int:
    """Day 1 is Mon 1 Dec 2031."""
    return (d - DAY1).days + 1


def on_day(n: int) -> dt.date:
    return DAY1 + dt.timedelta(days=n - 1)


# ---------------------------------------------------------------- the five proofs
PROOFS = OrderedDict([
    ("T1", "Seen: Halden holds the source and can rebuild the deployed version from its own repository"),
    ("T2", "Held: every identity, key, certificate and account is in Halden's name, with a Halden sponsor"),
    ("T3", "Run: a named Halden person has run it unaided, twice, with the vendor only watching"),
    ("T4", "Failed: a Halden person has handled a drill with a control down, from the runbook alone"),
    ("T5", "Covered: a second named Halden person has done the same, and both are on the rota"),
])
STATES = OrderedDict([("V", "vendor-run"), ("W", "vendor runs, Halden watches"), ("J", "Halden runs, vendor watches"),
                      ("H", "Halden-run"), ("M", "managed service under Halden's gates")])

# item: (name, what it does, never-list entries touched, writes or decides, follows an external change rate,
#        months to get the skill, Halden owner, primary operator, second operator)
ITEMS = OrderedDict([
    ("H01", ("Sync client (U4)", "applies approved corrections and merges to the master data hub, nightly 22:00", "NL04, NL05", True, False, 1,
             "Hannah Voss", "Tomás Ortega", "Mei Tanaka")),
    ("H02", ("Harvester jobs", "profiles, drafts descriptions and infers edges, nightly 01:00", "NL01, NL03", True, False, 1,
             "Hannah Voss", "Priya Raman", "Tomás Ortega")),
    ("H03", ("Steward-queue tooling", "queue, sort order, per-record receipts", "NL04", True, False, 1,
             "Walt Brubaker", "Samuel Aguilar", "Priya Raman")),
    ("H04", ("Quality agents' schedules and runtime", "arc 3: when the agents run and with which skill versions", "NL04, NL12", True, False, 2,
             "Walt Brubaker", "Mei Tanaka", "Samuel Aguilar")),
    ("H05", ("Duplicate-supplier matcher", "feature code and threshold behind the weekly duplicate run", "NL04", True, False, 2,
             "Joanna Kessler", "Priya Raman", "Mei Tanaka")),
    ("H06", ("MDM hub connector adaptation", "keeps the sync client's connector current with the hub's two releases a year", "NL04", True, True, 6,
             "Ravi Sundaram", "Latticework Data", "Tomás Ortega")),
    ("H07", ("Keyed-set runner", "runs the keyed sets for every skill, model and threshold change", "NL12", False, False, 1,
             "Hannah Voss", "Samuel Aguilar", "Priya Raman")),
    ("H08", ("Monitoring, alerts and the 07:00 check", "eleven morning checks and the pager rules", "", False, False, 1,
             "Ravi Sundaram", "Mei Tanaka", "Tomás Ortega")),
    ("H09", ("Release pipeline and environments", "CI, the copy environment and deployment of approved releases", "NL11, NL12", True, False, 1,
             "Ravi Sundaram", "Tomás Ortega", "Mei Tanaka")),
    ("H10", ("Credentials and certificates", "client certificates, keys, secrets and their rotation", "NL05, NL10", True, False, 1,
             "Neil Hartmann", "Tomás Ortega", "Mei Tanaka")),
    ("H11", ("Model-provider account and spend", "the account the harvester and the agents call, keys and spend caps", "", False, False, 1,
             "Ravi Sundaram", "Mei Tanaka", "Samuel Aguilar")),
    ("H12", ("Threshold and model refresh duties", "quarterly threshold review, keyed-set refresh, model-notice watch", "NL12", True, False, 1,
             "Hannah Voss", "Priya Raman", "Samuel Aguilar")),
    ("H13", ("On-call and incident handling", "the pager, the six incident classes and the first fifteen minutes", "NL04, NL06", True, False, 1,
             "Ravi Sundaram", "the rota of four", "Hannah Voss")),
    ("H14", ("Runbooks, design notes and decision log", "what the people who run it need to know", "", False, False, 1,
             "Hannah Voss", "Samuel Aguilar", "Priya Raman")),
])
MANAGED = "H06"

# proof events: (plan day, item, proof, result). A proof is "passed" while its latest result is a pass.
def _p(*rows):
    return [(d, i, t, "pass") for (d, i, t) in rows]


EVENTS = sorted(
    _p((3, "H01", "T1"), (26, "H01", "T2"), (28, "H01", "T3"), (29, "H01", "T4"), (30, "H01", "T5"),
       (2, "H02", "T1"), (19, "H02", "T2"), (25, "H02", "T3"), (29, "H02", "T4"), (30, "H02", "T5"),
       (3, "H03", "T1"), (12, "H03", "T2"), (20, "H03", "T3"), (27, "H03", "T4"), (30, "H03", "T5"),
       (4, "H04", "T1"), (19, "H04", "T2"), (26, "H04", "T3"), (29, "H04", "T4"), (30, "H04", "T5"),
       (61, "H05", "T1"), (28, "H05", "T2"), (75, "H05", "T3"), (80, "H05", "T4"), (82, "H05", "T5"),
       (6, "H06", "T1"), (30, "H06", "T2"),
       (8, "H07", "T1"), (14, "H07", "T2"), (21, "H07", "T3"), (28, "H07", "T4"), (30, "H07", "T5"),
       (5, "H08", "T1"), (12, "H08", "T2"), (22, "H08", "T3"), (29, "H08", "T4"), (30, "H08", "T5"),
       (6, "H09", "T1"), (18, "H09", "T2"), (26, "H09", "T3"), (29, "H09", "T4"), (30, "H09", "T5"),
       (4, "H10", "T1"), (26, "H10", "T2"), (28, "H10", "T3"), (29, "H10", "T4"), (30, "H10", "T5"),
       (5, "H11", "T1"), (19, "H11", "T2"), (24, "H11", "T3"), (28, "H11", "T4"), (30, "H11", "T5"),
       (9, "H12", "T1"), (15, "H12", "T2"), (30, "H12", "T4"), (30, "H12", "T5"), (107, "H12", "T3"),
       (12, "H13", "T2"), (20, "H13", "T1"), (31, "H13", "T3"), (29, "H13", "T4"), (30, "H13", "T5"),
       (11, "H14", "T1"), (20, "H14", "T2"), (26, "H14", "T3"), (29, "H14", "T4"), (30, "H14", "T5"))
    + [(22, "H14", "T3", "fail")]          # the first cold read of the runbook: eight steps needed the vendor
    + [(36, "H02", "T3", "fail"), (43, "H02", "T3", "pass")]   # INC-0007: the harvest needed the vendor's lock-file step
    , key=lambda e: (e[0], e[1], e[2]))


def proofs_at(item: str, day: int) -> dict:
    last = {}
    for d, i, t, r in EVENTS:
        if i == item and d <= day:
            last[t] = r == "pass"
    return {t: last.get(t, False) for t in PROOFS}


def state(item: str, day: int) -> str:
    p = proofs_at(item, day)
    if item == MANAGED:
        return "M" if p["T1"] and p["T2"] else ("W" if p["T1"] else "V")
    if not p["T1"]:
        return "V"
    if not p["T2"]:
        return "W"
    return "H" if p["T3"] and p["T4"] and p["T5"] else "J"


def board(day: int) -> dict:
    s = {i: state(i, day) for i in ITEMS}
    c = Counter(s.values())
    return {"day": day, "date": on_day(day).isoformat(), "weekday": on_day(day).strftime("%a"), "states": s,
            "counts": {k: c.get(k, 0) for k in STATES}, "open": sorted(i for i, v in s.items() if v not in ("H", "M"))}


def snapshots() -> list:
    return [board(d) for d in (0, 30, 60, 90)]


def blocked(day: int) -> list:
    """Items whose later proofs are in hand but whose earlier proof is not: the checker names the proof that holds them back."""
    out = []
    for i in ITEMS:
        p = proofs_at(i, day)
        if not p["T1"] and (p["T2"] or p["T3"]):
            out.append({"item": i, "name": ITEMS[i][0], "held_back_by": "T1", "also_passed": [t for t in ("T2", "T3", "T4", "T5") if p[t]]})
    return out


def regressions() -> list:
    out, seen = [], {}
    for d, i, t, r in EVENTS:
        if r == "fail":
            out.append({"day": d, "date": on_day(d).isoformat(), "item": i, "proof": t})
    return out


def check_item(item: str, day: int = 90) -> dict:
    name, what, nl, writes, ext, months, owner, op, second = ITEMS[item]
    p = proofs_at(item, day)
    return {"item": item, "name": name, "state": state(item, day), "owner": owner, "operator": op, "second": second,
            "proofs": {t: ("pass" if v else "open") for t, v in p.items()},
            "first_open": next((f"{t}: {PROOFS[t]}" for t, v in p.items() if not v and not (item == MANAGED and t in ("T3", "T4", "T5"))), None)}


# ---------------------------------------------------------------- the rule: managed service or ownership
MUST_OWN = ("the decision (definitions, gates, acceptance)", "the evidence and the keys (receipts, identities, accounts, source)",
            "the switch (the right and the means to stop it and to run without the vendor)")


def decide(item: str, holds_decision=True, holds_evidence=True, holds_switch=True) -> dict:
    name, what, nl, writes, ext, months, owner, op, second = ITEMS[item]
    musts = [holds_decision, holds_evidence, holds_switch]
    if not all(musts):
        miss = [MUST_OWN[i] for i, v in enumerate(musts) if not v]
        return {"item": item, "mode": "neither", "reason": "orphaned: Halden would not hold " + "; ".join(miss)}
    if ext and months > 3:
        return {"item": item, "mode": "managed service",
                "reason": f"the work follows an external release cycle and the skill takes about {months} months to hire; the three musts stay at Halden"}
    return {"item": item, "mode": "ownership", "reason": f"the skill is within reach (about {months} month{'s' if months != 1 else ''}) and the work does not follow an outside release cycle"}


def decisions() -> list:
    return [decide(i) for i in ITEMS]


# ---------------------------------------------------------------- duties, assets, tickets
# (duty, cadence, in the vendor's runbook, next due)
DUTIES = [
    ("D01", "Nightly sync run and the 07:00 morning check", "daily", True),
    ("D02", "Nightly harvest and the run-time alarm", "daily", True),
    ("D03", "Weekly purge of expired steward-queue proposals (Sunday 03:00)", "weekly", False),
    ("D04", "Weekly duplicate-supplier run (Sunday 05:00)", "weekly", True),
    ("D05", "Monthly check of the model-provider invoice against the cap (first working day)", "monthly", False),
    ("D06", "Quarterly threshold review (third Tuesday of March, June, September, December)", "quarterly", False),
    ("D07", "Quarterly rotation of keys and certificates (first working day of the quarter)", "quarterly", False),
    ("D08", "Regression run of the connector on each hub release (twice a year)", "per release", True),
    ("D09", "Annual renewal of the hub API registration (Saturday 28 February 2032)", "annual", False),
    ("D10", "Quarterly drill of the switch list", "quarterly", True),
]
DUTIES_DUE = {"D07": dt.date(2032, 1, 2), "D09": dt.date(2032, 2, 28), "D05": dt.date(2032, 1, 2), "D06": dt.date(2031, 12, 16),
              "D03": dt.date(2032, 1, 4)}

ASSETS = [
    ("A01", "Model-provider account and keys", "Latticework", 19), ("A02", "Hub API registration (renews Sat 28 Feb 2032)", "Latticework", 30),
    ("A03", "Container registry for the matcher and agent images", "Latticework", 28), ("A04", "Monitoring and paging account", "Latticework", 12),
    ("A05", "Repository host and CI project", "Halden", None), ("A06", "U4 client certificate (end date 31 Dec 2031)", "Halden", None),
    ("A07", "Secrets store entries", "Halden", None), ("A08", "Warehouse role for the harvester's profiling", "Halden", None),
    ("A09", "Steward-queue database", "Halden", None),
]

CLASSES = OrderedDict([
    ("C1", {"name": "Wrong write", "example": "INC-0006, the 1,236 batch corrections (Chapter 48)", "tickets": 9, "out_of_hours": 2, "paged_by_rule": 2,
            "vendor_only": 3, "page": "always", "first_fifteen": "use the item's switch; keep the receipts; call the never-list owner"}),
    ("C2", {"name": "Late or failed run", "example": "the harvest still running at 03:12 on Mon 5 Jan 2032", "tickets": 87, "out_of_hours": 11, "paged_by_rule": 3,
            "vendor_only": 21, "page": "only if a decision deadline is within 12 hours", "first_fifteen": "read the run log; check the lock and the warehouse session; restart from the runbook step"}),
    ("C3", {"name": "Access and credentials", "example": "an expiring certificate; a key in the wrong place", "tickets": 31, "out_of_hours": 2, "paged_by_rule": 1,
            "vendor_only": 6, "page": "when a credential is exposed or about to expire", "first_fifteen": "revoke or rotate; list what used it; call the identity owner"}),
    ("C4", {"name": "Change from outside", "example": "a model notice; a hub release; a tool description that changed", "tickets": 14, "out_of_hours": 0, "paged_by_rule": 0,
            "vendor_only": 11, "page": "never", "first_fifteen": "freeze the item; run the eight checks in the copy (Chapter 47)"}),
    ("C5", {"name": "Queue and user support", "example": "a steward cannot see her queue", "tickets": 58, "out_of_hours": 0, "paged_by_rule": 0,
            "vendor_only": 4, "page": "never", "first_fifteen": "business hours; the queue owner decides"}),
    ("C6", {"name": "Control down", "example": "the approval service or the gateway unavailable", "tickets": 15, "out_of_hours": 4, "paged_by_rule": 4,
            "vendor_only": 2, "page": "always", "first_fifteen": "confirm the controls fail closed; name the control that is down on the refusal; call Ravi"}),
])


def ticket_history() -> dict:
    t = sum(c["tickets"] for c in CLASSES.values()); o = sum(c["out_of_hours"] for c in CLASSES.values())
    v = sum(c["vendor_only"] for c in CLASSES.values()); p = sum(c["paged_by_rule"] for c in CLASSES.values())
    return {"window": "Sun 1 Dec 2030 to Sun 30 Nov 2031", "tickets": t, "out_of_hours": o, "paged_by_rule": p,
            "waited_until_morning": o - p, "vendor_only": v, "vendor_only_pct": round(100 * v / t, 1),
            "by_class": {k: {"tickets": c["tickets"], "out_of_hours": c["out_of_hours"], "paged_by_rule": c["paged_by_rule"], "vendor_only": c["vendor_only"]}
                         for k, c in CLASSES.items()}}


def duty_scan() -> dict:
    gaps = [d for d in DUTIES if not d[3]]
    return {"duties_found": len(DUTIES), "in_a_runbook": len(DUTIES) - len(gaps), "not_in_any_runbook": [d[0] for d in gaps],
            "sources_read": ["the scheduler's job list", "the vendor engineers' calendars", "the 214 tickets"],
            "assets": len(ASSETS), "in_the_vendors_name": [a[0] for a in ASSETS if a[2] == "Latticework"],
            "asset_transfer_days": {a[0]: a[3] for a in ASSETS if a[3]}}


# ---------------------------------------------------------------- on-call arithmetic (the 25 percent rule)
def rota(people: int = 4, shift_days: int = 7, events_a_year: int = 10, secondary: bool = False) -> dict:
    share = round(100 * (2 if secondary else 1) / people, 1)
    return {"people": people, "shift": f"{shift_days} days", "secondary_on_rota": secondary, "share_of_time_on_call_pct": share,
            "within_25_pct_rule": share <= 25.0, "events_per_person_a_year": round(events_a_year / people, 1),
            "minimum_people_for_24x7_two_deep": 8, "minimum_people_for_24x7_one_deep": 4}


# ---------------------------------------------------------------- the runbook
RUNBOOK = OrderedDict([
    (1, "Read this first: the 14 items, their owners, the switch list"), (2, "The 07:00 morning check: eleven checks"),
    (3, "Pages: six classes and the first fifteen minutes"), (4, "Switches: how to stop each item, who may, how to restore"),
    (5, "Reversal: from a receipt back to the record"), (6, "Scheduled duties: the ten, with dates"), (7, "The refresh calendar"),
    (8, "Credentials, certificates and accounts: the asset register"), (9, "Vendor contacts and tail support: who may call whom"),
    (10, "After an incident: the record, the review, the evidence"),
])
COLD_READS = [{"round": 1, "date": "2031-12-22", "steps": 94, "ran_as_written": 71, "fixed": 15, "needed_the_vendor": 8, "pass": False},
              {"round": 2, "date": "2031-12-26", "steps": 103, "ran_as_written": 98, "fixed": 5, "needed_the_vendor": 0, "pass": True}]
PROCEDURES = [(f"P{n:02d}", d) for n, d in enumerate([24, 24, 24, 24, 24, 24, 24, 24, 24, 36, 51, 51], 1)]   # 12 vendor-only fixes: plan day written
PROCEDURE_NOTES = {"P10": "stale harvest lock file: remove it before restarting (INC-0007)"}


def cold_read_pass(r: dict) -> bool:
    return r["needed_the_vendor"] == 0 and r["ran_as_written"] / r["steps"] >= 0.95


def runbook_check() -> dict:
    rows = []
    for r in COLD_READS:
        assert r["ran_as_written"] + r["fixed"] + r["needed_the_vendor"] == r["steps"]
        assert cold_read_pass(r) == r["pass"]
        rows.append({**r, "ran_as_written_pct": round(100 * r["ran_as_written"] / r["steps"], 1)})
    return {"sections": len(RUNBOOK), "cold_reads": rows, "vendor_only_procedures": len(PROCEDURES),
            "written_by_day_30": sum(1 for _, d in PROCEDURES if d <= 30), "written_by_day_60": sum(1 for _, d in PROCEDURES if d <= 60),
            "unwritten_at_inc0007": sum(1 for _, d in PROCEDURES if d >= day_no(INC0007)),
            "pass_rule": "no step needs the vendor and at least 95 percent run as written"}


def inc0007() -> dict:
    return {"incident": "INC-0007", "class": "C2", "date": INC0007.isoformat(), "weekday": INC0007.strftime("%a"),
            "close": "year-end close, working day 2 (working day 1 was Fri 2 Jan)", "harvest_started": "01:00", "alert": "03:12",
            "alert_text": "harvest running 132 minutes; median 41", "on_call": "Tomás Ortega", "called_vendor": "03:19",
            "vendor_answered": "03:21", "lock_removed": "03:26", "restarted": "03:28", "finished": "04:09", "close_refresh": "06:00, on time",
            "runbook_step_added": "03:40", "tail_support_response_in_contract": "4 business hours",
            "proof_revoked": "H02 T3 (run unaided), re-passed on plan day 43 after an unaided rerun"}


# ---------------------------------------------------------------- the refresh calendar
CLOSE_WORKING_DAYS = 5
HOLIDAYS = {dt.date(2031, 12, 25), dt.date(2032, 1, 1), dt.date(2032, 1, 19), dt.date(2032, 2, 16), dt.date(2032, 5, 31), dt.date(2032, 7, 5),
            dt.date(2032, 9, 6), dt.date(2032, 11, 25)}


def nth_weekday(year: int, month: int, weekday: int, n: int) -> dt.date:
    d = dt.date(year, month, 1)
    d += dt.timedelta(days=(weekday - d.weekday()) % 7)
    return d + dt.timedelta(weeks=n - 1)


def working_days_of_month(year: int, month: int) -> list:
    d, out = dt.date(year, month, 1), []
    while d.month == month:
        if d.weekday() < 5 and d not in HOLIDAYS:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def in_close_window(d: dt.date) -> bool:
    return d in working_days_of_month(d.year, d.month)[:CLOSE_WORKING_DAYS]


# (artefact, owner, cadence, rule, trigger)
REFRESH = [
    ("Duplicate-supplier threshold review", "Priya Raman", "quarterly", (2, 1, 3), "third Tuesday of March, June, September, December"),
    ("Keyed-set refresh (20 new cases from the quarter's tickets)", "Samuel Aguilar", "quarterly", (1, 1, 3), "second Tuesday of March, June, September, December"),
    ("Model notice watch and the eight checks", "Mei Tanaka", "monthly", (1, 1, 1), "second Tuesday of each month"),
    ("Access review of non-human identities", "Tomás Ortega", "half-yearly", (3, 2, 6), "third Wednesday of June and December"),
    ("Runbook cold read", "Samuel Aguilar", "half-yearly", (3, 1, 6), "third Wednesday of May and November"),
    ("Rotation of keys and certificates", "Tomás Ortega", "quarterly", (1, 1, 2), "second Tuesday of January, April, July, October"),
    ("Switch-list drill", "Tomás Ortega", "quarterly", (3, 2, 3), "second Wednesday of the second month of each quarter"),
]


def refresh_calendar(year: int = 2032) -> list:
    rows = []
    specs = {
        "Duplicate-supplier threshold review": [(m, 1, 3) for m in (3, 6, 9, 12)],
        "Keyed-set refresh (20 new cases from the quarter's tickets)": [(m, 1, 2) for m in (3, 6, 9, 12)],
        "Model notice watch and the eight checks": [(m, 1, 2) for m in range(1, 13)],
        "Access review of non-human identities": [(m, 2, 3) for m in (6, 12)],
        "Runbook cold read": [(m, 2, 3) for m in (5, 11)],
        "Rotation of keys and certificates": [(m, 1, 2) for m in (1, 4, 7, 10)],
        "Switch-list drill": [(m, 2, 2) for m in (2, 5, 8, 11)],
    }
    for name, owner, cadence, _rule, trigger in REFRESH:
        dates = []
        for m, wd, n in specs[name]:
            d = nth_weekday(year, m, wd, n)
            dates.append(d)
        rows.append({"artefact": name, "owner": owner, "cadence": cadence, "trigger": trigger,
                     "first_2032": dates[0].isoformat(), "weekday": dates[0].strftime("%a"),
                     "in_close_window": any(in_close_window(d) for d in dates), "on_holiday": any(d in HOLIDAYS for d in dates)})
    return rows


# ---------------------------------------------------------------- the eight clauses
CLAUSES = OrderedDict([
    ("H1", ("Exit plan and joint risk register", "absent", "yes")),
    ("H2", ("Source, build and licence for everything built for Halden, with history", "partial: the surfaces yes, the matcher's feature code no", "yes")),
    ("H3", ("Named engineers stay until day 31; thirty days' notice before any change", "absent", "yes")),
    ("H4", ("Shadowing and read-back: 40 engineer-days at contract rates", "absent", "yes")),
    ("H5", ("Tail support for named items for 59 days after expiry, four business hours", "absent", "yes")),
    ("H6", ("Nothing essential in the vendor's name; accounts moved before expiry", "absent", "yes")),
    ("H7", ("Return of Halden's data, labels and keys; deletion certificate", "A1 to A6 sent Mon 8 Sep, unsigned", "yes (A1 to A6 signed with it)")),
    ("H8", ("Release of the non-solicitation clause for named engineers", "absent", "declined by Latticework")),
])


def clause_status() -> dict:
    after_yes = [k for k, v in CLAUSES.items() if v[2].startswith("yes")]
    return {"clauses": len(CLAUSES), "before_present": 0, "before_partial": 1, "after_present": len(after_yes), "declined": [k for k, v in CLAUSES.items() if v[2].startswith("declined")],
            "signed": ADDENDUM.isoformat(), "signed_weekday": ADDENDUM.strftime("%a"), "day": day_no(ADDENDUM)}


# ---------------------------------------------------------------- the gate and the Scoreboard
def gate36() -> dict:
    b = board(89)
    return {"entry": 36, "date": GATE36.isoformat(), "weekday": GATE36.strftime("%a"), "time": "10:00", "gate": "Production gate (change of operator)",
            "plan_day": day_no(GATE36), "result": "pass with one condition", "states_on_that_day": b["counts"],
            "condition": "H12's first live threshold review is run by Priya Raman on Tue 16 Mar 2032 with the second operator present; owner Hannah Voss; the item closes then",
            "accountable": "Elena Vasquez", "owner": "Ravi Sundaram", "tail_support_ends": DAY90.isoformat()}


def scoreboard() -> dict:
    return {"falls_recorded": 6, "gate_register_entries": 36, "open_handover_items_before": 14, "open_handover_items_day_90": len(board(90)["open"]),
            "halden_run_items_day_90": board(90)["counts"]["H"], "managed_service_items": board(90)["counts"]["M"],
            "on_call": "Halden's rota of four from Wed 31 Dec 2031 17:00", "vendor_in_a_name_not_halden": 4, "after": 0,
            "days_from_board_to_last_open_item": (FIRST_LIVE_REFRESH - BOARD).days, "managed_service_term_months": MANAGED_TERM_MONTHS, "latticework_contract_ends": LW_ENDS.isoformat(), "next_live_refresh": FIRST_LIVE_REFRESH.isoformat(), "day_of_first_live_refresh": day_no(FIRST_LIVE_REFRESH)}


def timeline() -> list:
    rows = [(BOARD, "The board; Dorothy Ellery asks who will run what Latticework built"), (DECISION, "Decision signed: hand over, with one managed service"),
            (DAY1, "Day 1; ticket history and repository list exported"), (ADDENDUM, "Hand-over addendum signed (clauses H1 to H7)"),
            (INVENTORY_DONE, "Inventory done: 14 items, 10 duties, 9 assets; H05's source cannot be seen"), (dt.date(2031, 12, 15), "Latticework gives read access to the matcher's repository (H05)"), (dt.date(2031, 12, 16), "Last threshold review led by Latticework"),
            (dt.date(2031, 12, 19), "Model-provider account moved into Halden's name (A01)"), (dt.date(2032, 1, 13), "First Halden-run rotation of keys and certificates"),
            (dt.date(2032, 1, 23), "Latticework delivers the private package H05 needs to build"),
            (NEXT_BOARD, "The next board records the decision"), (dt.date(2031, 12, 22), "Runbook cold read, round 1: 8 steps need the vendor"),
            (dt.date(2031, 12, 26), "Cold read, round 2: passes"), (LW_ENDS, "Latticework's contract ends; Halden's rota of four starts 17:00"),
            (INC0007, "INC-0007 at 03:12: the harvest hangs on a stale lock file"), (dt.date(2032, 1, 30), "H05 rebuilt from Halden's repository (day 61)"),
            (RUNBOOK_DRAFT, "Latticework's first runbook draft arrives: 94 steps"), (TICKET_READ[0], "The 47 vendor-only tickets are read with Latticework's engineers (to Fri 19 Dec)"),
            (GATE36, "Gate 36: change of operator, pass with one condition"), (DAY90, "Day 90; tail support ends"), (FIRST_LIVE_REFRESH, "H12's first live threshold review")]
    return [{"date": d.isoformat(), "weekday": d.strftime("%a"), "event": e} for d, e in sorted(rows)]


# ---------------------------------------------------------------- Copperfield
def copperfield() -> dict:
    items = [("The add-in file and its parameters", "Copperfield's", 10), ("The licence for the add-in", "consultant's name", 15),
             ("The monthly refresh of the forecast (third working day)", "consultant, by habit", 20), ("The switch: apply forecast to purchase suggestions", "Marta's", 5),
             ("Who to ring, and what it costs per hour", "consultant", 10)]
    return {"site": "Copperfield Dairy", "consultant_leaves": "2031-12-19", "weekday": dt.date(2031, 12, 19).strftime("%a"),
            "items": [{"item": a, "held_in": b, "minutes": m} for a, b, m in items], "in_the_consultants_name_or_head": 3,
            "minutes_total": sum(m for _, _, m in items), "page": "one page, signed by Paul Brenner, kept by Marta Kowalczyk",
            "rule": "three proofs: Marta has the file and the licence; Marta has run the refresh once with the consultant watching; Marta knows the switch"}


# ---------------------------------------------------------------- injections
def inject_feature_code_in_vendor_repository() -> dict:
    day = day_no(INVENTORY_DONE)
    return {"day": day, "date": INVENTORY_DONE.isoformat(), "item": "H05", "state_on_that_day": state("H05", day),
            "first_open_proof": check_item("H05", day)["first_open"], "held_back_on_day_45": blocked(45),
            "what_the_board_shows": "H05 cannot leave 'vendor-run' while T1 is open, however many later proofs pass",
            "clause_that_closes_it": "H2: " + CLAUSES["H2"][0], "closed_on_day": 61, "closed_on": on_day(61).isoformat()}


def inject_duty_not_in_runbook() -> dict:
    s = duty_scan()
    return {"duties_found": s["duties_found"], "not_in_any_runbook": s["not_in_any_runbook"],
            "due_soonest": sorted((DUTIES_DUE[d].isoformat(), d) for d in s["not_in_any_runbook"] if d in DUTIES_DUE),
            "in_the_vendors_name": s["in_the_vendors_name"],
            "lesson": "a cold read finds steps that are unclear; only the schedules and the tickets find the duties that were never written"}


def inject_one_name_three_items() -> dict:
    first_draft = {"Priya Raman": ["H02", "H05", "H07", "H11", "H12"], "Tomás Ortega": ["H01", "H09", "H10"], "Mei Tanaka": ["H04", "H08"],
                   "Samuel Aguilar": ["H03", "H14"]}
    over = {k: v for k, v in first_draft.items() if len(v) > 3}
    final = Counter(v[7] for v in ITEMS.values() if v[7] not in ("Latticework Data", "the rota of four"))
    return {"limit": 3, "first_draft": first_draft, "over_the_limit": over, "after": dict(final), "max_after": max(final.values()),
            "rule": "no person is first operator for more than three items, and every item names a second"}


def injections() -> dict:
    return {"feature-code-in-vendor-repository": inject_feature_code_in_vendor_repository(), "duty-not-in-runbook": inject_duty_not_in_runbook(),
            "one-name-three-items": inject_one_name_three_items()}


# ---------------------------------------------------------------- the run
def run_chapter() -> dict:
    return {"seed": SEED, "standard": STANDARD, "proofs": PROOFS, "states": STATES, "snapshots": snapshots(), "decisions": decisions(),
            "tickets": ticket_history(), "duties": duty_scan(), "rota": rota(), "runbook": runbook_check(), "inc0007": inc0007(),
            "refresh": refresh_calendar(), "clauses": clause_status(), "gate36": gate36(), "copperfield": copperfield(),
            "scoreboard": scoreboard(), "timeline": timeline()}


def report_markdown() -> str:
    b0, b90 = board(0), board(90)
    L = [f"# After the vendor leaves, {STANDARD} (halden-kit ch49, Worked scenario)", "", f"Seed {SEED}. No language model is called.", "",
         f"- Hand-Over Board: {len(ITEMS)} items; open on day 0 {len(b0['open'])}, on day 90 {len(b90['open'])} ({', '.join(b90['open'])}).",
         f"- Day 1 is {DAY1.strftime('%a')} {DAY1.isoformat()}; day 90 is {DAY90.strftime('%a')} {DAY90.isoformat()}.", "",
         "| Item | Name | Day 0 | Day 30 | Day 60 | Day 90 | Owner | Operator | Second |", "|---|---|---|---|---|---|---|---|---|"]
    for i, v in ITEMS.items():
        L.append(f"| {i} | {v[0]} | {state(i, 0)} | {state(i, 30)} | {state(i, 60)} | {state(i, 90)} | {v[6]} | {v[7]} | {v[8]} |")
    return "\n".join(L) + "\n"


def log_csv() -> str:
    L = ["item,name,day0,day30,day60,day90,owner,operator,second"]
    for i, v in ITEMS.items():
        L.append(f'{i},"{v[0]}",{state(i, 0)},{state(i, 30)},{state(i, 60)},{state(i, 90)},{v[6]},{v[7]},{v[8]}')
    return "\n".join(L) + "\n"

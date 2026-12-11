"""Chapter 51: Copperfield Dairy's one ERP, the method at a smaller scale (Worked scenario; no language model is called).

Chapter 50 ended with Paul Brenner, Copperfield's CFO, reading Marta Kowalczyk's one-sheet run cost ($25,568 a year for
three governed products) and asking which of the book's methods Copperfield had actually needed. This module holds what
Marta and Paul used to answer: the method register (every method of Chapters 1 to 50 at two scales: kept the same, made
smaller, or left out), Copperfield's register of signed pages since 2028, Halden's five gate packs read item by item at
Copperfield's scale (three packs adopted, two folded into one page), the readiness register for the first arc at
Copperfield, the golden set of fifty, the twelve months of cost and benefit, the honest comparison with Halden, the places
where the small site did better and the places it should not try, and three failure injections.

Hours, rates, counts and dates are stated inputs for a Worked scenario, drawn from the Copperfield passages of Chapters 1 to
50 where they exist; Copperfield Dairy is fictional. Seed 20261079.
"""
from __future__ import annotations

import datetime as dt
from collections import OrderedDict

from . import costing as co
from . import evals as ev
from . import gates as ga

SEED = 20261079
STANDARD = "CF-STD-001"
COMMITTEE = co.COMMITTEE                    # Thu 22 Apr 2032: Halden's audit committee (Chapter 50); Paul reads Marta's sheet the same week
PAUL_ASKS = dt.date(2032, 4, 26)            # Mon: Paul asks which methods Copperfield needed
REGISTER_START = dt.date(2032, 4, 27)       # Tue: Marta starts the method register from her folder of signed pages and her calendar
REGISTER_DONE = dt.date(2032, 5, 7)         # Fri: the method register, 28 rows
HALDEN_REGISTER_READ = dt.date(2032, 5, 14) # Fri: Paul reads Halden's gate register (headings, dates, outcomes), with Elena Vasquez's agreement
GOLDEN_FIFTY = dt.date(2032, 5, 28)         # Fri: Marta labels ten more cases; the golden set reaches fifty
STANDARD_SIGNED = dt.date(2032, 6, 4)       # Fri: CF-STD-001, one page, signed by Paul Brenner; Dana Whitfield reads the register quarterly
FIRST_QUARTERLY_READ = dt.date(2032, 7, 2)  # Fri: Dana's first quarterly read of Marta's register
YEAR = (dt.date(2031, 5, 1), dt.date(2032, 4, 30))   # the twelve months compared, Thu 1 May 2031 to Fri 30 Apr 2032

MARTA_HOUR = 420 / 8                        # $52.50: Marta's rate in Chapter 50 ($420 a day)
DANA_HOUR = 90                              # Chapter 50
SPARE_HOURS_A_MONTH = round(4 * 52 / 12, 1) # one afternoon a week to spare (Chapter 29): 17.3 hours a month

# ---------------------------------------------------------------- the method register (Marta, Tue 27 Apr to Fri 7 May 2032)
# id: (chapters, method, Halden's form, Copperfield's form, decision, upkeep minutes a month where recorded, why)
SAME, SMALLER, OUT = "same", "smaller", "left out"
METHODS = OrderedDict([
    ("M01", ("1-2", "Trace the figure, write the definition, name the owner", "four-question trace across forty ERP instances",
             "an afternoon; two definitions on one page; the CFO owns the bank figure, the controller the ERP report", SAME, None,
             "the method is the same at any size")),
    ("M02", ("3", "A value case with graded inputs", "five value lines for Carl Henriksen's list", "one line: 14 hours a month at $48, $8,064 a year",
             SMALLER, None, "one decision, so one line")),
    ("M03", ("4", "A data key for the tables behind a figure", "keys for the board's tables", "six tables, two pages, an afternoon", SMALLER, None,
             "six tables, not hundreds")),
    ("M04", ("6-7", "The Claim-Status Ledger", "every vendor and programme claim", "three lines: the flyer's 'up to 30%', the 22-hour baseline, the December trial",
             SMALLER, None, "one claim was being made")),
    ("M05", ("8", "The diagnostic question bank", "40 questions for each of four arcs", "the same 40 questions in an afternoon (25 evidenced, 11 said only, 1 contradicted, 3 unanswered)",
             SAME, None, "the questions do not depend on size")),
    ("M06", ("9", "Governance as services", "a service catalogue", "three services (definitions, access, exceptions); no quality or lineage service, reasons on the page",
             SMALLER, None, "only three things are asked for")),
    ("M07", ("10-11", "A records inventory and contracts in an open format", "an inventory of the estate; contracts for every feed",
             "five records; contract CD-02 in ODCS for the bank portal", SAME, None, "the open format costs nothing and the bank reads it")),
    ("M08", ("12", "Measure where the time goes", "time-use study across stewards", "100 half-hour marks in one week", SAME, None,
             "a week of marks is the method")),
    ("M09", ("13-14", "Lineage from code and from usage", "a harvester over 2,400 pipelines", "41 objects parsed (39), the June query log, two views dropped",
             SMALLER, None, "41 objects fit in a parser run and an afternoon")),
    ("M10", ("15-16", "Resolve conflicting definitions and model them", "seven definitions of on-time delivery",
             "three definitions of borrowing-base inventory; Paul decides with the facility agreement; the model in two hours", SAME, None,
             "a decision by the owner, recorded, at any size")),
    ("M11", ("17", "Find the sensitive assets before an assistant does", "census across the estate",
             "14 assets, 4 sensitive, Paul's initialled folder list", SAME, None, "one missed folder is one too many")),
    ("M12", ("18", "The Data Readiness Register", "six columns for every input of every workflow", "nine certificate lines, 4 green, 3 amber, 2 red",
             SMALLER, None, "one workflow that matters")),
    ("M13", ("19-20", "Tolerances, checks and injected faults", "HAL-DQS-001 and the quality agents",
             "Dana's three tolerances; Marta's two checks; 3 of 3 injected faults caught", SMALLER, 30, "three tolerances cover the figure")),
    ("M14", ("21", "Monitoring", "a bought monitor on 212 tables (Chapter 50)", "150 tables, 18 roots, a Friday digest", SMALLER, None,
             "a digest a person reads beats alerts nobody does")),
    ("M15", ("22-23", "Contract change and the known-on date", "contract tests on every feed; bitemporal lineage",
             "CD-02: 3 of 3 bank changes caught before the certificate; a known-on column; restatement by day 6", SAME, None,
             "the bank changes its template without notice")),
    ("M16", ("24", "Five gates and the gate register", "five packs of 25 items, a register Patrick Mulcahy can rebuild alone",
             "one eight-line page, three signatures by Paul", SMALLER, 40, "one analyst can keep eight lines true")),
    ("M17", ("25-27", "Model-drafted descriptions, the cut and calibration bands", "a model step in the harvester with confidence bands",
             "18 columns written or approved by Marta; no model step (18 minutes saved against 60 of upkeep); no bands (31 proposals)",
             OUT, None, "the arithmetic says no: too few items and too little time saved")),
    ("M18", ("28-30", "Golden set, shadow and the reviewer's daily limit", "golden sets per stratum; shadow exit criteria by class; queue limits",
             "40 cases, now 50; 21 items read with a zero-miss rule; 10 reads a day", SMALLER, None, "a rule she can write in a line")),
    ("M19", ("31, 34", "The governed semantic layer and questions in plain language", "a semantic layer the copilot and agents must query",
             "six concepts as workbook views; the ERP feature may query the six views only", SMALLER, 60, "nine workbooks, not a platform")),
    ("M20", ("32-33", "Entitlements and what an assistant may read", "entitlement intersection at the gateway; context rules",
             "a 4 x 4 access matrix, the log read monthly; a list of 212 files", SMALLER, 75, "four roles and four classes")),
    ("M21", ("35", "Read the figure against its source every month", "the autopsy of the served override",
             "a ten-minute comparison of the view with the workbook", SMALLER, 10, "ten minutes caught a 4.09 percent error")),
    ("M22", ("36-38", "Stewardship agents and merges, every record approved", "the MDM hub and 61,000 supplier records",
             "412 supplier records, 11 pairs, every link approved by Marta; no hub", SMALLER, None, "a person can read 11 pairs")),
    ("M23", ("39-44", "Agent contracts, documents, retention, obligations, tests and the Never-List", "a standard for each, signed by three",
             "one page each, 35 to 55 minutes, signed by Paul", SMALLER, None, "one page holds what one analyst can keep")),
    ("M24", ("45-46", "The architecture and the gateway", "a gateway Ravi Sundaram's team runs; five views",
             "the ERP supplier's connector switch is the gateway, run by the supplier; Paul and Marta both hold the switch", SMALLER, None,
             "buy the gateway as a service; keep the switch")),
    ("M25", ("47-49", "Supplier updates, add-ins and the hand-over", "release reviews and the Hand-Over Board of 14 items",
             "five tests after every supplier update; a one-page hand-over", SMALLER, None, "one consultant, one page")),
    ("M26", ("50", "The run cost and the bake-off", "a ledger of 14 lines and a bake-off of four candidates", "one sheet of six lines; no bake-off",
             SMALLER, None, "the largest bought line is a reporting add-on")),
    ("M27", ("arc 4", "A data assistant that answers business users", "paused at Design, then in shadow", "none; about thirty people ask Marta",
             OUT, None, "no entitlement source fine enough to say who may see what")),
    ("M28", ("10, 37, 49", "A catalogue product, an MDM hub and an on-call rota", "bought and staffed", "none", OUT, None,
             "nothing to catalogue that a list cannot hold; one analyst is not a rota")),
])


def method_register() -> dict:
    rows = [{"id": k, "chapters": v[0], "method": v[1], "halden": v[2], "copperfield": v[3], "decision": v[4], "upkeep_min_a_month": v[5], "why": v[6]}
            for k, v in METHODS.items()]
    cnt = {d: sum(1 for r in rows if r["decision"] == d) for d in (SAME, SMALLER, OUT)}
    upkeep = sum(r["upkeep_min_a_month"] or 0 for r in rows)
    return {"rows": rows, "methods": len(rows), "counts": cnt, "kept": cnt[SAME] + cnt[SMALLER],
            "upkeep_min_a_month_recorded": upkeep, "upkeep_hours_a_month": round(upkeep / 60, 2),
            "spare_hours_a_month": SPARE_HOURS_A_MONTH, "upkeep_share_of_spare_pct": round(100 * upkeep / 60 / SPARE_HOURS_A_MONTH, 1),
            "left_out": [r["id"] for r in rows if r["decision"] == OUT]}


# ---------------------------------------------------------------- Copperfield's register of signed pages (from the chapters)
# (date or year, chapter, subject, minutes the session took where recorded)
SIGNED_PAGES = [
    ("2028", 24, "Certificate-drafting script: eight lines, signed at three points", None),
    ("2029-12-03", 37, "Supplier links: 11 candidate pairs, 9 linked, 2 rejected", 34),
    ("2030-01-28", 38, "Index card after reversing 9 links in the test copy", 26),
    ("2030-03-15", 39, "Contract for the ERP supplier's assistant: 41 saved notes, email switched off", 40),
    ("2030-06-03", 40, "Documents: nine folders, payroll link restricted, 14 summaries deleted", 55),
    ("2030-07-29", 41, "Retention: seven places for a payroll record", 50),
    ("2030-09-30", 42, "Obligations: four binding rows", 45),
    ("2031-01-24", 43, "Four tests, two owners; a planted $40,000 misstatement found in 12 minutes", None),
    ("2031-04-04", 44, "Never-List CF1 to CF5; CF5 failed on the first run and the setting was switched off", 35),
    ("2031-05-30", 45, "Architecture: three views, five components, a 25-minute restore test", None),
    ("2031-08-01", 46, "Assistant tools and the switch, tested in four minutes", 30),
    ("2031-09-12", 47, "The autumn update's suggested adjustments switched off", 25),
    ("2031-10-24", 48, "The consultant's forecast add-in: eleven settings, one switched off", 40),
    ("2031-12-19", 49, "Hand-over: five things, three in the consultant's name", 60),
]


def signed_pages() -> dict:
    rows = []
    for d, ch, s, m in SIGNED_PAGES:
        wd = dt.date.fromisoformat(d).strftime("%a") if len(d) == 10 else None
        rows.append({"date": d, "weekday": wd, "chapter": ch, "subject": s, "minutes": m, "signed_by": "Paul Brenner", "kept_by": "Marta Kowalczyk"})
    timed = [r["minutes"] for r in rows if r["minutes"] is not None]
    return {"rows": rows, "pages": len(rows), "timed": len(timed), "minutes_timed": sum(timed), "hours_timed": round(sum(timed) / 60, 2),
            "median_minutes": sorted(timed)[len(timed) // 2] if len(timed) % 2 else (sorted(timed)[len(timed) // 2 - 1] + sorted(timed)[len(timed) // 2]) / 2,
            "halden_gate_entries": co.scoreboard()["gate_register_entries"], "all_signed_by_one_person": True}


# ---------------------------------------------------------------- Halden's five packs at Copperfield's scale (Paul, Fri 14 May 2032)
KEEP, FOLD, DROP = "keep", "fold into the switch page", "drop"
PACK_AT_COPPERFIELD = {
    "I1": (KEEP, "Paul names the decision and its owner"), "I2": (KEEP, "in Paul's words: a restated certificate"),
    "I3": (KEEP, "Marta's three-line claim ledger"), "I4": (KEEP, "the 14-asset list, initialled"), "I5": (KEEP, "CF1 to CF5"),
    "D1": (FOLD, "the nine-line register, run at each certificate"), "D2": (FOLD, "amber lines carry a name and a date on the page"),
    "D3": (KEEP, "CD-02's definition, clauses 7.2 and 7.3"), "D4": (FOLD, "three tolerances on the figure, not one for every field"),
    "D5": (FOLD, "Paul reads the 4 x 4 matrix; there is no privacy office"), "D6": (FOLD, "each tolerance's reaction is one word on the page"),
    "B1": (FOLD, "CF1 to CF5 run after every supplier update"), "B2": (KEEP, "the switch, tested in four minutes"),
    "B3": (FOLD, "the Friday digest"), "B4": (DROP, "the route is Marta rings Paul; a document would add nothing"),
    "B5": (KEEP, "CD-02 is the one feed that matters"),
    "S1": (KEEP, "the golden set of fifty, CF1 to CF5 among the cases"), "S2": (KEEP, "the zero-miss rule, written first"),
    "S3": (KEEP, "Marta, ten reads a day"), "S4": (KEEP, "a tab in the workbook"),
    "P1": (KEEP, "exit criteria met"), "P2": (KEEP, "amber lines closed"), "P3": (KEEP, "no red line"),
    "P4": (KEEP, "the switch tested the day before each certificate"), "P5": (KEEP, "a review date; any supplier update ends the term early"),
}


def packs_at_two_scales() -> dict:
    rows, by_gate = [], OrderedDict()
    for g in ga.GATES:
        items = ga.SPEC[g]["items"]
        d = {KEEP: 0, FOLD: 0, DROP: 0}
        for code, text in items:
            t, why = PACK_AT_COPPERFIELD[code]
            d[t] += 1
            rows.append({"gate": g, "item": code, "halden": text, "copperfield": t, "how": why})
        by_gate[g] = {"items": len(items), **d, "adopted_as_a_pack": d[FOLD] == 0 and d[DROP] == 0}
    adopted = [g for g, v in by_gate.items() if v["adopted_as_a_pack"]]
    tot = {k: sum(v[k] for v in by_gate.values()) for k in (KEEP, FOLD, DROP)}
    return {"rows": rows, "by_gate": by_gate, "items": len(rows), "totals": tot, "packs_adopted": adopted,
            "folded": [g for g in by_gate if g not in adopted],
            "rule": "a pack is adopted whole or folded; Design and Build become one page of switches and tests because Copperfield configures what it buys and builds nothing"}


# ---------------------------------------------------------------- readiness register for arc 1 at Copperfield (Try it yourself)
COLUMNS = ("source", "freshness", "entitlement", "quality", "lineage", "owner")
ARC1_INPUTS = OrderedDict([
    ("ERP views (33)", {"source": ("green", "the ERP supplier's view definitions, exported"), "freshness": ("green", "read at month-end"),
                        "entitlement": ("green", "Marta's ERP read role; proposals go to Marta only"), "quality": ("green", "parsed 33 of 33"),
                        "lineage": ("green", "edges drawn by the parser"), "owner": ("green", "Dana Whitfield")}),
    ("Report queries (6)", {"source": ("green", "the report folder"), "freshness": ("green", "read at month-end"),
                            "entitlement": ("green", "Marta's ERP read role"), "quality": ("green", "parsed 6 of 6"),
                            "lineage": ("green", "edges drawn by the parser"), "owner": ("green", "Dana Whitfield")}),
    ("Workbook macros (2)", {"source": ("green", "the covenant workbook"), "freshness": ("green", "versioned in the folder"),
                             "entitlement": ("green", "Marta and Paul only"), "quality": ("amber", "not parsed; edges drawn by hand"),
                             "lineage": ("amber", "two edges drawn by Marta, confirmed by Dana"), "owner": ("green", "Paul Brenner")}),
    ("Covenant workbook formulas", {"source": ("green", "the workbook"), "freshness": ("green", "rebuilt each certificate"),
                                    "entitlement": ("green", "Marta and Paul only"), "quality": ("green", "two checks and three tolerances"),
                                    "lineage": ("green", "formula references"), "owner": ("green", "Paul Brenner")}),
    ("Lot register", {"source": ("green", "the ERP lot table"), "freshness": ("amber", "lot dates corrected to day 5"),
                      "entitlement": ("green", "Marta's ERP read role"), "quality": ("green", "Dana's limit of 80 cases a pallet"),
                      "lineage": ("green", "parsed"), "owner": ("green", "Dana Whitfield")}),
])
ARC4_ASKERS = 30          # about thirty people ask Marta (Chapter 26)


def readiness_arc1(entitlement_source: bool = True) -> dict:
    rows, counts = [], {"green": 0, "amber": 0, "red": 0}
    for name, cells in ARC1_INPUTS.items():
        row = {"input": name}
        for c in COLUMNS:
            colour, why = cells[c]
            if c == "entitlement" and not entitlement_source:
                colour, why = "amber", "no role list to read; Marta writes her own access down by hand (condition: the ERP supplier's role export)"
            row[c] = colour
            row[c + "_why"] = why
            counts[colour] += 1
        rows.append(row)
    return {"arc": 1, "rows": rows, "cells": len(rows) * len(COLUMNS), "counts": counts, "possible": counts["red"] == 0,
            "decision": "proceed with conditions" if counts["amber"] else "proceed"}


def readiness_arc4(entitlement_source: bool = True) -> dict:
    """Arc 4 answers about thirty people. Without a source that says who may see which rows, every entitlement cell is red."""
    inputs = list(ARC1_INPUTS) + ["Payroll export", "Customer price agreements"]
    if entitlement_source:
        ent = "amber"
        why = "the 4 x 4 matrix says who may see which class, not which rows; a person must be added for each asker"
    else:
        ent, why = "red", "no entitlement source at all: nothing says which of the thirty may see which rows"
    rows = [{"input": i, "entitlement": ent, "entitlement_why": why} for i in inputs]
    red = sum(1 for r in rows if r["entitlement"] == "red")
    return {"arc": 4, "askers": ARC4_ASKERS, "inputs": len(rows), "entitlement_red": red, "possible": red == 0 and ent == "green",
            "decision": "not possible: refuse at Intent" if red else "not ready: hold at Design",
            "why": "an assistant that answers thirty people must know, for each answer, whether this asker may see it"}


# ---------------------------------------------------------------- the golden set of fifty
CF_FORMULA_2032, CF_PAYROLL_2032 = ev.CF_FORMULA + 10, ev.CF_PAYROLL   # ten formula cases added Fri 28 May 2032 (bill-and-hold and lot-age lines)


def golden_set(formula: int = CF_FORMULA_2032, payroll: int = CF_PAYROLL_2032) -> dict:
    most = max([m for m in range(0, formula) if ev.wilson(formula - m, formula)[0] >= ev.FLOOR_ORDINARY] or [-1])
    return {"cases": formula + payroll, "formula_cells": formula, "payroll_cells": payroll,
            "formula_all_pass": ev.wilson(formula, formula), "formula_one_miss": ev.wilson(formula - 1, formula),
            "formula_three_misses": ev.wilson(formula - 3, formula) if formula > 3 else None,
            "most_misses_that_clear_0_80": most, "payroll_all_pass": ev.wilson(payroll, payroll) if payroll else None,
            "labelling_minutes": (formula + payroll) * ev.EXPERT_MIN, "one_miss_rule_needs": ev.n_min(ev.FLOOR_ORDINARY),
            "rule": "hold when the formula-cell lower bound is under 0.80; refuse on any payroll case that fails"}


def golden_growth() -> list:
    return [{"formula_cells": n, "all_pass": ev.wilson(n, n)[0], "one_miss": ev.wilson(n - 1, n)[0], "two_misses": ev.wilson(n - 2, n)[0],
             "three_misses": ev.wilson(n - 3, n)[0]} for n in (20, 25, 30, 34, 40, 44, 50, 60)]


# ---------------------------------------------------------------- twelve months of cost and benefit, Thu 1 May 2031 to Fri 30 Apr 2032
CERT_HOURS_BEFORE = 14      # hours a month on the certificate by hand (Chapters 3 and 24)
CERT_HOURS_NOW = 9          # from Marta's calendar, the twelve months to Fri 30 Apr 2032
RESTATEMENTS_AVOIDED = 2    # certificates redone after use a year before day-6 filing and the tolerances; modelled from 2027 (grade 2)
DANA_MARGIN_HOURS_SAVED = 10   # hours a month Dana no longer spends rebuilding the margin report (her timesheet)


def cost_and_benefit() -> dict:
    c = co.copperfield()
    per = c["per_product"]
    cert = round((CERT_HOURS_BEFORE - CERT_HOURS_NOW) * 12 * MARTA_HOUR, 2)
    rest = RESTATEMENTS_AVOIDED * c["certificate_redone_after_use"]
    margin = DANA_MARGIN_HOURS_SAVED * 12 * DANA_HOUR
    products = [
        {"product": "Covenant inventory figure (CD-02)", "owner": "Paul Brenner", "cost": per,
         "value_lines": [("certificate hours saved, 5 a month at $52.50", 1, cert), ("restatements avoided, two a year at $1,680", 2, rest)],
         "obligation": "the loan agreement, clauses 7.2 and 7.3"},
        {"product": "Bill-and-hold register", "owner": "Dana Whitfield", "cost": per, "value_lines": [],
         "obligation": "the grocery distributor's supplier code (Chapter 42)"},
        {"product": "Monthly margin by product line", "owner": "Dana Whitfield", "cost": per,
         "value_lines": [("Dana's hours saved, 10 a month at $90", 1, margin)], "obligation": None},
    ]
    for p in products:
        p["value"] = round(sum(v[2] for v in p["value_lines"]), 2)
        p["decision"] = "keep" if p["value"] >= p["cost"] else ("keep: obligation" if p["obligation"] else "demote")
        p["value_lines"] = [{"what": a, "grade": g, "a_year": v} for a, g, v in p["value_lines"]]
    val = round(sum(p["value"] for p in products), 2)
    beside = [("the $584,016.73 overstatement caught on Tue 4 Sep 2029 before the certificate (Chapter 35)", 3),
              ("the bank's renewal, which asked what the controls cost (Chapter 50)", 4)]
    return {"year": [YEAR[0].isoformat(), YEAR[1].isoformat()], "cost": c["total"], "products": products, "measured_value": val,
            "value_to_cost": round(val / c["total"], 2), "shortfall": round(c["total"] - val, 2), "beside_not_in": [{"what": a, "grade": g} for a, g in beside],
            "decisions": {p["product"]: p["decision"] for p in products}}


# ---------------------------------------------------------------- the one honest comparison
def comparison() -> dict:
    t = co.ledger_totals()
    a = co.allocate()
    w = co.worth_it()
    cb = cost_and_benefit()
    hv = w["value_total_base"]      # Halden's graded value at its base (Chapter 50, the programme against its cost)
    rows = [
        ("Run cost a year", f"${t['base']:,.2f}", f"${cb['cost']:,.2f}", f"Halden {co.copperfield()['ratio_to_halden']} times Copperfield"),
        ("Governed products", f"{38 - w['demote']} (after {w['demote']} demotions)", "3", ""),
        ("Direct cost of a governed product", f"median ${a['median']:,.2f}", f"${co.copperfield()['per_product']:,.2f}", "Copperfield's includes everything; Halden leaves $465,000 shared"),
        ("Measured and modelled value against run cost", f"{round(hv / t['base'], 2)}", f"{cb['value_to_cost']}", "Halden's programme pays on its graded lines; Copperfield's does not"),
        ("Products kept for an obligation", f"{w['keep_obligation']} of 38", "2 of 3", ""),
        ("Gate register entries or signed pages", "37", "14", "one signer at Copperfield"),
        ("Falls recorded (a wrong figure or action reached its user)", "6", "not counted", "Copperfield kept no Scoreboard before this chapter"),
        ("People who can run the method if one person leaves", "a rota of four, one-deep (Chapter 49)", "none: Marta alone", "Copperfield's largest risk"),
    ]
    return {"rows": [{"measure": a, "halden": b, "copperfield": c, "note": d} for a, b, c, d in rows],
            "halden_value_to_cost": round(hv / t["base"], 2), "copperfield_value_to_cost": cb["value_to_cost"]}


BETTER = [
    (29, "Mon 28 Aug 2028", "a three-line script printed parsed 102 against resolved 86 the Monday after the upgrade", "the graph lost 1,100 edges silently over three weeks"),
    (35, "Tue 4 Sep 2029", "a ten-minute monthly comparison caught a view 4.09 percent high before the certificate", "the override was served 1,675 times while it was live"),
    (38, "Fri 25 Jan 2030", "nine links reversed in the test copy in 26 minutes", "340 merges approved in 309 seconds; payments misrouted for eleven days"),
    (44, "Fri 4 Apr 2031", "CF5 failed on its first run and found auto-posting switched on by an update", "a near miss in a QA configuration that pointed at production"),
    (46, "Fri 1 Aug 2031", "the switch tested in four minutes", "the kill-switch drill: decided at 10:14, restored at 13:26"),
]
SHOULD_NOT_TRY = [
    (26, "a model step in the harvester", "18 minutes saved a month against 60 minutes of upkeep"),
    (27, "confidence bands", "31 proposals in two months; about another month to reach 36"),
    (28, "a pass rate for payroll cells", "6 of 6 gives a lower bound of 0.61"),
    (29, "a statistical exit from shadow", "21 items against the 25 a floor of 0.80 needs"),
    ("arc 4", "an assistant for business users", "no source says which of about thirty askers may see which rows"),
    (50, "a bake-off", "the largest bought line is a $9,600 reporting add-on"),
    (49, "a Hand-Over Board and a rota", "one analyst and one consultant"),
]


def better_and_not() -> dict:
    return {"better": [{"chapter": c, "date": d, "copperfield": a, "halden": b} for c, d, a, b in BETTER],
            "should_not_try": [{"chapter": c, "what": a, "why": b} for c, a, b in SHOULD_NOT_TRY]}


# ---------------------------------------------------------------- separation of the runner and the decider
DUTIES = OrderedDict([   # duty: (who runs it, who decides)
    ("Covenant certificate", ("Marta Kowalczyk", "Paul Brenner")),
    ("Bill-and-hold register", ("Marta Kowalczyk", "Dana Whitfield")),
    ("Exceptions to a tolerance", ("Marta Kowalczyk", "Dana Whitfield")),
    ("Access requests", ("Marta Kowalczyk", "Dana Whitfield")),
    ("Supplier links", ("Marta Kowalczyk", "Paul Brenner")),
    ("Supplier update tests CF1 to CF5", ("Marta Kowalczyk", "Paul Brenner")),
    ("The method register itself", ("Marta Kowalczyk", "Dana Whitfield, quarterly read")),
])


def separation_check(duties: dict | None = None) -> dict:
    duties = DUTIES if duties is None else duties
    same = [k for k, (r, d) in duties.items() if d.split(",")[0].strip() == r]
    return {"passes": not same, "duties": len(duties), "runs_and_decides": same,
            "rule": "the person who runs a duty does not decide its exceptions; at a small site the alternative control is a second reader with a date"}


def standard() -> list:
    return [
        ("L1", "Every figure that leaves Copperfield has an owner who is not the person who builds it."),
        ("L2", "Three packs are kept whole: Intent, Shadow and Production. Design and Build are one page of switches and tests."),
        ("L3", "Every bought feature that can write is listed with its switch; the tests run after every supplier update."),
        ("L4", "The golden set has fifty cases; Production holds when the formula-cell lower bound is under 0.80; any failed payroll case refuses."),
        ("L5", "The method register is read by Dana Whitfield each quarter and signed with the date."),
        ("L6", "A method is added only when the arithmetic for it is written on the page first."),
    ]


# ---------------------------------------------------------------- failure injections
def inject_no_entitlement_source() -> dict:
    return {"inject": "no-entitlement-source", "arc1": {k: v for k, v in readiness_arc1(False).items() if k != "rows"},
            "arc4": readiness_arc4(False), "lesson": "arc 1 survives with a condition because it answers one person; arc 4 cannot exist"}


def inject_one_person_runs_and_decides() -> dict:
    d = OrderedDict(DUTIES)
    d["Exceptions to a tolerance"] = ("Marta Kowalczyk", "Marta Kowalczyk")
    d["Bill-and-hold register"] = ("Marta Kowalczyk", "Marta Kowalczyk")
    return {"inject": "one-person-runs-and-decides", "check": separation_check(d),
            "as_in_chapter_9": "the first draft of the exceptions service had Marta running and deciding it"}


def inject_golden_set_of_twenty() -> dict:
    g = golden_set(formula=20, payroll=0)
    return {"inject": "golden-set-of-twenty", "golden": g, "fifty": {k: golden_set()[k] for k in ("formula_all_pass", "formula_one_miss", "most_misses_that_clear_0_80")},
            "passes_one_miss_rule": g["most_misses_that_clear_0_80"] >= 1, "drops_payroll": True,
            "lesson": "twenty cases save 60 minutes of labelling and leave no room for one miss; and the payroll refusal disappears with the payroll cases"}


def injections() -> dict:
    return {"no-entitlement-source": inject_no_entitlement_source(), "one-person-runs-and-decides": inject_one_person_runs_and_decides(),
            "golden-set-of-twenty": inject_golden_set_of_twenty()}


# ---------------------------------------------------------------- scoreboard, timeline, narrative
def scoreboard() -> dict:
    m = method_register()
    p = packs_at_two_scales()
    return {"falls_recorded": 6, "gate_register_entries": 37, "governed_products": 35,
            "second_site_methods": m["methods"], "second_site_same": m["counts"][SAME], "second_site_smaller": m["counts"][SMALLER],
            "second_site_left_out": m["counts"][OUT], "second_site_packs_adopted": len(p["packs_adopted"]), "second_site_signed_pages": signed_pages()["pages"],
            "second_site_value_to_cost": cost_and_benefit()["value_to_cost"]}


def timeline() -> list:
    rows = [(COMMITTEE, "Halden's audit committee; Paul Brenner reads Marta's cost sheet the same week"),
            (PAUL_ASKS, "Paul asks which methods Copperfield needed"),
            (REGISTER_START, "Marta starts the method register from her folder of signed pages and her calendar"),
            (REGISTER_DONE, "Method register: 28 rows; 7 the same, 18 smaller, 3 left out"),
            (HALDEN_REGISTER_READ, "Paul reads Halden's gate register (headings, dates, outcomes) and the five packs item by item"),
            (GOLDEN_FIFTY, "Ten formula cases labelled; the golden set reaches fifty"),
            (STANDARD_SIGNED, "CF-STD-001 signed by Paul Brenner: three packs whole, Design and Build on one page"),
            (FIRST_QUARTERLY_READ, "Dana Whitfield's first quarterly read of the method register")]
    return [{"date": d.isoformat(), "weekday": d.strftime("%a"), "event": e} for d, e in sorted(rows)]


NARRATIVE = {
    "register_working_days": 9,             # Tue 27 Apr to Fri 7 May 2032
    "paul_reading_minutes": 90,             # Fri 14 May: Halden's register and the 25 pack items
    "halden_register_shared": "headings, dates and outcomes only, with Elena Vasquez's agreement",
    "golden_added": 10,
    "golden_added_split": {"bill-and-hold lines": 5, "lot-age lines corrected after day 5": 5},
    "askers_arc4": ARC4_ASKERS,
    "standard_lines": 6,
}


def narrative() -> dict:
    n = dict(NARRATIVE)
    wd = sum(1 for i in range((REGISTER_DONE - REGISTER_START).days + 1) if (REGISTER_START + dt.timedelta(i)).weekday() < 5)
    n["register_working_days_check"] = wd
    n["golden_added_check"] = sum(NARRATIVE["golden_added_split"].values())
    return n


def run_chapter() -> dict:
    return {"seed": SEED, "standard_id": STANDARD, "method_register": {k: v for k, v in method_register().items() if k != "rows"},
            "signed_pages": {k: v for k, v in signed_pages().items() if k != "rows"}, "packs": {k: v for k, v in packs_at_two_scales().items() if k != "rows"},
            "readiness_arc1": {k: v for k, v in readiness_arc1().items() if k != "rows"}, "readiness_arc4": readiness_arc4(),
            "golden_set": golden_set(), "cost_and_benefit": cost_and_benefit(), "comparison": comparison(), "better_and_not": better_and_not(),
            "separation": separation_check(), "standard": [{"line": a, "text": b} for a, b in standard()], "scoreboard": scoreboard(), "timeline": timeline(), "narrative": narrative()}


def report_markdown() -> str:
    m = method_register()
    L = [f"# The method at a smaller scale, {STANDARD} (halden-kit ch51, Worked scenario)", "", f"Seed {SEED}. No language model is called.", "",
         f"- Methods: {m['methods']}; the same {m['counts'][SAME]}, smaller {m['counts'][SMALLER]}, left out {m['counts'][OUT]}.",
         f"- Recorded upkeep: {m['upkeep_min_a_month_recorded']} minutes a month against {SPARE_HOURS_A_MONTH} spare hours.", "",
         "| Id | Chapters | Method | Copperfield | Decision |", "|---|---|---|---|---|"]
    for r in m["rows"]:
        L.append(f"| {r['id']} | {r['chapters']} | {r['method']} | {r['copperfield']} | {r['decision']} |")
    return "\n".join(L) + "\n"


def log_csv() -> str:
    L = ["id,chapters,method,decision,upkeep_min_a_month"]
    for r in method_register()["rows"]:
        L.append(f'{r["id"]},"{r["chapters"]}","{r["method"]}",{r["decision"]},{r["upkeep_min_a_month"] if r["upkeep_min_a_month"] is not None else ""}')
    return "\n".join(L) + "\n"

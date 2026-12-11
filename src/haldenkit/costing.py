"""Chapter 50: build, buy and the cost of running it (Worked scenario; no language model is called).

Chapter 49 ended at gate 36 on Fri 27 Feb 2032, where Steven Kaminski asked what the 13 owned items and the one managed
service would cost to run for a year, what Latticework had cost for the same work, and who would say in a year that it had
been worth it. Dorothy Ellery put the same question on the audit committee's agenda. This module holds what Halden used to
answer: the run-cost ledger (HAL-COST-001), the model spend replayed for January and February 2032 with the account-level cap
and with per-workflow caps, the forecast, the cost per governed product by named drivers, the worth-it test, prevention
against detection on the board inventory figure, the comparison with Latticework, the bake-off of four ways to monitor the
tables behind the governed products, gate 37, Copperfield and three failure injections.

Rates, prices, hours, invoices, counts and dates are stated inputs for a Worked scenario, not measurements of Halden, of
Latticework, of any vendor or of any model provider. Model prices are the scenario's own, not any provider's list. Seed 20261078.
"""
from __future__ import annotations

import datetime as dt
import random
from collections import OrderedDict
from statistics import median

SEED = 20261078
STANDARD = "HAL-COST-001"
GATE36 = dt.date(2032, 2, 27)            # Fri: Steven Kaminski's question at gate 36 (Chapter 49)
WORK_STARTS = dt.date(2032, 3, 1)        # Mon: Kofi Mensah and Mei Tanaka start the ledger
STANDARD_SIGNED = dt.date(2032, 3, 5)    # Fri: HAL-COST-001 signed by Steven Kaminski and Elena Vasquez
LEDGER_V1 = dt.date(2032, 3, 12)         # Fri: first cut of the ledger
BAKEOFF_START = dt.date(2032, 3, 15)     # Mon: the bake-off starts on the copy
BAKEOFF_END = dt.date(2032, 4, 9)        # Fri: the bake-off ends
RESULTS = dt.date(2032, 4, 13)           # Tue: results read out
GATE37 = dt.date(2032, 4, 16)            # Fri: gate 37, Design gate for the bought monitor
COMMITTEE = dt.date(2032, 4, 22)         # Thu: audit committee; Dorothy Ellery
FIRST_FA_REVIEW = dt.date(2032, 7, 13)   # Tue: gate 37's condition, first quarterly review of false alerts
YEAR = (dt.date(2032, 3, 1), dt.date(2033, 2, 28))   # the forecast year, Mon 1 Mar 2032 to Mon 28 Feb 2033
LW_YEAR = (dt.date(2030, 12, 1), dt.date(2031, 11, 30))  # Latticework's last twelve months of run invoices (Sun to Sun)
SKILL_CHANGE = dt.date(2032, 1, 20)      # Tue: the quality agents' skill starts sending the full lineage context
ROLLBACK = dt.date(2032, 1, 29)          # Thu: the account cap is reached at 14:10; the skill is rolled back at 15:40
INVOICE = dt.date(2032, 2, 2)            # Mon: the first invoice in Halden's name

# ---------------------------------------------------------------- rates (Steven Kaminski's assumptions; grade 2 inputs)
DAY_RATE = {"analyst": 640, "engineer": 880}   # loaded US dollars a day; the analyst rate is Chapter 3's, held so the comparison is like for like
WORKING_DAYS = 220
HOUR_RATE_STEWARD = DAY_RATE["analyst"] / 8    # $80 an hour
ON_CALL_WEEK = 450
PRICE_IN, PRICE_OUT = 3.00, 15.00              # scenario prices, US dollars per million tokens


def fte(n: float, kind: str) -> float:
    return round(n * WORKING_DAYS * DAY_RATE[kind], 2)


# ---------------------------------------------------------------- the model workflows behind the gateway
# workflow: (name, calls a day, input tokens a call, output tokens a call, outcome, share of calls that succeed (low, base, high),
#            behaviour at its cap)
WORKFLOWS = OrderedDict([
    ("W1", ("Harvester drafts", 640, 9000, 700, "accepted draft", (0.65, 0.71, 0.78), "queue the drafts until the next day (fail closed)")),
    ("W2", ("Quality agents' findings", 2200, 6000, 400, "finding a steward kept", (0.38, 0.44, 0.52), "queue the findings; rules keep running (fail closed)")),
    ("W3", ("Copilot narratives over the semantic layer", 9500, 4000, 350, "answer not flagged by the asker", (0.88, 0.92, 0.95),
            "answer with the governed table and no narrative (degrade)")),
    ("W4", ("Steward assistant summaries", 300, 12000, 900, "summary used in a decision", (0.55, 0.63, 0.70), "stop; the queue works without it")),
])
FORECAST_SPREAD = (0.8, 1.0, 1.3)   # Mei Tanaka's low, base and high on calls; grade 2


def call_cost(tokens_in: int, tokens_out: int) -> float:
    return (tokens_in * PRICE_IN + tokens_out * PRICE_OUT) / 1_000_000


def daily_cost(w: str, tokens_in: int | None = None) -> float:
    name, calls, tin, tout = WORKFLOWS[w][:4]
    return calls * call_cost(tokens_in if tokens_in is not None else tin, tout)


def model_forecast() -> dict:
    rows, tot = [], [0.0, 0.0, 0.0]
    for w, v in WORKFLOWS.items():
        d = daily_cost(w)
        yr = [round(d * 365 * s, 2) for s in FORECAST_SPREAD]
        for i in range(3):
            tot[i] += yr[i]
        rows.append({"workflow": w, "name": v[0], "calls_a_day": v[1], "tokens_in": v[2], "tokens_out": v[3], "cost_a_call": round(call_cost(v[2], v[3]), 5),
                     "cost_a_day": round(d, 2), "year_low": yr[0], "year_base": yr[1], "year_high": yr[2],
                     "monthly_soft_alert": round(d * 365 / 12, 2), "monthly_hard_cap": round(d * 365 / 12 * FORECAST_SPREAD[2], 2), "at_the_cap": v[6]})
    return {"rows": rows, "year_low": round(tot[0], 2), "year_base": round(tot[1], 2), "year_high": round(tot[2], 2),
            "base_a_day": round(sum(daily_cost(w) for w in WORKFLOWS), 2)}


def cost_per_outcome() -> list:
    out = []
    for w, v in WORKFLOWS.items():
        d = daily_cost(w)
        lo, base, hi = v[5]
        out.append({"workflow": w, "outcome": v[4], "cost_a_call": round(call_cost(v[2], v[3]), 4),
                    "per_outcome_base": round(d / (v[1] * base), 4), "per_outcome_range": [round(d / (v[1] * hi), 4), round(d / (v[1] * lo), 4)]})
    return out


# ---------------------------------------------------------------- January and February 2032, replayed
LW_MONTHLY_MODEL = 7100.00          # Latticework's average monthly pass-through for model calls, Dec 2030 to Nov 2031
ACCOUNT_CAP = round(LW_MONTHLY_MODEL * 1.25, 2)   # Mei's estimate: $8,875.00 a month for the whole account, hard
ALERT_SHARE = 0.80
SKILL_TOKENS_IN = 30000             # W2's input tokens a call from Tue 20 Jan with the full lineage context


def _day_costs(d: dt.date, rolled_back_on: dt.date | None = ROLLBACK) -> dict:
    anomalous = d >= SKILL_CHANGE and (rolled_back_on is None or d <= rolled_back_on)
    return {w: daily_cost(w, SKILL_TOKENS_IN if (w == "W2" and anomalous) else None) for w in WORKFLOWS}


def replay_account_cap() -> dict:
    """What happened: one hard cap on the account, an alert at 80 percent read on the next working day."""
    days, cum, alert_day, cap_day = [], 0.0, None, None
    d = dt.date(2032, 1, 1)
    while d.month == 1:
        c = _day_costs(d)
        cum += sum(c.values())
        if alert_day is None and cum >= ALERT_SHARE * ACCOUNT_CAP:
            alert_day = d
        if cap_day is None and cum >= ACCOUNT_CAP:
            cap_day = d
        days.append({"date": d.isoformat(), "cost": round(sum(c.values()), 2), "cumulative": round(cum, 2)})
        d += dt.timedelta(days=1)
    alert_read = alert_day + dt.timedelta(days=(7 - alert_day.weekday()) % 7 or 0) if alert_day.weekday() >= 5 else alert_day
    stopped = ["W1", "W2", "W3", "W4"]
    return {"cap": ACCOUNT_CAP, "alert_at": round(ALERT_SHARE * ACCOUNT_CAP, 2), "alert_day": alert_day.isoformat(), "alert_weekday": alert_day.strftime("%a"),
            "alert_read": alert_read.isoformat(), "cap_reached": cap_day.isoformat(), "cap_reached_weekday": cap_day.strftime("%a"), "cap_reached_at": "14:10",
            "stopped_at_the_cap": stopped, "copilot_without_narratives": "14:10 to 15:40 on Thu 29 Jan, the second-last working day of January",
            "skill_rolled_back": "15:40", "cap_raised_to": 10500.00, "january_invoice": round(cum, 2), "invoice_date": INVOICE.isoformat(),
            "over_the_cap": round(cum - ACCOUNT_CAP, 2), "over_the_cap_pct": round(100 * (cum - ACCOUNT_CAP) / ACCOUNT_CAP, 1),
            "january_at_base": round(sum(daily_cost(w) for w in WORKFLOWS) * 31, 2), "days": days}


def tokens_rule(window: int = 28, factor: float = 1.5) -> dict:
    """The rule written after January: alert the same day when a workflow's tokens a call exceed 1.5 times its 28-day median."""
    med = WORKFLOWS["W2"][2]
    first = SKILL_CHANGE
    return {"rule": f"alert the workflow's owner the same day when tokens a call exceed {factor} times the {window}-day median", "workflow": "W2",
            "median_tokens_in": med, "threshold": int(med * factor), "observed": SKILL_TOKENS_IN, "alert_on": first.isoformat(), "alert_weekday": first.strftime("%a"),
            "days_earlier_than_the_account_alert": (dt.date.fromisoformat(replay_account_cap()["alert_day"]) - first).days}


def replay_workflow_caps() -> dict:
    """The same January with per-workflow caps (soft alert at base, hard cap at high) and the tokens rule."""
    f = {r["workflow"]: r for r in model_forecast()["rows"]}
    cum = {w: 0.0 for w in WORKFLOWS}
    hit = {}
    d = dt.date(2032, 1, 1)
    rolled = SKILL_CHANGE + dt.timedelta(days=1)    # rolled back the day after the tokens rule alerts
    while d.month == 1:
        c = _day_costs(d, rolled_back_on=rolled)
        for w in WORKFLOWS:
            cum[w] += c[w]
            if w not in hit and cum[w] >= f[w]["monthly_hard_cap"]:
                hit[w] = d.isoformat()
        d += dt.timedelta(days=1)
    return {"caps": {w: f[w]["monthly_hard_cap"] for w in WORKFLOWS}, "january": {w: round(v, 2) for w, v in cum.items()},
            "january_total": round(sum(cum.values()), 2), "caps_reached": hit, "rolled_back": rolled.isoformat(),
            "copilot_affected": "W3" in hit}


# ---------------------------------------------------------------- the run-cost ledger
# line: (id, category, what, basis, grade, owner, base, allocation driver or None, what it would be at Latticework)
def ledger(version: int = 2) -> list:
    m = model_forecast()
    L = [
        ("P1", "people", "Operators of the 13 owned items", "time logs Jan to Feb 2032: four people at 55 percent; 2.2 engineers", 2, "Ravi Sundaram", fte(2.2, "engineer"), "checks"),
        ("P2", "people", "On-call allowance", f"52 weeks at ${ON_CALL_WEEK} a week", 1, "Ravi Sundaram", 52 * ON_CALL_WEEK, None),
        ("P3", "people", "Stewards' decisions in the queue", "queue timestamps Jan to Feb 2032: 1,032 hours, times six; $80 an hour", 2, "Walt Brubaker", 6192 * HOUR_RATE_STEWARD, "steward hours"),
        ("P4", "people", "Data Office: gates, evidence packs, the register", "1.6 analysts", 2, "Elena Vasquez", fte(1.6, "analyst"), None),
        ("P5", "people", "Refresh duties and cold reads", "104 engineer-days from the refresh calendar", 2, "Hannah Voss", 104 * DAY_RATE["engineer"], None),
        ("P6", "people", "Internal audit's testing of the controls", "30 analyst-days", 2, "Patrick Mulcahy", 30 * DAY_RATE["analyst"], None),
        ("K1", "platform", "Warehouse compute for checks and the semantic layer", "tagged cloud bill Jan to Feb 2032: $47,300, times six", 2, "Ravi Sundaram", 283800, "checks"),
        ("K2", "platform", "Storage: evidence, receipts, logs and the lineage store", "tagged cloud bill, times six", 2, "Ravi Sundaram", 44400, None),
        ("K3", "platform", "Gateway, queue and lineage-store hosting", "tagged cloud bill, times six", 2, "Ravi Sundaram", 61200, None),
        ("M1", "model calls", "Model calls through the gateway (W1 to W4)", "forecast by workflow, base", 2, "Mei Tanaka", m["year_base"], "tokens"),
        ("B1", "bought", "Catalogue subscription", "contract, renewal Wed 1 Sep 2032", 1, "Hannah Voss", 418000, "assets"),
        ("B2", "bought", "H06 managed service (MDM hub connector)", "statement of work: $22,000 a month", 1, "Ravi Sundaram", 22000 * 12, "hub-fed"),
    ]
    if version >= 2:
        L.append(("P7", "people", "Running the monitor Q", "0.4 engineer from the bake-off's setup and tuning logs", 2, "Ravi Sundaram", fte(0.4, "engineer"), "tables"))
        L.append(("B3", "bought", "Table and row monitor (candidate Q, in Halden's cloud account)", "quote: licence $168,000 and infrastructure $36,000 a year", 1,
                  "Ravi Sundaram", 168000 + 36000, "tables"))
    return [{"id": a, "category": b, "what": c, "basis": d, "grade": e, "owner": f, "base": round(float(g), 2), "driver": h} for a, b, c, d, e, f, g, h in L]


OUT_OF_SCOPE = [("BI platform licence", "exists without governance; the copilot came with it"), ("ERP licences and the MDM hub", "exist without governance"),
                ("The warehouse's base platform", "exists without governance; only tagged compute for checks and the layer is counted"),
                ("Hand-over costs of Chapter 49", "one-off, December 2031 to February 2032; shown in the comparison with Latticework")]

RANGE = {"people": (0.9, 1.15), "platform": (0.85, 1.25), "model calls": (FORECAST_SPREAD[0], FORECAST_SPREAD[2]), "bought": (1.0, 1.0)}


def ledger_totals(version: int = 2) -> dict:
    L = ledger(version)
    by = OrderedDict()
    for r in L:
        by.setdefault(r["category"], 0.0)
        by[r["category"]] += r["base"]
    base = sum(r["base"] for r in L)
    low = sum(r["base"] * RANGE[r["category"]][0] for r in L)
    high = sum(r["base"] * RANGE[r["category"]][1] for r in L)
    model = by["model calls"]
    return {"version": version, "lines": len(L), "base": round(base, 2), "low": round(low, 2), "high": round(high, 2),
            "by_category": {k: round(v, 2) for k, v in by.items()}, "share_pct": {k: round(100 * v / base, 1) for k, v in by.items()},
            "model_calls_share_pct": round(100 * model / base, 1), "capped_lines": ["M1"],
            "grade_1_lines": [r["id"] for r in L if r["grade"] == 1], "grade_2_lines": [r["id"] for r in L if r["grade"] == 2]}


# ---------------------------------------------------------------- governed products
NAMED = [
    # id, name, owner, obligation, hub-fed, value base, value grade, mechanism
    ("G01", "Board inventory, net, quarter-end (INV-FIN-Q)", "Walt Brubaker", "SOX control over the board figure", False, 214000, 1,
     "close bridge rebuilt in 1.5 days instead of 9 by each of six analysts"),
    ("G02", "On-time delivery, group (OTD-GRP)", "Steven Kaminski", "", False, 96000, 2, "one figure in the board pack instead of seven"),
    ("G03", "On-time delivery, contract (OTD-CON)", "Leah Brennan", "customer contracts' service credits", False, 61000, 2, "credits computed from the contract definition"),
    ("G04", "Supplier master", "Joanna Kessler", "", True, 362950, 2, "duplicate supplier records handled once (Chapter 3, M3 base)"),
    ("G05", "Supplier on-time, purchase order (SOTD-PO)", "Joanna Kessler", "", False, 64000, 2, "chasers sent on the purchase-order date"),
    ("G06", "Customer master", "Leah Brennan", "", True, 212000, 2, "duplicate customer records handled once"),
]
# name, owner, value base, obligation
GENERIC = [("Plant scrap rate", "Marcus Odell", 120000, ""), ("Warranty claims", "Arjun Mehta", 90000, ""),
           ("Customer credit exposure", "Steven Kaminski", 84000, ""), ("Open purchase orders", "Joanna Kessler", 120000, ""),
           ("Inventory ageing", "Walt Brubaker", 72000, ""), ("Excess and obsolete reserve", "Walt Brubaker", 22000, "SOX control"),
           ("Consignment stock", "Javier Trevino", 120000, ""), ("In-transit stock", "Walt Brubaker", 58000, ""),
           ("Standard cost roll", "Walt Brubaker", 90000, ""), ("Plant capacity", "Marcus Odell", 38000, ""),
           ("Maintenance backlog", "Marcus Odell", 30000, ""), ("Safety incidents", "Marcus Odell", 72000, "OSHA recordkeeping"),
           ("Headcount by plant", "Rosa Delgado", 30000, "EEO-1 reporting"), ("Overtime hours", "Rosa Delgado", 58000, ""),
           ("Energy use by plant", "Marcus Odell", 90000, ""), ("Freight cost per shipment", "Joanna Kessler", 38000, ""),
           ("Returns and credits", "Leah Brennan", 46000, ""), ("Quote win rate", "Michelle Tran", 90000, ""),
           ("Price realisation", "Michelle Tran", 46000, ""), ("Days sales outstanding", "Steven Kaminski", 58000, ""),
           ("Days payable outstanding", "Steven Kaminski", 30000, ""), ("Cash forecast inputs", "Steven Kaminski", 38000, "bank covenant reporting"),
           ("Intercompany balances", "Steven Kaminski", 72000, "SOX control"), ("Tax provision inputs", "Steven Kaminski", 120000, "SOX control"),
           ("Product hierarchy", "Arjun Mehta", 150000, ""), ("Bill of materials", "Arjun Mehta", 140000, ""),
           ("Routing times", "Marcus Odell", 120000, ""), ("Supplier quality (PPM)", "Joanna Kessler", 58000, ""),
           ("Customer complaints", "Leah Brennan", 90000, ""), ("Engineering change orders", "Arjun Mehta", 46000, ""),
           ("Field service visits", "Leah Brennan", 58000, ""), ("Spare parts demand", "Marcus Odell", 46000, "")]
HUB_FED = {"Product hierarchy", "Bill of materials"}


def products() -> list:
    rng = random.Random(SEED)
    out = []
    for p in NAMED:
        out.append({"id": p[0], "name": p[1], "owner": p[2], "obligation": p[3], "hub_fed": p[4], "value_base": p[5], "value_grade": p[6], "mechanism": p[7]})
    for i, (n, o, v, ob) in enumerate(GENERIC):
        out.append({"id": f"G{7 + i:02d}", "name": n, "owner": o, "obligation": ob, "hub_fed": n in HUB_FED,
                    "value_base": v, "value_grade": rng.choice([1, 2, 2]),
                    "mechanism": "owner's measured or modelled line in the register"})
    # drivers
    big = {"G01": (52, 96, 610, 41, 26), "G02": (14, 30, 260, 12, 9), "G03": (11, 22, 190, 10, 7), "G04": (38, 70, 880, 22, 18),
           "G05": (9, 18, 140, 6, 5), "G06": (24, 44, 420, 16, 11)}
    for p in out:
        if p["id"] in big:
            a, c, h, t, tb = big[p["id"]]
        else:
            a, c, h, t, tb = rng.randint(3, 16), rng.randint(4, 20), rng.randint(40, 180), rng.randint(1, 8), rng.randint(2, 7)
        p.update({"assets": a, "checks_a_day": c * 10, "steward_hours": h, "token_share": t, "tables": tb})
    # scale steward hours to the measured 6,192
    tot = sum(p["steward_hours"] for p in out)
    for p in out:
        p["steward_hours"] = round(p["steward_hours"] * 6192 / tot, 1)
    for p in out:
        p["value_low"], p["value_high"] = round(p["value_base"] * 0.6), round(p["value_base"] * 1.5)
    return out


SHARED = ["P2", "P4", "P5", "P6", "K2", "K3"]


def allocate(method: str = "driver", version: int = 2) -> dict:
    P = products()
    L = {r["id"]: r for r in ledger(version)}
    keys = {"checks": "checks_a_day", "steward hours": "steward_hours", "tokens": "token_share", "assets": "assets", "tables": "tables"}
    cost = {p["id"]: 0.0 for p in P}
    unallocated = 0.0
    for lid, r in L.items():
        if method == "even":
            for p in P:
                cost[p["id"]] += r["base"] / len(P)
            continue
        if r["driver"] is None:
            unallocated += r["base"]
            continue
        if r["driver"] == "hub-fed":
            fed = [p for p in P if p["hub_fed"]]
            for p in fed:
                cost[p["id"]] += r["base"] / len(fed)
            continue
        k = keys[r["driver"]]
        tot = sum(p[k] for p in P)
        for p in P:
            cost[p["id"]] += r["base"] * p[k] / tot
    vals = sorted(cost.values())
    total_alloc = sum(vals)
    return {"method": method, "products": len(P), "per_product": {k: round(v, 2) for k, v in cost.items()}, "allocated": round(total_alloc, 2),
            "unallocated_shared": round(unallocated, 2), "shared_lines": SHARED if method == "driver" else [],
            "median": round(median(vals), 2), "min": round(vals[0], 2), "max": round(vals[-1], 2),
            "p10": round(vals[int(0.1 * (len(vals) - 1))], 2), "p90": round(vals[int(round(0.9 * (len(vals) - 1)))], 2),
            "mean_fully_loaded": round((total_alloc + unallocated) / len(P), 2),
            "max_product": max(cost, key=cost.get), "min_product": min(cost, key=cost.get)}


def worth_it(method: str = "driver") -> dict:
    a = allocate(method)
    rows = []
    for p in products():
        c = a["per_product"][p["id"]]
        if p["value_base"] >= c:
            d = "keep"
        elif p["obligation"]:
            d = "keep: obligation"
        else:
            d = "demote to documented asset"
        rows.append({"id": p["id"], "name": p["name"], "owner": p["owner"], "cost": c, "value_base": p["value_base"], "value_grade": p["value_grade"],
                     "obligation": p["obligation"] or "none", "decision": d})
    keep = [r for r in rows if r["decision"] == "keep"]
    obl = [r for r in rows if r["decision"] == "keep: obligation"]
    dem = [r for r in rows if r["decision"].startswith("demote")]
    return {"method": method, "rows": rows, "keep": len(keep), "keep_obligation": len(obl), "demote": len(dem), "demoted": [r["id"] for r in dem],
            "demoted_names": [r["name"] for r in dem], "direct_cost_of_demoted": round(sum(r["cost"] for r in dem), 2),
            "value_total_base": sum(p["value_base"] for p in products()), "value_total_low": sum(p["value_low"] for p in products()),
            "value_total_high": sum(p["value_high"] for p in products())}


# ---------------------------------------------------------------- prevention against detection on G01
def checks_cost(pid: str) -> float:
    """The part of a product's cost that is pre-use validation: its share of the operators (P1) and of check compute (K1)."""
    P = products()
    tot = sum(p["checks_a_day"] for p in P)
    mine = next(p for p in P if p["id"] == pid)["checks_a_day"]
    L = {r["id"]: r["base"] for r in ledger(2)}
    return round((L["P1"] + L["K1"]) * mine / tot, 2)


def prevention_vs_detection() -> dict:
    analyst = DAY_RATE["analyst"]
    trace = 3 * 3 * analyst                       # Chapter 1: three people for three days
    rebuild_2026 = 6 * 9 * 4 * analyst            # Chapter 3, M1: six analysts, nine days, four closes
    rebuild_2032 = 6 * 1.5 * 4 * analyst          # measured at the four closes to Q4 2031
    fix_before = HOUR_RATE_STEWARD * 1            # a finding fixed at source before the figure is used: one steward hour
    caught = 14                                   # breaches the pre-use checks caught on G01 in the four closes
    escaped = 1                                   # one reached the pack and was traced after use (Q2 2031)
    g01_checks = checks_cost("G01")
    detect = rebuild_2026 + (caught + escaped) * trace
    prevent = g01_checks + rebuild_2032 + caught * fix_before + escaped * trace
    return {"trace_after_use": trace, "fix_before_use": fix_before, "ratio": round(trace / fix_before, 1),
            "detection_regime": {"bridge_rebuild": rebuild_2026, "traces": (caught + escaped), "trace_cost": (caught + escaped) * trace, "total": detect},
            "prevention_regime": {"checks_allocated_to_G01": g01_checks, "bridge_rebuild": rebuild_2032, "fixed_before_use": caught,
                                  "fix_cost": caught * fix_before, "escaped": escaped, "trace_cost": escaped * trace, "total": round(prevent, 2)},
            "saving": round(detect - prevent, 2), "restatement_exposure": "grade 3, not costed (Chapter 3, M4)",
            "rebuild_saving": rebuild_2026 - rebuild_2032, "checks_less_rebuild_saving": round(g01_checks - (rebuild_2026 - rebuild_2032), 2),
            "break_even_defects_traces_only": round(g01_checks / (trace - fix_before), 1)}


def prevention_cost(defects: int, catch_share: float, fixed: float, before: float = 80.0, after: float = 5760.0) -> float:
    caught = defects * catch_share
    return round(fixed + caught * before + (defects - caught) * after, 2)


# ---------------------------------------------------------------- Latticework, for the same work
LW_RUN_FEE = 118000      # a month, run services only (sprints were billed separately, Chapter 48)
LW_HOSTING = 8000        # a month, environments passed through
HANDOVER_ONE_OFF = {"four people for ninety days at 40 percent": round(4 * 0.4 * 63 * DAY_RATE["engineer"], 2), "tail support fee, January and February": 36000,
                    "training and the drills": 14000}


def latticework_compare() -> dict:
    lw = {"run fee": LW_RUN_FEE * 12, "model calls passed through": LW_MONTHLY_MODEL * 12, "hosting passed through": LW_HOSTING * 12}
    L = {r["id"]: r["base"] for r in ledger(2)}
    same = ["P1", "P2", "P5", "K3", "M1", "B2"]
    hal = {k: L[k] for k in same}
    one_off = sum(HANDOVER_ONE_OFF.values())
    saving = sum(lw.values()) - sum(hal.values())
    return {"latticework_year": [d.isoformat() for d in LW_YEAR], "latticework": lw, "latticework_total": round(sum(lw.values()), 2),
            "halden_lines": same, "halden": hal, "halden_total": round(sum(hal.values()), 2), "saving_a_year": round(saving, 2),
            "one_off": HANDOVER_ONE_OFF, "one_off_total": round(one_off, 2), "payback_months": round(one_off / (saving / 12), 1),
            "grades": "Latticework's invoices grade 1; Halden's lines grade 1 or 2",
            "not_counted": "the risk that Halden's four people leave; the vendor's knowledge that left with it (Chapter 49)"}


# ---------------------------------------------------------------- the bake-off
ISSUES = OrderedDict([("table", 15), ("row", 15), ("value", 20), ("multi", 10)])   # 60 issues seeded in the copy by Priya Raman
CANDIDATES = OrderedDict([
    ("B", {"name": "Build: extend Halden's own checks", "mode": "built in Halden's account", "found": {"table": 13, "row": 14, "value": 19, "multi": 6},
           "false_alerts_week": 4.0, "hours_to_detect": 6.5, "setup_days": 34, "rows_leave": False, "halden_holds_switch": True, "exit_clause": True,
           "licence": 0, "infra": 30000, "people_fte": 1.2, "exit_cost": 0}),
    ("P", {"name": "Product P", "mode": "SaaS in the vendor's cloud", "found": {"table": 15, "row": 15, "value": 18, "multi": 8},
           "found_metadata_only": {"table": 15, "row": 12, "value": 9, "multi": 5}, "false_alerts_week": 14.0, "hours_to_detect": 2.0, "setup_days": 6,
           "rows_leave": True, "halden_holds_switch": True, "exit_clause": True, "licence": 150000, "infra": 0, "people_fte": 0.3, "exit_cost": 40000}),
    ("Q", {"name": "Product Q", "mode": "vendor software in Halden's cloud account (in-VPC)", "found": {"table": 15, "row": 14, "value": 17, "multi": 8},
           "false_alerts_week": 7.0, "hours_to_detect": 2.5, "setup_days": 11, "rows_leave": False, "halden_holds_switch": True, "exit_clause": True,
           "licence": 168000, "infra": 36000, "people_fte": 0.4, "exit_cost": 30000}),
    ("R", {"name": "Product R", "mode": "self-hosted open-source core with paid support", "found": {"table": 14, "row": 13, "value": 15, "multi": 7},
           "false_alerts_week": 9.0, "hours_to_detect": 4.0, "setup_days": 27, "rows_leave": False, "halden_holds_switch": True, "exit_clause": True,
           "licence": 60000, "infra": 42000, "people_fte": 1.0, "exit_cost": 10000}),
])
FLOORS = {"table": 0.90, "row": 0.90, "value": 0.75, "multi": 0.50}
MAX_FALSE_ALERTS = 10.0
YEARS = 3
TABLES = 212            # tables behind the 38 governed products, copied for the bake-off


def three_year_cost(c: dict) -> float:
    return round(YEARS * (c["licence"] + c["infra"] + fte(c["people_fte"], "engineer")) + c["exit_cost"], 2)


def bakeoff(on_vendor_data: bool = False) -> dict:
    rows, passers = [], []
    for k, c in CANDIDATES.items():
        found = c["found"]
        rates = {t: round(found[t] / n, 3) for t, n in ISSUES.items()}
        must = {"B1 run on Halden's schemas with undisclosed issues": not on_vendor_data, "B2 no rows leave Halden's estate": not c["rows_leave"],
                "B2 Halden holds the switch": c["halden_holds_switch"], "B2 exit clause and export": c["exit_clause"]}
        floors = {t: rates[t] >= FLOORS[t] for t in ISSUES}
        fa_ok = c["false_alerts_week"] <= MAX_FALSE_ALERTS
        ok = all(must.values()) and all(floors.values()) and fa_ok
        cost3 = three_year_cost(c)
        row = {"candidate": k, "name": c["name"], "mode": c["mode"], "found": found, "found_total": sum(found.values()), "rates": rates,
               "false_alerts_week": c["false_alerts_week"], "hours_to_detect": c["hours_to_detect"], "setup_days": c["setup_days"],
               "must_pass": must, "floors_met": floors, "false_alerts_ok": fa_ok, "passes": ok, "three_year_cost": cost3,
               "per_product_year": round(cost3 / YEARS / 38, 2), "failed_on": [n for n, v in must.items() if not v] + [f"{t} floor" for t, v in floors.items() if not v] + ([] if fa_ok else ["false alerts"])}
        if "found_metadata_only" in c:
            mo = c["found_metadata_only"]
            row["metadata_only"] = {"found": mo, "rates": {t: round(mo[t] / n, 3) for t, n in ISSUES.items()},
                                    "floors_met": {t: mo[t] / n >= FLOORS[t] for t, n in ISSUES.items()}}
        rows.append(row)
        if ok:
            passers.append((cost3, k))
    choice = min(passers)[1] if passers else None
    return {"issues": dict(ISSUES), "issues_total": sum(ISSUES.values()), "tables": TABLES, "floors": FLOORS, "max_false_alerts": MAX_FALSE_ALERTS,
            "weeks": 4, "dates": [BAKEOFF_START.isoformat(), BAKEOFF_END.isoformat()], "rows": rows, "passers": [k for _, k in sorted(passers)],
            "choice": choice, "valid": not on_vendor_data, "cheapest_three_year": min(rows, key=lambda r: r["three_year_cost"])["candidate"],
            "tuning": "every candidate had the same five working days of tuning before the issues were seeded"}


DEPLOYMENT_MODELS = OrderedDict([
    ("SaaS", {"where it runs": "the vendor's cloud", "what leaves": "metadata, query results and, for value-level checks, row samples",
              "who patches": "the vendor, on its calendar", "cost shape": "licence; little infrastructure; few people",
              "exit": "export of configuration and history, if the contract says so", "fits when": "no restricted data, or a metadata-only mode is enough"}),
    ("In-VPC", {"where it runs": "vendor software in your cloud account", "what leaves": "telemetry the contract allows; rows stay",
                "who patches": "the vendor ships, you apply within a window", "cost shape": "licence plus your infrastructure",
                "exit": "you hold the deployment; export still needs a clause", "fits when": "restricted data and a product you would rather not build"}),
    ("Self-hosted", {"where it runs": "your infrastructure, often an open-source core", "what leaves": "nothing by default",
                     "who patches": "you", "cost shape": "support fee, infrastructure and the most people", "exit": "easiest; you hold everything",
                     "fits when": "you have the engineers and want the control"}),
    ("Build", {"where it runs": "your infrastructure, your code", "what leaves": "nothing", "who patches": "you",
               "cost shape": "people, then infrastructure", "exit": "none needed; the risk is the people who wrote it",
               "fits when": "the logic is yours (tolerances, definitions) and nobody sells it"}),
])

VENDOR_TABLE = [
    ("18 Nov 2025", "Salesforce completes its acquisition of Informatica", "catalogue, integration, governance, quality, privacy, metadata and MDM services move onto a CRM vendor's platform", "R358"),
    ("13 Oct 2025", "Fivetran and dbt Labs sign a definitive agreement to merge (all-stock)", "ingestion and transformation under one company; the release says the two operate separately until closing and regulatory approval", "R491"),
    ("Coalesce 2025 (page edited 18 Dec 2025)", "MetricFlow, the engine behind the dbt Semantic Layer, moved to the Apache 2.0 licence", "metric definitions and their SQL generation become portable; aligned with Open Semantic Interchange", "R492"),
    ("10 Apr 2026", "Dataplex Universal Catalog renamed Knowledge Catalog", "API, client library, CLI and IAM names unchanged; positioned as context for agents (blog of 23 Apr 2026)", "R494, R493"),
    ("20 May 2026", "Unity Catalog and Unity Gateway for agents", "agents act with the invoking user's permissions; usage tables carry token counts and can be tagged by cost centre", "R464"),
    ("16 Jun 2026", "Unity Catalog metrics and ABAC extended at Data + AI Summit", "metrics as governed objects, open source and OSI-ready; ABAC grant policies (beta for models)", "R495"),
    ("10 Jul 2026", "Open Semantic Interchange renamed Apache Ossie (incubating)", "the specification moves to an Apache Incubator home; the spec and mission unchanged", "R374"),
]

BUYER_QUESTIONS = [
    "What leaves our estate in each deployment mode, and what do we lose if we choose the mode in which nothing leaves?",
    "Will you run on a copy of our schemas, with issues we seed and do not disclose, for four weeks?",
    "Who holds the switch, and how do we stop the product without your help?",
    "What does the exit give us, in what format, and does it include the history of checks and alerts?",
    "What is the unit of price, and what makes it grow: tables, rows, users, credits or calls?",
    "What is your release calendar, and how much notice do we get before a feature or a model is withdrawn?",
    "If your company is bought or merged, what in our contract survives the change of control?",
    "Which open formats does it read and write: lineage events, semantic definitions, the tool protocol our gateway speaks?",
]


# ---------------------------------------------------------------- gate 37, Copperfield, the Scoreboard
def gate37() -> dict:
    b = bakeoff()
    return {"gate": 37, "date": GATE37.isoformat(), "weekday": GATE37.strftime("%a"), "kind": "Design gate for a bought component",
            "chair": "Carl Henriksen", "accountable": "Elena Vasquez", "owner": "Ravi Sundaram", "choice": b["choice"],
            "result": "pass with one condition",
            "condition": "first quarterly review of Q's false alerts against the 10-a-week ceiling by Tue 13 Jul 2032; owner Ravi Sundaram",
            "conditions_already_met": ["rows stay in Halden's account (in-VPC)", "Halden holds the switch at the gateway", "exit clause: configuration and alert history in an open format"],
            "value_checks_stay_halden": "the tolerance checks of HAL-DQS-001 stay Halden's code; Q monitors tables and rows"}


def copperfield() -> dict:
    lines = [("Marta's time on the three products", "0.12 of an analyst at $420 a day", round(0.12 * WORKING_DAYS * 420, 2)),
             ("Dana Whitfield's monthly sign-off", "12 hours at $90", 12 * 90),
             ("The ERP vendor's reporting add-on", "subscription", 9600),
             ("Spreadsheet checks and the bank portal", "no extra cost", 0),
             ("Model calls", "none; Copperfield does not use one for this", 0),
             ("The consultant's forecast add-in (Chapter 49)", "licence now in Copperfield's name", 3800)]
    total = sum(x[2] for x in lines)
    products_ = ["covenant inventory figure (CD-02)", "bill-and-hold register", "monthly margin by product line"]
    trace = 2 * 420 * 2                         # a covenant certificate re-done after use: Marta and Dana, two days each
    pre = 40 / 60 * 420 / 8 * 12               # the pre-use check: 40 minutes a month at Marta's rate
    return {"site": "Copperfield Dairy", "lines": [{"what": a, "basis": b, "a_year": c} for a, b, c in lines], "total": round(total, 2),
            "products": products_, "per_product": round(total / len(products_), 2), "ratio_to_halden": round(ledger_totals()["base"] / total, 1),
            "pre_use_check_a_year": round(pre, 2), "certificate_redone_after_use": trace, "ratio_after_to_before_once": round(trace / (40 / 60 * 420 / 8), 1),
            "worth_it": "the covenant figure is kept as an obligation; the margin report passes on Dana's measured hours"}


def scoreboard() -> dict:
    t = ledger_totals()
    a = allocate()
    w = worth_it()
    return {"falls_recorded": 6, "gate_register_entries": 37, "run_cost_a_year_base": t["base"], "run_cost_low_high": [t["low"], t["high"]],
            "model_calls_share_pct": t["model_calls_share_pct"], "governed_products_before": 38, "governed_products_after": 38 - w["demote"],
            "median_cost_per_product": a["median"], "unallocated_shared": a["unallocated_shared"],
            "caps": "one account cap replaced by four workflow caps and the tokens rule", "monitor": "Q, in Halden's cloud account, from Mon 3 May 2032"}


def timeline() -> list:
    rows = [(GATE36, "Gate 36; Steven Kaminski asks what it costs to run, against Latticework, and who will say it was worth it"),
            (SKILL_CHANGE, "The quality agents' skill starts sending the full lineage context (30,000 tokens a call)"),
            (ROLLBACK, "The account cap is reached at 14:10; copilot narratives stop; the skill is rolled back at 15:40"),
            (INVOICE, "First model-provider invoice in Halden's name"), (WORK_STARTS, "Kofi Mensah and Mei Tanaka start the ledger"),
            (STANDARD_SIGNED, "HAL-COST-001 signed"), (LEDGER_V1, "Ledger, first cut: 12 lines"), (BAKEOFF_START, "Bake-off starts on the copy: 212 tables, 60 seeded issues"),
            (BAKEOFF_END, "Bake-off ends"), (RESULTS, "Results read out; P fails B2, B fails the table floor, R fails the row floor"),
            (GATE37, "Gate 37: Q chosen, pass with one condition"), (COMMITTEE, "Audit committee: the one-page sheet and the worth-it test"),
            (dt.date(2032, 5, 3), "Q runs in Halden's cloud account"), (FIRST_FA_REVIEW, "Gate 37's condition: first review of Q's false alerts")]
    return [{"date": d.isoformat(), "weekday": d.strftime("%a"), "event": e} for d, e in sorted(rows)]


# ---------------------------------------------------------------- the checks
def headline_check(lines: list) -> dict:
    bad = [l["id"] for l in lines if l["grade"] not in (1, 2)]
    return {"passes": not bad, "rejected": bad, "rule": "the headline adds grades 1 and 2 only; analogues and assertions are shown beside it, never in it"}


def cap_check(caps: dict) -> dict:
    missing = [w for w in WORKFLOWS if w not in caps]
    fail_open = [w for w, v in caps.items() if v.get("at_the_cap") == "continue"]
    return {"passes": not missing and not fail_open, "workflows_without_a_cap": missing, "fail_open": fail_open,
            "rule": "a cap per workflow, set from a forecast, with a stated behaviour at the cap; no workflow fails open"}


def workflow_caps() -> dict:
    return {r["workflow"]: {"soft_alert": r["monthly_soft_alert"], "hard_cap": r["monthly_hard_cap"], "at_the_cap": r["at_the_cap"]} for r in model_forecast()["rows"]}


# ---------------------------------------------------------------- injections
def inject_analogue_in_headline() -> dict:
    lines = [{"id": "V1", "grade": 1, "what": "measured value lines in the register"}, {"id": "V2", "grade": 2, "what": "modelled value lines"},
             {"id": "V3", "grade": 3, "what": "a vendor-commissioned composite study's 385 percent return (R079)"},
             {"id": "V4", "grade": 4, "what": "the monitor vendor's 'cut incidents by 80 percent'"}]
    return {"offered": lines, "check": headline_check(lines),
            "what_the_sheet_shows": "V3 and V4 beside the total, labelled with their source; the headline is V1 plus V2"}


def inject_bakeoff_on_vendor_data() -> dict:
    b = bakeoff(on_vendor_data=True)
    demo = {"table": 15, "row": 15, "value": 20, "multi": 10}
    return {"valid": b["valid"], "passers": b["passers"], "choice": b["choice"], "p_on_its_demo_data": demo, "p_on_its_demo_data_total": sum(demo.values()),
            "p_on_halden_copy": CANDIDATES["P"]["found"], "rule": "B1: a result on the vendor's data is a demonstration, not a bake-off; no candidate can pass"}


def inject_account_cap_only() -> dict:
    caps = {"account": {"hard_cap": ACCOUNT_CAP, "at_the_cap": "stop everything"}}
    r = replay_account_cap()
    return {"caps": caps, "check": cap_check(caps), "replay": {k: r[k] for k in ("cap_reached", "cap_reached_at", "stopped_at_the_cap", "january_invoice", "over_the_cap")},
            "with_workflow_caps": {k: v for k, v in replay_workflow_caps().items() if k != "caps"},
            "fail_open_variant": cap_check({w: {"at_the_cap": "continue"} for w in WORKFLOWS})}


def injections() -> dict:
    return {"analogue-in-headline": inject_analogue_in_headline(), "bakeoff-on-vendor-data": inject_bakeoff_on_vendor_data(),
            "account-cap-only": inject_account_cap_only()}


# ---------------------------------------------------------------- the run

# ---------------------------------------------------------------- narrative figures used in the chapter's prose
NARRATIVE = {
    "first_draft_ledger_lines": 16,            # less three that would carry on, less the one-off hand-over line: 12 (ledger v1)
    "first_draft_removed": {"would carry on": 3, "one-off hand-over cost": 1},
    "account_cap_set": dt.date(2031, 12, 19),  # Fri, the day the account moved into Halden's name
    "account_cap_margin": 0.25,                # $7,100 a month plus a quarter = $8,875
    "copilot_outage_minutes": 90,              # 14:10 to 15:40 on Thu 29 Jan 2032
    "bad_days": (dt.date(2032, 1, 20), dt.date(2032, 1, 29)),   # removed from the forecast's history: ten days
    "forecast_written_week_of": dt.date(2032, 3, 8),           # Mon
    "skill_back_in_april_tokens_in": 11000,
    "bakeoff_tuning_working_days": 5,
    "change_of_control_notice_days": 90,
    "demotions_decided_week_of": dt.date(2032, 4, 19),         # Mon
}


def narrative() -> dict:
    n = dict(NARRATIVE)
    lo, hi = n["bad_days"]
    out = {k: (v.isoformat() if isinstance(v, dt.date) else v) for k, v in n.items() if k != "bad_days"}
    out["bad_days"] = [lo.isoformat(), hi.isoformat(), (hi - lo).days + 1]
    out["ledger_v1_lines"] = n["first_draft_ledger_lines"] - sum(n["first_draft_removed"].values())
    out["account_cap_check"] = round(LW_MONTHLY_MODEL * (1 + n["account_cap_margin"]), 2)
    return out

def run_chapter() -> dict:
    return {"seed": SEED, "standard": STANDARD, "ledger": ledger(), "totals_v1": ledger_totals(1), "totals": ledger_totals(),
            "forecast": model_forecast(), "per_outcome": cost_per_outcome(), "january_account_cap": {k: v for k, v in replay_account_cap().items() if k != "days"},
            "tokens_rule": tokens_rule(), "january_workflow_caps": replay_workflow_caps(), "allocation": {k: v for k, v in allocate().items() if k != "per_product"},
            "allocation_even": {k: v for k, v in allocate("even").items() if k != "per_product"},
            "worth_it": {k: v for k, v in worth_it().items() if k != "rows"},
            "worth_it_even": {k: v for k, v in worth_it("even").items() if k != "rows"}, "prevention": prevention_vs_detection(),
            "latticework": latticework_compare(), "bakeoff": bakeoff(), "gate37": gate37(), "copperfield": copperfield(),
            "scoreboard": scoreboard(), "timeline": timeline(), "narrative": narrative()}


def report_markdown() -> str:
    t, a, w = ledger_totals(), allocate(), worth_it()
    L = [f"# The cost of running it, {STANDARD} (halden-kit ch50, Worked scenario)", "", f"Seed {SEED}. No language model is called.", "",
         f"- Run cost, {YEAR[0].isoformat()} to {YEAR[1].isoformat()}: base ${t['base']:,.2f} (low ${t['low']:,.2f}, high ${t['high']:,.2f}); model calls {t['model_calls_share_pct']} percent.",
         f"- Governed products: {a['products']}; median direct cost ${a['median']:,.2f}; shared and not allocated ${a['unallocated_shared']:,.2f}.",
         f"- Worth-it test: keep {w['keep']}, keep for an obligation {w['keep_obligation']}, demote {w['demote']} ({', '.join(w['demoted'])}).", "",
         "| Product | Name | Owner | Direct cost | Value (base) | Grade | Obligation | Decision |", "|---|---|---|---|---|---|---|---|"]
    for r in w["rows"]:
        L.append(f"| {r['id']} | {r['name']} | {r['owner']} | ${r['cost']:,.2f} | ${r['value_base']:,} | {r['value_grade']} | {r['obligation']} | {r['decision']} |")
    return "\n".join(L) + "\n"


def log_csv() -> str:
    L = ["product,name,owner,direct_cost,value_base,value_grade,obligation,decision"]
    for r in worth_it()["rows"]:
        L.append(f'{r["id"]},"{r["name"]}",{r["owner"]},{r["cost"]:.2f},{r["value_base"]},{r["value_grade"]},"{r["obligation"]}",{r["decision"]}')
    return "\n".join(L) + "\n"

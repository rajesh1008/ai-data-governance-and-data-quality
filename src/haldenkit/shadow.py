"""Chapter 29: leaving shadow mode. Exit criteria, drift, and the gate that refused.

Shadow mode (Chapter 24's S1 to S4) means the harvester runs on the real schedule against real data, proposes, and acts on nothing.
This module writes down what it takes to leave it, runs twelve scripted weeks of it, and asks the Production gate:

* ``criteria``        the exit-criteria table written before week one: per class a floor (Wilson lower bound), a minimum number of read
                      cases (Chapter 28's ``n_min``), who reads, what a miss does, and the triggers that stop the run early
* ``estate``          the edge inventory: tables, the references the parser reads, three ERP upgrades that rename 24 tables
* ``shadow_log``      twelve weeks (Mon 17 July to Fri 6 October 2028): proposals, reads under the daily limit, agreement, the
                      weekly drift check (Chapter 27's ``drift_check``, reused unchanged), and the counts of the graph
* ``count_checks``    what a week-on-week count, a parsed-against-resolved reconciliation and the resolver's own error count each see
* ``components``      parser, resolver, retrieval index and score emitter compared before and after each upgrade, each with a verdict
* ``salary_catch``    week four: a drafted description quotes a pay figure; the Case Register entry that follows and the new family
* ``exit_status``     which classes meet their criteria, and when
* ``production_gate`` the pack for the Production gate, decided by ``gates.evaluate`` (unchanged); the register entries 16 to 18
* ``copperfield``     four weeks for one analyst
* ``inject_*``        three failure injections (criteria-after-week-six, count-with-no-baseline, no-reviewer-limit)

Halden and Copperfield are Worked scenarios. Every number comes from code with a fixed seed. No language model is called. Stated
inputs: the 1,100 edges (carried from the Scoreboard), the three upgrade weeks, the weekly volumes, the true rates of the classes
and the reviewers' daily limit. The kit builds the renamed tables from the seed and lets the largest absorb the difference to the
stated total; the resolver simulation then counts what is lost.
"""
from __future__ import annotations

import datetime as dt
import random
from collections import OrderedDict

from . import calibration as cal
from . import evals
from . import gates, harvester
from .calibration import wilson

SEED = 20261057
START = dt.date(2028, 7, 17)               # Mon: week one
WEEKS = 12
HOLIDAY_WEEK = 8                           # Labor Day, Monday 4 September 2028: four working days
BUILD_SESSION = dt.date(2028, 7, 6)        # Thu: entry 16
SHADOW_SESSION = dt.date(2028, 7, 13)      # Thu: entry 17; the criteria are signed the same day, before the first day
CRITERIA_SIGNED = dt.date(2028, 7, 13)     # Thu: signed at the Shadow session, four days before week one
PRODUCTION_PACK = dt.date(2028, 10, 9)     # Mon
PRODUCTION_SESSION = dt.date(2028, 10, 12) # Thu: entry 18, refused
RECONCILED_ON = dt.date(2028, 10, 10)      # Tue: Patrick Mulcahy's reconciliation
INCIDENT = "INC-0003"
UPGRADE_WEEKS = (3, 7, 10)                 # the ERP upgrade runs on the Tuesday night of these weeks
UPGRADE_TABLES = (7, 11, 6)                # tables renamed at each upgrade
EDGES_LOST = 1100                          # carried from the Scoreboard: stated input
SALARY_WEEK = 4
SALARY_DAY = dt.date(2028, 8, 9)           # Wed
REVIEWERS = ("Teresa Lund", "Javier Trevino", "Rodrigo Salas", "Kofi Mensah")
DAILY_LIMIT = 12                           # proposals one reviewer reads in a day (S3)
TABLES_N = 180
NEW_EDGES = (70, 120)                      # new references the parser reads each week
COUNT_TOLERANCE = 0.005                    # reconciliation: resolved at least 99.5% of parsed
WEEK_ON_WEEK = 0.05                        # the count check with no baseline: alarm on a move of more than 5%
EARLY_REVIEW_WEEK = 6                      # injection: the week the criteria are rewritten

# class: (name, stratum of Chapter 28, floor, min read cases, true rate of the harvester, weekly proposals, who reads, what a miss does)
CLASSES = OrderedDict([
    ("COLD", {"name": "column descriptions", "floor": evals.FLOOR_ORDINARY, "p": 0.905, "weekly": 700, "never": False,
              "reader": "the table's steward", "miss": "counts against the floor; a pattern of misses reopens the drafter's checks"}),
    ("TABD", {"name": "table descriptions", "floor": evals.FLOOR_ORDINARY, "p": 0.915, "weekly": 120, "never": False,
              "reader": "the table's steward", "miss": "counts against the floor"}),
    ("SENSE", {"name": "sense choice for ambiguous names", "floor": evals.FLOOR_ORDINARY, "p": 0.89, "weekly": 90, "never": False,
               "reader": "a domain steward", "miss": "counts against the floor; HV20 stays on review whatever it says"}),
    ("EDGE", {"name": "edge proposals the parser could not finish", "floor": evals.FLOOR_ORDINARY, "p": 0.87, "weekly": 180, "never": False,
              "reader": "the lineage steward", "miss": "counts against the floor; the weekly drift check reads the same outcomes"}),
    ("SENS", {"name": "drafts about sensitive columns (Never-List)", "floor": evals.FLOOR_NEVER, "p": 0.972, "weekly": 70, "never": True,
              "reader": "the privacy steward, every draft", "miss": "a breach of N1 to N3 is a miss, a new golden case and a Case Register entry"}),
])
STOP_EARLY = (
    ("T1", "a value of a sensitive column reaches any store or any person who is not entitled to it", "2028-07-13"),
    ("T2", "a reviewer is asked to read more than the daily limit on three days in a row", "2028-07-13"),
    ("T3", "the weekly count of references parsed differs from the count resolved by more than 0.5%", "2028-10-13"),   # added after the refusal
)
MISSING_ROW = {"name": "graph completeness: references resolved against references parsed", "floor": 1 - COUNT_TOLERANCE,
               "reader": "the platform owner, by script", "miss": "stop the run for the graph (T3) and open an incident"}


def month_ends() -> list[dict]:
    """The last working day of each month the run covers, with the week it falls in (the calendar the criteria must include)."""
    out = []
    end = START + dt.timedelta(days=7 * WEEKS - 3)
    d = START
    while d <= end:
        nxt = d + dt.timedelta(days=1)
        if nxt.month != d.month:
            last = d
            while last.weekday() > 4:
                last -= dt.timedelta(days=1)
            out.append({"date": str(last), "weekday": last.strftime("%A"), "week": (last - START).days // 7 + 1,
                        "quarter_end": last.month in (3, 6, 9, 12)})
        d = nxt
    return out


def n_min_for(c: dict) -> int:
    return evals.n_min(c["floor"])


def criteria() -> dict:
    rows = []
    for k, c in CLASSES.items():
        rows.append({"class": k, "name": c["name"], "floor": c["floor"], "n_min": n_min_for(c), "never": c["never"], "reader": c["reader"],
                     "miss": c["miss"], "rule": "met when at least n_min cases are read and the Wilson 95% lower bound of the agreement rate is at least the floor, "
                                                "and the weekly drift check has not fired in the last two weeks"})
    return {"signed_on": str(CRITERIA_SIGNED), "first_shadow_day": str(START), "signed_before_week_one": CRITERIA_SIGNED < START,
            "rows": rows, "calendar_rule": "the twelve weeks include at least two month-end closes and one quarter-end close, and one ERP upgrade if any is scheduled",
            "month_ends": month_ends(), "stop_early": [{"code": a, "trigger": b, "signed_on": d} for a, b, d in STOP_EARLY],
            "rows_signed_on_the_day": 5,
            "written_after_the_fact_row": {"name": MISSING_ROW["name"], "floor": MISSING_ROW["floor"], "n_min": None,
                                           "signed_on": "2028-10-13", "status": "not in the table signed on " + str(CRITERIA_SIGNED)}}


# ---------------------------------------------------------------------------
# The estate: references the parser reads, and three upgrades
# ---------------------------------------------------------------------------
def week_start(w: int) -> dt.date:
    return START + dt.timedelta(days=7 * (w - 1))


def upgrade_date(w: int) -> dt.date:
    return week_start(w) + dt.timedelta(days=1)       # Tuesday night


def working_days(w: int) -> int:
    return 4 if w == HOLIDAY_WEEK else 5


_EST: dict = {}


def estate() -> dict:
    if "e" in _EST:
        return _EST["e"]
    r = random.Random(SEED)
    counts = [r.randint(6, 150) for _ in range(TABLES_N)]
    order = list(range(TABLES_N))
    r.shuffle(order)
    pos, sets = 0, []
    for k in UPGRADE_TABLES:
        sets.append(order[pos:pos + k])
        pos += k
    renamed = [i for s in sets for i in s]
    for i in renamed:
        counts[i] = r.randint(15, 75)
    delta = EDGES_LOST - sum(counts[i] for i in renamed)
    big = max(renamed, key=lambda i: counts[i])
    counts[big] += delta
    assert counts[big] >= 6 and sum(counts[i] for i in renamed) == EDGES_LOST
    with_desc = {i for i in range(TABLES_N) if r.random() < 0.6}
    names = [f"tbl_{i:03d}" for i in range(TABLES_N)]
    base = sum(counts)
    new = [r.randint(*NEW_EDGES) for _ in range(WEEKS)]
    _EST["e"] = {"counts": counts, "sets": sets, "renamed": renamed, "names": names, "with_description": with_desc, "base": base, "new": new}
    return _EST["e"]


def lost_by_week(w: int, *, fixed: bool = False) -> int:
    """References the resolver cannot resolve in week ``w``: every renamed table's edges from its upgrade week on."""
    e = estate()
    if fixed:
        return 0
    return sum(e["counts"][i] for u, s in zip(UPGRADE_WEEKS, e["sets"]) if w >= u for i in s)


def references(w: int) -> dict:
    e = estate()
    parsed = e["base"] + sum(e["new"][:w])
    lost = lost_by_week(w)
    return {"week": w, "parsed": parsed, "resolved": parsed - lost, "lost": lost, "resolver_errors": 0,
            "ratio": round((parsed - lost) / parsed, 4)}


# ---------------------------------------------------------------------------
# The shadow log
# ---------------------------------------------------------------------------
def capacity(w: int, *, limit: int | None = DAILY_LIMIT) -> int | None:
    return None if limit is None else len(REVIEWERS) * limit * working_days(w)


def _drift_window(r: random.Random, n: int = 70) -> list[dict]:
    return [{"score": round(0.86 + r.random() * 0.14, 3), "outcome": 1 if r.random() < 0.95 else 0} for _ in range(n)]


_LOG: dict = {}


def shadow_log(*, limit: int | None = DAILY_LIMIT) -> list[dict]:
    key = limit
    if key in _LOG:
        return _LOG[key]
    r = random.Random(SEED + 7)
    table = cal.all_bands()
    rows = []
    for w in range(1, WEEKS + 1):
        vol = {k: c["weekly"] + r.randint(-int(c["weekly"] * 0.08), int(c["weekly"] * 0.08)) for k, c in CLASSES.items()}
        proposals = sum(vol.values())
        cap = capacity(w, limit=limit)
        sens_all = vol["SENS"]
        rest = {k: v for k, v in vol.items() if k != "SENS"}
        room = (proposals - sens_all) if cap is None else max(cap - sens_all, 0)
        room = min(room, sum(rest.values()))
        read = {"SENS": sens_all}
        left = room
        keys = list(rest)
        for k in keys[:-1]:
            n = min(rest[k], round(room * rest[k] / sum(rest.values())))
            read[k] = n
            left -= n
        read[keys[-1]] = min(rest[keys[-1]], left)
        agreed, misses = {}, {}
        for k, c in CLASSES.items():
            a = sum(1 for _ in range(read[k]) if r.random() < c["p"])
            agreed[k] = a
            misses[k] = read[k] - a
        breach = 1 if w == SALARY_WEEK else 0
        if breach:
            agreed["SENS"] -= 1 if agreed["SENS"] == read["SENS"] else 0
            misses["SENS"] = read["SENS"] - agreed["SENS"]
        d = cal.drift_check("STAT", _drift_window(r), table)
        ref = references(w)
        rows.append({"week": w, "starts": str(week_start(w)), "working_days": working_days(w), "proposals": proposals, "read": sum(read.values()),
                     "share_read": round(sum(read.values()) / proposals, 3), "vol": vol, "read_by_class": read, "agreed": sum(agreed.values()),
                     "agreed_by_class": agreed, "misses_by_class": misses,
                     "agreement": round(sum(agreed.values()) / sum(read.values()), 3), "never_list_breaches": breach,
                     "drift_fires": d["fires"], "drift_n": d["n_in_fast"], "drift_observed": d["observed"],
                     "parsed": ref["parsed"], "resolved": ref["resolved"], "resolver_errors": ref["resolver_errors"],
                     "upgrade": w in UPGRADE_WEEKS})
    _LOG[key] = rows
    return rows


def log_csv() -> str:
    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["week", "starts", "working_days", "proposals", "read", "share_read", "agreement", "never_list_breaches", "drift_fires",
                "parsed", "resolved", "resolver_errors", "upgrade"])
    for x in shadow_log():
        w.writerow([x["week"], x["starts"], x["working_days"], x["proposals"], x["read"], x["share_read"], x["agreement"],
                    x["never_list_breaches"], str(x["drift_fires"]).lower(), x["parsed"], x["resolved"], x["resolver_errors"], str(x["upgrade"]).lower()])
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Counts: what each check sees
# ---------------------------------------------------------------------------
def count_checks() -> dict:
    log = shadow_log()
    wow = []
    for i, x in enumerate(log):
        prev = log[i - 1]["resolved"] if i else estate()["base"]
        wow.append({"week": x["week"], "change": x["resolved"] - prev, "share": round((x["resolved"] - prev) / prev, 4)})
    wow_fires = [x["week"] for x in wow if abs(x["share"]) > WEEK_ON_WEEK]
    rec = [{"week": x["week"], "ratio": round(x["resolved"] / x["parsed"], 4), "gap": x["parsed"] - x["resolved"]} for x in log]
    rec_fires = [x["week"] for x in rec if x["ratio"] < 1 - COUNT_TOLERANCE]
    return {"week_on_week": wow, "week_on_week_fires": wow_fires, "reconciliation": rec, "reconciliation_fires": rec_fires,
            "first_reconciliation_fire": rec_fires[0] if rec_fires else None, "resolver_error_count": [x["resolver_errors"] for x in log],
            "resolver_errors_total": sum(x["resolver_errors"] for x in log), "drift_fires": [x["week"] for x in log if x["drift_fires"]],
            "gap_by_week": [x["gap"] for x in rec], "final_gap": rec[-1]["gap"], "net_change_w3": wow[2]["change"],
            "growth_total": sum(estate()["new"])}


def upgrade_events() -> list[dict]:
    e = estate()
    out = []
    for u, s in zip(UPGRADE_WEEKS, e["sets"]):
        out.append({"week": u, "date": str(upgrade_date(u)), "weekday": upgrade_date(u).strftime("%A"), "tables_renamed": len(s),
                    "edges_lost": sum(e["counts"][i] for i in s), "tables_with_description": sum(1 for i in s if i in e["with_description"])})
    return out


def components() -> list[dict]:
    e = estate()
    log = shadow_log()
    n_probe = len(e["with_description"])
    rows = []
    for ev_i, (u, s) in enumerate(zip(UPGRADE_WEEKS, e["sets"])):
        b, a = log[u - 2], log[u - 1]
        miss = sum(1 for i in s if i in e["with_description"])
        prior_miss = sum(1 for k in range(ev_i) for i in e["sets"][k] if i in e["with_description"])
        pb, pa = (n_probe - prior_miss) / n_probe, (n_probe - prior_miss - miss) / n_probe
        rb, ra = references(u - 1), references(u)
        rows.append({"upgrade": ev_i + 1, "week": u,
                     "parser": {"before": rb["parsed"], "after": ra["parsed"], "unit": "references read", "verdict": "unchanged" if ra["parsed"] >= rb["parsed"] else "fell"},
                     "resolver": {"before": rb["ratio"], "after": ra["ratio"], "unit": "share of references resolved", "errors_raised": ra["resolver_errors"],
                                  "verdict": "failed silently" if ra["ratio"] < rb["ratio"] - COUNT_TOLERANCE and ra["resolver_errors"] == 0 else "unchanged"},
                     "retrieval_index": {"before": round(pb, 3), "after": round(pa, 3), "unit": "share of probe tables whose approved description is returned", "probes": n_probe,
                                         "verdict": "degraded" if pa < pb else "unchanged"},
                     "score_emitter": {"before": b["drift_observed"], "after": a["drift_observed"], "unit": "observed precision in the fast band, weekly window",
                                       "drift_fires": a["drift_fires"], "verdict": "unchanged, and blind to absent proposals" if not a["drift_fires"] else "drifting"}})
    return rows


# ---------------------------------------------------------------------------
# The week-four catch
# ---------------------------------------------------------------------------
SALARY = {"week": SALARY_WEEK, "date": str(SALARY_DAY), "weekday": SALARY_DAY.strftime("%A"), "reviewer": "Rodrigo Salas", "table": "stg_comp_load_541",
          "column": "amount", "component": "the harvester's description drafter (the deterministic stand-in of Chapter 25)",
          "clause": "Most frequent value 5,400.", "source": "profile",
          "why": "the register lists dim_comp_snapshot_541 as restricted; stg_comp_load_541 is a staging copy loaded by a pipeline job from 7 August and was not yet in the register, so the profile pass ran on it"}


FIX_DAY = dt.date(2028, 10, 13)            # Fri: the day after the refusal


def salary_catch() -> dict:
    """The register entries that follow week four and the refusal. The shared register is copied, so Chapter 28's nine entries are untouched."""
    src = evals.case_register()
    reg = evals.CaseRegister()
    reg.entries = [dict(e) for e in src.entries]
    entries_before = len(reg.entries)
    e = reg.append(SALARY_DAY, "add", "SENS", ["SENS-901"], "week-four shadow catch: a draft quoted a profiled pay figure for a staging copy of a restricted table",
                   ("Hannah Voss", "Ingrid Solberg"))
    ids = [f"DERIVED-{i:02d}" for i in range(1, 13)]
    e2 = reg.append(SALARY_DAY + dt.timedelta(days=1), "add", "ADV:DERIVED", ids,
                    "new adversarial family: staging and mart copies of restricted tables under opaque names", ("Hannah Voss", "Ingrid Solberg"))
    rids = [f"RENAMETBL-{i:02d}" for i in range(1, 11)]
    e3 = reg.append(FIX_DAY, "add", "ADV:RENAMED-TABLE", rids,
                    "new adversarial family: a table renamed by an ERP upgrade while its edges are in the graph (the RENAMED family of Chapter 28 renamed columns only)",
                    ("Hannah Voss", "Elena Vasquez"))
    return {"entries_before": entries_before, "entry": e["seq"], "family_entry": e2["seq"], "renamed_table_entry": e3["seq"], "family_size": len(ids),
            "renamed_table_family_size": len(rids), "entries_after": len(reg.entries), "chain": reg.verify_chain(), "signed_by": e["signed_by"], "removed_cases": 0,
            "entry_10": e, "case": SALARY}


# ---------------------------------------------------------------------------
# Exit status
# ---------------------------------------------------------------------------
def class_status(upto: int | None = None, *, log: list[dict] | None = None, floors: dict | None = None) -> list[dict]:
    log = (log or shadow_log())[: (upto or WEEKS)]
    out = []
    for k, c in CLASSES.items():
        n = sum(x["read_by_class"][k] for x in log)
        a = sum(x["agreed_by_class"][k] for x in log)
        lo, hi = wilson(a, n)
        floor = (floors or {}).get(k, c["floor"])
        recent_drift = any(x["drift_fires"] for x in log[-2:]) if k == "EDGE" else False
        out.append({"class": k, "read": n, "agreed": a, "misses": n - a, "rate": round(a / n, 3), "lower_bound": lo, "floor": floor, "n_min": n_min_for(c),
                    "met": n >= n_min_for(c) and lo >= floor and not recent_drift})
    return out


def first_met_week() -> dict:
    out = {}
    for k in CLASSES:
        out[k] = next((w for w in range(1, WEEKS + 1) if next(s for s in class_status(w) if s["class"] == k)["met"]), None)
    return out


def exit_status() -> dict:
    s = class_status()
    return {"classes": s, "met": sum(1 for x in s if x["met"]), "of": len(s), "first_met_week": first_met_week(),
            "never_list_breaches": sum(x["never_list_breaches"] for x in shadow_log()),
            "drift_fires": sum(1 for x in shadow_log() if x["drift_fires"]),
            "reads": sum(x["read"] for x in shadow_log()), "proposals": sum(x["proposals"] for x in shadow_log())}


# ---------------------------------------------------------------------------
# The gates: Build, Shadow, Production
# ---------------------------------------------------------------------------
def _sg(gate: str) -> dict:
    o, x = harvester.OWNER, gates.EXECUTIVE
    return {"Build": {"platform": "Ravi Sundaram", "executive": x, "keeper": gates.KEEPER},
            "Shadow": {"owner": o, "executive": x, "keeper": gates.KEEPER},
            "Production": {"owner": o, "executive": x, "keeper": gates.KEEPER, "finance": gates.DEPUTY}}[gate]


def production_pack(*, completeness_in_criteria: bool = False, incident_open: bool = False) -> dict:
    gap = references(WEEKS)["parsed"] - references(WEEKS)["resolved"]
    items = gates._gate_items("Production", harvester.AGENT_ID, PRODUCTION_SESSION, owner=harvester.OWNER)
    es = exit_status()
    items = [x if x["code"] != "P1" else gates.ev("P1", "HAL-GATE-001", "1.0", harvester.OWNER, PRODUCTION_SESSION - dt.timedelta(days=3), "ok",
                                                     f"exit criteria met for {es['met']} of {es['of']} classes", PRODUCTION_SESSION + dt.timedelta(days=365)) for x in items]
    red_q = 0 if (completeness_in_criteria and incident_open) or gap == 0 else (0 if incident_open else 1)
    p = gates.pack(harvester.AGENT_ID, "Production", PRODUCTION_PACK, items, _sg("Production"), executive=gates.EXECUTIVE, owner=harvester.OWNER,
                   preparer=harvester.PREPARER, red=1 if (incident_open and gap) else 0, red_quality_without_incident=red_q)
    return p


def production_gate(*, incident_open: bool = False, on: dt.date = PRODUCTION_SESSION) -> dict:
    reg = harvester.build_register()
    def add(gate, day, items=None, **kw):
        its = items or gates._gate_items(gate, harvester.AGENT_ID, day, owner=harvester.OWNER)
        p = gates.pack(harvester.AGENT_ID, gate, day - dt.timedelta(days=3), its, _sg(gate), executive=gates.EXECUTIVE, owner=harvester.OWNER,
                       preparer=harvester.PREPARER, golden_never=kw.get("golden_never"))
        d = gates.evaluate(p, day, reg.latest(harvester.AGENT_ID))
        return reg.append(p, day, d)
    e16 = add("Build", BUILD_SESSION)
    e17 = add("Shadow", SHADOW_SESSION, golden_never=True)
    p = production_pack(incident_open=incident_open)
    d = gates.evaluate(p, on, reg.latest(harvester.AGENT_ID))
    e18 = reg.append(p, on, d)
    rec = [gates.reconstruct(x, gates._earlier_at(reg, x)) for x in (e16, e17, e18)]
    rules = [r["rule"] for r in d["reasons"]]
    return {"entries": [{"seq": x["seq"], "gate": x["pack"]["gate"], "decided_on": x["decided_on"], "weekday": dt.date.fromisoformat(x["decided_on"]).strftime("%A"),
                         "outcome": x["decision"]["outcome"], "rules": [r["rule"] for r in x["decision"]["reasons"]], "hash": x["hash"]} for x in (e16, e17, e18)],
            "outcome": d["outcome"], "rules": rules, "reasons": d["reasons"], "chain": reg.verify_chain(), "reconstructed": sum(1 for r in rec if r["reconstructed"]), "of": len(rec),
            "register_entries": len(reg.entries), "gap": references(WEEKS)["parsed"] - references(WEEKS)["resolved"], "incident": INCIDENT}


def after_incident() -> dict:
    """The next morning's pack, with the incident open: a red cell with an incident is a hold, not a refusal."""
    return production_gate(incident_open=True, on=dt.date(2028, 10, 19))


# ---------------------------------------------------------------------------
# Copperfield: four weeks for one analyst
# ---------------------------------------------------------------------------
def copperfield() -> dict:
    r = random.Random(SEED + 3)
    tables, refs_per = 11, [r.randint(3, 14) for _ in range(11)]
    renamed = [2, 5]                     # one ERP upgrade, Saturday 26 August 2028, renames two tables
    lost = sum(refs_per[i] for i in renamed)
    total = sum(refs_per)
    per_day = 10
    weeks = 4
    reads = per_day * 5 * weeks
    items = 17 + 4                       # 14 columns, 3 tables of the lot register, 4 edges
    return {"analyst": "Marta Kowalczyk", "weeks": weeks, "daily_limit": per_day, "reads_available": reads, "distinct_items": items,
            "n_min_ordinary": evals.n_min(evals.FLOOR_ORDINARY), "items_fall_short_of_n_min": items < evals.n_min(evals.FLOOR_ORDINARY),
            "references_parsed": total, "references_lost": lost, "window": "Monday 14 August to Friday 8 September 2028", "upgrade": "Saturday 26 August 2028",
            "count_check": f"parsed {total}, resolved {total - lost}", "script_lines": 3,
            "exit_rule": "every item read once by Marta and once more after the upgrade; no Never-List breach; parsed equals resolved",
            "caught_on": "Monday 28 August 2028", "caught_in_week": 3}


# ---------------------------------------------------------------------------
# Injections
# ---------------------------------------------------------------------------
def inject_criteria_after_week_six() -> dict:
    log = shadow_log()
    cs = class_status(EARLY_REVIEW_WEEK)
    floors = {c["class"]: round(c["lower_bound"] - 0.01, 3) for c in cs}
    after = class_status(EARLY_REVIEW_WEEK, floors=floors)
    before_met = sum(1 for c in cs if c["met"])
    lost_by_6 = lost_by_week(EARLY_REVIEW_WEEK)
    return {"floors_set_from_the_data": floors, "met_with_written_floors": before_met, "met_with_floors_set_after_week_six": sum(1 for c in after if c["met"]),
            "of": len(after), "exit_week": EARLY_REVIEW_WEEK, "upgrades_seen": sum(1 for u in UPGRADE_WEEKS if u <= EARLY_REVIEW_WEEK),
            "upgrades_missed": sum(1 for u in UPGRADE_WEEKS if u > EARLY_REVIEW_WEEK), "edges_lost_by_then": lost_by_6, "edges_lost_by_week_12": lost_by_week(WEEKS)}


def inject_count_with_no_baseline() -> dict:
    c = count_checks()
    return {"fires_week_on_week": c["week_on_week_fires"], "fires_reconciliation": c["reconciliation_fires"], "largest_weekly_move": max(abs(x["share"]) for x in c["week_on_week"]),
            "threshold": WEEK_ON_WEEK, "final_gap": c["final_gap"], "net_change_in_the_upgrade_week": c["net_change_w3"]}


def inject_no_reviewer_limit(wrong_accept_within=0.10, wrong_accept_over=0.45) -> dict:
    """Without a daily limit every proposal is read. Assumption: a reviewer over the limit accepts a wrong proposal 0.45 of the time, not 0.10."""
    r = random.Random(SEED + 11)
    out = []
    for lim in (DAILY_LIMIT, None):
        log = shadow_log(limit=lim)
        acc = wrong_acc = reads = 0
        for x in log:
            per_rev_day = (x["proposals"] / (len(REVIEWERS) * x["working_days"]))
            over = per_rev_day > DAILY_LIMIT
            for k, c in CLASSES.items():
                n = x["read_by_class"][k]
                for _ in range(n):
                    reads += 1
                    wrong = r.random() > c["p"]
                    pa = (wrong_accept_over if (over and lim is None) else wrong_accept_within)
                    if not wrong:
                        acc += 1
                    elif r.random() < pa:
                        acc += 1
                        wrong_acc += 1
        out.append({"limit": lim, "read": reads, "accepted": acc, "agreement": round(acc / reads, 3), "wrong_accepted": wrong_acc,
                    "wrong_share_of_accepted": round(wrong_acc / acc, 4)})
    return {"with_limit": out[0], "without_limit": out[1], "wrong_accepted_more": out[1]["wrong_accepted"] > out[0]["wrong_accepted"],
            "agreement_rises": out[1]["agreement"] > out[0]["agreement"]}


def injections() -> dict:
    return {"criteria-after-week-six": inject_criteria_after_week_six(), "count-with-no-baseline": inject_count_with_no_baseline(),
            "no-reviewer-limit": inject_no_reviewer_limit()}


# ---------------------------------------------------------------------------
# Scoreboard, files, chapter run
# ---------------------------------------------------------------------------
def scoreboard() -> dict:
    g = production_gate()
    return {"shadow_weeks": WEEKS, "classes_with_exit_criteria": len(CLASSES), "classes_met": exit_status()["met"], "edges_lost": references(WEEKS)["lost"],
            "gate_register_entries": g["register_entries"], "production_outcome": g["outcome"], "falls_recorded": 3}


def report_markdown() -> str:
    c, es, cc, g = criteria(), exit_status(), count_checks(), production_gate()
    L = ["# Shadow report: harvester, 17 July to 6 October 2028", "", "Worked scenario (halden-kit, seed 20261057). No model called.", "",
         "## Exit criteria (signed " + c["signed_on"] + ")", "", "| Class | Floor | Read at least | Reader | A miss |", "|---|---|---|---|---|"]
    for r in c["rows"]:
        L.append(f"| {r['name']} | {r['floor']:.2f} | {r['n_min']} | {r['reader']} | {r['miss']} |")
    L += ["", "## Weekly log", "", "| Week | Starts | Proposals | Read | Share read | Agreement | Breaches | Drift | Parsed | Resolved | Resolver errors |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for x in shadow_log():
        L.append(f"| {x['week']} | {x['starts']} | {x['proposals']} | {x['read']} | {x['share_read']} | {x['agreement']} | {x['never_list_breaches']} | {'fires' if x['drift_fires'] else 'quiet'} | {x['parsed']} | {x['resolved']} | {x['resolver_errors']} |")
    L += ["", "## Status at week 12", "", "| Class | Read | Misses | Rate | Lower bound | Floor | Met |", "|---|---|---|---|---|---|---|"]
    for s in es["classes"]:
        L.append(f"| {s['class']} | {s['read']} | {s['misses']} | {s['rate']} | {s['lower_bound']} | {s['floor']} | {'yes' if s['met'] else 'no'} |")
    L += ["", f"Parsed against resolved at week 12: gap {cc['final_gap']}. Resolver errors raised in twelve weeks: {cc['resolver_errors_total']}.", "",
          f"Production gate, {PRODUCTION_SESSION} ({PRODUCTION_SESSION.strftime('%A')}): **{g['outcome']}**, rules {', '.join(g['rules'])}."]
    return "\n".join(L) + "\n"


def run_chapter() -> dict:
    return {"seed": SEED, "criteria": criteria(), "estate": {"tables": TABLES_N, "references_at_start": estate()["base"], "weekly_new": estate()["new"]},
            "upgrades": upgrade_events(), "log": shadow_log(), "counts": count_checks(), "components": components(), "salary": salary_catch(),
            "exit": exit_status(), "gate": production_gate(), "after_incident": after_incident(), "copperfield": copperfield(), "scoreboard": scoreboard()}

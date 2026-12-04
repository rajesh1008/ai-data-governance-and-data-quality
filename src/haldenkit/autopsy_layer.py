"""Chapter 35: autopsy of the override that slipped into the layer (haldenkit.autopsy_layer).

Chapter 31 classified a change to the semantic layer by comparing the six attributes of the approved record, and let a steward
approve a change that touched none of them. Chapter 34 sent every copilot question about on-time delivery through one record and one
compiler. This module reconstructs what happened when a plant's request reached that compiler by a path the classifier could not
see: a field in the catalogue's description form, synced into the layer's repository by a service credential, read by the live
compiler and not by the nightly build that feeds the board pack.

It builds a seeded order book (26 plants, January to July 2029) in SQLite, compiles on-time delivery from the approved record with
and without the override, replays the copilot's and the agents' requests while the override was live, and then runs the five
changes the autopsy adopted, each as a test:

1. owner routing        every path the compiler reads has an owner; a service credential never approves; an unowned path fails closed
2. semantic diff rule   a change is classified by what it does to a reference set of compiled requests, not by the field it edits
3. single-definition    every consumer path returns the same value for the same request
4. exception register   an exception has an owner, a scope, a label, a start and an expiry, and the compiler applies only what is in it
5. Scoreboard line      concept-slice-months served with more than one value, counted every week

Accuracy is checked against an oracle in plain Python over the generated rows, sharing no SQL with the compiler. No language model is
called. The shares (cancelled, held, customer-collect, short shipments), the delay distributions, the request volumes and the
mix of slices are stated inputs; everything else is computed.
"""
from __future__ import annotations

import datetime as dt
import functools
import hashlib
import json
import random
import sqlite3
from collections import Counter, OrderedDict, defaultdict
from dataclasses import replace

from . import nl2sql_eval as nq
from . import semantic_layer as sl

SEED = 20261063
CONCEPT = 1
MONTHS = ("2029-01", "2029-02", "2029-03", "2029-04", "2029-05", "2029-06", "2029-07")
REGION = nq.REGION
PLANTS = nq.PLANTS
SEGMENTS = nq.SEGMENTS

# the timeline of the autopsy (Worked scenario)
REVIEW = dt.date(2029, 7, 3)          # Tue: monthly operations review; Javier raises customer-collect lines with Marcus
EDIT = dt.date(2029, 7, 9)            # Mon: Javier edits the description and sets the plant time-basis field
APPROVED = dt.date(2029, 7, 10)       # Tue: Kofi approves the description change (description class)
SYNC = "2029-07-10T23:40"             # Tue night: the catalogue sync commits under the service credential
LIVE = dt.datetime(2029, 7, 11, 6, 0)          # Wed 06:00: the layer reloads; the live compiler reads the override
PACK = dt.date(2029, 8, 16)           # Thu: August board pack (July figures); two numbers on the table
OPENED = dt.datetime(2029, 8, 17, 11, 20)      # Fri: INC-0004 opened
REMOVED = dt.datetime(2029, 8, 17, 16, 5)      # Fri: override removed by Priya at Marcus's instruction
AUTOPSY = dt.date(2029, 8, 23)        # Thu: the autopsy session
SESSION = dt.date(2029, 9, 4)         # Tue: Marcus's decision on the customer-collect exception
RELEASE = dt.date(2029, 9, 6)         # Thu: layer release with the five tests; gate register entry 20
CLOSED = dt.date(2029, 9, 13)         # Thu: INC-0004 closed
SEPT_PACK = dt.date(2029, 9, 20)      # Thu: September pack

SERVICE = "svc-lw-catalogue-sync"
OVERRIDE = {"P19": "dispatch"}        # the field as synced: plant P19 measured at dispatch, for every line

# stated shares and distributions
LINES_PER_MONTH = 1900
CANCEL_SHARE = 0.03
HOLD_SHARE = 0.05
SHORT_SHARE = 0.02
COLLECT_SHARE = {"P19": 0.18, "P20": 0.10, "P14": 0.06}
COLLECT_OTHER = 0.02
PLANT_WEIGHT_P19 = 2.0
# dispatch delay against plan, in days, for carrier lines (negative is early)
DISPATCH_DELAY = ((-2, 0.13), (-1, 0.24), (0, 0.44), (1, 0.09), (2, 0.05), (3, 0.03), (5, 0.02))
PLAN_BUFFER = 1                        # carrier lines are planned to leave one day before transit requires
TRANSIT_NOISE = ((0, 0.85), (1, 0.12), (2, 0.03))
TRANSIT_NOISE_MEXICO = ((0, 0.74), (1, 0.16), (2, 0.07), (3, 0.03))                  # border crossings
READY_DELAY = ((-2, 0.30), (-1, 0.32), (0, 0.26), (1, 0.07), (2, 0.03), (4, 0.02))    # customer-collect lines: ready at the dock
CUSTOMER_DELAY = ((0, 0.70), (1, 0.14), (2, 0.08), (3, 0.05), (5, 0.03))              # customer's truck arrives after the promise
# requests while the override was live (stated volumes per working day) and the slice mix
COPILOT_PER_DAY = 38
AGENT_PER_DAY = 22
SLICE_MIX = (("group", 0.30), ("plant", 0.45), ("region", 0.15), ("segment", 0.10))
LATEST_MONTH_SHARE = 0.60
ASKERS = 600
AGENTS = ("A2 board question assistant", "A3 P19 production-planning", "DA data assistant")
MOVE_TOL = 0.00005                    # a value moves when it differs at the fourth decimal

PATHS = OrderedDict([
    ("copilot", "live compile through the layer"),
    ("agents", "live compile through the layer"),
    ("plant dashboards", "live compile through the layer"),
    ("board pack", "nightly build from the approved record"),
    ("plant bonus", "nightly build from the approved record"),
])
LIVE_PATHS = ("copilot", "agents", "plant dashboards")


def _pick(rng: random.Random, dist) -> int:
    r, acc = rng.random(), 0.0
    for v, p in dist:
        acc += p
        if r < acc:
            return v
    return dist[-1][0]


def _workdays(y: int, m: int) -> list[dt.date]:
    d = dt.date(y, m, 1)
    out = []
    while d.month == m:
        if d.weekday() < 5:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def _transit(plant: str) -> tuple[int, int]:
    return (2, 6) if REGION[plant] == "Mexico" else (1, 4)


# ---------------------------------------------------------------------------
# The order book
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def order_book() -> list[dict]:
    rng = random.Random(SEED)
    weights = {p: (PLANT_WEIGHT_P19 if p == "P19" else round(rng.uniform(0.6, 1.4), 3)) for p in PLANTS}
    tot = sum(weights.values())
    rows, n = [], 0
    for mo in MONTHS:
        y, m = int(mo[:4]), int(mo[5:])
        days = _workdays(y, m)
        for p in PLANTS:
            k = round(LINES_PER_MONTH * weights[p] / tot)
            for _ in range(k):
                n += 1
                promised = rng.choice(days)
                collect = rng.random() < COLLECT_SHARE.get(p, COLLECT_OTHER)
                qty = rng.choice((6, 12, 12, 24, 36, 48, 60, 100))
                row = {"line_id": f"SO-{int(p[1:])}-{n:05d}", "plant": p, "region": REGION[p], "segment": rng.choice(SEGMENTS),
                       "qty": qty, "promised": promised, "cancelled": int(rng.random() < CANCEL_SHARE),
                       "hold": int(rng.random() < HOLD_SHARE), "collect": int(collect)}
                if collect:
                    ready = promised + dt.timedelta(days=_pick(rng, READY_DELAY))
                    arrive = promised + dt.timedelta(days=_pick(rng, CUSTOMER_DELAY))
                    dispatch = max(ready, arrive)
                    delivered = dispatch                       # the customer takes the goods at Halden's dock
                else:
                    lo, hi = _transit(p)
                    t = rng.randint(lo, hi)
                    delay = _pick(rng, DISPATCH_DELAY)
                    dispatch = promised - dt.timedelta(days=t + PLAN_BUFFER) + dt.timedelta(days=delay)
                    ready = dispatch - dt.timedelta(days=rng.choice((0, 0, 1)))
                    noise = TRANSIT_NOISE_MEXICO if REGION[p] == "Mexico" else TRANSIT_NOISE
                    delivered = dispatch + dt.timedelta(days=t + _pick(rng, noise))
                short = rng.random() < SHORT_SHARE
                row.update({"ready": ready, "dispatch": dispatch, "delivered": delivered, "qty_delivered": qty - (qty // 6 if short else 0)})
                rows.append(row)
    return rows


@functools.lru_cache(maxsize=1)
def _db() -> sqlite3.Connection:
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute("CREATE TABLE order_line (line_id TEXT PRIMARY KEY, plant TEXT, region TEXT, segment TEXT, qty INTEGER, promised TEXT, "
                "ready TEXT, cancelled INTEGER, hold INTEGER, collect INTEGER)")
    con.execute("CREATE TABLE delivery (line_id TEXT, dispatch TEXT, delivered TEXT, qty_delivered INTEGER)")
    for r in order_book():
        con.execute("INSERT INTO order_line VALUES (?,?,?,?,?,?,?,?,?,?)", (r["line_id"], r["plant"], r["region"], r["segment"], r["qty"],
                    r["promised"].isoformat(), r["ready"].isoformat(), r["cancelled"], r["hold"], r["collect"]))
        con.execute("INSERT INTO delivery VALUES (?,?,?,?)", (r["line_id"], r["dispatch"].isoformat(), r["delivered"].isoformat(), r["qty_delivered"]))
    con.commit()
    return con


def book_summary() -> dict:
    B = order_book()
    due = [r for r in B if not r["cancelled"] and not r["hold"]]
    return {"order_lines": len(B), "months": f"{MONTHS[0]} to {MONTHS[-1]}", "plants": len(PLANTS), "cancelled": sum(r["cancelled"] for r in B),
            "under_customer_hold": sum(1 for r in B if r["hold"] and not r["cancelled"]), "lines_due": len(due),
            "customer_collect_lines_due": sum(r["collect"] for r in due),
            "p19_lines_due": sum(1 for r in due if r["plant"] == "P19"),
            "p19_customer_collect_due": sum(1 for r in due if r["plant"] == "P19" and r["collect"]),
            "p19_lines_due_july": sum(1 for r in due if r["plant"] == "P19" and r["promised"].strftime("%Y-%m") == "2029-07")}


# ---------------------------------------------------------------------------
# The compiler (the layer's), with the override and the exception register as inputs
# ---------------------------------------------------------------------------
def _month_bounds(mo: str) -> tuple[str, str]:
    y, m = int(mo[:4]), int(mo[5:])
    last = (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1))
    return f"{mo}-01", last.isoformat()


def compile_otd(slice_kind: str, slice_value: str | None, month: str, overrides: dict | None = None, exceptions: list | None = None,
                as_of: dt.date | None = None) -> tuple[str, list]:
    """SQL for on-time delivery from approved record 1, with bound parameters. Overrides map plant -> 'dispatch'; exceptions are
    register entries the compiler may apply when in force on ``as_of``."""
    rec = sl.approved_record(CONCEPT)
    assert rec.time_basis == "delivery event date"
    params: list = []
    basis = "d.delivered"
    if overrides:
        plants = sorted(p for p, b in overrides.items() if b == "dispatch")
        basis = f"CASE WHEN l.plant IN ({','.join('?' * len(plants))}) THEN d.dispatch ELSE d.delivered END"
        params += plants
    ontime = f"(COALESCE(d.qty_delivered, 0) >= l.qty AND {basis} <= l.promised)"
    for e in in_force(exceptions or [], as_of):
        ontime = f"({ontime} OR (l.collect = 1 AND l.ready <= l.promised AND COALESCE(d.qty_delivered, 0) >= l.qty))"
    lo, hi = _month_bounds(month)
    sql = (f"SELECT COUNT(*) AS due, SUM(CASE WHEN {ontime} THEN 1 ELSE 0 END) AS on_time FROM order_line l "
           f"LEFT JOIN delivery d ON d.line_id = l.line_id WHERE l.cancelled = ? AND l.hold = ? AND l.promised BETWEEN ? AND ?")
    params += [0, 0, lo, hi]
    if slice_kind in ("plant", "region", "segment"):
        sql += f" AND l.{slice_kind} = ?"
        params.append(slice_value)
    return sql, params


def query_hash(sql: str, params: list) -> str:
    return hashlib.sha256((sql + "|" + json.dumps(params)).encode()).hexdigest()[:16]


_RUN_CACHE: dict = {}


def run(slice_kind: str, slice_value: str | None, month: str, overrides=None, exceptions=None, as_of=None) -> dict:
    key = (slice_kind, slice_value, month, json.dumps(overrides, sort_keys=True), json.dumps(exceptions, sort_keys=True, default=str), str(as_of))
    if key not in _RUN_CACHE:
        _RUN_CACHE[key] = _run(slice_kind, slice_value, month, overrides, exceptions, as_of)
    return dict(_RUN_CACHE[key])


def _run(slice_kind, slice_value, month, overrides, exceptions, as_of) -> dict:
    sql, params = compile_otd(slice_kind, slice_value, month, overrides, exceptions, as_of)
    due, on = _db().execute(sql, params).fetchone()
    return {"due": due, "on_time": on or 0, "value": round((on or 0) / due, 4) if due else None, "hash": query_hash(sql, params)}


@functools.lru_cache(maxsize=None)
def oracle(slice_kind: str, slice_value: str | None, month: str) -> dict:
    """The owner's definition in plain Python: delivered complete by the original promised date, holds and cancelled lines out."""
    due = on = 0
    for r in order_book():
        if r["cancelled"] or r["hold"] or r["promised"].strftime("%Y-%m") != month:
            continue
        if slice_kind != "group" and r[slice_kind] != slice_value:
            continue
        due += 1
        on += int(r["qty_delivered"] >= r["qty"] and r["delivered"] <= r["promised"])
    return {"due": due, "on_time": on, "value": round(on / due, 4)}


def reference_set() -> list[tuple[str, str | None, str]]:
    out = []
    for mo in MONTHS:
        out.append(("group", None, mo))
        out += [("region", r, mo) for r in ("Midwest", "South", "Mexico")]
        out += [("segment", s, mo) for s in SEGMENTS]
        out += [("plant", p, mo) for p in PLANTS]
    return out


# ---------------------------------------------------------------------------
# The change, and how the Chapter 31 process saw it
# ---------------------------------------------------------------------------
DESCRIPTION_BEFORE = ("Share of order lines delivered complete by the original promised date, on the customer's calendar. "
                      "Customer holds excluded; Halden reissues keep the original date. Not on-time dispatch (plant).")
DESCRIPTION_AFTER = DESCRIPTION_BEFORE + (" At P19 Saltillo, customer-collected loads are measured when they are ready at the dock, "
                                          "because the customer's truck is outside the plant's control.")
CODEOWNERS = OrderedDict([("records/", "Marcus Odell (owner, on-time delivery)"), ("compiler/", "Priya Raman, Ravi Sundaram"),
                          ("descriptions/", "stewards (any one)"), ("tests/", "Priya Raman")])


def change() -> dict:
    return {"id": "CHG-0711-OTD", "concept": "on-time delivery (CNF-001)", "entered_by": "Javier Trevino (steward; P19 plant controller)",
            "entered": EDIT.isoformat(), "form": "catalogue description form, 'plant time basis' field set to dispatch for P19",
            "approved_by": "Kofi Mensah (steward)", "approved": APPROVED.isoformat(), "diff_shown": "description text only",
            "dwell_seconds": 190, "commit_author": SERVICE, "committed": SYNC,
            "files": ["descriptions/on-time-delivery.md", "overrides/on-time-delivery.yml"],
            "override_as_synced": {"plant": "P19", "time_basis": "dispatch"}, "live": LIVE.isoformat(timespec="minutes")}


def override_file_text() -> str:
    """The file the sync connector wrote, as committed (four lines)."""
    return ("# synced from catalogue: on-time delivery, plant notes\n"
            "concept: CNF-001\n"
            "plant: P19\n"
            "time_basis: dispatch\n")


def old_process() -> dict:
    """What the Chapter 31 classifier and review rules made of it."""
    before = sl.approved_record(CONCEPT)
    after = replace(before)                   # the record's six attributes, owner and freshness are untouched
    cls = sl.classify_change(before, after)
    signers = {"semantic": ["owner"], "administrative": ["owner"], "description": ["steward"]}[cls.split(":")[0]]
    owned = {f: next((o for k, o in CODEOWNERS.items() if f.startswith(k)), None) for f in change()["files"]}
    return {"class": cls, "required_signers": signers, "signed": ["Kofi Mensah (steward)"], "merged": True,
            "code_owner_by_file": owned, "service_credential_on_bypass_list": True,
            "description_moved": DESCRIPTION_BEFORE != DESCRIPTION_AFTER}


# ---------------------------------------------------------------------------
# Effects
# ---------------------------------------------------------------------------
def effect(month: str = "2029-07") -> dict:
    out = OrderedDict()
    for k, v in (("group", None), ("plant", "P19"), ("region", "Mexico")):
        a, b, o = run(k, v, month), run(k, v, month, OVERRIDE), oracle(k, v, month)
        out[f"{k}{'' if v is None else ' ' + v}"] = {"definition": a["value"], "with_override": b["value"], "oracle": o["value"],
                                                     "due": a["due"], "on_time_definition": a["on_time"], "on_time_override": b["on_time"]}
    return out


def p19_by_month() -> list[dict]:
    out = []
    for mo in MONTHS:
        a, b = run("plant", "P19", mo), run("plant", "P19", mo, OVERRIDE)
        e = run("plant", "P19", mo, None, [exception_entry()], dt.date(2030, 6, 30))
        out.append({"month": mo, "due": a["due"], "definition": a["value"], "with_override": b["value"], "with_exception": e["value"]})
    return out


def collect_lines(month: str = "2029-07", plant: str = "P19") -> dict:
    """What Javier asked about: customer-collect lines that were ready at the dock by the promise but collected late."""
    rows = [r for r in order_book() if r["plant"] == plant and r["collect"] and not r["cancelled"] and not r["hold"]
            and r["promised"].strftime("%Y-%m") == month]
    late = [r for r in rows if not (r["qty_delivered"] >= r["qty"] and r["delivered"] <= r["promised"])]
    ready_ok = [r for r in late if r["ready"] <= r["promised"] and r["qty_delivered"] >= r["qty"]]
    od = [r for r in late if r["qty_delivered"] >= r["qty"] and r["dispatch"] <= r["promised"]]
    return {"plant": plant, "month": month, "customer_collect_lines_due": len(rows), "late_under_definition": len(late),
            "ready_by_promise_but_collected_late": len(ready_ok), "made_on_time_by_the_override": len(od)}


def what_the_override_moved(month: str = "2029-07") -> dict:
    """Which P19 lines changed verdict under the override, by kind."""
    lines = [r for r in order_book() if r["plant"] == "P19" and not r["cancelled"] and not r["hold"] and r["promised"].strftime("%Y-%m") == month]
    c = Counter()
    for r in lines:
        full = r["qty_delivered"] >= r["qty"]
        a = full and r["delivered"] <= r["promised"]
        b = full and r["dispatch"] <= r["promised"]
        if a != b:
            c["carrier lines late at the customer, dispatched by the promise" if not r["collect"] else "customer-collect"] += 1
    return {"month": month, "p19_lines_due": len(lines), "verdict_changed": sum(c.values()), "by_kind": dict(c)}


@functools.lru_cache(maxsize=1)
def semantic_diff() -> dict:
    moved, by_kind = [], Counter()
    ref = reference_set()
    for k, v, mo in ref:
        a, b = run(k, v, mo), run(k, v, mo, OVERRIDE)
        if abs(a["value"] - b["value"]) > MOVE_TOL:
            moved.append({"slice": k if v is None else f"{k} {v}", "month": mo, "before": a["value"], "after": b["value"],
                          "hash_before": a["hash"], "hash_after": b["hash"]})
            by_kind[k] += 1
    hashes_changed = sum(1 for k, v, mo in ref if run(k, v, mo)["hash"] != run(k, v, mo, OVERRIDE)["hash"])
    largest = max(moved, key=lambda m: abs(m["after"] - m["before"]))
    return {"reference_requests": len(ref), "compiled_text_changed": hashes_changed, "values_moved": len(moved),
            "moved_by_slice": dict(by_kind), "largest_move": largest, "class": "semantic (by effect)" if moved else "description",
            "closed_months_moved": sum(1 for m in moved if m["month"] < "2029-07"), "moved": moved}


def figures_moved_statement() -> str:
    d = semantic_diff()
    g = next(m for m in d["moved"] if m["slice"] == "group" and m["month"] == "2029-07")
    p = next(m for m in d["moved"] if m["slice"] == "plant P19" and m["month"] == "2029-07")
    return (f"{d['values_moved']} of {d['reference_requests']} reference requests move; group July 2029 {g['before']} to {g['after']}; "
            f"P19 July 2029 {p['before']} to {p['after']}; {d['closed_months_moved']} moved values are in closed months")


# ---------------------------------------------------------------------------
# The five changes, as tests
# ---------------------------------------------------------------------------
OWNERSHIP = OrderedDict([("records/", "Marcus Odell"), ("overrides/", "Marcus Odell"), ("compiler/", "Priya Raman"),
                         ("descriptions/", "steward"), ("tests/", "Priya Raman")])


def owner_routing(files: list[str], approvals: list[str], author: str, bypass: bool = False, ownership=None) -> dict:
    own = ownership if ownership is not None else OWNERSHIP
    required, unowned = OrderedDict(), []
    for f in files:
        o = next((v for k, v in own.items() if f.startswith(k)), None)
        if o is None:
            unowned.append(f)
        else:
            required.setdefault(o, []).append(f)
    human = [a for a in approvals if not a.startswith("svc-") and a != author]
    missing = [o for o in required if not (o in human or (o == "steward" and any(a != author for a in human)))]
    if bypass:
        return {"required": dict(required), "missing": missing, "unowned": unowned, "decision": "merged (bypass)", "refused": False}
    reasons = [f"owner has not signed: {o}" for o in missing] + [f"no owner for path: {f}" for f in unowned]
    return {"required": dict(required), "missing": missing, "unowned": unowned,
            "decision": "refused" if reasons else "merged", "reasons": reasons, "refused": bool(reasons)}


def test_owner_routing() -> dict:
    c = change()
    july = owner_routing(c["files"], ["Kofi Mensah", SERVICE], SERVICE)
    signed = owner_routing(c["files"], ["Kofi Mensah", "Marcus Odell"], "Javier Trevino")
    svc_only = owner_routing(["descriptions/on-time-delivery.md"], [SERVICE], SERVICE)
    no_line = owner_routing(c["files"], ["Kofi Mensah", "Marcus Odell"], "Javier Trevino", ownership=CODEOWNERS_AS_WAS())
    return {"july_change": july, "with_owner_signature": signed["decision"], "service_credential_alone": svc_only["decision"],
            "ownership_map_as_it_was": no_line["decision"], "ownership_map_as_it_was_reasons": no_line["reasons"]}


def CODEOWNERS_AS_WAS() -> OrderedDict:
    return OrderedDict([("records/", "Marcus Odell"), ("compiler/", "Priya Raman"), ("descriptions/", "steward"), ("tests/", "Priya Raman")])


def single_definition_test(override_live: bool = True, months=MONTHS) -> dict:
    """Every consumer path, every reference request: one value or a disagreement."""
    disagreements, by_path = [], Counter()
    for k, v, mo in reference_set():
        if mo not in months:
            continue
        vals = {}
        for p in PATHS:
            vals[p] = run(k, v, mo, OVERRIDE if (override_live and p in LIVE_PATHS) else None)["value"]
        if len(set(vals.values())) > 1:
            disagreements.append({"slice": k if v is None else f"{k} {v}", "month": mo, "values": vals})
            for p in PATHS:
                if vals[p] != oracle(k, v, mo)["value"]:
                    by_path[p] += 1
    return {"requests": sum(1 for r in reference_set() if r[2] in months), "paths": len(PATHS), "disagreements": len(disagreements),
            "wrong_by_path": {p: by_path.get(p, 0) for p in PATHS}, "passed": not disagreements,
            "example": next((d for d in disagreements if d["slice"] == "group" and d["month"] == "2029-07"), None)}


def exception_entry(expiry: str | None = "2030-12-31") -> dict:
    return {"id": "EXC-OTD-001", "concept": "on-time delivery (CNF-001)", "owner": "Marcus Odell",
            "scope": "customer-collect lines, every plant", "rule": "on time if complete and ready at the dock by the promised date",
            "reason": "the customer's truck, not the plant, decides the collection date", "decided": SESSION.isoformat(),
            "effective": "2030-01-01", "expiry": expiry, "label": "includes EXC-OTD-001 (customer-collect lines ready on time)",
            "decision_record": "DR-CNF-001-c3"}


def validate_exception(e: dict) -> list[str]:
    errs = []
    for k in ("owner", "scope", "rule", "reason", "effective", "expiry", "label", "decision_record"):
        if not e.get(k):
            errs.append(f"E-{k}: missing")
    if e.get("owner") and not sl.is_person(e["owner"]):
        errs.append("E-owner: not a named person")
    if e.get("effective") and e.get("expiry") and e["expiry"] <= e["effective"]:
        errs.append("E-expiry: not after the effective date")
    if e.get("effective") and e.get("expiry"):
        span = (dt.date.fromisoformat(e["expiry"]) - dt.date.fromisoformat(e["effective"])).days
        if span > 366:
            errs.append("E-expiry: more than a year after the effective date")
    return errs


def in_force(exceptions: list, as_of: dt.date | None) -> list:
    if as_of is None:
        return []
    out = []
    for e in exceptions:
        if validate_exception(e):
            continue
        if dt.date.fromisoformat(e["effective"]) <= as_of <= dt.date.fromisoformat(e["expiry"]):
            out.append(e)
    return out


def compile_with_register(slice_kind, slice_value, month, overrides: dict | None, register: list, as_of: dt.date) -> dict:
    """The compiler after the autopsy: an override not in the register refuses; an exception in force is applied and labelled."""
    if overrides:
        return {"decision": "refused", "reason": "unregistered-override: plant time basis for " + ", ".join(sorted(overrides)), "value": None}
    r = run(slice_kind, slice_value, month, None, register, as_of)
    f = in_force(register, as_of)
    return {"decision": "answered", "value": r["value"], "labels": [e["label"] for e in f], "hash": r["hash"]}


def test_exception_register() -> dict:
    e = exception_entry()
    before = compile_with_register("plant", "P19", "2029-07", None, [e], dt.date(2029, 9, 20))
    during = compile_with_register("plant", "P19", "2029-07", None, [e], dt.date(2030, 6, 30))
    after = compile_with_register("plant", "P19", "2029-07", None, [e], dt.date(2031, 1, 6))
    unreg = compile_with_register("plant", "P19", "2029-07", OVERRIDE, [e], dt.date(2029, 9, 20))
    open_ended = exception_entry(expiry=None)
    return {"entry_errors": validate_exception(e), "open_ended_errors": validate_exception(open_ended),
            "before_effective": before, "in_force": during, "after_expiry": after, "unregistered_override": unreg}


def exception_effect(month: str = "2029-07") -> dict:
    """Had EXC-OTD-001 been in force for the month: what it moves, every plant."""
    e = [exception_entry()]
    asof = dt.date(2030, 6, 30)
    g0, g1 = run("group", None, month), run("group", None, month, None, e, asof)
    p0, p1 = run("plant", "P19", month), run("plant", "P19", month, None, e, asof)
    moved = sum(1 for p in PLANTS if run("plant", p, month)["value"] != run("plant", p, month, None, e, asof)["value"])
    return {"month": month, "group": [g0["value"], g1["value"]], "p19": [p0["value"], p1["value"]], "p19_override": run("plant", "P19", month, OVERRIDE)["value"],
            "plants_moved": moved, "lines_made_on_time_group": g1["on_time"] - g0["on_time"]}


# ---------------------------------------------------------------------------
# The window: what was served while the override was live
# ---------------------------------------------------------------------------
def _days_live() -> list[dt.date]:
    d, out = LIVE.date(), []
    while d <= REMOVED.date():
        if d.weekday() < 5:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


@functools.lru_cache(maxsize=1)
def served_log() -> list[dict]:
    rng = random.Random(SEED + 1)
    weights = [(p, PLANT_WEIGHT_P19 if p == "P19" else 1.0) for p in PLANTS]
    tw = sum(w for _, w in weights)
    rows, n = [], 0
    for d in _days_live():
        latest = "2029-07" if d.month == 8 or d.day > 15 else "2029-06"
        for route, per in (("copilot", COPILOT_PER_DAY), ("agents", AGENT_PER_DAY)):
            k = max(0, int(round(rng.gauss(per, per ** 0.5))))
            for _ in range(k):
                n += 1
                kind = rng.choices([s for s, _ in SLICE_MIX], [w for _, w in SLICE_MIX])[0]
                if kind == "plant":
                    r, acc, v = rng.random() * tw, 0.0, None
                    for p, w in weights:
                        acc += w
                        if r < acc:
                            v = p
                            break
                    v = v or PLANTS[-1]
                elif kind == "region":
                    v = rng.choice(("Midwest", "South", "Mexico"))
                elif kind == "segment":
                    v = rng.choice(SEGMENTS)
                else:
                    v = None
                mo = latest if rng.random() < LATEST_MONTH_SHARE else rng.choice([m for m in MONTHS if m < latest])
                asker = rng.choice(AGENTS) if route == "agents" else f"U{rng.randint(1, ASKERS):04d}"
                served = run(kind, v, mo, OVERRIDE)
                truth = run(kind, v, mo)
                rows.append({"request": f"R{n:05d}", "date": d.isoformat(), "route": route, "asker": asker, "slice": kind if v is None else f"{kind} {v}",
                             "month": mo, "served": served["value"], "definition": truth["value"], "hash": served["hash"],
                             "differs": int(abs(served["value"] - truth["value"]) > MOVE_TOL)})
    return rows


def window() -> dict:
    L = served_log()
    bad = [r for r in L if r["differs"]]
    return {"working_days_live": len(_days_live()), "requests": len(L), "by_route": dict(Counter(r["route"] for r in L)),
            "served_a_different_value": len(bad), "different_by_route": dict(Counter(r["route"] for r in bad)),
            "different_by_slice_kind": dict(Counter(r["slice"].split()[0] for r in bad)),
            "different_for_closed_months": sum(1 for r in bad if r["month"] < "2029-07"),
            "distinct_askers_affected": len({r["asker"] for r in bad if r["route"] == "copilot"}),
            "agents_affected": sorted({r["asker"] for r in bad if r["route"] == "agents"}),
            "p19_dashboard_days": len(_days_live())}


def two_numbers() -> dict:
    """The August pack: page 9 from the nightly build, the operations update from the copilot."""
    a, b = run("group", None, "2029-07"), run("group", None, "2029-07", OVERRIDE)
    return {"request": "on-time delivery, group, July 2029", "board_pack_page_9": a["value"], "pack_hash": a["hash"],
            "copilot_in_operations_update": b["value"], "copilot_hash": b["hash"], "oracle": oracle("group", None, "2029-07")["value"],
            "gap_points": round((b["value"] - a["value"]) * 100, 2), "due": a["due"], "on_time_pack": a["on_time"], "on_time_copilot": b["on_time"]}


def scoreboard_line() -> list[dict]:
    """Concept-slice-months served with more than one value, by week (Monday), July to September 2029."""
    sd = semantic_diff()["values_moved"]
    out = []
    d = dt.date(2029, 7, 2)
    while d <= dt.date(2029, 9, 17):
        end = d + dt.timedelta(days=4)
        live = LIVE.date() <= end and d <= REMOVED.date()
        out.append({"week_of": d.isoformat(), "served_with_more_than_one_value": sd if live else 0})
        d += dt.timedelta(days=7)
    return out


def weekly_run_counterfactual() -> dict:
    """Had the Monday 06:30 single-definition run existed: the first Monday it fails, and what was served before and after it."""
    first = next(dt.date.fromisoformat(w["week_of"]) for w in scoreboard_line() if w["served_with_more_than_one_value"])
    monday = first if first >= LIVE.date() else first + dt.timedelta(days=7)
    L = served_log()
    before = [r for r in L if r["date"] < monday.isoformat()]
    after = [r for r in L if r["date"] >= monday.isoformat()]
    return {"first_failing_monday": monday.isoformat(), "days_after_live": (monday - LIVE.date()).days,
            "requests_before": len(before), "different_before": sum(r["differs"] for r in before),
            "requests_from_that_monday": len(after), "different_from_that_monday": sum(r["differs"] for r in after)}


def timeline() -> list[dict]:
    T = [(REVIEW, "Monthly operations review: Javier Trevino raises customer-collect lines counted late at P19; Marcus Odell asks for it in writing"),
         (EDIT, "Javier edits the on-time delivery description and sets the plant time-basis field (P19: dispatch) in the catalogue form"),
         (APPROVED, "Kofi Mensah approves the description change; the diff shows the text, not the field"),
         (APPROVED, f"23:40 the catalogue sync commits two files to the layer repository as {SERVICE}, on the bypass list; overrides/ has no code owner"),
         (LIVE.date(), "06:00 the layer reloads; the live compiler reads the override; the nightly build does not"),
         (PACK, "August board pack: page 9 shows the nightly figure for July, the operations update the copilot's; Dorothy Ellery asks which"),
         (OPENED.date(), "11:20 INC-0004 opened; Kofi traces both numbers by query hash; 16:05 Priya Raman removes the override at Marcus's instruction"),
         (AUTOPSY, "Autopsy session: timeline, five changes as tests, no person named as a cause"),
         (SESSION, "Marcus decides EXC-OTD-001 (customer-collect lines ready on time), effective 1 Jan 2030, expiry 31 Dec 2030"),
         (RELEASE, "Layer release with the five tests; gate register entry 20"),
         (CLOSED, "INC-0004 closed: single-definition test 0 disagreements for a week, consumer notices acknowledged"),
         (SEPT_PACK, "September pack: the Scoreboard records fall 4")]
    return [{"date": d.isoformat(), "weekday": d.strftime("%a"), "event": e} for d, e in T]


# ---------------------------------------------------------------------------
# Failure injections
# ---------------------------------------------------------------------------
def inject_classify_by_record() -> dict:
    """Use Chapter 31's classifier alone: the change is a description change and a steward may approve it."""
    o = old_process()
    return {"class": o["class"], "required_signers": o["required_signers"], "merged": o["merged"],
            "values_moved_unseen": semantic_diff()["values_moved"]}


def inject_bypass_for_sync() -> dict:
    """Keep the sync credential on the bypass list: owner routing is computed, and ignored."""
    c = change()
    r = owner_routing(c["files"], ["Kofi Mensah", SERVICE], SERVICE, bypass=True)
    return {"decision": r["decision"], "missing": r["missing"], "single_definition_disagreements": single_definition_test()["disagreements"]}


def inject_exception_without_expiry() -> dict:
    """Register EXC-OTD-001 with an expiry of 2099 and let the compiler apply it unvalidated: it is still moving P19's July 2029
    figure in 2031 and in 2035, years after anyone could say why."""
    e = exception_entry(expiry="2099-12-31")
    without = run("plant", "P19", "2029-07")["value"]
    years = [{"as_of": f"{y}-06-30", "value_if_applied": _apply_unvalidated(), "without": without} for y in (2031, 2035)]
    return {"entry": {k: e[k] for k in ("id", "effective", "expiry")}, "validator_errors": validate_exception(e), "years": years}


def _apply_unvalidated() -> float:
    """The compiler with the exception's rule hard-wired, as it would run if the register's dates were never read."""
    lo, hi = _month_bounds("2029-07")
    ontime = ("((COALESCE(d.qty_delivered, 0) >= l.qty AND d.delivered <= l.promised) OR "
              "(l.collect = 1 AND l.ready <= l.promised AND COALESCE(d.qty_delivered, 0) >= l.qty))")
    sql = (f"SELECT COUNT(*), SUM(CASE WHEN {ontime} THEN 1 ELSE 0 END) FROM order_line l LEFT JOIN delivery d ON d.line_id = l.line_id "
           "WHERE l.cancelled = 0 AND l.hold = 0 AND l.promised BETWEEN ? AND ? AND l.plant = ?")
    due, on = _db().execute(sql, [lo, hi, "P19"]).fetchone()
    return round(on / due, 4)


def injections() -> dict:
    return {"classify-by-record": inject_classify_by_record(), "bypass-for-sync": inject_bypass_for_sync(),
            "exception-without-expiry": inject_exception_without_expiry()}


# ---------------------------------------------------------------------------
# Copperfield Dairy: the comment that changed a view
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def copperfield() -> dict:
    rng = random.Random(SEED + 2)
    lots = []
    for i in range(1, 381):
        value = round(rng.uniform(12000, 64000), 2)
        lots.append({"lot": f"L{i:04d}", "value": value, "bill_and_hold": int(i % 47 == 0 or i % 53 == 0)})
    total = round(sum(l["value"] for l in lots), 2)
    bh = [l for l in lots if l["bill_and_hold"]]
    bh_value = round(sum(l["value"] for l in bh), 2)
    workbook = round(total - bh_value, 2)
    view_after = total
    return {"month_end": "2029-08-31", "lots": len(lots), "bill_and_hold_lots": len(bh), "bill_and_hold_value": bh_value,
            "workbook_borrowing_base_inventory": workbook, "view_after_upgrade": view_after, "difference": round(view_after - workbook, 2),
            "upgrade": "2029-08-04", "caught": "2029-09-04", "check_minutes": 10,
            "view": "v_inventory_month_end", "comment_in_change_log": "clarified bill-and-hold handling"}


# ---------------------------------------------------------------------------
# Scoreboard, run, log, report
# ---------------------------------------------------------------------------
def scoreboard() -> dict:
    sd = single_definition_test()
    return {"falls_recorded": 4, "fall_4": "two values of on-time delivery served from one layer (Chapter 35)",
            "concept_slice_months_with_more_than_one_value_during_incident": semantic_diff()["values_moved"],
            "after_release": single_definition_test(override_live=False)["disagreements"],
            "single_definition_test_paths": sd["paths"], "gate_register_entries": 20, "incidents": "INC-0004 opened Fri 17 Aug 2029, closed Thu 13 Sep 2029",
            "registered_exceptions": 1, "production_pack": "held under P-RED, C1 to C3 carried", "copilot": "no decision recorded"}


def run_chapter() -> dict:
    return {"seed": SEED, "book": book_summary(), "two_numbers": two_numbers(), "effect_july": effect(), "collect_lines_p19_july": collect_lines(),
            "override_moved": what_the_override_moved(), "old_process": old_process(),
            "semantic_diff": {k: v for k, v in semantic_diff().items() if k != "moved"}, "figures_moved": figures_moved_statement(),
            "owner_routing": test_owner_routing(), "single_definition": {k: v for k, v in single_definition_test().items()},
            "single_definition_after": single_definition_test(override_live=False)["disagreements"],
            "exception_register": test_exception_register(), "exception_effect": exception_effect(), "window": window(),
            "weekly_run_counterfactual": weekly_run_counterfactual(), "copperfield": copperfield(), "scoreboard": scoreboard()}


def log_csv() -> str:
    cols = ("request", "date", "route", "asker", "slice", "month", "served", "definition", "differs", "hash")
    out = [",".join(cols)]
    for r in served_log():
        out.append(",".join(str(r[c]) for c in cols))
    return "\n".join(out) + "\n"


def report_markdown() -> str:
    t = two_numbers(); d = semantic_diff(); w = window(); s = single_definition_test()
    L = ["# Chapter 35: autopsy of the override (halden-kit, Worked scenario)", "",
         f"Seed {SEED}. Order book {book_summary()['order_lines']} lines, {MONTHS[0]} to {MONTHS[-1]}. No model called.", "",
         "## Two numbers", "", f"- Board pack page 9, group July 2029: {t['board_pack_page_9']} (hash {t['pack_hash']})",
         f"- Copilot, same request: {t['copilot_in_operations_update']} (hash {t['copilot_hash']})", f"- Oracle: {t['oracle']}", "",
         "## Semantic diff", "", f"- {figures_moved_statement()}", "", "## Single-definition test", "",
         f"- {s['requests']} requests x {s['paths']} paths: {s['disagreements']} disagreements with the override live; "
         f"{single_definition_test(override_live=False)['disagreements']} after removal", "",
         "## Window", "", f"- {w['requests']} requests on {w['working_days_live']} working days; {w['served_a_different_value']} served a different value", "",
         "## Timeline", ""] + [f"- {e['weekday']} {e['date']}: {e['event']}" for e in timeline()]
    return "\n".join(L) + "\n"

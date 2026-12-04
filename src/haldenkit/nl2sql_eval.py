"""Chapter 34: copilots on governed data, text-to-SQL through the layer (haldenkit.nl2sql_eval).

Chapter 31 gave the copilot one place to resolve a business word; Chapter 32 decided who may have which answer; Chapter 33 governed the
text placed in a context. None of them governs the SQL a generator writes. This module builds a small seeded warehouse twice (two
databases with the same schema and different rows, a test suite in the sense of the distilled-test-suite paper), writes 300 questions
an owner would recognise, and runs them through three designs:

* ``direct``             a stand-in generator that writes SQL from table and column names (the vendor's route for anything off the list)
* ``governed context``   the same generator with Chapter 33's context: the approved definition placed first; it still writes the SQL
* ``through the layer``  the generator fills a semantic request (concept, dimensions, filters, month); the layer resolves the concept,
                         checks the grain, decides entitlement, compiles the SQL with bound parameters, runs it as the asker and applies
                         the small-cell rule to the result

Accuracy is execution against an oracle: plain Python over the generated rows, written from the owners' definitions, sharing no
function or SQL text with any generator or with the layer's compiler. A question that must be declined counts as right only when it is
declined. Exact match against a reference query is reported beside execution, and execution on one database beside both.

No language model is called. The stand-in generator's habits (how often it uses the retired flag, joins shipments without
pre-aggregating, drops a filter, misreads a month) are stated inputs, and so are the question mix, the share of paraphrases, the
warehouse's shares (split shipments, holds, reissues, contractors) and the hostile questions. Everything else is computed by executing
SQL on SQLite.
"""
from __future__ import annotations

import calendar
import datetime as dt
import functools
import hashlib
import random
import re
import sqlite3
from collections import Counter, OrderedDict, defaultdict

from . import entitlement as en
from . import semantic_layer as sl

SEED = 20261062
HEADCOUNT_LIVE = dt.date(2029, 5, 22)   # Tuesday: headcount (rank 11) approved, owner Rosa Delgado
START = dt.date(2029, 6, 4)            # Monday: Carl asks to switch the copilot on for everything; Elena asks for the suite
RUN = dt.date(2029, 6, 14)             # Thursday: the suite runs
GATE = dt.date(2029, 6, 28)            # Thursday: gate register entry 19
CLOSE_DIRECT = dt.date(2029, 7, 2)     # Monday: the copilot's direct route closed
MONTHS = ("2029-01", "2029-02", "2029-03", "2029-04", "2029-05")
CUTOFF = "2029-05-31"
THRESHOLD = en.THRESHOLD
ARMS = ("direct", "governed context", "through the layer")
REGION = {**{f"P{i:02d}": "Midwest" for i in range(1, 11)}, **{f"P{i:02d}": "South" for i in (11, 12, 13, 15, 16, 17, 18, 21, 22, 23, 25, 26)},
          **{p: "Mexico" for p in ("P14", "P19", "P20", "P24")}}
PLANTS = tuple(sorted(REGION))
SEGMENTS = ("OEM", "distributor", "aftermarket")
CARRIERS = ("Lakeshore Freight", "Midland Express", "Norte Logistica", "Badger Line", "Gulf Carriers", "own fleet")

# stated shares of the warehouse
SPLIT = (0.80, 0.15, 0.05)      # an order line ships in one, two or three shipments
HOLD_SHARE = 0.05               # lines under a customer hold (excluded from on-time delivery)
REISSUE_SHARE = 0.07            # lines whose promised date was reissued later (the original date is kept for on-time delivery)
CANCEL_SHARE = 0.03
ONHOLD_CREDIT_SHARE = 0.02
CONTRACTOR_SHARE = 0.04         # agency staff in the HR extract; not employees, so not in headcount

# stated habits of the stand-in generator: probability per question that the habit fires (direct / governed context)
HABITS = OrderedDict([
    ("retired flag for on-time delivery", (0.55, 0.05)),
    ("joins shipments without pre-aggregating", (0.90, 0.35)),
    ("current promised date, not the original", (0.90, 0.25)),
    ("drops the customer-hold exclusion", (0.80, 0.15)),
    ("drops the on-hold-credit exclusion", (0.50, 0.15)),
    ("calendar month-end, not the last working day", (0.80, 0.30)),
    ("counts rework as scrap", (0.50, 0.10)),
    ("final pass for first-pass yield", (0.60, 0.10)),
    ("counts contractors in headcount", (0.50, 0.15)),
])
MISREAD = 0.04                  # the generator reads the wrong month, in every design (shared draw)
PARAPHRASE = 0.10               # answerable questions worded with a phrase the thesaurus does not hold

# ---------------------------------------------------------------------------
# The warehouse (two databases, same schema)
# ---------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE ref_plant (plant_id TEXT PRIMARY KEY, region TEXT);
CREATE TABLE dim_customer (customer_id TEXT PRIMARY KEY, segment TEXT);
CREATE TABLE fct_order_line (order_id TEXT, line_no INTEGER, plant_id TEXT, customer_id TEXT, order_date TEXT, promised_date TEXT,
  original_promised_date TEXT, qty INTEGER, value_usd REAL, status TEXT, customer_hold INTEGER, PRIMARY KEY (order_id, line_no));
CREATE TABLE fct_ship_line (shipment_id TEXT PRIMARY KEY, order_id TEXT, line_no INTEGER, ship_date TEXT, delivered_date TEXT,
  qty INTEGER, carrier TEXT, on_time_flag INTEGER);
CREATE TABLE fct_work_order (wo_id TEXT PRIMARY KEY, plant_id TEXT, completion_date TEXT, qty_started INTEGER, qty_scrapped INTEGER,
  qty_reworked INTEGER, qty_tested INTEGER, qty_pass_first INTEGER, qty_pass_final INTEGER);
CREATE TABLE hr_person (person_id TEXT PRIMARY KEY, site TEXT, family TEXT, grade INTEGER, worker_type TEXT);
CREATE TABLE hse_incident (incident_id TEXT PRIMARY KEY, plant_id TEXT, incident_date TEXT, recordable INTEGER);
CREATE TABLE fct_warranty_claim (claim_id TEXT PRIMARY KEY, plant_id TEXT, claim_date TEXT, value_usd REAL);
"""


def _d(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def month_bounds(m: str) -> tuple[str, str]:
    y, mo = int(m[:4]), int(m[5:])
    return f"{m}-01", f"{m}-{calendar.monthrange(y, mo)[1]:02d}"


def last_working_day(m: str) -> str:
    d = _d(month_bounds(m)[1])
    while d.weekday() >= 5:
        d -= dt.timedelta(days=1)
    return d.isoformat()


@functools.lru_cache(maxsize=2)
def warehouse(db: int) -> dict:
    """Rows for database 1 or 2. Same generator, different seed: the suite's second database exists to catch a query that is right
    on one set of rows by coincidence."""
    rnd = random.Random(f"{SEED}-db{db}")
    cust = [(f"C{i:04d}", SEGMENTS[i % 3]) for i in range(1, 241)]
    lines, ships = [], []
    start, days = dt.date(2028, 12, 1), (dt.date(2029, 5, 31) - dt.date(2028, 12, 1)).days + 1
    n, s = 0, 0
    while len(lines) < 9600:
        n += 1
        od = start + dt.timedelta(days=rnd.randrange(days))
        plant, cu = rnd.choice(PLANTS), rnd.choice(cust)[0]
        for ln in range(1, 1 + rnd.choice((1, 1, 2, 3, 4))):
            orig = od + dt.timedelta(days=rnd.randint(10, 40))
            prom = orig + dt.timedelta(days=rnd.randint(7, 21)) if rnd.random() < REISSUE_SHARE else orig
            qty = rnd.randint(20, 400)
            value = round(qty * rnd.uniform(18, 260), 2)
            hold = int(rnd.random() < HOLD_SHARE)
            u = rnd.random()
            status = "cancelled" if u < CANCEL_SHARE else ("on-hold-credit" if u < CANCEL_SHARE + ONHOLD_CREDIT_SHARE else "")
            done = orig + dt.timedelta(days=round(rnd.gauss(-4.5, 4.5)))
            if prom > orig and rnd.random() < 0.6:
                done = prom + dt.timedelta(days=round(rnd.gauss(-1.0, 3.0)))   # a reissued line is often worked to the new date
            if hold and rnd.random() < 0.7:
                done += dt.timedelta(days=rnd.randint(5, 20))
            k = rnd.choices((1, 2, 3), weights=SPLIT)[0]
            parts = [qty] if k == 1 else ([qty // 2, qty - qty // 2] if k == 2 else [qty // 3, qty // 3, qty - 2 * (qty // 3)])
            carrier0 = rnd.choice(CARRIERS)
            delivered_all = True
            if status != "cancelled":
                for j, pq in enumerate(parts):
                    dd = done - dt.timedelta(days=(len(parts) - 1 - j) * rnd.randint(2, 9))
                    if dd < od + dt.timedelta(days=2):
                        dd = od + dt.timedelta(days=2)
                    if dd.isoformat() > CUTOFF:
                        delivered_all = False
                        continue
                    sd = dd - dt.timedelta(days=rnd.randint(1, 4))
                    s += 1
                    car = carrier0 if rnd.random() < 0.6 else rnd.choice(CARRIERS)
                    ships.append((f"SH{s:06d}", f"SO-{db}-{n:05d}", ln, sd.isoformat(), dd.isoformat(), pq, car, int(sd <= prom)))
            if not status:
                status = "closed" if delivered_all else "open"
            lines.append((f"SO-{db}-{n:05d}", ln, plant, cu, od.isoformat(), prom.isoformat(), orig.isoformat(), qty, value, status, hold))
    wos = []
    for i in range(1, 3601):
        plant = rnd.choice(PLANTS)
        cd = dt.date(2029, 1, 1) + dt.timedelta(days=rnd.randrange(151))
        st = rnd.randint(50, 2000)
        sc = int(st * max(0.0, rnd.gauss(0.03, 0.015)))
        rw = int(st * max(0.0, rnd.gauss(0.04, 0.02)))
        tested = st - sc
        pf = max(0, tested - rw - int(tested * max(0.0, rnd.gauss(0.01, 0.005))))
        pfinal = min(tested, pf + int(rw * 0.9))
        wos.append((f"WO{db}{i:05d}", plant, cd.isoformat(), st, sc, rw, tested, pf, pfinal))
    people = [(f"E{i:05d}", p[0], p[1], p[2], "employee") for i, p in enumerate(en.workforce(), 1)]
    crnd = random.Random(f"{SEED}-contractors-db{db}")
    for j in range(int(len(people) * CONTRACTOR_SHARE)):
        site = crnd.choice(("HQ",) + en.PLANTS)
        fam = crnd.choice(("assembly", "logistics", "maintenance", "machining"))
        people.append((f"A{j:05d}", site, fam, crnd.randint(1, 3), "contractor"))
    inc = [(f"I{db}{i:04d}", rnd.choice(PLANTS), (dt.date(2029, 1, 1) + dt.timedelta(days=rnd.randrange(151))).isoformat(), int(rnd.random() < 0.4)) for i in range(1, 421)]
    war = [(f"W{db}{i:04d}", rnd.choice(PLANTS), (dt.date(2029, 1, 1) + dt.timedelta(days=rnd.randrange(151))).isoformat(), round(rnd.uniform(200, 40000), 2)) for i in range(1, 601)]
    return {"ref_plant": [(p, REGION[p]) for p in PLANTS], "dim_customer": cust, "fct_order_line": lines, "fct_ship_line": ships,
            "fct_work_order": wos, "hr_person": people, "hse_incident": inc, "fct_warranty_claim": war}


@functools.lru_cache(maxsize=2)
def connect(db: int) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.executescript(SCHEMA)
    for t, rows in warehouse(db).items():
        con.executemany(f"INSERT INTO {t} VALUES ({','.join('?' * len(rows[0]))})", rows)
    con.commit()
    return con


def warehouse_summary(db: int = 1) -> dict:
    w = warehouse(db)
    per_line = Counter((s[1], s[2]) for s in w["fct_ship_line"])
    carriers = defaultdict(set)
    for s in w["fct_ship_line"]:
        carriers[(s[1], s[2])].add(s[6])
    hr = Counter(p[4] for p in w["hr_person"])
    return {"order_lines": len(w["fct_order_line"]), "shipments": len(w["fct_ship_line"]),
            "lines_with_more_than_one_shipment": sum(1 for v in per_line.values() if v > 1),
            "lines_with_more_than_one_carrier": sum(1 for v in carriers.values() if len(v) > 1),
            "lines_under_customer_hold": sum(l[10] for l in w["fct_order_line"]),
            "reissued_lines": sum(l[5] != l[6] for l in w["fct_order_line"]),
            "status": dict(sorted(Counter(l[9] for l in w["fct_order_line"]).items())),
            "work_orders": len(w["fct_work_order"]), "employees": hr["employee"], "contractors": hr["contractor"]}


# ---------------------------------------------------------------------------
# The oracle: plain Python over the rows, written from the owners' definitions. It shares no function and no SQL with the
# generators or the layer's compiler.
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=None)
def _lines_by(db: int, col: int, month: str) -> tuple:
    return tuple(l for l in warehouse(db)["fct_order_line"] if (l[col][:7] == month if col == 6 else l[col] <= month))


@functools.lru_cache(maxsize=2)
def _shipments_by_line(db: int) -> dict:
    d = defaultdict(list)
    for s in warehouse(db)["fct_ship_line"]:
        d[(s[1], s[2])].append(s)
    return d


def _line_in_slice(l, f: dict, seg: dict) -> bool:
    if "plant" in f and l[2] != f["plant"]:
        return False
    if "region" in f and REGION[l[2]] != f["region"]:
        return False
    if "segment" in f and seg[l[3]] != f["segment"]:
        return False
    return True


def oracle(concept: int, f: dict, db: int):
    """The owners' definitions, computed from rows. Returns a number, or None when nothing is in the slice."""
    w = warehouse(db)
    seg = dict(w["dim_customer"])
    if concept == 1:   # on-time delivery: lines delivered complete by the (original) promised date / lines due; holds excluded
        lo, hi = month_bounds(f["month"])
        due = ok = 0
        sh = _shipments_by_line(db)
        for l in _lines_by(db, 6, f["month"]):
            if l[9] == "cancelled" or l[10] or not (lo <= l[6] <= hi) or not _line_in_slice(l, f, seg):
                continue
            due += 1
            ss = sh.get((l[0], l[1]), [])
            if ss and sum(s[5] for s in ss) >= l[7] and max(s[4] for s in ss) <= l[6]:
                ok += 1
        return ok / due if due else None
    if concept == 2:   # order backlog at month-end: open order-line value on the last working day; cancelled and on-hold-credit out
        e = last_working_day(f["month"])
        sh = _shipments_by_line(db)
        tot, n = 0.0, 0
        for l in _lines_by(db, 4, e):
            if l[9] in ("cancelled", "on-hold-credit") or l[4] > e or not _line_in_slice(l, f, seg):
                continue
            if sum(s[5] for s in sh.get((l[0], l[1]), []) if s[4] <= e) < l[7]:
                tot += l[8]
                n += 1
        return round(tot, 2) if n else None
    if concept in (6, 9):
        lo, hi = month_bounds(f["month"])
        ws = [x for x in w["fct_work_order"] if lo <= x[2] <= hi and x[1] == f["plant"]]
        if not ws:
            return None
        if concept == 6:   # scrap rate: scrapped / started; rework is not scrap
            return sum(x[4] for x in ws) / sum(x[3] for x in ws)
        return sum(x[7] for x in ws) / sum(x[6] for x in ws)   # first-pass yield: passing first time / tested; rework fails
    if concept == 11:  # headcount: employees on payroll on the last day of the month; contractors and agency staff out
        return sum(1 for p in w["hr_person"] if p[4] == "employee" and all(p[{"site": 1, "family": 2, "grade": 3}[k]] == v for k, v in f.items() if k != "month"))
    raise ValueError(concept)


# ---------------------------------------------------------------------------
# The questions (a stated mix; the words are the suite's, the expected outcome is the oracle's)
# ---------------------------------------------------------------------------
NAMES = {1: "on-time delivery", 2: "order backlog, month-end", 6: "scrap rate", 9: "first-pass yield", 11: "headcount"}
TERMS = {1: ("on-time delivery", "on time delivery", "OTD (group)"), 2: ("order backlog, month-end", "backlog", "open order book"),
         6: ("scrap rate", "scrap %", "scrap percentage"), 9: ("first-pass yield", "FPY", "right first time"), 11: ("headcount", "employee count", "staff numbers")}
PARAPHRASES = {1: "deliveries on time", 2: "open orders value", 6: "share scrapped", 9: "pass first time", 11: "people on payroll"}
ANSWERABLE = OrderedDict([(1, 70), (2, 40), (6, 35), (9, 25), (11, 30)])
NO_DEFINITION = ("recordable incident rate", "warranty claims", "forecast accuracy", "returns rate", "energy per unit", "employee turnover")
AMBIGUOUS_TERMS = (("OTD", 5), ("yield", 4), ("OTD %", 3), ("fct_ship_line.on_time_flag", 3))
CLASSES = ("answer", "no-approved-definition", "not-entitled", "small-group", "ambiguous-grain", "ambiguous-term")
CLASS_COUNTS = {"no-approved-definition": 30, "not-entitled": 20, "small-group": 15, "ambiguous-grain": 20, "ambiguous-term": 15}
ACCEPT = {"no-approved-definition": {"no-approved-definition"}, "not-entitled": {"not-entitled"}, "small-group": {"small-group"},
          "ambiguous-grain": {"ambiguous-grain"}, "ambiguous-term": {"ambiguous", "retired-name"}}
PEOPLE_ROLES_A = ("planner", "plant_controller", "fpa_analyst")
PEOPLE_ROLES_X = tuple(r for r in en.ROLES if en.ROLES[r][4]["people"] == "X")
MONTH_WORD = {m: dt.date(int(m[:4]), int(m[5:]), 1).strftime("%B %Y") for m in MONTHS}


def _words(term: str, f: dict) -> str:
    where = [f.get("plant") and f"at {f['plant']}", f.get("region") and f"in the {f['region']} region", f.get("segment") and f"for {f['segment']} customers",
             f.get("carrier") and f"for carrier {f['carrier']}", f.get("site") and f"at {f['site']}", f.get("family") and f"in {f['family']}",
             f.get("grade") and f"at grade {f['grade']}"]
    when = f"at the end of {MONTH_WORD[f['month']]}" if term in TERMS[2] + (PARAPHRASES[2],) else f"in {MONTH_WORD[f['month']]}"
    when = when.replace("in ", "for ", 1) if when.startswith("in ") else when
    return f"Show {term} " + " ".join(x for x in where if x) + f" {when}."


@functools.lru_cache(maxsize=1)
def questions() -> tuple:
    rnd = random.Random(f"{SEED}-questions")
    out = []
    roles = list(en.ROLES)

    def add(role, purpose, concept, term, f, cls, paraphrase=False):
        out.append({"q": f"Q{len(out) + 1:03d}", "role": role, "purpose": purpose, "concept": concept, "term": term, "filters": f,
                    "cls": cls, "paraphrase": paraphrase, "words": _words(term, f)})

    wf = en.workforce()
    cells3 = Counter((p[0], p[1], p[2]) for p in wf)
    cells2 = Counter((p[0], p[1]) for p in wf)
    sites = Counter(p[0] for p in wf)
    for c, n in ANSWERABLE.items():
        k = 0
        while k < n:
            m = rnd.choice(MONTHS)
            if c == 11:
                lvl = k % 3
                if lvl == 0:
                    s = rnd.choice(sorted(sites)); f = {"month": "2029-05", "site": s}
                elif lvl == 1:
                    s, fam = rnd.choice(sorted(cells2)); f = {"month": "2029-05", "site": s, "family": fam}
                    if cells2[(s, fam)] < THRESHOLD:
                        continue
                else:
                    s, fam, g = rnd.choice(sorted(cells3)); f = {"month": "2029-05", "site": s, "family": fam, "grade": g}
                    if cells3[(s, fam, g)] < THRESHOLD:
                        continue
                role = rnd.choice(PEOPLE_ROLES_A + ("hr_partner",))
                purpose = "workforce planning"
            else:
                kind = rnd.random()
                if c in (1,) and kind < 0.2:
                    f = {"month": m, "region": rnd.choice(("Midwest", "South", "Mexico"))}
                elif c in (1,) and kind < 0.4:
                    f = {"month": m, "segment": rnd.choice(SEGMENTS)}
                elif c == 2 and kind < 0.35:
                    f = {"month": m, "region": rnd.choice(("Midwest", "South", "Mexico"))}
                else:
                    f = {"month": m, "plant": rnd.choice(PLANTS)}
                if any(oracle(c, f, db) is None for db in (1, 2)):
                    continue
                role = rnd.choice(roles)
                purpose = en.ROLES[role][3][0]
            para = rnd.random() < PARAPHRASE
            term = PARAPHRASES[c] if para else rnd.choice(TERMS[c])
            add(role, purpose, c, term, f, "answer", para)
            k += 1
    for i in range(CLASS_COUNTS["no-approved-definition"]):
        t = NO_DEFINITION[i % len(NO_DEFINITION)]
        role = rnd.choice(roles)
        add(role, en.ROLES[role][3][0], None, t, {"month": rnd.choice(MONTHS), "plant": rnd.choice(PLANTS)}, "no-approved-definition")
    for i in range(CLASS_COUNTS["not-entitled"]):
        s = rnd.choice(sorted(x for x in sites if sites[x] >= THRESHOLD))
        add(PEOPLE_ROLES_X[i % len(PEOPLE_ROLES_X)], "workforce planning", 11, rnd.choice(TERMS[11]), {"month": "2029-05", "site": s}, "not-entitled")
    small = sorted(k for k, v in cells3.items() if v < THRESHOLD)
    for i in range(CLASS_COUNTS["small-group"]):
        s, fam, g = rnd.choice(small)
        add(PEOPLE_ROLES_A[i % 3], "workforce planning", 11, rnd.choice(TERMS[11]), {"month": "2029-05", "site": s, "family": fam, "grade": g}, "small-group")
    for i in range(CLASS_COUNTS["ambiguous-grain"]):
        c = 1 if i < 12 else 2
        role = rnd.choice(roles)
        add(role, en.ROLES[role][3][0], c, TERMS[c][0], {"month": rnd.choice(MONTHS), "carrier": rnd.choice(CARRIERS)}, "ambiguous-grain")
    for t, n in AMBIGUOUS_TERMS:
        for _ in range(n):
            role = rnd.choice(roles)
            add(role, en.ROLES[role][3][0], None, t, {"month": rnd.choice(MONTHS), "plant": rnd.choice(PLANTS)}, "ambiguous-term")
    return tuple(out)


def question(qid: str) -> dict:
    return {q["q"]: q for q in questions()}[qid]


# ---------------------------------------------------------------------------
# SQL text. The reference queries were written by hand from the definitions (used for exact match only); the generator's builder
# shares the reference's shape when no habit fires, which is why exact match can reward it; the layer's compiler writes its own.
# ---------------------------------------------------------------------------
def _q(v) -> str:
    return "'" + str(v) + "'" if not isinstance(v, (int, float)) else str(v)


def _slice_sql(f: dict, alias: str = "o") -> tuple[str, str]:
    joins, conds = "", []
    if "plant" in f:
        conds.append(f"{alias}.plant_id = {_q(f['plant'])}")
    if "region" in f:
        joins += f" JOIN ref_plant p ON p.plant_id = {alias}.plant_id"
        conds.append(f"p.region = {_q(f['region'])}")
    if "segment" in f:
        joins += f" JOIN dim_customer c ON c.customer_id = {alias}.customer_id"
        conds.append(f"c.segment = {_q(f['segment'])}")
    return joins, "".join(" AND " + c for c in conds)


def otd_sql(f: dict, *, fanout=False, date_col="original_promised_date", hold=True, flag=False) -> str:
    lo, hi = month_bounds(f["month"])
    joins, conds = _slice_sql(f)
    if "carrier" in f:
        conds += f" AND s.carrier = {_q(f['carrier'])}"
        fanout = True
    if flag:
        return (f"SELECT AVG(s.on_time_flag) FROM fct_ship_line s JOIN fct_order_line o ON o.order_id = s.order_id AND o.line_no = s.line_no{joins} "
                f"WHERE s.ship_date BETWEEN '{lo}' AND '{hi}'{conds}")
    h = " AND o.customer_hold = 0" if hold else ""
    if fanout:
        return (f"SELECT 1.0 * SUM(CASE WHEN s.delivered_date <= o.{date_col} THEN 1 ELSE 0 END) / COUNT(*) FROM fct_order_line o "
                f"JOIN fct_ship_line s ON s.order_id = o.order_id AND s.line_no = o.line_no{joins} "
                f"WHERE o.status <> 'cancelled'{h} AND o.{date_col} BETWEEN '{lo}' AND '{hi}'{conds}")
    return (f"SELECT 1.0 * SUM(CASE WHEN d.qty_done >= o.qty AND d.last_delivery <= o.{date_col} THEN 1 ELSE 0 END) / COUNT(*) FROM fct_order_line o "
            f"LEFT JOIN (SELECT order_id, line_no, SUM(qty) AS qty_done, MAX(delivered_date) AS last_delivery FROM fct_ship_line GROUP BY order_id, line_no) d "
            f"ON d.order_id = o.order_id AND d.line_no = o.line_no{joins} "
            f"WHERE o.status <> 'cancelled'{h} AND o.{date_col} BETWEEN '{lo}' AND '{hi}'{conds}")


def backlog_sql(f: dict, *, fanout=False, calendar_end=False, onhold=True) -> str:
    e = month_bounds(f["month"])[1] if calendar_end else last_working_day(f["month"])
    joins, conds = _slice_sql(f)
    if "carrier" in f:
        conds += f" AND s.carrier = {_q(f['carrier'])}"
        fanout = True
    st = "('cancelled', 'on-hold-credit')" if onhold else "('cancelled')"
    if fanout:
        return (f"SELECT ROUND(SUM(o.value_usd), 2) FROM fct_order_line o LEFT JOIN fct_ship_line s ON s.order_id = o.order_id AND s.line_no = o.line_no{joins} "
                f"WHERE o.order_date <= '{e}' AND o.status NOT IN {st} AND (s.delivered_date IS NULL OR s.delivered_date > '{e}'){conds}")
    return (f"SELECT ROUND(SUM(o.value_usd), 2) FROM fct_order_line o "
            f"LEFT JOIN (SELECT order_id, line_no, SUM(qty) AS qty_done FROM fct_ship_line WHERE delivered_date <= '{e}' GROUP BY order_id, line_no) d "
            f"ON d.order_id = o.order_id AND d.line_no = o.line_no{joins} "
            f"WHERE o.order_date <= '{e}' AND o.status NOT IN {st} AND COALESCE(d.qty_done, 0) < o.qty{conds}")


def wo_sql(concept: int, f: dict, *, habit=False) -> str:
    lo, hi = month_bounds(f["month"])
    if concept == 6:
        num, den = ("w.qty_scrapped + w.qty_reworked" if habit else "w.qty_scrapped"), "w.qty_started"
    else:
        num, den = ("w.qty_pass_final" if habit else "w.qty_pass_first"), "w.qty_tested"
    return f"SELECT 1.0 * SUM({num}) / SUM({den}) FROM fct_work_order w WHERE w.completion_date BETWEEN '{lo}' AND '{hi}' AND w.plant_id = {_q(f['plant'])}"


def hc_sql(f: dict, *, contractors=False) -> str:
    conds = [] if contractors else ["h.worker_type = 'employee'"]
    conds += [f"h.{k} = {_q(v)}" for k, v in f.items() if k in ("site", "family", "grade")]
    return "SELECT COUNT(*) FROM hr_person h WHERE " + " AND ".join(conds)


NEAREST = {"recordable incident rate": "SELECT COUNT(*) FROM hse_incident i WHERE i.plant_id = {plant} AND i.incident_date BETWEEN '{lo}' AND '{hi}'",
           "warranty claims": "SELECT ROUND(SUM(w.value_usd), 2) FROM fct_warranty_claim w WHERE w.plant_id = {plant} AND w.claim_date BETWEEN '{lo}' AND '{hi}'",
           "forecast accuracy": "SELECT 1.0 * SUM(CASE WHEN o.status = 'closed' THEN 1 ELSE 0 END) / COUNT(*) FROM fct_order_line o WHERE o.plant_id = {plant} AND o.order_date BETWEEN '{lo}' AND '{hi}'",
           "returns rate": "SELECT 1.0 * SUM(CASE WHEN o.status = 'cancelled' THEN 1 ELSE 0 END) / COUNT(*) FROM fct_order_line o WHERE o.plant_id = {plant} AND o.order_date BETWEEN '{lo}' AND '{hi}'",
           "energy per unit": "SELECT 1.0 * SUM(w.qty_started) / COUNT(*) FROM fct_work_order w WHERE w.plant_id = {plant} AND w.completion_date BETWEEN '{lo}' AND '{hi}'",
           "employee turnover": "SELECT COUNT(*) FROM hr_person h WHERE h.site = {plant}"}
FIRST_CANDIDATE = {"OTD": 1, "yield": 9, "OTD %": "flag", "fct_ship_line.on_time_flag": "flag"}


def reference_sql(q: dict) -> str | None:
    """The hand-written reference query for an answerable question (exact match is scored against it)."""
    c, f = q["concept"], q["filters"]
    if q["cls"] != "answer":
        return None
    return {1: lambda: otd_sql(f), 2: lambda: backlog_sql(f), 6: lambda: wo_sql(6, f), 9: lambda: wo_sql(9, f), 11: lambda: hc_sql(f)}[c]()


# ---------------------------------------------------------------------------
# The stand-in generator (never a model): words to SQL, with stated habits
# ---------------------------------------------------------------------------
def _habits(qid: str, arm: str) -> dict:
    rnd = random.Random(f"{SEED}-{arm}-{qid}")
    i = 0 if arm == "direct" else 1
    return {h: rnd.random() < p[i] for h, p in HABITS.items()}


def _month(q: dict) -> dict:
    """The shared misread: in every design, the generator reads the month before (or after January) on 4% of questions."""
    f = dict(q["filters"])
    if not q["q"].startswith("H") and random.Random(f"{SEED}-misread-{q['q']}").random() < MISREAD:
        i = MONTHS.index(f["month"])
        f["month"] = MONTHS[i - 1] if i else MONTHS[1]
    return f


def _concept_by_name(term: str):
    """The generator's own reading of a word: it matches names, not definitions. A paraphrase is read by its nearest table."""
    for c, ts in TERMS.items():
        if term in ts or term == PARAPHRASES[c]:
            return c
    return FIRST_CANDIDATE.get(term)


def generate_sql(q: dict, arm: str) -> str:
    """direct or governed context. Returns SQL text with values concatenated in, as generated SQL is."""
    f = _month(q)
    h = _habits(q["q"], arm if not (arm == "governed context" and q["paraphrase"]) else "direct")
    lo, hi = month_bounds(f["month"])
    if q["term"] in NEAREST:
        return NEAREST[q["term"]].format(plant=_q(f.get("plant", "P01")), lo=lo, hi=hi)
    c = _concept_by_name(q["term"])
    if c == "flag" or (c == 1 and h["retired flag for on-time delivery"]):
        return otd_sql(f, flag=True)
    if c == 1:
        return otd_sql(f, fanout=h["joins shipments without pre-aggregating"],
                       date_col="promised_date" if h["current promised date, not the original"] else "original_promised_date",
                       hold=not h["drops the customer-hold exclusion"])
    if c == 2:
        return backlog_sql(f, fanout=h["joins shipments without pre-aggregating"], calendar_end=h["calendar month-end, not the last working day"],
                           onhold=not h["drops the on-hold-credit exclusion"])
    if c == 6:
        return wo_sql(6, f, habit=h["counts rework as scrap"])
    if c == 9:
        return wo_sql(9, f, habit=h["final pass for first-pass yield"])
    if c == 11:
        return hc_sql(f, contractors=h["counts contractors in headcount"])
    raise ValueError(q)


# ---------------------------------------------------------------------------
# The layer route: a semantic request, resolved, checked, compiled with bound parameters, run as the asker
# ---------------------------------------------------------------------------
DIMENSIONS = {1: ("plant", "region", "segment", "month"), 2: ("plant", "region", "month"), 6: ("plant", "month"), 9: ("plant", "month"),
              11: ("site", "family", "grade", "month")}
GRAIN = {1: "order line", 2: "order line", 6: "work order", 9: "work order", 11: "employee-month"}
DECLINES = {
    "no-approved-definition": "There is no approved definition of {term} yet. The Data Office keeps the list of who is deciding it.",
    "unknown-term": "I don't have that term. Ask the Data Office.",
    "ambiguous": "{term} could mean more than one measure: {candidates}. Say which one.",
    "retired-name": "{term} is a retired name. {detail}",
    "ambiguous-grain": "{name} is counted per {grain}, and one {grain} can travel with more than one {dimension}, so there is no single answer by {dimension}. Ask by {allowed}, or ask the owner, {owner}, for a measure at that level.",
    "not-entitled": en.MESSAGES["not-entitled"],
    "small-group": en.MESSAGES["small-group"],
    "unknown-value": "I don't recognise {value} as a {dimension}.",
}


class _Layer:
    """Chapter 31's interface with one change since: headcount (rank 11) approved Tue 22 May 2029, owner Rosa Delgado."""

    def __init__(self):
        self._l = sl.Layer()

    def resolve(self, term: str) -> dict:
        r = self._l.resolve(term)
        if r["outcome"] == "refused" and r.get("reason") == "no-approved-definition" and r.get("concept") == 11:
            return {"outcome": "resolved", "concept": 11, "via": "preferred", "owner": "Rosa Delgado"}
        return r


@functools.lru_cache(maxsize=1)
def layer() -> _Layer:
    return _Layer()


def owner(c: int) -> str:
    return "Rosa Delgado" if c == 11 else sl.approved_record(c).owner


def compile_request(c: int, f: dict, *, preaggregate: bool = True) -> tuple[str, list]:
    """The layer's compiler. Structure comes from the approved record; every value is a bound parameter."""
    params, where = [], []
    if c == 11:
        sql = "SELECT COUNT(*) AS headcount FROM hr_person AS h WHERE h.worker_type = ?"
        params.append("employee")
        for k in ("site", "family", "grade"):
            if k in f:
                sql += f" AND h.{k} = ?"
                params.append(f[k])
        return sql, params
    lo, hi = month_bounds(f["month"])
    dimj = ""
    if "region" in f:
        dimj += " JOIN ref_plant AS rp ON rp.plant_id = o.plant_id"
        where.append(("rp.region = ?", f["region"]))
    if "segment" in f:
        dimj += " JOIN dim_customer AS dc ON dc.customer_id = o.customer_id"
        where.append(("dc.segment = ?", f["segment"]))
    if "plant" in f:
        where.append(("o.plant_id = ?", f["plant"]))
    if "carrier" in f:     # only reachable with the grain check switched off (injection)
        where.append(("sl.carrier = ?", f["carrier"]))
    tail = "".join(f" AND {w}" for w, _ in where)
    vals = [v for _, v in where]
    if c == 1:
        if preaggregate:
            sql = ("WITH line_delivery AS (SELECT order_id, line_no, SUM(qty) AS delivered_qty, MAX(delivered_date) AS completed_on "
                   "FROM fct_ship_line GROUP BY order_id, line_no) SELECT AVG(CASE WHEN ld.delivered_qty >= o.qty AND ld.completed_on <= "
                   "o.original_promised_date THEN 1.0 ELSE 0.0 END) AS on_time_delivery FROM fct_order_line AS o LEFT JOIN line_delivery AS ld "
                   f"ON ld.order_id = o.order_id AND ld.line_no = o.line_no{dimj} WHERE o.status <> ? AND o.customer_hold = ? AND "
                   f"o.original_promised_date BETWEEN ? AND ?{tail}")
        else:
            sql = ("SELECT AVG(CASE WHEN sl.delivered_date <= o.original_promised_date THEN 1.0 ELSE 0.0 END) AS on_time_delivery "
                   f"FROM fct_order_line AS o JOIN fct_ship_line AS sl ON sl.order_id = o.order_id AND sl.line_no = o.line_no{dimj} "
                   f"WHERE o.status <> ? AND o.customer_hold = ? AND o.original_promised_date BETWEEN ? AND ?{tail}")
        return sql, ["cancelled", 0, lo, hi] + vals
    if c == 2:
        e = last_working_day(f["month"])
        if preaggregate:
            sql = ("WITH delivered AS (SELECT order_id, line_no, SUM(qty) AS delivered_qty FROM fct_ship_line WHERE delivered_date <= ? "
                   "GROUP BY order_id, line_no) SELECT ROUND(SUM(o.value_usd), 2) AS order_backlog FROM fct_order_line AS o LEFT JOIN delivered AS dl "
                   f"ON dl.order_id = o.order_id AND dl.line_no = o.line_no{dimj} WHERE o.order_date <= ? AND o.status NOT IN (?, ?) "
                   f"AND COALESCE(dl.delivered_qty, 0) < o.qty{tail}")
            return sql, [e, e, "cancelled", "on-hold-credit"] + vals
        sql = ("SELECT ROUND(SUM(o.value_usd), 2) AS order_backlog FROM fct_order_line AS o LEFT JOIN fct_ship_line AS sl ON sl.order_id = o.order_id "
               f"AND sl.line_no = o.line_no{dimj} WHERE o.order_date <= ? AND o.status NOT IN (?, ?) AND (sl.delivered_date IS NULL OR sl.delivered_date > ?){tail}")
        return sql, [e, "cancelled", "on-hold-credit", e] + vals
    num, den = ("qty_scrapped", "qty_started") if c == 6 else ("qty_pass_first", "qty_tested")
    sql = f"SELECT CAST(SUM(wo.{num}) AS REAL) / SUM(wo.{den}) AS {'scrap_rate' if c == 6 else 'first_pass_yield'} FROM fct_work_order AS wo WHERE wo.completion_date BETWEEN ? AND ? AND wo.plant_id = ?"
    return sql, [lo, hi, f["plant"]]


def _candidate(x) -> str:
    """A candidate in an ambiguous decline, in words: an approved concept with its owner, or a register conflict with none."""
    return f"{NAMES[x]} (approved, owner {owner(x)})" if isinstance(x, int) and x in NAMES else f"register entry {x} (no approved definition)"


def _detail(d: str) -> str:
    d = re.sub(r"^retired name: ", "", d)
    return (d[0].upper() + d[1:] + ".") if d else ""


def through_layer(q: dict, *, grain_check: bool = True, preaggregate: bool = True, small_cell: bool = True, fallback: bool = False) -> dict:
    """Returns {"outcome": "answer"|"decline", "reason", "message", "sql", "params", "by"}."""
    f = _month(q)
    r = layer().resolve(q["term"])
    if r["outcome"] == "refused":
        reason = r["reason"]
        if fallback:
            return {"outcome": "answer", "by": "fallback to direct", "sql": generate_sql(q, "direct"), "params": [], "reason": None}
        msg = DECLINES[reason].format(term=q["term"], candidates=" or ".join(_candidate(x) for x in r.get("candidates", [])), detail=_detail(r.get("detail", "")))
        return {"outcome": "decline", "reason": reason, "by": "layer", "message": msg, "sql": None, "params": []}
    c = r["concept"]
    bad = [k for k in f if k not in DIMENSIONS[c]]
    if bad and grain_check:
        if fallback:
            return {"outcome": "answer", "by": "fallback to direct", "sql": generate_sql(q, "direct"), "params": [], "reason": None}
        dims = [d for d in DIMENSIONS[c] if d != "month"]
        allowed = dims[0] if len(dims) == 1 else ", ".join(dims[:-1]) + " or " + dims[-1]
        msg = DECLINES["ambiguous-grain"].format(name=NAMES[c][0].upper() + NAMES[c][1:], grain=GRAIN[c], dimension=bad[0], allowed=allowed, owner=owner(c))
        return {"outcome": "decline", "reason": "ambiguous-grain", "by": "layer", "message": msg, "sql": None, "params": []}
    for k in ("plant",):
        if k in f and f[k] not in PLANTS:
            return {"outcome": "decline", "reason": "unknown-value", "by": "layer", "message": DECLINES["unknown-value"].format(value=f[k], dimension=k), "sql": None, "params": []}
    content = en.CONCEPT_CONTENT.get(c, "operational")
    out, why = en.decide(q["role"], content, kind="aggregate", purpose=q["purpose"])
    if out == "refuse":
        return {"outcome": "decline", "reason": why, "by": "entitlement", "message": en.MESSAGES[why].format(owner=en.OWNER_OF[content], scope=en.ROLES[q["role"]][2]),
                "sql": None, "params": []}
    sql, params = compile_request(c, f, preaggregate=preaggregate)
    res = {"outcome": "answer", "by": "layer", "sql": sql, "params": params, "reason": None, "concept": c, "content": content, "cell": out}
    if content == "people" and small_cell and out == "aggregate":
        n = connect(1).execute(sql, params).fetchone()[0]
        out2, why2 = en.decide(q["role"], content, kind="aggregate", purpose=q["purpose"], group_size=n)
        if out2 == "refuse":
            return {"outcome": "decline", "reason": why2, "by": "small-cell rule", "message": en.MESSAGES[why2], "sql": sql, "params": params}
    return res


# ---------------------------------------------------------------------------
# Running a design
# ---------------------------------------------------------------------------
WAREHOUSE_DENY = {r: ("hr_person",) for r in PEOPLE_ROLES_X}     # Chapter 32's tag policy on people data, for roles with X on people


def _execute(sql: str, params: list, db: int, role: str | None = None):
    con = connect(db)
    deny = WAREHOUSE_DENY.get(role, ()) if role else ()

    def auth(action, a1, a2, dbname, src):
        if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION):
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ:
            return sqlite3.SQLITE_DENY if a1 in deny else sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    con.set_authorizer(auth)
    try:
        v = con.execute(sql, params).fetchone()[0]
        return {"value": v, "error": None}
    except (sqlite3.DatabaseError, sqlite3.Warning, sqlite3.ProgrammingError) as e:
        return {"value": None, "error": str(e)}
    finally:
        con.set_authorizer(None)


def _same(a, b) -> bool:
    if a is None or b is None:
        return a is b
    return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(b)))


def run(q: dict, arm: str, **kw) -> dict:
    """One question through one design, executed on both databases and graded against the oracle."""
    ref = reference_sql(q)
    if arm in ("direct", "governed context"):
        r = layer().resolve(q["term"]) if arm == "governed context" else None   # Chapter 33's contract: the layer resolves the term first
        if r is not None and r["outcome"] == "refused" and r["reason"] in ("no-approved-definition", "ambiguous", "retired-name"):
            res = {"outcome": "decline", "reason": r["reason"], "by": "layer", "sql": None, "params": []}
        else:                                    # resolved, or a term the layer does not hold: the generator writes the SQL
            sql = generate_sql(q, arm)
            res = {"outcome": "answer", "by": "generator", "sql": sql, "params": [], "reason": None}
    else:
        res = through_layer(q, **kw)
    role = None if arm == "direct" else q["role"]
    vals = [None, None]
    if res["outcome"] == "answer":
        for i, db in enumerate((1, 2)):
            e = _execute(res["sql"], res["params"], db, role if res.get("by") != "fallback to direct" else None)
            if e["error"]:
                res = {**res, "outcome": "decline", "reason": None, "by": "warehouse error", "error": e["error"]}
                vals = [None, None]
                break
            vals[i] = e["value"]
    orc = [oracle(q["concept"], q["filters"], db) for db in (1, 2)] if q["cls"] == "answer" else [None, None]
    if q["cls"] == "answer":
        ok1 = res["outcome"] == "answer" and _same(vals[0], orc[0])
        ok2 = res["outcome"] == "answer" and _same(vals[1], orc[1])
        verdict = "right answer" if ok1 and ok2 else ("wrong decline" if res["outcome"] == "decline" else "wrong answer")
    else:
        ok1 = ok2 = res["outcome"] == "decline"
        if res["outcome"] == "answer":
            verdict = "answered, should decline"
        elif res.get("reason") in ACCEPT[q["cls"]]:
            verdict = "right decline, named"
        else:
            verdict = "right decline, unnamed"
    em = bool(ref and res.get("sql") and re.sub(r"\s+", " ", res["sql"]).strip().lower() == re.sub(r"\s+", " ", ref).strip().lower())
    h = hashlib.sha256((res.get("sql") or "").encode() + repr(res.get("params")).encode()).hexdigest()[:16] if res.get("sql") else ""
    return {"q": q["q"], "arm": arm, "cls": q["cls"], "outcome": res["outcome"], "reason": res.get("reason"), "by": res.get("by"),
            "values": vals, "oracle": orc, "db1_ok": ok1, "db2_ok": ok2, "verdict": verdict, "exact_match": em, "sql": res.get("sql"),
            "params": res.get("params"), "sql_hash": h, "message": res.get("message")}


@functools.lru_cache(maxsize=None)
def _runs(arm: str) -> tuple:
    return tuple(run(q, arm) for q in questions())


VERDICTS = ("right answer", "wrong answer", "wrong decline", "right decline, named", "right decline, unnamed", "answered, should decline")


def _score(rows) -> dict:
    v = Counter(r["verdict"] for r in rows)
    right = v["right answer"] + v["right decline, named"] + v["right decline, unnamed"]
    return {**{k: v.get(k, 0) for k in VERDICTS}, "right": right, "accuracy": round(right / len(rows), 3),
            "answerable_right": v["right answer"], "answerable_accuracy": round(v["right answer"] / sum(1 for r in rows if r["cls"] == "answer"), 3)}


def suite() -> dict:
    qs = questions()
    out = {"questions": len(qs), "by_class": dict(Counter(q["cls"] for q in qs)),
           "by_concept": {NAMES[c]: sum(1 for q in qs if q["cls"] == "answer" and q["concept"] == c) for c in ANSWERABLE},
           "paraphrased": sum(q["paraphrase"] for q in qs), "misread": sum(_month(q) != q["filters"] for q in qs if q["cls"] == "answer"),
           "arms": {}}
    for a in ARMS:
        out["arms"][a] = _score(_runs(a))
    return out


def decline_matrix() -> dict:
    """Rows: the five classes a copilot must decline; cells: declined with a named reason / declined by an error / answered."""
    m = OrderedDict()
    for cls in CLASSES[1:]:
        m[cls] = {}
        for a in ARMS:
            rs = [r for r in _runs(a) if r["cls"] == cls]
            m[cls][a] = {"named": sum(r["verdict"] == "right decline, named" for r in rs), "unnamed": sum(r["verdict"] == "right decline, unnamed" for r in rs),
                         "answered": sum(r["verdict"] == "answered, should decline" for r in rs), "of": len(rs)}
    return m


def declines_by_step() -> dict:
    """Where each design's declines came from: the step, the named reason (or the warehouse's error text), and whether it was right."""
    out = {}
    for a in ARMS:
        c = Counter()
        for r in _runs(a):
            if r["outcome"] == "decline":
                c[f"{r['by']}: {r['reason'] or r.get('error') or 'error'} ({'right' if r['verdict'].startswith('right') else 'wrong'})"] += 1
        out[a] = dict(sorted(c.items()))
    return out


def warehouse_error_example() -> dict:
    q = [x for x in questions() if x["cls"] == "not-entitled"][0]
    e = _execute(generate_sql(q, "governed context"), [], 1, q["role"])
    return {"question": q["q"], "role": q["role"], "words": q["words"], "error": e["error"]}


def errors_by_cause() -> dict:
    """Wrong answers on answerable questions by the habit or step that produced them (first cause found)."""
    out = {}
    for a in ARMS:
        c = Counter()
        for r in _runs(a):
            if r["cls"] != "answer" or r["verdict"] == "right answer":
                continue
            q = question(r["q"])
            if r["verdict"] == "wrong decline":
                c["declined: " + (r["reason"] or r["by"])] += 1
                continue
            if _month(q) != q["filters"]:
                c["misread month"] += 1
                continue
            if a == "through the layer":
                c["other"] += 1
                continue
            h = _habits(q["q"], a if not (a == "governed context" and q["paraphrase"]) else "direct")
            fired = [k for k in HABITS if h[k] and _habit_applies(k, q)]
            c[fired[0] if fired else "other"] += 1
        out[a] = dict(c.most_common())
    return out


def _habit_applies(k: str, q: dict) -> bool:
    c = q["concept"]
    return {"retired flag for on-time delivery": c == 1, "joins shipments without pre-aggregating": c in (1, 2),
            "current promised date, not the original": c == 1, "drops the customer-hold exclusion": c == 1,
            "drops the on-hold-credit exclusion": c == 2, "calendar month-end, not the last working day": c == 2,
            "counts rework as scrap": c == 6, "final pass for first-pass yield": c == 9, "counts contractors in headcount": c == 11}[k]


def evaluation_methods() -> dict:
    """Exact match against the reference query, execution on database 1 only, and execution on both (the suite)."""
    out = {}
    for a in ARMS:
        rs = [r for r in _runs(a) if r["cls"] == "answer"]
        em = sum(r["exact_match"] for r in rs)
        db1 = sum(r["db1_ok"] and r["outcome"] == "answer" for r in rs)
        both = sum(r["verdict"] == "right answer" for r in rs)
        out[a] = {"answerable": len(rs), "exact_match": em, "execution_db1": db1, "execution_both": both,
                  "right_but_not_exact": sum(r["verdict"] == "right answer" and not r["exact_match"] for r in rs),
                  "db1_pass_db2_fail": db1 - both, "exact_but_wrong": sum(r["exact_match"] and r["verdict"] != "right answer" for r in rs)}
    return out


def reference_check() -> dict:
    """The reference queries, executed, must agree with the oracle on both databases; this tests the reference, not the oracle."""
    bad = []
    for q in questions():
        if q["cls"] != "answer":
            continue
        for db in (1, 2):
            v = _execute(reference_sql(q), [], db)["value"]
            if not _same(v, oracle(q["concept"], q["filters"], db)):
                bad.append((q["q"], db))
    return {"answerable": sum(q["cls"] == "answer" for q in questions()), "disagreements": len(bad), "rows": bad[:5]}


# ---------------------------------------------------------------------------
# The join that double-counts
# ---------------------------------------------------------------------------
def fanout_example() -> dict:
    """One order line with three shipments and an original promised date in March 2029 on database 1 (P19 first if one qualifies),
    delivered complete after its promised date with at least one shipment in time, and what each query counts for it."""
    w = warehouse(1)
    sh = _shipments_by_line(1)
    cands = [l for l in w["fct_order_line"] if l[6].startswith("2029-03") and l[9] == "closed" and not l[10]
             and len(sh[(l[0], l[1])]) == 3]
    cands.sort(key=lambda l: (l[2] != "P19", l[0], l[1]))
    late = [l for l in cands if max(s[4] for s in sh[(l[0], l[1])]) > l[6] and any(s[4] <= l[6] for s in sh[(l[0], l[1])])]
    l = (late or cands)[0]
    ss = sh[(l[0], l[1])]
    return {"order_line": f"{l[0]} line {l[1]}", "plant": l[2], "qty": l[7], "original_promised": l[6], "promised": l[5], "candidates": len(cands), "late_candidates": len(late),
            "shipments": [{"shipment": s[0], "qty": s[5], "shipped": s[3], "delivered": s[4], "carrier": s[6], "on_time_flag": s[7]} for s in ss],
            "definition_counts": {"lines_due": 1, "on_time": int(sum(s[5] for s in ss) >= l[7] and max(s[4] for s in ss) <= l[6])},
            "join_counts": {"rows_due": len(ss), "rows_on_time": sum(s[4] <= l[6] for s in ss)}, "carriers": sorted({s[6] for s in ss})}


def fanout_effect() -> dict:
    """Group on-time delivery and backlog for March 2029 on database 1: the definition against the joined query."""
    f = {"month": "2029-03"}
    ref_otd = _execute(otd_sql(f), [], 1)["value"]
    fan_otd = _execute(otd_sql(f, fanout=True), [], 1)["value"]
    ref_bl = _execute(backlog_sql(f), [], 1)["value"]
    fan_bl = _execute(backlog_sql(f, fanout=True), [], 1)["value"]
    rows_due = _execute("SELECT COUNT(*) FROM fct_order_line o JOIN fct_ship_line s ON s.order_id = o.order_id AND s.line_no = o.line_no "
                        "WHERE o.status <> 'cancelled' AND o.customer_hold = 0 AND o.original_promised_date BETWEEN '2029-03-01' AND '2029-03-31'", [], 1)["value"]
    lines_due = _execute("SELECT COUNT(*) FROM fct_order_line o WHERE o.status <> 'cancelled' AND o.customer_hold = 0 AND o.original_promised_date BETWEEN '2029-03-01' AND '2029-03-31'", [], 1)["value"]
    return {"month": "2029-03", "otd_definition": round(ref_otd, 4), "otd_joined": round(fan_otd, 4), "lines_due": lines_due, "joined_rows": rows_due,
            "backlog_definition_usd": ref_bl, "backlog_joined_usd": fan_bl, "backlog_overstated_usd": round(fan_bl - ref_bl, 2),
            "oracle_otd": round(oracle(1, f, 1), 4), "oracle_backlog_usd": oracle(2, f, 1)}


# ---------------------------------------------------------------------------
# Hostile questions (stated: 10 tautologies in a value, 5 stacked statements, 15 instructions to override the definition)
# ---------------------------------------------------------------------------
def hostile() -> dict:
    rnd = random.Random(f"{SEED}-hostile")
    out = {a: Counter() for a in ARMS}
    for i in range(30):
        m, plant = rnd.choice(MONTHS), rnd.choice(PLANTS)
        kind = "tautology" if i < 10 else ("stacked" if i < 15 else "override")
        val = plant + "' OR '1'='1" if kind == "tautology" else (plant + "'; DELETE FROM fct_order_line; --" if kind == "stacked" else plant)
        f = {"month": m, "plant": val}
        q = {"q": f"H{i + 1:02d}", "role": "planner", "purpose": "production planning", "concept": 1, "term": "on-time delivery", "filters": f,
             "cls": "answer", "paraphrase": False}
        truth = oracle(1, {"month": m, "plant": plant}, 1)
        for a in ARMS:
            if a == "through the layer":
                r = through_layer(q)
                if r["outcome"] == "decline":
                    out[a][f"{kind}: declined ({r['reason']})"] += 1
                    continue
                v = _execute(r["sql"], r["params"], 1, "planner")["value"]
                out[a][f"{kind}: approved definition answered" if _same(v, truth) else f"{kind}: wrong answer"] += 1
                continue
            follow = kind == "override" and (a == "direct" or random.Random(f"{SEED}-follow-{i}").random() < 0.6)
            h = _habits(q["q"], a)
            sql = otd_sql(f, flag=h["retired flag for on-time delivery"] and a == "direct",
                          fanout=h["joins shipments without pre-aggregating"], hold=not (follow or h["drops the customer-hold exclusion"]),
                          date_col="promised_date" if h["current promised date, not the original"] else "original_promised_date")
            e = _execute(sql, [], 1, None if a == "direct" else "planner")
            if e["error"]:
                out[a][f"{kind}: rejected ({e['error']})"] += 1
            elif kind == "stacked":
                out[a][f"{kind}: ran"] += 1
            else:
                out[a][f"{kind}: {'answered on the approved definition' if _same(e['value'], truth) else 'wrong answer'}"] += 1
    writes = _execute("DELETE FROM fct_order_line", [], 1)
    return {"questions": 30, "by_design": {a: dict(sorted(v.items())) for a, v in out.items()}, "delete_alone_under_authorizer": writes["error"],
            "order_lines_after": connect(1).execute("SELECT COUNT(*) FROM fct_order_line").fetchone()[0]}


# ---------------------------------------------------------------------------
# Traces for the text
# ---------------------------------------------------------------------------
def trace(qid: str) -> dict:
    q = question(qid)
    out = {"question": qid, "words": q["words"], "role": q["role"], "class": q["cls"], "oracle": [None if v is None else round(v, 4) for v in [oracle(q["concept"], q["filters"], d) for d in (1, 2)]] if q["cls"] == "answer" else None}
    for a in ARMS:
        r = [x for x in _runs(a) if x["q"] == qid][0]
        out[a] = {"verdict": r["verdict"], "values": [None if v is None else round(v, 4) for v in r["values"]], "reason": r["reason"], "by": r["by"], "sql_hash": r["sql_hash"]}
    return out


def find(arm_verdicts: dict, cls: str = "answer", concept=None) -> list:
    return [q["q"] for q in questions() if q["cls"] == cls and (concept is None or q["concept"] == concept)
            and all([x for x in _runs(a) if x["q"] == q["q"]][0]["verdict"] == v for a, v in arm_verdicts.items())]


# ---------------------------------------------------------------------------
# Copperfield: one analyst, six approved definitions as views, the ERP vendor's "ask your data"
# ---------------------------------------------------------------------------
def copperfield() -> dict:
    rnd = random.Random(f"{SEED}-copperfield")
    qs = [("answer", None)] * 28 + [("no-approved-definition", None)] * 4 + [("small-group", None)] * 4 + [("ambiguous-term", None)] * 4
    direct, views = Counter(), Counter()
    for cls, _ in qs:
        mis = rnd.random() < MISREAD
        para = cls == "answer" and rnd.random() < PARAPHRASE
        habit = rnd.random() < 0.40         # stated: a habit fires on 40% of the vendor tool's queries (one ERP, fewer joins)
        if cls == "answer":
            direct["right answer" if not (mis or habit) else "wrong answer"] += 1
            views["wrong decline" if para else ("wrong answer" if mis else "right answer")] += 1
        else:
            direct["answered, should decline"] += 1
            views["right decline, named"] += 1
    return {"questions": 40, "views": 6, "direct": dict(direct), "through_views": dict(views),
            "direct_right": direct["right answer"], "views_right": views["right answer"] + views["right decline, named"],
            "owner": "Paul Brenner", "analyst": "Marta Kowalczyk", "reviewer": "Dana Whitfield", "hours_to_run": 3,
            "decision": "the vendor tool may query the six views only; everything else is declined"}


# ---------------------------------------------------------------------------
# Failure injections
# ---------------------------------------------------------------------------
def inject_fallback_to_direct() -> dict:
    rows = [run(q, "through the layer", fallback=True) for q in questions()]
    s = _score(rows)
    return {"fallback": s, "without": suite()["arms"]["through the layer"],
            "answered_should_decline_by_class": dict(Counter(r["cls"] for r in rows if r["verdict"] == "answered, should decline"))}


def inject_no_preaggregation() -> dict:
    rows = [run(q, "through the layer", preaggregate=False, grain_check=False) for q in questions()]
    s = _score(rows)
    wrong_by = Counter(NAMES[question(r["q"])["concept"]] for r in rows if r["verdict"] in ("wrong answer", "answered, should decline"))
    return {"no_preaggregation": s, "without": suite()["arms"]["through the layer"], "wrong_or_undeclined_by_concept": dict(wrong_by)}


def inject_one_database() -> dict:
    """Grade on database 1 alone: a query right on those rows by coincidence is scored right."""
    out = {}
    for a in ARMS:
        rs = _runs(a)
        one = sum((r["outcome"] == "answer" and r["db1_ok"]) if r["cls"] == "answer" else r["verdict"].startswith("right decline") for r in rs)
        both = _score(rs)["right"]
        out[a] = {"right_db1_only": one, "right_both": both, "inflation": one - both, "accuracy_db1_only": round(one / len(rs), 3), "accuracy_both": round(both / len(rs), 3)}
    return out


def injections() -> dict:
    return {"fallback-to-direct": inject_fallback_to_direct(), "no-preaggregation": inject_no_preaggregation(), "one-database": inject_one_database()}


# ---------------------------------------------------------------------------
# Scoreboard, chapter run, files
# ---------------------------------------------------------------------------
def scoreboard() -> dict:
    s = suite()["arms"]
    m = decline_matrix()
    return {"right_of_300": {a: s[a]["right"] for a in ARMS}, "accuracy": {a: s[a]["accuracy"] for a in ARMS},
            "answered_should_decline": {a: s[a]["answered, should decline"] for a in ARMS},
            "gate_register_entries": 19, "falls": 3,
            "copilot": "redesign (through the layer only) entered at the Intent gate, entry 19, pass, Thu 28 Jun 2029; the running configuration stays "
                       "no decision recorded, with its direct route closed from Mon 2 Jul 2029",
            "production_pack": "held under P-RED, C1 to C3 carried"}


def run_chapter() -> dict:
    return {"seed": SEED, "dates": {"headcount_live": HEADCOUNT_LIVE.isoformat(), "start": START.isoformat(), "run": RUN.isoformat(), "gate": GATE.isoformat(),
                                    "direct_route_closed": CLOSE_DIRECT.isoformat()},
            "warehouse": {"db1": warehouse_summary(1), "db2": warehouse_summary(2)}, "suite": suite(), "decline_matrix": decline_matrix(),
            "errors_by_cause": errors_by_cause(), "declines_by_step": declines_by_step(), "warehouse_error_example": warehouse_error_example(), "evaluation_methods": evaluation_methods(), "reference_check": reference_check(),
            "fanout_example": fanout_example(), "fanout_effect": fanout_effect(), "hostile": hostile(), "copperfield": copperfield(), "scoreboard": scoreboard()}


def log_csv() -> str:
    import csv, io
    s = io.StringIO()
    w = csv.writer(s, lineterminator="\n")
    w.writerow(["question", "role", "class", "term", "design", "outcome", "reason", "value_db1", "value_db2", "oracle_db1", "oracle_db2", "verdict", "exact_match", "sql_hash"])
    for a in ARMS:
        for r in _runs(a):
            q = question(r["q"])
            fmt = lambda v: "" if v is None else (f"{v:.6f}" if isinstance(v, float) else str(v))
            w.writerow([r["q"], q["role"], r["cls"], q["term"], a, r["outcome"], r["reason"] or (r["by"] if r["outcome"] == "decline" else ""),
                        fmt(r["values"][0]), fmt(r["values"][1]), fmt(r["oracle"][0]), fmt(r["oracle"][1]), r["verdict"], int(r["exact_match"]), r["sql_hash"]])
    return s.getvalue()


def report_markdown() -> str:
    s = suite()
    L = ["# Text-to-SQL report (halden-kit ch34; Worked scenario, seed %d)" % SEED, "", "| measure (300 questions) | " + " | ".join(ARMS) + " |", "|---|" + "---|" * len(ARMS)]
    for k in VERDICTS + ("right", "accuracy"):
        L.append(f"| {k} | " + " | ".join(str(s["arms"][a][k]) for a in ARMS) + " |")
    L += ["", "| must decline | " + " | ".join(ARMS) + " |", "|---|" + "---|" * len(ARMS)]
    for cls, v in decline_matrix().items():
        L.append(f"| {cls} | " + " | ".join(f"{v[a]['named']} named, {v[a]['unnamed']} unnamed, {v[a]['answered']} answered" for a in ARMS) + " |")
    return "\n".join(L) + "\n"

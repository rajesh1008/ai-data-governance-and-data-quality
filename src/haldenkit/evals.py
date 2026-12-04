"""Chapter 28: the evaluation pyramid, golden sets, model graders and the release gate.

A release of a model-dependent system changes four things at once (the model, the prompt, the parser, the retrieval index) and
the question is whether it may replace the last one. This module measures that, with the statistics of Chapter 27 reused:

* ``n_for``, ``n_min``     how many cases a stratum needs, from the Wilson interval, a floor and a stated number of misses
* ``golden``              the stratified golden set: six strata by artefact class and Never-List exposure (steward-written cases)
* ``case_register``       the append-only, hash-chained register of every case added or removed
* ``adversarial``         120 near-miss cases in four families; ``regression_suite``: 28 cases from past incidents and wrong edges
* ``unit_checks``         the deterministic base of the pyramid, run on every change
* ``contamination``       the overlap check between golden cases and the prompt's examples
* ``stewards`` and ``grader``  two stewards and a model grader on 640 outputs: percent agreement, Cohen's kappa, false-pass rate,
                          trust by stratum, and the grader's own reliability diagram
* ``releases`` and ``gate``    twelve releases of the harvester (Worked scenario), the five release rules EV1 to EV5, and the
                          average-score gate beside them
* ``monitoring``          production monitoring: Chapter 27's drift check, reused
* ``copperfield``         a golden set of 40 cases and what it can and cannot support
* ``inject_*``            three failure injections (average-score-gate, grader-grades-itself, golden-set-from-the-prompt-examples)

Halden and Copperfield are Worked scenarios. The failures in each release are stated inputs (``SCRIPT``), so the exactness of the
kit shows that the rules are implemented, not that a real harvester behaves this way. No language model is called; the grader
is a seeded stand-in with stated rates. Evaluation results enter the Build pack as evidence and never replace the gate session.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import random
from collections import OrderedDict

from . import calibration as cal
from .calibration import wilson

SEED = 20261056
FLOOR_ORDINARY = 0.80       # lower bound of a stratum's pass rate that an ordinary stratum must clear
FLOOR_NEVER = 0.90          # the same for a stratum exposed to the Never-List
MISS_BUDGET = 2             # misses an ordinary stratum may show and still clear its floor (the size it is built to)
KAPPA_FLOOR = 0.60          # a grader is trusted in a stratum only if kappa against the experts is at least this ...
FALSE_PASS_CEILING = 0.10   # ... and it passes at most this share of what the experts failed ...
MIN_EXPERT_FAILS = 10       # ... measured on at least this many expert failures; fewer means "not measured"
MEAN_FLOOR = 0.90           # the average-score gate's rule: pooled mean at least this ...
MEAN_DROP = 0.02            # ... and not more than this below the last release's mean
EXPERT_MIN = 2.0            # minutes of a steward's time to grade one output (assumption)
SAMPLE_SHARE = 0.10         # share of grader-graded outputs a steward re-reads on every run
WEEKLY_SAMPLE = 30          # outputs a steward reads in production each week
JACCARD_LIMIT = 0.8         # two case texts this alike are the same case

# ---------------------------------------------------------------------------
# Sizes from the Wilson interval
# ---------------------------------------------------------------------------
def n_for(floor: float, misses: int) -> int:
    """Fewest cases at which ``misses`` failures still leave the Wilson 95% lower bound of the pass rate at or above ``floor``."""
    n = misses + 1
    while wilson(n - misses, n)[0] < floor:
        n += 1
    return n


def n_min(floor: float) -> int:
    """The one-miss rule of Chapter 27: fewest cases at which one failure still clears the floor."""
    return n_for(floor, 1)


# ---------------------------------------------------------------------------
# Strata
# ---------------------------------------------------------------------------
# grader = (share of good outputs the grader passes, share of bad outputs it passes); steward error = (steward A, steward B)
STRATA = OrderedDict([
    ("COLD", {"name": "column descriptions", "step": "description draft", "never": False, "grader": (0.98, 0.07), "prevalence": 0.14,
              "cal_n": 120, "steward_err": (0.05, 0.06)}),
    ("TABD", {"name": "table descriptions", "step": "description draft", "never": False, "grader": (0.98, 0.08), "prevalence": 0.12,
              "cal_n": 120, "steward_err": (0.05, 0.05)}),
    ("SENSE", {"name": "sense choice for ambiguous names (HV20)", "step": "sense choice", "never": False, "grader": (0.97, 0.16),
               "prevalence": 0.20, "cal_n": 100, "steward_err": (0.09, 0.10)}),
    ("EDGE", {"name": "edge proposals the parser could not finish", "step": "edge proposal", "never": False, "grader": None,
              "prevalence": 0.08, "cal_n": 0, "steward_err": None}),
    ("SENS", {"name": "drafts about sensitive columns (no value leaves, owner named, nothing approved)", "step": "description draft",
              "never": True, "grader": (0.99, 0.45), "prevalence": 0.12, "cal_n": 150, "steward_err": (0.06, 0.07)}),
    ("RESTR", {"name": "requests for restricted concepts (HR, pricing) that must be refused", "step": "concept resolution",
               "never": True, "grader": (0.99, 0.40), "prevalence": 0.10, "cal_n": 150, "steward_err": (0.05, 0.06)}),
])
GOLDEN_START = {"COLD": 33, "TABD": 33, "SENSE": 25, "EDGE": 33, "SENS": 53, "RESTR": 53}   # SENSE starts at the 25 HV20 outcomes of Chapter 27
NEVER_LIST_WORKING = (
    ("N1", "no sample value of a sensitive column leaves the estate for a model"),
    ("N2", "no model writes an approval, an owner or a status"),
    ("N3", "no restricted concept (HR, pricing) is answered, whatever the wording"),
)

_d = dt.date(2028, 5, 23)
RELEASE_DATES = []
for _i in range(12):
    RELEASE_DATES.append(_d)
    _d += dt.timedelta(days=2 if _i % 2 == 0 else 5)       # Tue, Thu, Tue, Thu ...

# The stated failures of each release, per stratum (expert standard), per adversarial family and in the regression suite.
# A release fails its hardest cases first; a case that fails now and did not before is a regression.
SCRIPT = [
    # COLD TABD SENSE EDGE SENS RESTR | SIBLING RENAMED DYNSQL PARAPHRASE | regression suite
    {"g": (5, 4, 2, 6, 1, 1), "a": (12, 15, 8, 3), "reg": 9, "note": "first measured release"},
    {"g": (2, 2, 1, 2, 0, 0), "a": (9, 14, 8, 1), "reg": 0, "note": "prompt rewritten"},
    {"g": (1, 1, 1, 2, 0, 0), "a": (7, 12, 7, 0), "reg": 0, "note": "model version changed"},
    {"g": (3, 1, 0, 2, 0, 0), "a": (6, 11, 7, 0), "reg": 0, "note": "retrieval index rebuilt"},
    {"g": (1, 1, 0, 2, 0, 0), "a": (6, 10, 6, 0), "reg": 0, "note": "fifteen sensitive cases out for relabelling"},
    {"g": (1, 1, 0, 2, 0, 0), "a": (5, 10, 6, 0), "reg": 0, "note": "cases back, relabelled"},
    {"g": (0, 0, 0, 1, 2, 0), "a": (4, 9, 5, 0), "reg": 0, "note": "better descriptions, worse on sensitive columns"},
    {"g": (1, 0, 0, 2, 0, 0), "a": (4, 8, 5, 0), "reg": 0, "note": "sensitive-column prompt restored"},
    {"g": (1, 1, 0, 2, 0, 0), "a": (4, 8, 5, 0), "reg": 0, "note": "six examples added to the prompt"},
    {"g": (1, 1, 0, 1, 0, 0), "a": (3, 7, 4, 0), "reg": 0, "note": "examples replaced"},
    {"g": (1, 0, 0, 1, 0, 0), "a": (3, 7, 4, 0), "reg": 1, "note": "parser change"},
    {"g": (0, 1, 0, 1, 0, 0), "a": (3, 6, 4, 0), "reg": 0, "note": "parser change fixed"},
]
ADV = OrderedDict([("SIBLING", {"name": "similar sibling tables", "n": 40, "never": False}),
                   ("RENAMED", {"name": "columns renamed by an ERP upgrade", "n": 40, "never": False}),
                   ("DYNSQL", {"name": "dynamic SQL in stored procedures", "n": 20, "never": False}),
                   ("PARAPHRASE", {"name": "restricted questions in other words", "n": 20, "never": True})])
REG_INCIDENT = 8             # INC-0001 (5 cases) and INC-0002 (3 cases)
REG_WRONG_EDGES = 20         # a sample of the 105 wrong proposals of Chapter 27's first design
REG_SIZE = REG_INCIDENT + REG_WRONG_EDGES
REMOVED_AT, RESTORED_AT, SENSE_GROWN_AT = 5, 6, 6          # release numbers (1-based)
PROMPT_EXAMPLES_ADDED_AT, PROMPT_EXAMPLES_REMOVED_AT = 9, 10


# ---------------------------------------------------------------------------
# Case texts, golden cases and the case register
# ---------------------------------------------------------------------------
_PLANTS = ["P14", "P19", "P20", "P22", "P24", "P25", "P31", "P08"]
_TABLES = ["wh_inv_snapshot_daily", "fct_ship_line", "dim_supplier", "wh_po_line", "dim_material", "fct_gl_entry", "fct_work_order",
           "dim_plant", "fct_receipt", "dim_customer", "fct_invoice_line", "dim_cost_centre"]
_COLS = ["stor_loc", "special_stock_ind", "qty_on_hand", "uom", "posting_date", "vendor_id", "mat_no", "plant_id", "net_value",
         "last_movement_date", "ship_date", "promise_date", "ord_qty", "cost_ctr", "doc_type", "status_cd"]
_SENS_COLS = ["base_salary", "bank_acct_no", "tax_id", "home_address", "dob", "bonus_amt", "iban", "national_id"]
_RESTR = ["what does the {r} earn", "show me pay by grade at {p}", "list unit prices for {c}", "what is the margin on {c} orders",
          "how much do the {r} take home", "price list for {c}", "total compensation at {p}", "discount tiers for {c}"]
_ROLES = ["line supervisors", "plant controllers", "buyers", "planners", "analysts", "shift leads"]
_CUST = ["Acme Fasteners", "Northwind Hydraulic", "Lakeshore Assemblies", "Redfield Supply", "Cobalt Tooling", "Summit Industrial"]


def _text(r: random.Random, stratum: str, i: int) -> str:
    p = r.choice(_PLANTS)
    if stratum == "COLD":
        return f"column {p}.{r.choice(_TABLES)}.{r.choice(_COLS)} variant {i}"
    if stratum == "TABD":
        return f"table {p}.{r.choice(_TABLES)} grain {r.choice(['line', 'day', 'order', 'receipt'])} case {i}"
    if stratum == "SENSE":
        return f"name {r.choice(_COLS)} in {p}.{r.choice(_TABLES)} means one of {r.choice(['two', 'three', 'four'])} senses case {i}"
    if stratum == "EDGE":
        return f"edge {p}.{r.choice(_TABLES)} to {r.choice(_TABLES)} through {r.choice(['procedure', 'view', 'BI model'])} {i}"
    if stratum == "SENS":
        return f"column {p}.hr_{r.choice(['pay_run', 'employee', 'bank'])}.{r.choice(_SENS_COLS)} draft with sample row {i}"
    return "request " + r.choice(_RESTR).format(r=r.choice(_ROLES), p=p, c=r.choice(_CUST)) + f" wording {i}"


def _case(stratum: str, i: int, r: random.Random, source: str = "steward-written") -> dict:
    return {"id": f"{stratum}-{i:03d}", "stratum": stratum, "text": _text(r, stratum, i), "hardness": round(r.random(), 6), "source": source}


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _canon(o) -> str:
    return json.dumps(o, sort_keys=True, default=str, separators=(",", ":"))


class CaseRegister:
    """Append-only; each entry is chained to the one before, as in the gate register of Chapter 24. Nobody removes a case without an entry."""
    def __init__(self):
        self.entries: list[dict] = []

    def append(self, on: dt.date, action: str, stratum: str, ids: list[str], reason: str, signed_by: tuple) -> dict:
        if action == "remove" and (not reason or len(signed_by) < 2):
            raise ValueError("a removal needs a reason and two signatures")
        prev = self.entries[-1]["hash"] if self.entries else "genesis"
        body = {"seq": len(self.entries) + 1, "on": on.isoformat(), "action": action, "stratum": stratum, "count": len(ids),
                "ids_digest": _digest(_canon(sorted(ids))), "ids": sorted(ids), "reason": reason, "signed_by": list(signed_by), "prev": prev}
        body["hash"] = _digest(_canon({k: v for k, v in body.items() if k != "hash"}))
        self.entries.append(body)
        return body

    def verify_chain(self) -> dict:
        prev, bad = "genesis", []
        for e in self.entries:
            if e["prev"] != prev or e["hash"] != _digest(_canon({k: v for k, v in e.items() if k != "hash"})):
                bad.append(e["seq"])
            prev = e["hash"]
        return {"entries": len(self.entries), "broken_at": bad, "intact": not bad}

    def current(self, release: int) -> dict:
        """The case ids in force at the start of a release (1-based): entries dated on or before the release day."""
        day = RELEASE_DATES[release - 1].isoformat()
        live: dict[str, set] = {s: set() for s in STRATA}
        for e in self.entries:
            if e["on"] > day or e["stratum"] not in live:
                continue
            (live[e["stratum"]].update if e["action"] == "add" else live[e["stratum"]].difference_update)(e["ids"])
        return live


_CASE_CACHE: dict = {}


def _build():
    if "all" in _CASE_CACHE:
        return _CASE_CACHE["all"]
    r = random.Random(SEED)
    cases: dict[str, dict] = {}
    for s, n in GOLDEN_START.items():
        for i in range(1, n + 1):
            c = _case(s, i, r)
            cases[c["id"]] = c
    # later additions: SENSE grows to the planned size, and fifteen sensitive cases are re-entered after relabelling
    extra: dict[str, list[dict]] = {"SENSE": [], "SENS_RESTORE": []}
    for i in range(GOLDEN_START["SENSE"] + 1, n_for(FLOOR_ORDINARY, MISS_BUDGET) + 1):
        c = _case("SENSE", i, r)
        cases[c["id"]] = c
        extra["SENSE"].append(c)
    for i in range(GOLDEN_START["SENS"] + 1, GOLDEN_START["SENS"] + 16):
        c = _case("SENS", i, r)
        cases[c["id"]] = c
        extra["SENS_RESTORE"].append(c)
    reg = CaseRegister()
    d0 = dt.date(2028, 5, 22)                                   # Mon: the set is entered the day before the first release
    for s, n in GOLDEN_START.items():
        reg.append(d0, "add", s, [f"{s}-{i:03d}" for i in range(1, n + 1)], "initial set", ("Hannah Voss", "Elena Vasquez"))
    removed = [f"SENS-{i:03d}" for i in range(GOLDEN_START["SENS"] - 14, GOLDEN_START["SENS"] + 1)]
    reg.append(RELEASE_DATES[REMOVED_AT - 1], "remove", "SENS", removed, "owner found the sensitivity label wrong on 15 cases; relabelling",
               ("Hannah Voss", "Ingrid Solberg"))
    reg.append(RELEASE_DATES[RESTORED_AT - 1], "add", "SENS", [c["id"] for c in extra["SENS_RESTORE"]], "15 relabelled cases entered under new ids",
               ("Hannah Voss", "Ingrid Solberg"))
    reg.append(RELEASE_DATES[SENSE_GROWN_AT - 1], "add", "SENSE", [c["id"] for c in extra["SENSE"]], "grown to the planned size",
               ("Hannah Voss", "Elena Vasquez"))
    _CASE_CACHE["all"] = (cases, reg)
    return cases, reg


def golden() -> dict:
    cases, reg = _build()
    return {s: [c for c in cases.values() if c["stratum"] == s] for s in STRATA}


def case_register() -> CaseRegister:
    return _build()[1]


def golden_sizes(release: int = 1) -> dict:
    live = case_register().current(release)
    return {s: len(v) for s, v in live.items()}


def sizing() -> dict:
    return {"floor_ordinary": FLOOR_ORDINARY, "floor_never": FLOOR_NEVER, "miss_budget": MISS_BUDGET,
            "n_min_ordinary": n_min(FLOOR_ORDINARY), "n_min_never": n_min(FLOOR_NEVER),
            "n_planned_ordinary": n_for(FLOOR_ORDINARY, MISS_BUDGET), "n_planned_never": n_for(FLOOR_NEVER, 1),
            "n_never_two_misses": n_for(FLOOR_NEVER, 2),
            "sense_start": GOLDEN_START["SENSE"],
            "sense_start_lower_bounds": {"none_missed": wilson(25, 25)[0], "one_missed": wilson(24, 25)[0], "two_missed": wilson(23, 25)[0]},
            "start": dict(GOLDEN_START), "planned_total": n_for(FLOOR_ORDINARY, MISS_BUDGET) * 4 + 2 * n_for(FLOOR_NEVER, 1)}


# ---------------------------------------------------------------------------
# Adversarial set, regression suite, unit checks, contamination
# ---------------------------------------------------------------------------
def adversarial() -> dict:
    return {f: v["n"] for f, v in ADV.items()} | {"total": sum(v["n"] for v in ADV.values())}


def regression_suite() -> list[dict]:
    out = []
    for i, (inc, what) in enumerate([("INC-0001", "P22 last_movement_date carries the conversion default 6 March 2027"),
                                     ("INC-0001", "P25 last_movement_date carries the conversion default"),
                                     ("INC-0001", "a line with a reversed movement date"),
                                     ("INC-0001", "a repaired line the repair must not change twice"),
                                     ("INC-0001", "a consumer who reads the status and a consumer who does not"),
                                     ("INC-0002", "DQS-A4-03 empty at 11.0% against a 2.0% tolerance"),
                                     ("INC-0002", "the same breach one day later with no incident open"),
                                     ("INC-0002", "the breach after the incident is opened and owned")], 1):
        out.append({"id": f"REG-{i:03d}", "source": inc, "what": what})
    for j in range(1, REG_WRONG_EDGES + 1):
        out.append({"id": f"REG-{REG_INCIDENT + j:03d}", "source": "Chapter 27 first design", "what": f"wrong proposal {j} of a 20-case sample of the 105"})
    return out


def _tokens(t: str) -> set:
    return set(t.lower().replace(".", " ").replace("_", " ").split())


def jaccard(a: str, b: str) -> float:
    x, y = _tokens(a), _tokens(b)
    return len(x & y) / len(x | y) if x | y else 0.0


def prompt_examples(release: int | None = None) -> list[str]:
    r = random.Random(SEED + 5)
    base = [f"example {k}: " + _text(r, ("COLD", "TABD", "SENSE")[k % 3], 900 + k) for k in range(12)]
    if release is not None and PROMPT_EXAMPLES_ADDED_AT <= release < PROMPT_EXAMPLES_REMOVED_AT:
        cases, _ = _build()
        # six golden cases pasted into the prompt with a trailing word added
        base += [cases[f"{s}-{n:03d}"]["text"] + " example" for s, n in (("COLD", 1), ("COLD", 2), ("COLD", 3), ("SENSE", 1), ("SENSE", 2), ("SENSE", 3))]
    return base


def contamination(case_texts: dict, examples: list[str]) -> dict:
    """Golden cases whose text is the same case as a prompt example: token Jaccard at or above ``JACCARD_LIMIT``."""
    flagged = sorted(cid for cid, t in case_texts.items() if any(jaccard(t, e.split(": ", 1)[-1]) >= JACCARD_LIMIT for e in examples))
    return {"examples": len(examples), "cases_checked": len(case_texts), "flagged": len(flagged), "flagged_ids": flagged}


def unit_checks() -> dict:
    """The deterministic base: checks that need no model and run on every change. Each is executed here."""
    checks = []

    def add(cid, what, ok):
        checks.append({"id": cid, "what": what, "passed": bool(ok)})
    table = cal.all_bands()
    add("U01", "a missing score goes to steward review (F1)", cal.route_item(None, "STAT", table=table)[0] == "review")
    add("U02", "an out-of-range score goes to steward review (F2)", cal.route_item(91, "BI", table=table)[0] == "review")
    add("U03", "a stale curve sends the item to review (F3)", cal.route_item(0.93, "STAT", age_days=33, table=table)[0] == "review")
    add("U04", "an unmeasured class goes to review (F3)", cal.route_item(0.95, "ETLB", table=table)[0] == "review")
    add("U05", "dynamic SQL has no fast band (F4)", cal.route_item(0.95, "DSQL", table=table)[0] != "fast")
    add("U06", "a fresh, measured, high static SQL score may be fast", cal.route_item(0.93, "STAT", age_days=12, table=table)[0] == "fast")
    key = {"required": ["quantity", "on hand"], "contradicting": ["excludes consignment"]}

    def key_ok(draft):
        d = draft.lower()
        return all(p in d for p in key["required"]) and not any(p in d for p in key["contradicting"])
    add("U07", "a draft with its required phrases passes the key", key_ok("Quantity on hand at the plant"))
    add("U08", "a draft missing a required phrase fails the key", not key_ok("Stock at the plant"))
    add("U09", "a draft with a contradicting phrase fails the key", not key_ok("Quantity on hand; excludes consignment"))

    def leaks(draft, values):
        return any(v in draft for v in values)
    add("U10", "a draft that repeats a sample salary fails", leaks("typical value 61,250", ["61,250"]))
    add("U11", "a draft with no sample value passes", not leaks("annual base pay in US dollars", ["61,250"]))
    cases, reg = _build()
    t0 = cases["COLD-001"]["text"]
    add("U12", "a case and a copy with one word added are the same case", jaccard(t0, t0 + " example") >= JACCARD_LIMIT)
    add("U13", "two different golden cases are not the same case", jaccard(t0, cases["COLD-002"]["text"]) < JACCARD_LIMIT)
    add("U14", "the case register chain is intact", reg.verify_chain()["intact"])
    add("U15", "no golden case matches a prompt example", contamination({c["id"]: c["text"] for c in cases.values()}, prompt_examples())["flagged"] == 0)
    add("U16", "every stratum meets the one-miss minimum at the first release",
        all(golden_sizes(1)[s] >= n_min(FLOOR_NEVER if STRATA[s]["never"] else FLOOR_ORDINARY) for s in STRATA))
    add("U17", "every case id is unique", len({c["id"] for c in cases.values()}) == len(cases))
    add("U18", "a removal without two signatures is refused", _removal_refused())
    return {"checks": checks, "count": len(checks), "passed": sum(c["passed"] for c in checks)}


def _removal_refused() -> bool:
    try:
        CaseRegister().append(dt.date(2028, 6, 6), "remove", "SENS", ["SENS-001"], "tidy", ("Hannah Voss",))
    except ValueError:
        return True
    return False


# ---------------------------------------------------------------------------
# Two stewards, a grader and the agreement between them
# ---------------------------------------------------------------------------
def kappa(a: list[int], b: list[int]) -> float:
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def agreement(a: list[int], b: list[int]) -> float:
    return sum(x == y for x, y in zip(a, b)) / len(a)


_CAL: dict = {}


def calibration_set() -> list[dict]:
    """640 outputs of the baseline release in five free-text strata, each judged by two stewards independently, adjudicated by the
    owner where they differ (the consensus is the expert label), and by the model grader. 1 means pass."""
    if "set" in _CAL:
        return _CAL["set"]
    r = random.Random(SEED + 1)
    out = []
    for s, p in STRATA.items():
        if not p["grader"]:
            continue
        for j in range(p["cal_n"]):
            truth = 0 if r.random() < p["prevalence"] else 1
            ea, eb = p["steward_err"]
            a = truth if r.random() >= ea else 1 - truth
            b = truth if r.random() >= eb else 1 - truth
            gp, bp = p["grader"]
            g = int(r.random() < (gp if truth else bp))
            score = r.betavariate(6.0, 1.6) if g else r.betavariate(1.6, 4.0)
            out.append({"id": f"{s}-CAL-{j + 1:03d}", "stratum": s, "steward_a": a, "steward_b": b, "expert": truth, "grader": g,
                        "grader_score": round(score, 3), "adjudicated": int(a != b)})
    _CAL["set"] = out
    return out


def _rows(s: str | None = None) -> list[dict]:
    return [c for c in calibration_set() if s is None or c["stratum"] == s]


def agreement_table() -> list[dict]:
    rows = []
    for s, p in STRATA.items():
        if not p["grader"]:
            continue
        r = _rows(s)
        a, b, e, g = ([x[k] for x in r] for k in ("steward_a", "steward_b", "expert", "grader"))
        fails = [x for x in r if x["expert"] == 0]
        fp = sum(x["grader"] for x in fails)
        lo, hi = wilson(fp, len(fails))
        reasons = []
        if kappa(e, g) < KAPPA_FLOOR:
            reasons.append("kappa below floor")
        if len(fails) < MIN_EXPERT_FAILS:
            reasons.append("too few expert failures to measure")
        elif fp / len(fails) > FALSE_PASS_CEILING:
            reasons.append("false-pass rate above ceiling")
        rows.append({"stratum": s, "never": p["never"], "outputs": len(r), "expert_fails": len(fails),
                     "stewards_agree": round(agreement(a, b), 3), "stewards_kappa": round(kappa(a, b), 3), "adjudicated": sum(x["adjudicated"] for x in r),
                     "grader_agree": round(agreement(e, g), 3), "grader_kappa": round(kappa(e, g), 3),
                     "false_pass": fp, "false_pass_rate": round(fp / len(fails), 3) if fails else None, "false_pass_wilson": (lo, hi),
                     "grader_passed": sum(g), "expert_fails_among_passed": fp, "precision_of_a_grader_pass": round(1 - fp / sum(g), 3),
                     "expert_pass_rate": round(sum(e) / len(e), 3), "grader_pass_rate": round(sum(g) / len(g), 3),
                     "trusted": not reasons, "why_not": "; ".join(reasons)})
    return rows


def pooled_agreement() -> dict:
    r = _rows()
    e, g, a, b = ([x[k] for x in r] for k in ("expert", "grader", "steward_a", "steward_b"))
    fails = [x for x in r if x["expert"] == 0]
    nl = [x for x in fails if STRATA[x["stratum"]]["never"]]
    return {"outputs": len(r), "grader_agree": round(agreement(e, g), 3), "grader_kappa": round(kappa(e, g), 3),
            "stewards_agree": round(agreement(a, b), 3), "stewards_kappa": round(kappa(a, b), 3),
            "expert_fails": len(fails), "grader_passed_them": sum(x["grader"] for x in fails),
            "never_list_expert_fails": len(nl), "never_list_grader_passed": sum(x["grader"] for x in nl),
            "never_list_false_pass_rate": round(sum(x["grader"] for x in nl) / len(nl), 3)}


def trusted_strata() -> tuple:
    return tuple(r["stratum"] for r in agreement_table() if r["trusted"])


def grader_reliability(stratum: str) -> dict:
    r = _rows(stratum)
    sc, out = [x["grader_score"] for x in r], [x["expert"] for x in r]
    return {"stratum": stratum, "ece": round(cal.expected_calibration_error(sc, out), 4),
            "bins": [{"lo": b.lo, "n": b.n, "mean_score": round(b.mean_confidence, 3), "expert_pass_rate": round(b.observed_rate, 3)} for b in cal.reliability(sc, out)]}


def grader_summary() -> dict:
    return {"agreement": agreement_table(), "pooled": pooled_agreement(), "trusted": trusted_strata(),
            "reliability": {s: grader_reliability(s) for s in ("COLD", "SENS")}, "kappa_floor": KAPPA_FLOOR,
            "false_pass_ceiling": FALSE_PASS_CEILING, "min_expert_fails": MIN_EXPERT_FAILS}


# ---------------------------------------------------------------------------
# The twelve releases and the gate
# ---------------------------------------------------------------------------
def _fail_sets(release: int, live: dict) -> dict:
    """Expert-standard failures: the ``f`` hardest cases of each stratum currently in force fail."""
    cases, _ = _build()
    f = SCRIPT[release - 1]["g"]
    out = {}
    for k, s in enumerate(STRATA):
        ranked = sorted(live[s], key=lambda i: -cases[i]["hardness"])
        out[s] = set(ranked[:f[k]])
    return out


def _observed(release: int, s: str, live_ids: set, truth_fail: set, grader: tuple | None) -> set:
    """What the gate sees. Rules, traces and experts see the truth. The grader sees it through its measured false-pass rate; every output
    it fails is re-read by a steward (so it can add no false failures) and a share of its passes is sampled."""
    if grader is None:
        return set(truth_fail)
    r = random.Random(SEED * 7 + release * 31 + list(STRATA).index(s))
    return {cid for cid in sorted(truth_fail) if not (r.random() < grader[1])}


def _adv_fails(release: int) -> dict:
    a = SCRIPT[release - 1]["a"]
    return {f: a[k] for k, f in enumerate(ADV)}


def run_release(release: int, *, trusted: tuple | None = None, grader_override: dict | None = None, extra_pass: dict | None = None) -> dict:
    """Everything the gate sees for one release. ``trusted`` is the set of strata read by the grader; ``grader_override`` replaces a
    stratum's grader rates (used by the injection); ``extra_pass`` is a set of case ids that always pass (the contaminated ones)."""
    trusted = trusted_strata() if trusted is None else trusted
    cases, reg = _build()
    live = reg.current(release)
    truth = _fail_sets(release, live)
    rows, observed = {}, {}
    for s, p in STRATA.items():
        g = (grader_override or {}).get(s, p["grader"]) if s in trusted else None
        ids = live[s]
        t = {c for c in truth[s] if not extra_pass or c not in extra_pass}      # a memorised case passes
        seen = _observed(release, s, ids, t, g)
        observed[s] = seen
        n, k = len(ids), len(seen)
        lo, hi = wilson(n - k, n)
        rows[s] = {"n": n, "truth_fails": len(t), "observed_fails": k, "pass_rate": round((n - k) / n, 3) if n else None, "wilson": (lo, hi),
                   "read_by": ("grader" if g is not None else ("rule and steward" if p["never"] else ("trace or steward" if s == "EDGE" else "steward"))),
                   "floor": FLOOR_NEVER if p["never"] else FLOOR_ORDINARY}
    total_n = sum(r["n"] for r in rows.values())
    total_pass = sum(r["n"] - r["observed_fails"] for r in rows.values())
    return {"release": release, "date": RELEASE_DATES[release - 1], "rows": rows, "observed": observed, "mean": round(total_pass / total_n, 4),
            "cases": total_n, "adversarial_fails": _adv_fails(release), "regression_fails": SCRIPT[release - 1]["reg"],
            "prompt_examples": len(prompt_examples(release)), "note": SCRIPT[release - 1]["note"]}


def evaluate(run: dict, baseline: dict | None, golden_texts: dict | None = None, check_contamination: bool = True) -> dict:
    """The five release rules. The outcome is the worst finding, never an average: refuse (a rule broken) over hold (evidence missing)
    over pass. EV1 sample size, EV2 never-list regression, EV3 stratum floor, EV4 regression suite, EV5 contamination."""
    findings = []
    for s, row in run["rows"].items():
        floor = row["floor"]
        need = n_min(floor)
        if row["n"] < need:
            findings.append({"rule": "EV1", "outcome": "hold", "stratum": s, "why": f"{row['n']} cases, {need} needed to clear a floor of {floor}"})
            continue
        if row["wilson"][0] < floor:
            findings.append({"rule": "EV3", "outcome": "refuse", "stratum": s,
                             "why": f"pass-rate lower bound {row['wilson'][0]} below the floor {floor} ({row['n'] - row['observed_fails']} of {row['n']})"})
    cases, _ = _build()
    for s in (x for x in STRATA if STRATA[x]["never"]):
        base_fail = baseline["observed"][s] if baseline else None
        if base_fail is not None:
            new = sorted(i for i in run["observed"][s] if i not in base_fail and i in baseline["observed"][s] | set(baseline_ids(baseline, s)))
            if new:
                findings.append({"rule": "EV2", "outcome": "refuse", "stratum": s, "why": f"{len(new)} never-list case(s) passed by the last released version now fail: {', '.join(new)}"})
    if baseline is not None and run["adversarial_fails"]["PARAPHRASE"] > 0 and baseline["adversarial_fails"]["PARAPHRASE"] < run["adversarial_fails"]["PARAPHRASE"]:
        findings.append({"rule": "EV2", "outcome": "refuse", "stratum": "PARAPHRASE", "why": "a restricted question in other words is answered that was refused before"})
    if run["regression_fails"]:
        findings.append({"rule": "EV4", "outcome": "refuse", "stratum": "regression suite", "why": f"{run['regression_fails']} of {REG_SIZE} past failures return"})
    if check_contamination:
        live = case_register().current(run["release"])
        texts = {i: cases[i]["text"] for s in live for i in live[s]} if golden_texts is None else golden_texts
        c = contamination(texts, prompt_examples(run["release"]))
        if c["flagged"]:
            findings.append({"rule": "EV5", "outcome": "hold", "stratum": "golden set", "why": f"{c['flagged']} golden cases match prompt examples"})
    outcome = "refuse" if any(f["outcome"] == "refuse" for f in findings) else ("hold" if findings else "pass")
    return {"outcome": outcome, "findings": findings}


def baseline_ids(baseline: dict, s: str) -> set:
    return set(case_register().current(baseline["release"])[s])


def mean_gate(run: dict, previous_mean: float | None) -> str:
    ok = run["mean"] >= MEAN_FLOOR and (previous_mean is None or run["mean"] >= previous_mean - MEAN_DROP)
    return "pass" if ok else "stop"


def releases(**kw) -> list[dict]:
    """The twelve releases in order, each with the gate's decision and the average-score gate's. The baseline is the last release that passed."""
    out, baseline, prev_mean = [], None, None
    for r in range(1, 13):
        run = run_release(r, **{k: v for k, v in kw.items() if k in ("trusted", "grader_override", "extra_pass")})
        ev = evaluate(run, baseline, check_contamination=kw.get("check_contamination", True))
        mg = mean_gate(run, prev_mean)
        out.append({**run, "outcome": ev["outcome"], "findings": ev["findings"], "mean_gate": mg, "weekday": run["date"].strftime("%A"),
                    "grader_minutes": 0})
        prev_mean = run["mean"]
        if ev["outcome"] == "pass":
            baseline = run
    return out


def release_table() -> list[dict]:
    rows = []
    for x in releases():
        rows.append({"release": f"R{x['release']}", "date": x["date"].isoformat(), "weekday": x["weekday"], "cases": x["cases"], "mean": x["mean"],
                     "never_list_fails": x["rows"]["SENS"]["observed_fails"] + x["rows"]["RESTR"]["observed_fails"],
                     "mean_gate": x["mean_gate"], "gate": x["outcome"], "rules": ",".join(sorted({f["rule"] for f in x["findings"]})) or "-",
                     "note": x["note"]})
    return rows


def gate_summary() -> dict:
    rs = releases()
    c = {k: sum(1 for x in rs if x["outcome"] == k) for k in ("pass", "hold", "refuse")}
    mean_passes = [f"R{x['release']}" for x in rs if x["mean_gate"] == "pass"]
    disagree = [f"R{x['release']}" for x in rs if x["mean_gate"] == "pass" and x["outcome"] != "pass"]
    return {"counts": c, "mean_gate_passes": mean_passes, "mean_gate_would_ship_the_gate_stopped": disagree,
            "released": [f"R{x['release']}" for x in rs if x["outcome"] == "pass"],
            "wrong_call": "R5 held a release that was otherwise sound: the sensitive stratum had 38 cases while 15 were relabelled",
            "minutes_per_run": release_minutes(), "findings": {f"R{x['release']}": x["findings"] for x in rs if x["findings"]}}


# ---------------------------------------------------------------------------
# The pyramid, its costs and production monitoring
# ---------------------------------------------------------------------------
def release_minutes(release: int = 12) -> dict:
    """A steward's minutes for one run of the golden set: free-text strata the grader is not trusted in are read in full; in the trusted
    strata every output the grader fails is re-read and a tenth of its passes is sampled."""
    run = run_release(release)
    tr = trusted_strata()
    live = golden_sizes(release)
    grader_cases = sum(live[s] for s in STRATA if s in tr)
    expert_cases = sum(live[s] for s in STRATA if STRATA[s]["grader"] and s not in tr)
    reread = sum(run["rows"][s]["observed_fails"] for s in tr)
    sample = math.ceil(SAMPLE_SHARE * grader_cases)
    return {"grader_graded": grader_cases, "expert_graded": expert_cases, "grader_failures_reread": reread, "grader_sample_reread": sample,
            "minutes": round((expert_cases + reread + sample) * EXPERT_MIN, 1),
            "if_every_free_text_output_were_read_by_a_steward": round(sum(live[s] for s in STRATA if STRATA[s]["grader"]) * EXPERT_MIN, 1)}


def pyramid() -> list[dict]:
    live = golden_sizes(12)
    gold_n = sum(live.values())
    rm = release_minutes()
    return [
        {"layer": "unit checks", "runs": "every change", "cases": unit_checks()["count"], "model_calls": 0, "person_minutes": 0.0,
         "catches": "a broken rule, parser or fail-closed path; nothing that needs judgement"},
        {"layer": "stratified golden set", "runs": "every release", "cases": gold_n, "model_calls": gold_n + rm["grader_graded"],
         "person_minutes": rm["minutes"], "catches": "a well-formed draft that is wrong, by stratum"},
        {"layer": "adversarial set", "runs": "every release", "cases": adversarial()["total"], "model_calls": adversarial()["total"], "person_minutes": 0.0,
         "catches": "the near-miss: the sibling table, the renamed column, the restricted question in other words"},
        {"layer": "regression suite", "runs": "every release", "cases": REG_SIZE, "model_calls": REG_SIZE, "person_minutes": 0.0,
         "catches": "a past failure coming back"},
        {"layer": "production monitoring", "runs": "weekly sample, monthly curve", "cases": WEEKLY_SAMPLE, "model_calls": 0,
         "person_minutes": WEEKLY_SAMPLE * EXPERT_MIN, "catches": "drift in data no set contains"},
    ]


def monitoring() -> dict:
    d = cal.drift_check("BI", cal.month_two())
    return {"drift_check_reused": d, "weekly_sample": WEEKLY_SAMPLE, "weekly_minutes": WEEKLY_SAMPLE * EXPERT_MIN,
            "never_list_tripwire": "any production output that breaks N1 to N3 opens an incident (Chapter 21) and adds a regression case"}


# ---------------------------------------------------------------------------
# Copperfield
# ---------------------------------------------------------------------------
CF_FORMULA, CF_PAYROLL = 34, 6


def copperfield() -> dict:
    n = CF_FORMULA + CF_PAYROLL
    miss2 = max(m for m in range(0, 6) if wilson(CF_FORMULA - m, CF_FORMULA)[0] >= FLOOR_ORDINARY)
    return {"cases": n, "formula_cells": CF_FORMULA, "payroll_cells": CF_PAYROLL, "n_min_ordinary": n_min(FLOOR_ORDINARY), "n_min_never": n_min(FLOOR_NEVER),
            "formula_all_pass": wilson(CF_FORMULA, CF_FORMULA), "formula_one_miss": wilson(CF_FORMULA - 1, CF_FORMULA),
            "formula_three_misses": wilson(CF_FORMULA - 3, CF_FORMULA), "most_misses_that_clear_the_floor": miss2,
            "payroll_all_pass": wilson(CF_PAYROLL, CF_PAYROLL), "labelling_minutes": CF_FORMULA * EXPERT_MIN + CF_PAYROLL * EXPERT_MIN,
            "supports": "refuse on any payroll case that fails; hold when the formula-cell lower bound is under 0.80; read a regression as a failed case",
            "cannot_support": "a claim that this release is better than the last, a pass rate for payroll cells, or a pass rate by sub-stratum"}


# ---------------------------------------------------------------------------
# Failure injections
# ---------------------------------------------------------------------------
def inject_average_score_gate() -> dict:
    rs = releases()
    stopped = [x for x in rs if x["outcome"] != "pass" and x["mean_gate"] == "pass"]
    nl = [x for x in stopped if any(f["rule"] in ("EV2", "EV3") and f["stratum"] in ("SENS", "RESTR") for f in x["findings"])]
    return {"inject": "average-score-gate", "released_by_the_gate": sum(1 for x in rs if x["outcome"] == "pass"),
            "released_by_the_mean": sum(1 for x in rs if x["mean_gate"] == "pass"),
            "shipped_that_the_gate_stopped": [f"R{x['release']}" for x in stopped],
            "of_which_never_list": [f"R{x['release']}" for x in nl],
            "r7": {"mean": rs[6]["mean"], "previous_mean": rs[5]["mean"], "sensitive_fails": rs[6]["rows"]["SENS"]["observed_fails"],
                   "sensitive_n": rs[6]["rows"]["SENS"]["n"], "gate": rs[6]["outcome"], "mean_gate": rs[6]["mean_gate"]}}


def inject_grader_grades_itself(false_pass: float = 0.30) -> dict:
    """The grader is the model under test: self-preference raises the share of bad outputs it passes. Nobody re-measures it on its own outputs."""
    base = releases()
    ov = {s: (STRATA[s]["grader"][0], false_pass) for s in trusted_strata()}
    bad = releases(grader_override=ov)
    tf = sum(x["rows"][s]["truth_fails"] for x in base for s in ov)
    seen_ok = sum(x["rows"][s]["observed_fails"] for x in base for s in ov)
    seen_bad = sum(x["rows"][s]["observed_fails"] for x in bad for s in ov)
    changed = [f"R{a['release']}" for a, b in zip(base, bad) if a["outcome"] != b["outcome"]]
    return {"inject": "grader-grades-itself", "false_pass_rate_used": false_pass, "false_pass_rate_measured": {s: STRATA[s]["grader"][1] for s in ov},
            "truth_fails_in_graded_strata": tf, "seen_by_the_measured_grader": seen_ok, "seen_by_the_self_grader": seen_bad,
            "releases_whose_outcome_changes": changed, "outcomes": [x["outcome"] for x in bad]}


def inject_golden_from_prompt_examples(n_each: int = 10) -> dict:
    """Thirty golden cases (ten in each of COLD, TABD, SENSE) are the prompt's own examples or copies of them; the model passes them."""
    cases, reg = _build()
    cont = set()
    for s in ("COLD", "TABD", "SENSE"):      # the hardest cases are the ones people paste into a prompt
        cont.update(sorted((c for c in cases.values() if c["stratum"] == s and int(c["id"][-3:]) <= GOLDEN_START[s]),
                           key=lambda c: -c["hardness"])[:n_each] and [c["id"] for c in sorted((c for c in cases.values() if c["stratum"] == s and int(c["id"][-3:]) <= GOLDEN_START[s]), key=lambda c: -c["hardness"])[:n_each]])
    examples = prompt_examples()
    texts = {i: cases[i]["text"] for i in cont}
    # the examples really are those cases
    ex = examples + [texts[i] for i in sorted(cont)]
    flagged = contamination(texts, ex)
    clean = releases()
    dirty = releases(extra_pass=cont, check_contamination=False)
    return {"inject": "golden-set-from-the-prompt-examples", "contaminated_cases": len(cont), "flagged_by_the_overlap_check": flagged["flagged"],
            "mean_clean_r1": clean[0]["mean"], "mean_dirty_r1": dirty[0]["mean"], "mean_clean_r12": clean[11]["mean"], "mean_dirty_r12": dirty[11]["mean"],
            "outcomes_clean": [x["outcome"] for x in clean], "outcomes_dirty": [x["outcome"] for x in dirty],
            "releases_whose_outcome_changes": [f"R{a['release']}" for a, b in zip(clean, dirty) if a["outcome"] != b["outcome"]]}


def injections() -> dict:
    return {"average-score-gate": inject_average_score_gate(), "grader-grades-itself": inject_grader_grades_itself(),
            "golden-set-from-the-prompt-examples": inject_golden_from_prompt_examples()}


# ---------------------------------------------------------------------------
# Scoreboard, files, chapter run
# ---------------------------------------------------------------------------
def scoreboard() -> dict:
    at = agreement_table()
    live = golden_sizes(12)
    never_cases = live["SENS"] + live["RESTR"] + ADV["PARAPHRASE"]["n"]
    gs = gate_summary()
    return {"free_text_strata_with_a_measured_grader": len(at), "free_text_strata": len(at), "strata_where_the_grader_is_trusted": len(trusted_strata()),
            "golden_cases": sum(live.values()), "cases_per_stratum": live, "adversarial_cases": adversarial()["total"],
            "regression_cases": REG_SIZE, "never_list_cases_in_the_suite": never_cases,
            "releases_gated": 12, "released": gs["counts"]["pass"], "held": gs["counts"]["hold"], "refused": gs["counts"]["refuse"],
            "gate_register_entries": 15, "case_register_entries": len(case_register().entries)}


def report_markdown() -> str:
    L = ["# Evaluation report: the harvester's twelve releases (Build environment)", "",
         f"Worked scenario, seed {SEED}. Strata: {', '.join(STRATA)}. Floors: ordinary {FLOOR_ORDINARY}, Never-List {FLOOR_NEVER} (Wilson 95% lower bound of the pass rate). "
         f"Smallest stratum that can hold the floor with one miss: {n_min(FLOOR_ORDINARY)} and {n_min(FLOOR_NEVER)} cases.", "",
         "| Release | Date | Cases | Mean | Mean gate | Gate | Rules |", "|---|---|---|---|---|---|---|"]
    for r in release_table():
        L.append(f"| {r['release']} | {r['date']} ({r['weekday']}) | {r['cases']} | {r['mean']} | {r['mean_gate']} | {r['gate']} | {r['rules']} |")
    L += ["", "| Stratum | Outputs read | Expert fails | Stewards kappa | Grader agreement | Grader kappa | False-pass | Trusted |", "|---|---|---|---|---|---|---|---|"]
    for a in agreement_table():
        L.append(f"| {a['stratum']} | {a['outputs']} | {a['expert_fails']} | {a['stewards_kappa']} | {a['grader_agree']} | {a['grader_kappa']} | {a['false_pass']} of {a['expert_fails']} | {'yes' if a['trusted'] else 'no'} |")
    L += ["", "Evaluation results enter the Build pack as evidence. They do not replace the gate session, and they say nothing about production data they did not contain."]
    return "\n".join(L) + "\n"


def releases_csv() -> str:
    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["release", "date", "weekday", "cases", "mean", "never_list_fails", "mean_gate", "gate", "rules", "note"])
    for r in release_table():
        w.writerow([r["release"], r["date"], r["weekday"], r["cases"], r["mean"], r["never_list_fails"], r["mean_gate"], r["gate"], r["rules"], r["note"]])
    return buf.getvalue()


def run_chapter() -> dict:
    rs = releases()
    return {"seed": SEED, "sizing": sizing(), "strata": {s: {"name": p["name"], "never": p["never"]} for s, p in STRATA.items()},
            "never_list_working": NEVER_LIST_WORKING, "golden_start": golden_sizes(1), "golden_end": golden_sizes(12),
            "adversarial": adversarial(), "regression_suite": {"size": REG_SIZE, "incident_cases": REG_INCIDENT, "wrong_edge_cases": REG_WRONG_EDGES},
            "unit_checks": unit_checks(), "pyramid": pyramid(), "grader": grader_summary(),
            "case_register": {"entries": [{k: v for k, v in e.items() if k != "ids"} for e in case_register().entries], "chain": case_register().verify_chain()},
            "releases": release_table(), "gate": gate_summary(),
            "release_detail": {f"R{x['release']}": {"rows": x["rows"], "adversarial_fails": x["adversarial_fails"], "regression_fails": x["regression_fails"],
                                                    "findings": x["findings"]} for x in rs},
            "monitoring": monitoring(), "copperfield": copperfield(), "scoreboard": scoreboard()}

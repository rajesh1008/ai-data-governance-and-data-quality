"""Chapter 5: Week One. Name the owners, score the candidate workflows, baseline before tools,
write the mechanism sentence.

Everything here is deterministic and runs on synthetic Halden fixtures (Worked scenario):

* ``NOMINATIONS``      the week-one owner conversations for the fifteen Chapter 4 datasets that had no name
                       on them, with the outcome of each (accepted, declined, team offered, pending, none);
* ``is_person``        the registry rule that an owner or a steward is a person, not a team or a role;
* ``apply_week_one``   the asset registry after the accepted names are recorded;
* ``CANDIDATES``       twelve candidate first workflows with the evidence behind each of the four tests;
* ``score``            the four tests (frequent, measurable, bounded, owned), 0 to 3 each, pass at 2;
* ``tickets``          twelve months of the Data Platform Engineering question queue, seeded;
* ``monthly`` / ``seasonality`` / ``baseline_sheet``  the baseline, the atypical-month check and the re-baseline;
* ``mechanism_check``  the seven parts a mechanism sentence must name before a CFO will read it;
* ``run_week_one``     the whole chapter, ending in the Scoreboard cells it moves.

No language model is called. The ticket queue is generated from a fixed seed; the effect sizes behind it
(quarter-end load, the October trace) are Worked scenario inputs stated in ``TICKET_INPUTS``.
"""
from __future__ import annotations

import dataclasses
import math
import random
import re
import statistics as st
from dataclasses import dataclass

from . import governance as g
from . import value as v
from .lineage import LineageGraph

SEED = 20261028
TESTS = ("frequent", "measurable", "bounded", "owned")
PASS_MARK = 2

# ---------------------------------------------------------------------------
# 1. Owners: the registry accepts a person, not a team or a role
# ---------------------------------------------------------------------------
_TEAM_WORDS = ("team", "group", "systems", "department", "office", "function", "finance", "operations",
               "engineering", "analyst", "manager", "controller", "steward", "nominee", "placeholder", "tbc")


def is_person(name: str | None) -> bool:
    """A registry owner or steward is a named person: two or more capitalised words and no team or role words.
    'Walt Brubaker' passes; 'group finance systems', 'senior analyst, Manufacturing Finance' and
    'the P19 plant controller' do not."""
    if not name or "," in name or "(" in name:
        return False
    words = name.split()
    if len(words) < 2 or any(w.lower() in _TEAM_WORDS for w in words):
        return False
    return all(re.match(r"^[A-Z][a-z'\-]+$", w) for w in words)


def role_strings(assets: dict[str, g.Asset]) -> list[dict]:
    """Owner or steward entries that are filled but are not a person (Chapter 4 open item)."""
    out = []
    for a in assets.values():
        for role in ("owner", "steward"):
            val = getattr(a, role)
            if val and not is_person(val):
                out.append({"table": a.name, "role": role, "value": val})
    return out


@dataclass(frozen=True)
class Nomination:
    table: str
    candidate: str | None      # who was asked (a person or what was offered)
    evidence: str              # why that candidate: who loads, queries, changes or signs off the table
    outcome: str               # accepted | declined | team offered | pending | no candidate
    day: str                   # ISO date of the outcome in week one
    steward: str | None = None
    note: str = ""


OUTCOMES = ("accepted", "declined", "team offered", "pending", "no candidate")

# Worked scenario: week one is Monday 30 November to Friday 4 December 2026.
NOMINATIONS: tuple[Nomination, ...] = (
    Nomination("wh_inv_snapshot_daily", "Walt Brubaker",
               "Manufacturing Finance runs most queries against it; his close workbook reads it", "accepted",
               "2026-12-01", "Teresa Lund", "accepts for the board purpose; wants the 2019 comment withdrawn"),
    Nomination("stg_inventory_q_end", "group finance systems",
               "SQL header 'Owner: group finance systems'", "team offered", "2026-11-30", None,
               "refused by the registry: a team cannot be an owner; Steven Kaminski asked to name a person"),
    Nomination("stg_inventory_q_end", "Owen Brandt",
               "manager of group finance systems, named by Steven Kaminski", "accepted", "2026-12-03", None,
               "steward still to be named"),
    Nomination("copilot_query_log", "Hannah Voss",
               "product owner for data tooling; the log is her product's output", "accepted", "2026-11-30",
               "Hannah Voss"),
    Nomination("ref_erp_instance", "Ravi Sundaram",
               "his team operates all forty instances", "declined", "2026-12-01", None,
               "custodian, not owner: 'I run it; I do not decide what counts as an instance'"),
    Nomination("ext_P19_onhand", "the P19 plant controller",
               "runs the procedure that writes the extract", "pending", "2026-12-04", None,
               "plant manager has not agreed"),
    Nomination("ref_plant", "operations nominee (to be named by Carl Henriksen)",
               "plant master changes are approved in the COO's office", "pending", "2026-12-04"),
    Nomination("dim_supplier", "procurement (to be named)", "supplier master maintained by procurement",
               "pending", "2026-12-04"),
    Nomination("dim_material", "Walt Brubaker", "standard costs are his; the material master is not",
               "declined", "2026-12-01", None, "will own one more table this quarter, not two"),
    Nomination("fct_po_receipt", "procurement (to be named)", "receipts are posted by plant receiving",
               "pending", "2026-12-04"),
    Nomination("fct_ship_line", "operations nominee (to be named by Carl Henriksen)",
               "on-time delivery has seven definitions and no owner", "pending", "2026-12-04"),
    Nomination("hr_payroll_plant", "human resources (to be named)",
               "sensitive asset: Ingrid Solberg will not allow indexing until an owner is named", "pending",
               "2026-12-04"),
    Nomination("contract_pricing", "sales (to be named)", "commercially confidential", "pending", "2026-12-04"),
    Nomination("eng_drawing_register", "engineering (to be named)",
               "export classification is set by trade compliance", "pending", "2026-12-04"),
    Nomination("fct_work_order", "plant operations (to be named)", "work orders are plant data", "pending",
               "2026-12-04"),
    Nomination("pl_legacy_zz", None, "nobody loads, queries or changes it knowingly since 2022",
               "no candidate", "2026-11-30", None,
               "on the two-week clock from 30 Nov 2026; flagged unowned and withdrawn from agent use on 14 Dec if still unclaimed"),
)

TERESA = "Teresa Lund"   # the senior analyst, Manufacturing Finance, named in week one


def final_outcomes(noms: tuple[Nomination, ...] = NOMINATIONS) -> dict[str, Nomination]:
    """The last recorded outcome per table (a later accepted name supersedes an offered team)."""
    last: dict[str, Nomination] = {}
    for n in sorted(noms, key=lambda n: n.day):
        last[n.table] = n
    return last


def apply_week_one(assets: dict[str, g.Asset] = g.ASSETS,
                   noms: tuple[Nomination, ...] = NOMINATIONS) -> dict[str, g.Asset]:
    """Record accepted names that pass ``is_person``; replace the steward role string with Teresa Lund."""
    out = dict(assets)
    for name, a in assets.items():
        if a.steward == "senior analyst, Manufacturing Finance":
            out[name] = dataclasses.replace(a, steward=TERESA)
    for n in final_outcomes(noms).values():
        if n.outcome != "accepted" or not is_person(n.candidate):
            continue
        base = out.get(n.table) or g.Asset(n.table, None, None, g.DPE)
        out[n.table] = dataclasses.replace(base, owner=n.candidate,
                                           steward=n.steward if is_person(n.steward) else base.steward)
    return out


def naming_summary(noms: tuple[Nomination, ...] = NOMINATIONS) -> dict:
    fin = final_outcomes(noms)
    counts = {o: sum(1 for n in fin.values() if n.outcome == o) for o in OUTCOMES}
    refused_teams = [n.table for n in noms if n.outcome == "team offered"]
    return {"tables": len(fin), "final": counts, "team_offers_refused": refused_teams,
            "accepted": sorted(t for t, n in fin.items() if n.outcome == "accepted"),
            "declined": sorted(t for t, n in fin.items() if n.outcome == "declined"),
            "conversations": len(noms)}


def signable(assets: dict[str, g.Asset]) -> dict:
    """Datasets of the Chapter 4 twenty with a named person (owner or steward) who could sign a draft."""
    from .capability import DATASETS
    ok = [d.name for d in DATASETS if any(is_person(x) for x in
                                          ((assets.get(d.name) or g.Asset(d.name, None, None, None)).owner,
                                           (assets.get(d.name) or g.Asset(d.name, None, None, None)).steward))]
    return {"count": len(ok), "of": len(DATASETS), "datasets": ok}


# ---------------------------------------------------------------------------
# 2. Twelve candidate first workflows and the four tests
# ---------------------------------------------------------------------------
SENSITIVE = {"hr_payroll_plant", "contract_pricing", "eng_drawing_register", "dim_supplier"}
# A concept counts as owned only when its definition is approved and signed by a named owner (the resolver's test).
# The gross latest-snapshot concept has a nominee from 3 Dec 2026 but no signed definition, so it is not owned.
CONCEPT_OWNED = {"inventory, net, quarter-end": True, "inventory, gross, latest snapshot": False,
                 "on-hand owned stock": False, "on-time delivery": False, "supplier (legal entity)": False}


@dataclass(frozen=True)
class Candidate:
    cid: str
    name: str
    arc: int | None                 # 1 harvester, 2 semantic layer, 3 quality agents, 4 data assistant
    sponsor: str
    workflow_owner: str | None      # the person who owns the number the workflow moves
    events_per_week: float | None   # None: computed from the ticket fixture
    baseline_months: int            # months of timestamped history for the measure
    outcome_measure: bool           # is there a countable outcome (not just activity)?
    tables: tuple[str, ...]
    concepts: tuple[str, ...]
    systems: int
    open_scope: bool = False        # "any question", "every asset"
    unit: str = ""


# Worked scenario inputs, except C01's volume, which comes from the ticket fixture.
CANDIDATES: tuple[Candidate, ...] = (
    Candidate("C01", "Harvester for the inventory chain: parsed lineage and steward-approved descriptions", 1,
              "Elena Vasquez", "Ravi Sundaram", None, 12, True,
              ("rpt_board_inventory", "mart_inventory_net_by_plant", "int_inventory_owned", "stg_inventory_q_end",
               "wh_inv_snapshot_daily", "wh_inv_reserve", "fin_manual_adjustment", "ext_P19_onhand", "ref_plant"),
              ("inventory, net, quarter-end", "on-hand owned stock"), 3,
              unit="inventory lineage and definition questions to Data Platform Engineering"),
    Candidate("C02", "Semantic layer serving the two inventory definitions to the copilot", 2,
              "Elena Vasquez", "Hannah Voss", 12.0, 6, True,
              ("rpt_board_inventory", "mart_inventory_net_by_plant", "wh_inv_snapshot_daily", "copilot_query_log"),
              ("inventory, net, quarter-end", "inventory, gross, latest snapshot"), 4,
              unit="copilot inventory questions"),
    Candidate("C03", "Quality agent proposing supplier-master merges for steward approval", 3,
              "Steven Kaminski", None, 15.0, 3, True, ("dim_supplier", "fct_po_receipt"),
              ("supplier (legal entity)",), 40, unit="proposed merges"),
    Candidate("C04", "Data assistant: business users ask the catalogue anything", 4,
              "Carl Henriksen", "Carl Henriksen", 400.0, 6, False,
              ("copilot_query_log", "hr_payroll_plant", "contract_pricing", "dim_supplier", "fct_ship_line",
               "wh_inv_snapshot_daily", "rpt_board_inventory"),
              ("inventory, gross, latest snapshot", "on-time delivery"), 6, open_scope=True,
              unit="questions from about 600 copilot users"),
    Candidate("C05", "Close explainer agent (A1)", None, "Steven Kaminski", "Walt Brubaker", 0.3, 12, True,
              ("rpt_board_inventory", "mart_inventory_net_by_plant", "int_inventory_owned", "stg_inventory_q_end",
               "wh_inv_snapshot_daily", "wh_inv_reserve", "fin_manual_adjustment"),
              ("inventory, net, quarter-end",), 2, unit="close variance questions"),
    Candidate("C06", "P19 production-planning agent (A3)", None, "Carl Henriksen", "Carl Henriksen", 25.0, 3, True,
              ("ext_P19_onhand", "wh_inv_snapshot_daily", "dim_material"), ("on-hand owned stock",), 2,
              unit="planning runs"),
    Candidate("C07", "Supplier delivery chaser (A4)", None, "Carl Henriksen", None, 60.0, 0, False,
              ("fct_ship_line", "fct_po_receipt", "dim_supplier"), ("on-time delivery",), 3,
              unit="late-delivery chases"),
    Candidate("C08", "Excess-and-obsolete reserve reviewer (A5)", None, "Steven Kaminski", "Walt Brubaker", 0.25,
              12, True, ("wh_inv_reserve", "wh_inv_snapshot_daily"), ("inventory, net, quarter-end",), 2,
              unit="reserve reviews"),
    Candidate("C09", "Sensitive-data discovery on HR and pricing tables", None, "Ingrid Solberg",
              "Ingrid Solberg", 0.0, 0, False, ("hr_payroll_plant", "contract_pricing", "eng_drawing_register"),
              (), 3, unit="one-off classification pass"),
    Candidate("C10", "Weekly audit of the copilot's inventory answers against the approved figure", None,
              "Elena Vasquez", "Hannah Voss", 12.0, 6, True,
              ("copilot_query_log", "rpt_board_inventory", "wh_inv_snapshot_daily"),
              ("inventory, net, quarter-end",), 2, unit="copilot inventory answers"),
    Candidate("C11", "Unit-of-measure check for bar stock measured in feet", None, "Walt Brubaker", "Walt Brubaker",
              8.0, 12, True, ("dim_material", "wh_inv_snapshot_daily"), (), 2, unit="material lines checked"),
    Candidate("C12", "Draft descriptions for every catalogue asset and accept them in bulk", None,
              "Carl Henriksen", None, 5000.0, 0, False, (), (), 2, open_scope=True,
              unit="catalogue assets"),
)


def _owned(item: str, assets: dict[str, g.Asset]) -> bool:
    if item in CONCEPT_OWNED:
        return CONCEPT_OWNED[item]
    a = assets.get(item)
    return a is not None and is_person(a.owner)


def score(c: Candidate, assets: dict[str, g.Asset], events_per_week: float | None = None) -> dict:
    """Four tests, each 0 to 3, with the reason. A workflow is eligible only if every test scores 2 or more;
    the total ranks eligible workflows and never rescues a failed test."""
    epw = c.events_per_week if c.events_per_week is not None else events_per_week
    f = 3 if epw >= 20 else 2 if epw >= 5 else 1 if epw >= 1 else 0
    m = (3 if c.baseline_months >= 12 else 2 if c.baseline_months >= 3 else 1 if c.baseline_months >= 1 else 0)
    if not c.outcome_measure:
        m = min(m, 1)
    unowned_sensitive = [t for t in c.tables if t in SENSITIVE and not _owned(t, assets)]
    if c.open_scope:
        b = 0
    elif unowned_sensitive:
        b = 1
    elif len(c.tables) <= 10 and c.systems <= 3:
        b = 3
    elif len(c.tables) <= 25 and c.systems <= 6:
        b = 2
    else:
        b = 1
    items = list(c.tables) + list(c.concepts)
    share = (sum(_owned(i, assets) for i in items) / len(items)) if items else 0.0
    if not is_person(c.workflow_owner):
        o = 0
    elif share == 1.0:
        o = 3
    elif share >= 2 / 3:
        o = 2
    else:
        o = 1
    s = {"frequent": f, "measurable": m, "bounded": b, "owned": o}
    failed = [t for t in TESTS if s[t] < PASS_MARK]
    return {"cid": c.cid, "name": c.name, "arc": c.arc, "sponsor": c.sponsor, "scores": s, "total": sum(s.values()),
            "eligible": not failed, "failed": failed, "events_per_week": round(epw, 1),
            "owned_share": round(share, 3), "owned_items": f"{sum(_owned(i, assets) for i in items)} of {len(items)}",
            "unowned_sensitive": unowned_sensitive}


def grid(assets: dict[str, g.Asset], events_per_week_c01: float) -> list[dict]:
    rows = [score(c, assets, events_per_week_c01) for c in CANDIDATES]
    return sorted(rows, key=lambda r: (not r["eligible"], -r["total"], r["cid"]))


# ---------------------------------------------------------------------------
# 3. The question queue: twelve months of tickets (seeded), the baseline and the atypical month
# ---------------------------------------------------------------------------
MONTHS = ("2025-12", "2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06", "2026-07", "2026-08",
          "2026-09", "2026-10", "2026-11")
QUARTER_END = {"2025-12", "2026-03", "2026-06", "2026-09"}
TICKET_INPUTS = {   # Worked scenario inputs for the generator
    "base_per_month": 92, "quarter_end_volume": 1.35, "october_volume": 1.9,
    "median_hours": 2.4, "quarter_end_hours": 1.2, "october_hours": 1.55,
    "median_cycle_days": 3.5, "quarter_end_cycle": 1.3, "october_cycle": 2.4,
    "reopen_p": 0.08, "reopen_p_qe": 0.10, "reopen_p_oct": 0.16, "wrong_p": 0.035, "wrong_p_oct": 0.06,
    "types": {"lineage": 0.55, "definition": 0.30, "access or other": 0.15},
    "engineers": {"eng01": 0.40, "eng02": 0.17, "eng03": 0.09, "eng04": 0.08, "eng05": 0.07, "eng06": 0.06,
                  "eng07": 0.05, "eng08": 0.04, "eng09": 0.04},
    "eng04_resigned": "2026-10-16", "retirement_eligible": ("eng01", "eng02"),
    "loaded_hour_usd": 95.0, "sql_share_of_pipelines": 1870 / 2400,
}


@dataclass(frozen=True)
class Ticket:
    tid: str
    month: str
    qtype: str
    engineer: str
    hours: float
    cycle_days: float
    reopened: bool
    wrong: bool


def tickets(seed: int = SEED, inject: tuple[str, float] | None = None) -> list[Ticket]:
    """The inventory-domain questions in the DPE-ASK queue, December 2025 to November 2026.
    ``inject=(month, factor)`` keeps only that share of one month's questions, as if the queue had been
    closed for part of the month (the Try It Yourself failure injection; factor below 1)."""
    p = TICKET_INPUTS
    rng = random.Random(seed)
    out: list[Ticket] = []
    types, tw = zip(*p["types"].items())
    engs, ew = zip(*p["engineers"].items())
    for mon in MONTHS:
        qe, octo = mon in QUARTER_END, mon == "2026-10"
        vol = p["base_per_month"] * (p["quarter_end_volume"] if qe else 1) * (p["october_volume"] if octo else 1)
        hf = (p["quarter_end_hours"] if qe else 1) * (p["october_hours"] if octo else 1)
        cf = (p["quarter_end_cycle"] if qe else 1) * (p["october_cycle"] if octo else 1)
        n = round(vol * (0.92 + 0.16 * rng.random()))
        rp = p["reopen_p_oct"] if octo else p["reopen_p_qe"] if qe else p["reopen_p"]
        wp = p["wrong_p_oct"] if octo else p["wrong_p"]
        for i in range(n):
            eng = rng.choices(engs, ew)[0]
            if eng == "eng04" and mon in ("2026-11",):
                eng = "eng01"
            out.append(Ticket(f"DPE-ASK-{mon.replace('-', '')}-{i + 1:03d}", mon, rng.choices(types, tw)[0], eng,
                              round(p["median_hours"] * hf * math.exp(rng.gauss(0, 0.55)), 2),
                              round(p["median_cycle_days"] * cf * math.exp(rng.gauss(0, 0.6)), 1),
                              rng.random() < rp, rng.random() < wp))
    if inject:
        # Applied after generation so that every other month is unchanged: keep the first share of the month.
        mon, factor = inject
        month = [t for t in out if t.month == mon]
        keep = {t.tid for t in month[:round(len(month) * factor)]}
        out = [t for t in out if t.month != mon or t.tid in keep]
    return out


def monthly(ts: list[Ticket]) -> list[dict]:
    rows = []
    for mon in MONTHS:
        m = [t for t in ts if t.month == mon]
        rows.append({"month": mon, "quarter_end": mon in QUARTER_END, "questions": len(m),
                     "engineer_hours": round(sum(t.hours for t in m), 1),
                     "median_hours": round(st.median(t.hours for t in m), 2),
                     "median_cycle_days": round(st.median(t.cycle_days for t in m), 1),
                     "reopened_pct": round(100 * sum(t.reopened for t in m) / len(m), 1),
                     "wrong_pct": round(100 * sum(t.wrong for t in m) / len(m), 1)})
    return rows


def seasonality(rows: list[dict], measure: str = "engineer_hours", high: float = 1.5, low: float = 0.67) -> list[dict]:
    """Compare each month with the median of the other months in the same phase (quarter-end or not).
    A ratio outside [low, high] is atypical; the quarter-end difference itself is seasonal, not atypical."""
    out = []
    for r in rows:
        peers = [x[measure] for x in rows if x["quarter_end"] == r["quarter_end"] and x["month"] != r["month"]]
        ref = st.median(peers)
        ratio = r[measure] / ref
        out.append({"month": r["month"], "quarter_end": r["quarter_end"], measure: r[measure],
                    "same_phase_median": round(ref, 1), "ratio": round(ratio, 2),
                    "atypical": ratio > high or ratio < low})
    return out


def phase_effect(rows: list[dict], measure: str = "engineer_hours") -> dict:
    qe = [r[measure] for r in rows if r["quarter_end"]]
    other = [r[measure] for r in rows if not r["quarter_end"] and r["month"] != "2026-10"]
    return {"quarter_end_median": round(st.median(qe), 1), "other_median_excl_october": round(st.median(other), 1),
            "ratio": round(st.median(qe) / st.median(other), 2)}


def baseline_sheet(ts: list[Ticket], naive_month: str = "2026-10") -> dict:
    """The naive one-month baseline against the like-for-like one: medians by phase over the months the
    seasonality check does not flag, and an annual figure built from 8 ordinary and 4 quarter-end months."""
    rows = monthly(ts)
    flags = {s["month"]: s["atypical"] for s in seasonality(rows)}
    naive = next(r for r in rows if r["month"] == naive_month)
    keep = [r for r in rows if not flags[r["month"]]]
    measures = ("questions", "engineer_hours", "median_hours", "median_cycle_days", "reopened_pct", "wrong_pct")

    def med(rs, k):
        return round(st.median(r[k] for r in rs), 2)
    ordinary = {k: med([r for r in keep if not r["quarter_end"]], k) for k in measures}
    qend = {k: med([r for r in keep if r["quarter_end"]], k) for k in measures}
    annual_hours = round(8 * ordinary["engineer_hours"] + 4 * qend["engineer_hours"], 1)
    return {"naive_month": naive_month, "naive": {k: naive[k] for k in measures},
            "naive_annualised_hours": round(12 * naive["engineer_hours"], 1),
            "excluded_months": sorted(m for m, f in flags.items() if f),
            "ordinary_month": ordinary, "quarter_end_month": qend, "annual_hours_like_for_like": annual_hours,
            "overstatement_pct": round(100 * (12 * naive["engineer_hours"] / annual_hours - 1), 1)}


def queue_facts(ts: list[Ticket]) -> dict:
    """Who answers, and how much of the queue the parsed graph could reach at most."""
    n = len(ts)
    by_eng: dict[str, int] = {}
    for t in ts:
        by_eng[t.engineer] = by_eng.get(t.engineer, 0) + 1
    top = max(by_eng, key=by_eng.get)
    retire = sum(by_eng.get(e, 0) for e in TICKET_INPUTS["retirement_eligible"])
    lineage = sum(1 for t in ts if t.qtype == "lineage")
    ceiling = lineage * TICKET_INPUTS["sql_share_of_pipelines"]
    weeks = 365 / 7
    return {"questions_12_months": n, "per_week": round(n / weeks, 1),
            "by_type": {k: sum(1 for t in ts if t.qtype == k) for k in TICKET_INPUTS["types"]},
            "top_engineer": top, "top_engineer_share_pct": round(100 * by_eng[top] / n, 1),
            "retirement_eligible_share_pct": round(100 * retire / n, 1),
            "answered_by_engineer_who_resigned": by_eng.get("eng04", 0),
            "parse_reachable_ceiling_pct": round(100 * ceiling / n, 1),
            "sql_share_of_pipelines_pct": round(100 * TICKET_INPUTS["sql_share_of_pipelines"], 1)}


# ---------------------------------------------------------------------------
# 4. The mechanism sentence
# ---------------------------------------------------------------------------
MECHANISM_PARTS = ("change", "measure", "baseline", "target_and_date", "counted_by", "money_or_risk", "owner")


@dataclass(frozen=True)
class Mechanism:
    arc: str
    change: str | None
    measure: str | None
    baseline: str | None
    target_and_date: str | None
    counted_by: str | None
    money_or_risk: str | None
    owner: str | None

    def sentence(self) -> str:
        return (f"{self.change}, so that {self.measure} moves from {self.baseline} to {self.target_and_date}, "
                f"counted by {self.counted_by}; {self.money_or_risk}. Owner: {self.owner}.")


def mechanism_check(m: Mechanism) -> list[str]:
    """What a CFO would send back: any missing part, an owner who is not a person, a baseline with no number,
    a target with no date."""
    probs = [f"missing: {p}" for p in MECHANISM_PARTS if not getattr(m, p)]
    if m.owner and not is_person(m.owner):
        probs.append("owner is not a named person")
    if m.baseline and not re.search(r"\d", m.baseline):
        probs.append("baseline has no number")
    if m.target_and_date and not re.search(r"20\d\d", m.target_and_date):
        probs.append("target has no date")
    return probs


def mechanisms(sheet: dict, facts: dict) -> list[Mechanism]:
    o = sheet["ordinary_month"]["engineer_hours"]
    q = sheet["quarter_end_month"]["engineer_hours"]
    return [
        Mechanism("1 harvester (C01)",
                  "Parse the inventory pipelines and have each drafted description in the inventory chain approved "
                  "by its named steward",
                  "engineer hours a month spent answering inventory lineage and definition questions",
                  f"{o:,.1f} in an ordinary month and {q:,.1f} in a quarter-end month (like-for-like, December 2025 "
                  "to November 2026, October excluded)",
                  "a reduction of a quarter in both by 31 March 2027, with the wrong-answer share no higher than "
                  "its baseline",
                  "Ravi Sundaram from the DPE-ASK queue, weekly",
                  "the hours return to the engineering backlog and are priced at the loaded rate as capacity, not "
                  f"cash; the share of questions only two retirement-eligible engineers answer "
                  f"({facts['retirement_eligible_share_pct']}%) falls",
                  "Ravi Sundaram"),
        Mechanism("2 semantic layer (C02)",
                  "Serve the approved net quarter-end definition and the gross latest-snapshot definition to the "
                  "copilot through one governed layer",
                  "share of copilot inventory answers that match an approved definition and say which",
                  "not yet measured (the log records questions and answers, not which definition was used)",
                  "a number set after four weeks of the weekly audit, by 31 March 2027",
                  "Hannah Voss from the copilot query log",
                  "fewer board and operations figures that disagree without saying why",
                  "Hannah Voss"),
        Mechanism("3 quality agents (C03)",
                  "Propose supplier-master merges for one steward to approve per record",
                  "duplicate supplier records across the forty instances",
                  "7 in 100 in the Chapter 3 sample of 61,000 records",
                  "to be set by the owner of the supplier master by 30 June 2027",
                  "the supplier-master steward from a fresh sample",
                  "about $85 a duplicate a year in Chapter 3's worked scenario",
                  None),
        Mechanism("4 data assistant (C04)",
                  "Let business users ask the catalogue in plain language",
                  "questions answered correctly without an analyst",
                  "unknown",
                  "most questions answered",
                  "the vendor",
                  "productivity",
                  "the business"),
    ]


# ---------------------------------------------------------------------------
# 5. The whole chapter
# ---------------------------------------------------------------------------
def run_week_one(db, graph: LineageGraph, names, registry, assets: dict[str, g.Asset] = g.ASSETS) -> dict:
    after = apply_week_one(assets)
    ts = tickets()
    facts = queue_facts(ts)
    epw = facts["per_week"]
    before_grid, after_grid = grid(assets, epw), grid(after, epw)
    rows = monthly(ts)
    sheet = baseline_sheet(ts)
    inj = tickets(inject=("2026-05", 0.45))
    inj_rows = monthly(inj)
    inj_naive = baseline_sheet(inj, naive_month="2026-05")
    ready0 = v.readiness(v.AGENTS, names, registry, assets, graph)
    ready1 = v.readiness(v.AGENTS, names, registry, after, graph)
    aud0 = g.authority_audit(graph, "rpt_board_inventory", assets)
    aud1 = g.authority_audit(graph, "rpt_board_inventory", after)
    mech = mechanisms(sheet, facts)
    rate = TICKET_INPUTS["loaded_hour_usd"]
    quarter_cut = round(0.25 * sheet["annual_hours_like_for_like"], 1)
    carl = next(r for r in after_grid if r["cid"] == "C04")
    return {
        "naming": naming_summary(),
        "nominations": [dataclasses.asdict(n) for n in NOMINATIONS],
        "role_strings_before": role_strings(assets), "role_strings_after": role_strings(after),
        "signable_before": signable(assets), "signable_after": signable(after),
        "authority_before": {k: aud0[k] for k in ("tables", "tables_with_gaps", "role_gaps", "tables_without_owner")},
        "authority_after": {k: aud1[k] for k in ("tables", "tables_with_gaps", "role_gaps", "tables_without_owner")},
        "readiness_before": {"can_start": ready0["can_start"], "total": ready0["total"],
                             "claimed_usd_startable": ready0["claimed_usd_startable"]},
        "readiness_after": {"can_start": ready1["can_start"], "total": ready1["total"],
                            "claimed_usd": ready1["claimed_usd"],
                            "claimed_usd_startable": ready1["claimed_usd_startable"],
                            "agents": {a["agent"]: a["blockers"] for a in ready1["agents"]}},
        "grid_before": before_grid, "grid_after": after_grid,
        "eligible_before": [r["cid"] for r in before_grid if r["eligible"]],
        "eligible_after": [r["cid"] for r in after_grid if r["eligible"]],
        "carl_favourite": carl,
        "queue": facts, "monthly": rows, "seasonality": seasonality(rows), "phase_effect": phase_effect(rows),
        "baseline_sheet": sheet,
        "target": {"quarter_reduction_hours_a_year": quarter_cut,
                   "capacity_usd_a_year_at_loaded_rate": round(quarter_cut * rate, 2), "loaded_hour_usd": rate},
        "mechanisms": [{"arc": m.arc, "sentence": m.sentence(), "problems": mechanism_check(m)} for m in mech],
        "injection": {"month": "2026-05", "factor": 0.45,
                      "seasonality": [s for s in seasonality(inj_rows) if s["atypical"]],
                      "naive": inj_naive["naive"], "naive_annualised_hours": inj_naive["naive_annualised_hours"],
                      "annual_hours_like_for_like": inj_naive["annual_hours_like_for_like"],
                      "understatement_pct": round(100 * (inj_naive["naive_annualised_hours"]
                                                         / inj_naive["annual_hours_like_for_like"] - 1), 1)},
        "scoreboard": {
            "owners_named_this_week": naming_summary()["final"]["accepted"],
            "datasets_signable": f"{signable(after)['count']} of {signable(after)['of']}",
            "board_figure_tables_without_owner": f"{len(aud1['tables_without_owner'])} of {aud1['tables']}",
            "agents_able_to_start": f"{ready1['can_start']} of {ready1['total']}",
            "first_workflow": after_grid[0]["cid"],
            "week_one_kpi_baseline_hours": {"ordinary_month": sheet["ordinary_month"]["engineer_hours"],
                                            "quarter_end_month": sheet["quarter_end_month"]["engineer_hours"]},
        },
    }

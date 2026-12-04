"""Chapter 25: the harvester. Descriptions a drafter proposes, edges a proposer infers, and the steward who decides.

The harvester is the arc-one pipeline (parser core, drafts, steward queue). It is the first supply-side tool to go through
HAL-GATE-001, and its rule is the one Chapter 24 set for every agent: a gate admits it to propose, never to publish.

* ``gate_passage``   the harvester's Intent and Design packs, decided by ``gates.evaluate`` (unchanged) and appended to the
                     register of the first session as entries 13 to 15
* ``batch``          the trial batch: the tables read by A1, A3 and A5, their columns with the steward's key (written before
                     any draft), the evidence the harvester may read, and the tables refused at the enrichment checks
* ``draft_column``   the stand-in drafter: a deterministic script that writes one clause per piece of evidence and cites it.
                     It is not a language model. Its one deliberate weakness is the elaborating clause with no source.
* ``check_draft``    deterministic checks before any steward sees a draft: strip clauses with no evidence, refuse a draft that
                     only restates the name, refer a column with nothing to say
* ``review_queue``   the review-queue fixture: every item, its state, the steward, the decision and the minutes
* ``edges``          proposed edges from warehouse columns to BI models and spreadsheets the parser cannot read, each with
                     its evidence, decided by the rule that a name never confirms an edge
* ``copperfield``    the same pipeline on the January 2028 lot register, for one analyst
* ``inject_*``       three failure injections (restate-name, publish-on-similarity, name-match-edge)

Halden and Copperfield are Worked scenarios. Every number comes from code with a fixed seed. No language model is called.
The steward's minutes per decision and the review budgets are stated assumptions, not measurements.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import random
import re
from collections import Counter, defaultdict

from . import gates

SEED = 20261053
AGENT_ID = "HV"
AGENT_NAME = "Harvester (arc 1)"
OWNER = "Hannah Voss"
PREPARER = "Priya Raman"
FIRST_SUBMITTED = dt.date(2028, 4, 3)      # Mon
FIRST_DECIDED = dt.date(2028, 4, 6)        # Thu: Intent held, I-DEC
RESUBMITTED = dt.date(2028, 4, 10)         # Mon
GATE_SESSION = dt.date(2028, 4, 13)        # Thu: Intent pass, Design with one condition
TRIAL_START = dt.date(2028, 4, 17)         # Mon
TRIAL_END = dt.date(2028, 4, 28)           # Fri
STEWARD_BACK = dt.date(2028, 4, 24)        # Mon: Rodrigo Salas back from leave
GOVERNABLE_ASSETS = 1834

# ---------------------------------------------------------------------------
# Minutes per steward action (stated assumptions) and the trial budgets
# ---------------------------------------------------------------------------
MINUTES = {"approve": 1.0, "edit": 4.0, "reject": 1.5, "write": 6.0, "table_edit": 4.0, "table_write": 8.0,
           "edge_confirm": 5.0, "edge_reject": 3.0, "edge_wait": 1.0}
BUDGET = {"Teresa Lund": 240, "Javier Trevino": 180, "Rodrigo Salas": 90, "Kofi Mensah": 180}   # minutes each steward agreed to give the two weeks (Rodrigo: the second week only)

# ---------------------------------------------------------------------------
# The trial batch: tables read by A1, A3 and A5
# ---------------------------------------------------------------------------
TABLES = (   # name, agent(s), steward, grain keys the parser can read (None when it cannot), derived (mart or int)
    ("rpt_board_inventory", "A1", "Teresa Lund", ("plant_code", "snapshot_date"), True),
    ("mart_inventory_net_by_plant", "A1 A5", "Teresa Lund", ("plant_code", "snapshot_date"), True),
    ("int_inventory_owned", "A1", "Teresa Lund", ("plant_code", "material_id", "snapshot_date"), True),
    ("wh_inv_reserve", "A1 A5", "Teresa Lund", ("plant_code", "material_id", "fiscal_period"), True),
    ("fin_manual_adjustment", "A1", "Teresa Lund", None, False),
    ("wh_inv_snapshot_daily", "A1 A5", "Teresa Lund", None, False),
    ("stg_inventory_q_end", "A1", "Kofi Mensah", None, False),
    ("fin_fx_rate_month", "A1", "Kofi Mensah", ("currency_code", "fiscal_period"), True),
    ("rpt_board_close_notes", "A1", "Kofi Mensah", None, False),
    ("mart_eo_review", "A5", "Teresa Lund", ("plant_code", "material_id", "fiscal_period"), True),
    ("fct_inv_movement", "A5", "Teresa Lund", None, False),
    ("ref_eo_bucket", "A5", "Kofi Mensah", None, False),
    ("fin_eo_policy", "A5", "Kofi Mensah", None, False),
    ("mart_slow_moving", "A5", "Kofi Mensah", ("plant_code", "material_id"), True),
    ("ext_P19_onhand", "A3", "Javier Trevino", None, False),
    ("ext_P19_onhand_monday", "A3", "Javier Trevino", None, False),
    ("ref_plant", "A1 A3 A5", "Javier Trevino", None, False),
    ("int_p19_available_to_build", "A3", "Javier Trevino", ("material_id", "snapshot_date"), True),
    ("fct_prod_order", "A3", "Rodrigo Salas", None, False),
    ("fct_mrp_plan", "A3", "Rodrigo Salas", None, False),
    ("ref_work_center", "A3", "Rodrigo Salas", None, False),
    ("mart_p19_shortage", "A3", "Rodrigo Salas", ("material_id", "plan_date"), True),
    ("ref_bom_p19", "A3", "Rodrigo Salas", None, False),
    ("fct_p19_scrap", "A3", "Javier Trevino", None, False),
)
REFUSED_AT_ENRICHMENT = (   # read by A1, A3 or A5 but not eligible for drafting on 14 April 2028 (Chapter 10's checks)
    ("dim_material", "A3 A5", "no steward named (owner accepted)"),
    ("stg_p19_kanban", "A3", "no steward named"),
    ("tmp_eo_override_2027", "A5", "scratch table: retire or register"),
    ("fin_cost_rollup", "A1 A5", "sensitivity decision pending"),
    ("pl_legacy_zz", "A5", "withdrawn from agent use (14 Dec 2026)"),
)

# Column templates: name -> (class, type, facts the key requires as (source, fact)), the dictionary meaning if any
# Sources: name (what the name says), profile (statistics, never values of sensitive columns), parser (the SQL that
# builds it), definition (an approved definition it resolves to), history (record history), steward (only a person knows)
COLS = {
    # self-evident
    "plant_code": ("self-evident", "char(3)", [("name", "plant code"), ("profile", "26 values from P01 to P26, never empty"), ("parser", "joins to ref_plant")]),
    "material_id": ("self-evident", "varchar(18)", [("name", "material identifier"), ("profile", "18-character ERP material number"), ("parser", "joins to dim_material")]),
    "snapshot_date": ("self-evident", "date", [("name", "snapshot date"), ("profile", "one value per day; latest is the load date")]),
    "fiscal_period": ("self-evident", "char(7)", [("name", "fiscal period"), ("profile", "format YYYY-MM, 24 values")]),
    "currency_code": ("self-evident", "char(3)", [("name", "currency code"), ("profile", "ISO 4217 code: USD, MXN, CAD")]),
    "erp_instance": ("self-evident", "varchar(10)", [("name", "ERP instance"), ("profile", "HAL-ERP-01 to HAL-ERP-40")]),
    "created_at": ("self-evident", "timestamp", [("name", "created at"), ("profile", "set once at insert; never updated")]),
    "loaded_at": ("self-evident", "timestamp", [("name", "loaded at"), ("profile", "warehouse load time, not event time (HAL-TMP-001)")]),
    "stor_loc": ("self-evident", "varchar(4)", [("name", "storage location"), ("profile", "four-character location; CNSG at P19")]),
    "work_center": ("self-evident", "varchar(8)", [("name", "work centre"), ("parser", "joins to ref_work_center")]),
    "order_number": ("self-evident", "varchar(12)", [("name", "order number"), ("profile", "unique per row")]),
    "plan_date": ("self-evident", "date", [("name", "plan date"), ("profile", "one value per planning run")]),
    "employee_id": ("self-evident", "varchar(8)", [("name", "employee identifier"), ("profile", "personal: no profile is taken")]),
    "approver_name": ("self-evident", "varchar(60)", [("name", "approver name"), ("profile", "personal: no profile is taken")]),
    # context-aided
    "net_value_usd": ("context-aided", "numeric(18,2)", [("name", "net value in US dollars"), ("parser", "gross value less the EO reserve, converted at the month-end rate")]),
    "eo_reserve_usd": ("context-aided", "numeric(18,2)", [("name", "excess and obsolete reserve in US dollars"), ("parser", "from wh_inv_reserve, by material and period")]),
    "days_on_hand": ("context-aided", "numeric(9,1)", [("name", "days on hand"), ("parser", "quantity on hand divided by the 90-day average daily issue")]),
    "available_to_build": ("context-aided", "numeric(14,3)", [("name", "available to build"), ("definition", "approved definition P19-OHAB")]),
    "value_usd": ("context-aided", "numeric(18,2)", [("name", "value in US dollars"), ("parser", "local value times fin_fx_rate_month")]),
    "shortage_qty": ("context-aided", "numeric(14,3)", [("name", "shortage quantity"), ("parser", "requirement less available to build, floored at zero")]),
    # ambiguity-prone (dictionary meaning; True when the dictionary meaning is wrong here)
    "line": ("ambiguity-prone", "smallint", [("name", "line"), ("steward", "production line at the plant, not an order line")]),
    "status": ("ambiguity-prone", "char(1)", [("name", "status"), ("steward", "release status of the production order: C created, R released, T technically complete")]),
    "qty": ("ambiguity-prone", "numeric(14,3)", [("name", "quantity"), ("steward", "in the material's base unit; bar stock at P11 is in feet")]),
    "amount": ("ambiguity-prone", "numeric(18,2)", [("name", "amount"), ("steward", "adjustment in local currency, signed; positive raises inventory")]),
    "type_cd": ("ambiguity-prone", "varchar(4)", [("name", "type code"), ("steward", "movement type from the ERP: 101 receipt, 261 issue to order, 551 scrap")]),
    "flag": ("ambiguity-prone", "char(1)", [("name", "flag"), ("steward", "Y when the close team reviewed the row")]),
    # domain-dependent
    "special_stock_ind": ("domain-dependent", "char(1)", [("profile", "values K and blank"), ("steward", "K marks consignment stock owned by the supplier")]),
    "adj_reason_cd": ("domain-dependent", "varchar(4)", [("profile", "11 values"), ("steward", "reason for a manual adjustment; list kept by Walt Brubaker's team")]),
    "eo_bucket": ("domain-dependent", "varchar(6)", [("profile", "values B0 to B4"), ("steward", "age bucket under the EO policy; B4 is reserved at 100%")]),
    "abc_class": ("domain-dependent", "char(1)", [("profile", "values A, B and C"), ("steward", "planning class by annual usage value; reset each January")]),
    "mrp_controller": ("domain-dependent", "char(3)", [("profile", "14 values"), ("steward", "planner responsible for the material at the plant")]),
    "zz_dt": ("domain-dependent", "date", [("steward", "date of the last physical count; set by the 2019 acquisition's count tool")]),
    "k7": ("domain-dependent", "varchar(2)", [("steward", "legacy cost element; meaning held by the plant controller")]),
}
DICTIONARY = {"qty": "quantity", "cd": "code", "dt": "date", "ind": "indicator", "eo": "excess and obsolete", "usd": "US dollars",
              "stor": "storage", "loc": "location", "id": "identifier", "erp": "ERP", "mrp": "materials requirements planning",
              "zz": "", "k7": ""}
# What a dictionary-driven drafter adds for an ambiguity-prone name, and whether that is right at Halden
DICT_MEANING = {"line": ("order line number", False), "status": ("status of the record", True), "qty": ("number of units", True),
                "amount": ("monetary amount", True), "type_cd": ("type of the record", True), "flag": ("yes or no indicator", True)}
# Plausible clauses with no source, added by the elaborating habit (they are the drafter's, not the evidence's)
ELABORATIONS = {"line": "used by customer service to track order progress", "status": "updated nightly by the ERP",
                "amount": "always positive", "type_cd": "maintained by finance", "special_stock_ind": "used for vendor-managed inventory reporting",
                "abc_class": "recalculated weekly", "mrp_controller": "the buyer's initials", "flag": "set by the data quality rules"}

POOLS = {"self-evident": [c for c, v in COLS.items() if v[0] == "self-evident"],
         "context-aided": [c for c, v in COLS.items() if v[0] == "context-aided"],
         "ambiguity-prone": [c for c, v in COLS.items() if v[0] == "ambiguity-prone"],
         "domain-dependent": [c for c, v in COLS.items() if v[0] == "domain-dependent"]}
SENSITIVE = {"employee_id", "approver_name"}
ONLY = {   # columns that belong to some tables only (by agent, or by table)
    "plan_date": {"A3"}, "work_center": {"A3"}, "order_number": {"A3"}, "line": {"A3"}, "status": {"A3"}, "shortage_qty": {"A3"},
    "available_to_build": {"A3"}, "mrp_controller": {"A3", "A5"}, "currency_code": {"A1", "A5"}, "net_value_usd": {"A1", "A5"},
    "eo_reserve_usd": {"A1", "A5"}, "value_usd": {"A1", "A5"}, "eo_bucket": {"A5"}, "days_on_hand": {"A5", "A3"},
    "adj_reason_cd": {"fin_manual_adjustment", "rpt_board_close_notes", "fct_inv_movement"}, "amount": {"fin_manual_adjustment", "rpt_board_close_notes", "fct_inv_movement", "fin_eo_policy"},
    "employee_id": {"fin_manual_adjustment", "fct_prod_order", "fct_p19_scrap"}, "approver_name": {"fin_manual_adjustment", "rpt_board_close_notes"},
    "flag": {"rpt_board_close_notes", "fin_manual_adjustment", "mart_eo_review"}, "zz_dt": {"ext_P19_onhand", "fct_inv_movement", "ref_bom_p19"},
    "k7": {"ext_P19_onhand", "fct_p19_scrap"},
}


def _allowed(col: str, table: str, agents: list[str]) -> bool:
    o = ONLY.get(col)
    return o is None or table in o or bool(o & set(agents))
STOP = set("a an and the of in on at to for by from is are be as or not per with its it this that each one no never only "
           "value values code".split())
TYPE_WORDS = set("date timestamp number numeric text string integer char varchar field column identifier key".split())
FILLER = set("record records row rows data information detail details entry item attribute the".split())   # words that add nothing


def batch() -> dict:
    """Deterministic: each table gets a fixed column list drawn by class from the seeded generator."""
    r = random.Random(SEED)
    out = []
    for name, agents, steward, grain, derived in TABLES:
        n = r.randint(11, 18)
        cols = list(dict.fromkeys([g for g in (grain or ())]))
        tries = 0
        while len(cols) < n and tries < 400:
            tries += 1
            cls = r.choices(("self-evident", "context-aided", "ambiguity-prone", "domain-dependent"),
                            weights=(0.50, 0.17 if derived else 0.06, 0.15, 0.18))[0]
            c = r.choice(POOLS[cls])
            if c not in cols and _allowed(c, name, agents.split()):
                cols.append(c)
            if len(cols) >= 24:
                break
        out.append({"table": name, "agents": agents.split(), "steward": steward, "grain": grain, "derived": derived, "columns": cols})
    return {"tables": out, "refused": [{"table": t, "agents": a.split(), "reason": why} for t, a, why in REFUSED_AT_ENRICHMENT],
            "columns": sum(len(t["columns"]) for t in out)}


def evidence_for(table: dict, col: str) -> set[str]:
    """Which sources the harvester may read for this column. Profiles are never taken for sensitive columns; the parser
    reaches a column only in tables built by SQL it can read (derived), plus join keys everywhere."""
    have = {"name"}
    if col not in SENSITIVE and col not in ("zz_dt", "k7"):
        have.add("profile")
    if table["derived"] or col in ("plant_code", "material_id", "work_center"):
        have.add("parser")
    if col == "available_to_build" and table["table"] in ("int_p19_available_to_build", "mart_p19_shortage"):
        have.add("definition")
    return have


# ---------------------------------------------------------------------------
# The stand-in drafter and the checks
# ---------------------------------------------------------------------------
def expand(name: str) -> str:
    parts = [DICTIONARY.get(p, p) for p in name.split("_")]
    return " ".join(p for p in parts if p).strip()


def draft_column(table: dict, col: str, *, elaborate: bool = True) -> dict:
    """One clause per piece of evidence, each carrying its source; ``None`` as the source marks a clause nothing supplied."""
    cls, sqltype, facts = COLS[col]
    have = evidence_for(table, col)
    clauses = []
    if col in ("zz_dt", "k7"):
        return {"table": table["table"], "column": col, "class": cls, "clauses": [], "abstained": True}
    clauses.append((_cap(expand(col)), "name"))
    if col in DICT_MEANING:
        clauses.append((_cap(DICT_MEANING[col][0]), "dictionary"))
    for src, fact in facts:
        if src in have and src not in ("name", "steward"):
            if src == "profile" and col in SENSITIVE:
                continue
            clauses.append((fact[0].upper() + fact[1:], src))
    if elaborate and col in ELABORATIONS and len([c for c in clauses if c[1] not in ("name",)]) <= 1:
        clauses.append((ELABORATIONS[col][0].upper() + ELABORATIONS[col][1:], None))
    return {"table": table["table"], "column": col, "class": cls, "clauses": clauses, "abstained": False}


def _cap(t: str) -> str:
    return t[:1].upper() + t[1:]


def text_of(clauses) -> str:
    return " ".join(c.rstrip(".") + "." for c, _ in clauses)


def _content_tokens(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP]


def restates_name(name: str, text: str) -> bool:
    """True when the text adds nothing to the name: every content word is a word of the name (or its expansion) or a type word."""
    nm = set(_content_tokens(name.replace("_", " ") + " " + expand(name)))
    rest = [w for w in _content_tokens(text) if w not in nm and w not in TYPE_WORDS and w not in FILLER]
    return not rest


def check_draft(d: dict, *, tautology_check: bool = True, strip_unsupported: bool = True) -> dict:
    """Before any steward sees it: strip unsupported clauses, then refuse a restatement, refer an empty draft."""
    if d["abstained"]:
        return {**d, "state": "referred", "reason": "nothing to say but the name", "stripped": 0, "text": ""}
    kept = [c for c in d["clauses"] if c[1] is not None] if strip_unsupported else list(d["clauses"])
    stripped = len(d["clauses"]) - len(kept)
    text = text_of(kept)
    if tautology_check and restates_name(d["column"], text):
        return {**d, "clauses": kept, "state": "rejected by check", "reason": "restates the name", "stripped": stripped, "text": text}
    return {**d, "clauses": kept, "state": "queued", "reason": "", "stripped": stripped, "text": text}


def grade(d: dict) -> str:
    """The steward's reading, simulated from the key: approve, edit or reject (wrong)."""
    _, _, facts = COLS[d["column"]]
    srcs = {s for _, s in d["clauses"]}
    if d["column"] in DICT_MEANING and not DICT_MEANING[d["column"]][1] and "dictionary" in srcs:
        return "wrong"
    if any(s is None for s in srcs):
        return "wrong"                                    # an unsupported clause reached the steward (injection only)
    needed = {s for s, _ in facts if s != "name"}
    return "accurate" if needed and needed <= srcs else "incomplete"


# ---------------------------------------------------------------------------
# The review queue
# ---------------------------------------------------------------------------
def review_queue(*, tautology_check: bool = True, strip_unsupported: bool = True, approve_restatements_p: float = 0.0, order: str = "table") -> dict:
    b = batch()
    rr = random.Random(SEED + 1)
    items = []
    for t in b["tables"]:
        tdraft = {"kind": "table", "table": t["table"], "column": "", "class": "table", "steward": t["steward"],
                  "state": "queued" if t["grain"] else "referred",
                  "text": ("One row per " + " and ".join(expand(k) for k in t["grain"]) + " (from the GROUP BY of the job that builds it).") if t["grain"] else "",
                  "reason": "" if t["grain"] else "grain not readable from code", "stripped": 0, "sources": "parser" if t["grain"] else ""}
        items.append(tdraft)
        for c in t["columns"]:
            d = check_draft(draft_column(t, c), tautology_check=tautology_check, strip_unsupported=strip_unsupported)
            items.append({"kind": "column", "table": t["table"], "column": c, "class": d["class"], "steward": t["steward"], "state": d["state"],
                          "text": d["text"], "reason": d["reason"], "stripped": d["stripped"], "sources": " ".join(sorted({s or "none" for _, s in d.get("clauses", [])})),
                          "_d": d})
    # Decisions within each steward's budget. order="table": a steward finishes a table (its description, its drafts, then the
    # columns to write) before the next, in the order of TABLES. order="kind": all table descriptions, then all drafts, then writing.
    spent = Counter()

    def decide(it, phase):
        st = it["steward"]
        budget = BUDGET[st]
        if phase == "table":
            m = MINUTES["table_edit"] if it["state"] == "queued" else MINUTES["table_write"]
            if spent[st] + m <= budget:
                spent[st] += m
                it["decision"], it["minutes"] = ("approved with edits" if it["state"] == "queued" else "written by steward"), m
            else:
                it["decision"], it["minutes"] = "deferred", 0
        elif phase == "queued":
            g_ = "restatement" if restates_name(it["column"], it["text"]) else grade(it["_d"])
            m = {"accurate": MINUTES["approve"], "incomplete": MINUTES["edit"], "wrong": MINUTES["reject"], "restatement": MINUTES["approve"]}[g_]
            if spent[st] + m <= budget:
                spent[st] += m
                if g_ == "restatement":
                    it["decision"] = "approved as drafted" if rr.random() < approve_restatements_p else "rejected by steward"
                    it["why"] = "restates the name"
                else:
                    it["decision"] = {"accurate": "approved as drafted", "incomplete": "approved with edits", "wrong": "rejected by steward"}[g_]
                    it["why"] = "wrong meaning" if g_ == "wrong" else ""
                it["minutes"] = m
            else:
                it["decision"], it["minutes"] = "deferred", 0
        elif phase == "write":
            m = MINUTES["write"]
            if spent[st] + m <= budget:
                spent[st] += m
                it["after"] = "written by steward"
                it["minutes"] = it.get("minutes", 0) + m
                if it["state"] != "queued":
                    it["decision"] = "written by steward"
            else:
                it["after"] = "deferred"
                if it["state"] != "queued":
                    it["decision"], it["minutes"] = "deferred", 0

    def phase_of(it):
        if it["kind"] == "table":
            return "table"
        return "queued" if it["state"] == "queued" else "write"

    def needs_write(it):
        return it["kind"] == "column" and (it["state"] in ("referred", "rejected by check") or it.get("decision") == "rejected by steward")

    if order == "table":
        for t in b["tables"]:
            its = [i for i in items if i["table"] == t["table"]]
            for i in its:
                if phase_of(i) in ("table", "queued"):
                    decide(i, phase_of(i))
            for i in its:
                if needs_write(i):
                    decide(i, "write")
    else:
        for ph in ("table", "queued"):
            for i in items:
                if phase_of(i) == ph:
                    decide(i, ph)
        for i in items:
            if needs_write(i):
                decide(i, "write")
    for it in items:
        it.pop("_d", None)
    return {"items": items, "spent": dict(spent), "batch": b}


def _approved(it) -> bool:
    return it.get("decision") in ("approved as drafted", "approved with edits", "written by steward") or it.get("after") == "written by steward"


def queue_summary(**kw) -> dict:
    q = review_queue(**kw)
    items = q["items"]
    cols = [i for i in items if i["kind"] == "column"]
    tabs = [i for i in items if i["kind"] == "table"]
    st = Counter(i["state"] for i in cols)
    dec = Counter(i.get("decision", "") for i in cols)
    by_class = defaultdict(Counter)
    for i in cols:
        by_class[i["class"]][i["state"] if i["state"] != "queued" else "queued: " + i.get("decision", "")] += 1
    approved_cols = [i for i in cols if _approved(i)]
    texts = Counter(i["text"] for i in approved_cols if i.get("decision") == "approved as drafted")
    full = [t["table"] for t in tabs if _approved(t) and all(_approved(c) for c in cols if c["table"] == t["table"])]
    drafted = sum(1 for i in cols if i["state"] != "referred")
    return {"tables_in_batch": len(tabs), "tables_refused_at_enrichment": len(q["batch"]["refused"]), "columns": len(cols),
            "drafted": drafted, "abstained": st["referred"], "rejected_by_check": st["rejected by check"], "queued": st["queued"],
            "clauses_stripped": sum(i["stripped"] for i in cols), "drafts_with_a_stripped_clause": sum(1 for i in cols if i["stripped"]),
            "column_decisions": {k: v for k, v in dec.items() if k}, "column_approved": len(approved_cols),
            "column_approved_as_drafted": sum(1 for i in cols if i.get("decision") == "approved as drafted"),
            "column_approved_with_edits": sum(1 for i in cols if i.get("decision") == "approved with edits"),
            "column_written_by_steward": sum(1 for i in cols if i.get("after") == "written by steward" or i.get("decision") == "written by steward"),
            "column_rejected_by_steward": sum(1 for i in cols if i.get("decision") == "rejected by steward"),
            "column_deferred": sum(1 for i in cols if not _approved(i)),
            "tables_approved": sum(1 for i in tabs if _approved(i)), "tables_deferred": sum(1 for i in tabs if i.get("decision") == "deferred"),
            "table_drafts_from_grain": sum(1 for i in tabs if i["state"] == "queued"),
            "by_class": {k: dict(v) for k, v in by_class.items()}, "steward_minutes": q["spent"],
            "steward_minutes_total": sum(q["spent"].values()),
            "approved_texts_shared_by_more_than_one_column": sum(1 for t, n in texts.items() if n > 1),
            "drafts_per_approved_column": round(drafted / len(approved_cols), 2) if approved_cols else None,
            "most_repeated_approved_text": texts.most_common(1)[0] if texts else None,
            "tables_fully_described": full, "coverage_assets": f"{len(full)} of {GOVERNABLE_ASSETS}"}


def review_queue_csv() -> str:
    q = review_queue()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["item", "kind", "table", "column", "class", "steward", "state", "check_reason", "clauses_stripped", "sources", "draft", "decision", "why", "after", "minutes"])
    for k, i in enumerate(q["items"], 1):
        w.writerow([f"HV-{k:04d}", i["kind"], i["table"], i["column"], i["class"], i["steward"], i["state"], i["reason"], i["stripped"], i["sources"],
                    i["text"], i.get("decision", ""), i.get("why", ""), i.get("after", ""), i.get("minutes", 0)])
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Edges to assets the parser cannot read
# ---------------------------------------------------------------------------
OUTSIDE = (   # asset, kind, code readable (definition text), seen in the query log during the trial, fields -> true source (table, column) or None
    ("BI: Plant inventory", "BI model", True, True, {"plant_code": ("mart_inventory_net_by_plant", "plant_code"), "net_value_usd": ("mart_inventory_net_by_plant", "net_value_usd"),
                                                    "snapshot_date": ("mart_inventory_net_by_plant", "snapshot_date"), "eo_reserve_usd": ("mart_inventory_net_by_plant", "eo_reserve_usd")}),
    ("BI: Board inventory page", "BI model", True, True, {"plant_code": ("rpt_board_inventory", "plant_code"), "net_value_usd": ("rpt_board_inventory", "net_value_usd"),
                                                         "fiscal_period": ("rpt_board_inventory", "fiscal_period")}),
    ("BI: EO review", "BI model", True, False, {"material_id": ("mart_eo_review", "material_id"), "eo_bucket": ("mart_eo_review", "eo_bucket"),
                                               "eo_reserve_usd": ("mart_eo_review", "eo_reserve_usd"), "days_on_hand": ("mart_slow_moving", "days_on_hand")}),
    ("BI: P19 shortages", "BI model", False, True, {"material_id": ("mart_p19_shortage", "material_id"), "shortage_qty": ("mart_p19_shortage", "shortage_qty"),
                                                   "plan_date": ("mart_p19_shortage", "plan_date"), "line": ("ref_work_center", "line")}),
    ("BI: Movement analysis", "BI model", False, True, {"type_cd": ("fct_inv_movement", "type_cd"), "qty": ("fct_inv_movement", "qty"), "plant_code": ("fct_inv_movement", "plant_code")}),
    ("BI: FX check", "BI model", True, False, {"currency_code": ("fin_fx_rate_month", "currency_code"), "fiscal_period": ("fin_fx_rate_month", "fiscal_period")}),
    ("XLS: Close adjustments tracker", "spreadsheet", False, False, {"amount": ("fin_manual_adjustment", "amount"), "adj_reason_cd": ("fin_manual_adjustment", "adj_reason_cd"),
                                                                   "plant_code": None}),
    ("XLS: P19 Monday count", "spreadsheet", False, False, {"material_id": ("ext_P19_onhand_monday", "material_id"), "qty": ("ext_P19_onhand_monday", "qty"),
                                                          "stor_loc": None}),
    ("XLS: Slow movers for plants", "spreadsheet", False, False, {"material_id": ("mart_slow_moving", "material_id"), "days_on_hand": ("mart_slow_moving", "days_on_hand"),
                                                                "abc_class": None}),
)


def ngrams(s: str, n: int = 3) -> set[str]:
    s = f"  {s.lower()} "
    return {s[i:i + n] for i in range(len(s) - n + 1)}


def similarity(a: str, b: str) -> float:
    x, y = ngrams(a), ngrams(b)
    return round(len(x & y) / len(x | y), 3) if x | y else 0.0


def propose_edges(top: int = 2, floor: float = 0.5) -> list[dict]:
    """For each field of an outside asset, the ``top`` batch columns by name similarity at or above ``floor``, ties broken by
    table order. Evidence: name always; values when both profiles agree; code and trace as the asset allows."""
    b = batch()
    cand = []
    for asset, kind, code_ok, trace_ok, fields in OUTSIDE:
        for f, true in fields.items():
            scored = []
            for ti, t in enumerate(b["tables"]):
                for c in t["columns"]:
                    s = similarity(f, c)
                    if s >= floor:
                        scored.append((-s, ti, t["table"], c, s))
            scored.sort()
            if true and not any(x[2] == true[0] and x[3] == true[1] for x in scored[:top]):
                # the true source is outside the top names: the harvester still proposes it when code or trace names it
                if code_ok or trace_ok:
                    scored.insert(0, (-similarity(f, true[1]), -1, true[0], true[1], similarity(f, true[1])))
            for _, _, tab, col, s in scored[:top]:
                is_true = bool(true) and (tab, col) == tuple(true)
                ev = ["name"]
                if col == f and col not in SENSITIVE:
                    ev.append("values")          # the two profiles agree; on a conformed key they agree everywhere
                if code_ok:
                    ev.append("code")
                if trace_ok:
                    ev.append("trace")
                cand.append({"asset": asset, "kind": kind, "field": f, "table": tab, "column": col, "similarity": s, "evidence": ev,
                             "true": is_true, "true_source": f"{true[0]}.{true[1]}" if true else "not in the batch"})
    return cand


def decide_edge(e: dict, *, accept_on_name: float | None = None) -> str:
    """Confirm only on code or trace that names this source; reject when code or trace names another; otherwise wait.
    ``accept_on_name`` is the injection: accept when the names are at least this similar, whatever else is known."""
    if accept_on_name is not None and e["similarity"] >= accept_on_name:
        return "confirmed"
    reads = [x for x in ("code", "trace") if x in e["evidence"]]
    if reads:
        return "confirmed" if e["true"] else "rejected"
    return "awaiting trace"


def edge_summary(*, accept_on_name: float | None = None) -> dict:
    es = propose_edges()
    rows = []
    for e in es:
        d = decide_edge(e, accept_on_name=accept_on_name)
        rows.append({**e, "decision": d, "status": {"confirmed": "verified", "rejected": "rejected", "awaiting trace": "inferred"}[d]})
    c = Counter(r["decision"] for r in rows)
    wrong_confirmed = sum(1 for r in rows if r["decision"] == "confirmed" and not r["true"])
    true_rejected = sum(1 for r in rows if r["decision"] == "rejected" and r["true"])
    by_ev = Counter("code or trace" if ("code" in r["evidence"] or "trace" in r["evidence"]) else "name and values" if "values" in r["evidence"] else "name only" for r in rows)
    mins = sum(MINUTES[{"confirmed": "edge_confirm", "rejected": "edge_reject", "awaiting trace": "edge_wait"}[r["decision"]]] for r in rows)
    return {"proposed": len(rows), "decisions": dict(c), "confirmed_wrong": wrong_confirmed, "true_rejected": true_rejected,
            "true_proposals": sum(1 for r in rows if r["true"]), "false_proposals": sum(1 for r in rows if not r["true"]),
            "by_evidence": dict(by_ev), "awaiting_true": sum(1 for r in rows if r["decision"] == "awaiting trace" and r["true"]),
            "assets": len(OUTSIDE), "minutes": mins, "rows": rows,
            "same_name_proposals": sum(1 for r in rows if r["field"] == r["column"]),
            "same_name_false": sum(1 for r in rows if r["field"] == r["column"] and not r["true"])}


# ---------------------------------------------------------------------------
# The gate passage: Intent (held, then passed) and Design, reusing gates.evaluate unchanged
# ---------------------------------------------------------------------------
READINESS = (5, 1, 0)   # harvester inputs: catalogue export, parser output, profiles, definitions, BI definitions green; steward roster amber


def build_register():
    """The gate register after the harvester's three packs (entries 13 to 15); Chapter 29 appends to it."""
    return _passage()[0]


def gate_passage() -> dict:
    reg, e1, e2, e3 = _passage()
    return _passage_summary(reg, e1, e2, e3)


def _passage():
    reg, _ = gates.first_session()
    sg = {"owner": OWNER, "executive": gates.EXECUTIVE}
    # 1. first Intent pack: an unbounded decision
    items = gates._gate_items("Intent", AGENT_ID, FIRST_DECIDED, owner=OWNER)
    items = [x if x["code"] != "I1" else gates.ev("I1", "HAL-GATE-001", "1.0", OWNER, FIRST_DECIDED - dt.timedelta(days=2), "fail",
                                                     "no bounded decision: 'describe every asset in the catalogue'", FIRST_DECIDED + dt.timedelta(days=365)) for x in items]
    p1 = gates.pack(AGENT_ID, "Intent", FIRST_SUBMITTED, items, sg, executive=gates.EXECUTIVE, owner=OWNER, preparer=PREPARER)
    d1 = gates.evaluate(p1, FIRST_DECIDED, reg.latest(AGENT_ID))
    e1 = reg.append(p1, FIRST_DECIDED, d1)
    # 2. resubmitted Intent pack: a steward's decision, for the assets read by A1, A3 and A5
    items = gates._gate_items("Intent", AGENT_ID, GATE_SESSION, owner=OWNER)
    items = [x if x["code"] != "I1" else gates.ev("I1", "HAL-GATE-001", "1.0", OWNER, GATE_SESSION - dt.timedelta(days=3), "ok",
                                                     "a steward's decision to approve a description or an edge, for the tables read by A1, A3 and A5",
                                                     GATE_SESSION + dt.timedelta(days=365)) for x in items]
    p2 = gates.pack(AGENT_ID, "Intent", RESUBMITTED, items, sg, executive=gates.EXECUTIVE, owner=OWNER, preparer=PREPARER)
    d2 = gates.evaluate(p2, GATE_SESSION, reg.latest(AGENT_ID))
    e2 = reg.append(p2, GATE_SESSION, d2)
    # 3. Design pack: one amber cell (the steward roster), with a condition
    items = gates._gate_items("Design", AGENT_ID, GATE_SESSION, owner=OWNER)
    cond = [{"cell": "HV-amber-1: steward roster (Rodrigo Salas on leave until Friday 21 April)", "person": OWNER, "due": str(STEWARD_BACK)}]
    sgd = {**sg, "keeper": gates.KEEPER, "privacy": "Ingrid Solberg"}
    p3 = gates.pack(AGENT_ID, "Design", RESUBMITTED, items, sgd, executive=gates.EXECUTIVE, owner=OWNER, preparer=PREPARER,
                    red=READINESS[2], amber=READINESS[1], conditions=cond)
    d3 = gates.evaluate(p3, GATE_SESSION, reg.latest(AGENT_ID))
    e3 = reg.append(p3, GATE_SESSION, d3)
    return reg, e1, e2, e3


def _passage_summary(reg, e1, e2, e3) -> dict:
    rec = [gates.reconstruct(e, gates._earlier_at(reg, e)) for e in (e1, e2, e3)]
    return {"entries": [{"seq": e["seq"], "gate": e["pack"]["gate"], "decided_on": e["decided_on"], "outcome": e["decision"]["outcome"],
                         "rules": [r["rule"] for r in e["decision"]["reasons"]], "conditions": len(e["decision"]["conditions"]),
                         "executive": e["pack"]["executive"], "owner": e["pack"]["owner"], "preparer": e["pack"]["preparer"],
                         "reconstructor": e["pack"]["reconstructor"], "hash": e["hash"], "prev": e["prev"]} for e in (e1, e2, e3)],
            "chain": reg.verify_chain(), "reconstructed": sum(1 for r in rec if r["reconstructed"]), "of": len(rec),
            "readiness": {"green": READINESS[0], "amber": READINESS[1], "red": READINESS[2]},
            "admits": gates.SPEC["Design"]["admits"], "register_entries": len(reg.entries)}


def preparer_as_owner_check() -> dict:
    """What the evaluator says if Hannah Voss had prepared her own pack and signed it as owner: R7, refused."""
    reg, _ = gates.first_session()
    items = gates._gate_items("Intent", AGENT_ID, GATE_SESSION, owner=OWNER)
    p = gates.pack(AGENT_ID, "Intent", RESUBMITTED, items, {"owner": OWNER, "executive": gates.EXECUTIVE}, executive=gates.EXECUTIVE, owner=OWNER, preparer=OWNER)
    d = gates.evaluate(p, GATE_SESSION, reg.latest(AGENT_ID))
    return {"outcome": d["outcome"], "rules": [r["rule"] for r in d["reasons"]]}


# ---------------------------------------------------------------------------
# Copperfield: the January 2028 lot register, one analyst
# ---------------------------------------------------------------------------
CF_LOTS, CF_RESTATED = 380, 14
CF_REVIEW_MIN = 90       # assumption: Marta's review minutes in a month, beyond the 40 minutes of the gate page
CF_ERP_COLUMNS = 612     # Worked scenario: columns in Copperfield's ERP schema export (41 tables)
CF_COLUMNS = (   # table, column, class, sources available, what the key needs beyond the evidence
    ("lot_register", "lot_id", "self-evident", ("name", "profile"), ""),
    ("lot_register", "product_code", "self-evident", ("name", "profile"), ""),
    ("lot_register", "plant", "self-evident", ("name", "profile"), ""),
    ("lot_register", "lot_status", "ambiguity-prone", ("name",), "H means on hold for quality, not shipped"),
    ("lot_register", "bill_and_hold", "domain-dependent", ("name", "profile"), "sold to the grocery distributor, held at Copperfield; ineligible"),
    ("lot_register", "customer_ref", "self-evident", ("name",), ""),
    ("lot_dates", "lot_id", "self-evident", ("name", "profile"), ""),
    ("lot_dates", "production_date", "context-aided", ("name", "profile", "history"), "keyed by hand from the make sheet"),
    ("lot_dates", "receipt_date", "self-evident", ("name", "profile"), ""),
    ("lot_dates", "age_days", "context-aided", ("name", "parser"), ""),
    ("lot_dates", "known_on", "context-aided", ("name", "parser"), ""),
    ("lot_values", "lot_id", "self-evident", ("name", "profile"), ""),
    ("lot_values", "cost_usd", "self-evident", ("name", "profile"), ""),
    ("lot_values", "eligible_inventory_usd", "domain-dependent", ("name", "parser"), "loan agreement clauses 7.2 and 7.3"),
    ("lot_values", "ineligible_slow_moving_usd", "domain-dependent", ("name", "parser"), "lots older than the bank's limit"),
    ("lot_values", "valuation_basis", "ambiguity-prone", ("name",), "standard cost, not market"),
    ("lot_values", "qty_lb", "self-evident", ("name", "profile"), ""),
    ("lot_values", "adj_flag", "ambiguity-prone", ("name",), "set when Marta adjusts a lot by hand"),
)
CF_EDGES = (   # certificate line, proposed source, how it is known, true
    ("Certificate line 1: gross inventory", "lot_values.cost_usd", "formula", True),
    ("Certificate line 2: ineligible bill-and-hold", "lot_register.bill_and_hold", "formula", True),
    ("Certificate line 3: ineligible slow-moving", "lot_values.ineligible_slow_moving_usd", "formula", True),
    ("Certificate line 4: eligible inventory", "lot_values.eligible_inventory_usd", "formula", True),
    ("Certificate line 3: ineligible slow-moving", "lot_dates.age_days", "name", False),
    ("Certificate line 5: lots on hold", "lot_register.lot_status", "name", True),
)


def copperfield() -> dict:
    rows = []
    for tab, col, cls, have, need in CF_COLUMNS:
        name_only = set(have) == {"name"}
        if name_only and cls != "self-evident":
            state = "rejected by check"          # the draft would restate the name; Marta writes it
        elif name_only:
            state = "rejected by check"
        else:
            state = "queued"
        if state == "queued":
            dec = "approved with edits" if need else "approved as drafted"
        else:
            dec = "written by Marta"
        rows.append({"table": tab, "column": col, "class": cls, "sources": list(have), "state": state, "decision": dec})
    # Marta's minutes, in queue order: drafts first, then the columns to write, then the edges
    spent, done = 0.0, []
    for r in rows:
        if r["state"] == "queued":
            m = MINUTES["edit"] if r["decision"] == "approved with edits" else MINUTES["approve"]
            if spent + m <= CF_REVIEW_MIN:
                spent += m
                done.append(r)
            else:
                r["decision"] = "deferred"
    for r in rows:
        if r["state"] != "queued":
            if spent + MINUTES["write"] <= CF_REVIEW_MIN:
                spent += MINUTES["write"]
                done.append(r)
            else:
                r["decision"] = "deferred"
    edges = []
    for line, src, how, true in CF_EDGES:
        d = "confirmed" if how == "formula" else "awaiting trace"
        m = MINUTES["edge_confirm"] if d == "confirmed" else MINUTES["edge_wait"]
        if spent + m <= CF_REVIEW_MIN:
            spent += m
        else:
            d = "deferred"
        edges.append({"line": line, "source": src, "evidence": how, "decision": d, "true": true})
    drafts = sum(1 for r in rows if r["state"] == "queued") + sum(1 for r in rows if r["state"] == "rejected by check")
    approved = sum(1 for r in rows if r["decision"] in ("approved as drafted", "approved with edits", "written by Marta"))
    col_minutes = sum((MINUTES["edit"] if r["decision"] == "approved with edits" else MINUTES["approve"]) if r["state"] == "queued" else MINUTES["write"]
                      for r in rows if r["decision"] != "deferred")
    per_item = col_minutes / approved if approved else None
    per_month = int(CF_REVIEW_MIN // per_item) if per_item else 0
    pd = next(r for r in rows if r["column"] == "production_date")
    return {"lots": CF_LOTS, "restated_lots": CF_RESTATED, "columns": len(rows), "drafts": drafts,
            "queued": sum(1 for r in rows if r["state"] == "queued"), "rejected_by_check": sum(1 for r in rows if r["state"] == "rejected by check"),
            "approved": approved, "deferred": sum(1 for r in rows if r["decision"] == "deferred"),
            "edges_proposed": len(edges), "edges_confirmed": sum(1 for e in edges if e["decision"] == "confirmed"),
            "edges_awaiting": sum(1 for e in edges if e["decision"] == "awaiting trace"), "edges_deferred": sum(1 for e in edges if e["decision"] == "deferred"),
            "minutes_used": spent, "minutes_budget": CF_REVIEW_MIN, "drafts_per_approval": round(drafts / approved, 2) if approved else None,
            "column_minutes": col_minutes, "minutes_per_approved_column": round(per_item, 2) if per_item else None, "approvals_per_month": per_month,
            "erp_columns": CF_ERP_COLUMNS, "drafts_per_monthly_approval_if_whole_erp": round(CF_ERP_COLUMNS / per_month, 1) if per_month else None,
            "months_to_clear_whole_erp": -(-CF_ERP_COLUMNS // per_month) if per_month else None,
            "production_date_draft": f"Production date of the lot. {CF_RESTATED} of {CF_LOTS} lots had this date changed between working days 2 and 5 of January 2028 (record history).",
            "production_date_decision": pd["decision"], "rows": rows, "edges": edges}


# ---------------------------------------------------------------------------
# Failure injections
# ---------------------------------------------------------------------------
RESTATEMENT_APPROVAL_P = 0.5     # assumption: a tired steward approves a restatement half the time, because it is not wrong


def inject_restate_name() -> dict:
    """The tautology check switched off. Restatements reach the queue; some are approved because they are not wrong."""
    good, bad = queue_summary(), queue_summary(tautology_check=False, approve_restatements_p=RESTATEMENT_APPROVAL_P)
    q = review_queue(tautology_check=False, approve_restatements_p=RESTATEMENT_APPROVAL_P)
    approved_restate = [i for i in q["items"] if i["kind"] == "column" and i.get("why") == "restates the name" and i.get("decision") == "approved as drafted"]
    texts = Counter(i["text"] for i in approved_restate)
    return {"inject": "restate-name", "restatements_reaching_the_queue": sum(1 for i in q["items"] if i.get("why") == "restates the name"),
            "restatements_approved": len(approved_restate), "approval_probability_assumed": RESTATEMENT_APPROVAL_P,
            "column_approved_with_check": good["column_approved"], "column_approved_without_check": bad["column_approved"],
            "written_by_steward_with_check": good["column_written_by_steward"], "written_by_steward_without_check": bad["column_written_by_steward"],
            "most_repeated_restatement": texts.most_common(1)[0] if texts else None,
            "distinct_texts_among_approved_restatements": len(texts)}


def inject_publish_on_similarity(threshold: float = 0.9) -> dict:
    """The harvester copies an approved description from a same-named column in another table and publishes it, with no
    steward, when the names are at least ``threshold`` similar. Same name is not same meaning."""
    q = review_queue()
    approved = {}
    for i in q["items"]:
        if i["kind"] == "column" and _approved(i) and i["column"] not in approved:
            approved[i["column"]] = i["table"]
    # Same name, same meaning? At Halden a conformed key or a computed column means the same in every table that has it;
    # an ambiguity-prone name means whatever that table's owner says it means (the key for each table differs).
    published, wrong = 0, 0
    for i in q["items"]:
        if i["kind"] != "column" or _approved(i):
            continue
        src = approved.get(i["column"])
        if src and src != i["table"] and similarity(i["column"], i["column"]) >= threshold:
            published += 1
            if COLS[i["column"]][0] == "ambiguity-prone":
                wrong += 1
    return {"inject": "publish-on-similarity", "threshold": threshold, "published_without_a_steward": published, "of_which_wrong_meaning": wrong,
            "coverage_reported_with_injection": queue_summary()["column_approved"] + published, "coverage_reported_without": queue_summary()["column_approved"],
            "steward_signatures_on_published": 0}


def inject_name_match_edge(threshold: float = 0.9) -> dict:
    good, bad = edge_summary(), edge_summary(accept_on_name=threshold)
    return {"inject": "name-match-edge", "threshold": threshold, "confirmed_with_rule": good["decisions"].get("confirmed", 0),
            "confirmed_wrong_with_rule": good["confirmed_wrong"], "confirmed_on_name": bad["decisions"].get("confirmed", 0),
            "confirmed_wrong_on_name": bad["confirmed_wrong"], "awaiting_with_rule": good["decisions"].get("awaiting trace", 0),
            "awaiting_on_name": bad["decisions"].get("awaiting trace", 0)}


def injections() -> dict:
    return {"restate_name": inject_restate_name(), "publish_on_similarity": inject_publish_on_similarity(), "name_match_edge": inject_name_match_edge()}


# ---------------------------------------------------------------------------
# Design note, Scoreboard and the chapter run
# ---------------------------------------------------------------------------
STATES = {
    "description": ("drafted", "rejected by check", "referred", "queued", "approved as drafted", "approved with edits", "rejected by steward", "written by steward", "deferred"),
    "edge": ("proposed", "awaiting trace", "confirmed", "rejected"),
}
RULES = (
    ("H1", "The harvester proposes; it publishes nothing. Only a named steward or the owner approves a description or an edge."),
    ("H2", "Every clause of a draft cites the evidence it came from; a clause with no source is removed before a steward sees the draft."),
    ("H3", "A draft that only restates the name is refused by the check and the column goes to the steward to write."),
    ("H4", "No profile is taken of a sensitive column; a draft may state a profile's counts and a reference column's codes, never a row."),
    ("H5", "An inferred edge is confirmed only on code or a trace that names its source; a name or a value pattern never confirms one."),
    ("H6", "Coverage counts approved descriptions only; drafts, queued items and edges awaiting a trace are reported beside it, never in it."),
    ("H7", "The harvester does not draft the core model: entities, grain and approved definitions come from their owners."),
)


def design_markdown() -> str:
    lines = ["# The harvester: design rules (Halden, April 2028)", "", "Owner: Hannah Voss. Keeper: Elena Vasquez. Accountable executive: Carl Henriksen.",
             "Register entries 13 to 15 (HAL-GATE-001). Worked scenario; halden-kit v0.1.0, haldenkit.harvester.", ""]
    lines += [f"- **{c}** {t}" for c, t in RULES]
    lines += ["", "Description states: " + ", ".join(STATES["description"]) + ".", "Edge states: " + ", ".join(STATES["edge"]) + "."]
    return "\n".join(lines) + "\n"


def scoreboard() -> dict:
    s, e, gp = queue_summary(), edge_summary(), gate_passage()
    return {"approved_descriptions_assets": s["coverage_assets"], "approved_column_descriptions_in_batch": f'{s["column_approved"]} of {s["columns"]}',
            "drafts_reaching_stewards": s["queued"], "drafts_refused_by_check": s["rejected_by_check"], "columns_referred": s["abstained"],
            "edges_to_outside_assets": {"proposed": e["proposed"], "confirmed": e["decisions"].get("confirmed", 0), "rejected": e["decisions"].get("rejected", 0),
                                        "awaiting_trace": e["decisions"].get("awaiting trace", 0)},
            "inferred_store_after": 186 + e["decisions"].get("awaiting trace", 0), "inferred_in_any_coverage_figure": 0,
            "gate_register_entries": gp["register_entries"], "supply_side_tools_through_design": 1}


def run_chapter() -> dict:
    return {"seed": SEED, "gate": gate_passage(), "preparer_as_owner": preparer_as_owner_check(), "queue": queue_summary(),
            "edges": {k: v for k, v in edge_summary().items() if k != "rows"}, "copperfield": {k: v for k, v in copperfield().items() if k not in ("rows",)},
            "scoreboard": scoreboard()}

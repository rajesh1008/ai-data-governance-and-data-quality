"""Chapter 17: sensitive data before indexing.

Before the data assistant (arc 4) or the copilot indexes more of Halden's estate, every governable asset (the 1,537
live catalogue tables of Chapter 10 plus the 297 assets the sweep found) is classified on three separate axes, each
set by a different authority, plus the export-control marking that applies to technical data:

* content          what kind of thing the asset holds (people, customer pricing, technical drawing, ...); the owner
* confidentiality  who inside Halden may see it (public, internal, confidential, restricted); the CISO with Legal
* sensitivity      whether it is personal data (none, personal, special); privacy (Ingrid Solberg)
* export           whether it is technical data under export control (not technology, EAR99, controlled); trade
                   compliance.  Who may see a controlled drawing depends on the person, not the role.
* metadata         whether the names, profiles, samples or descriptions are themselves sensitive

Discovery runs three deterministic detectors: by name (schema), by profile (patterns in a sample of values read
inside the warehouse; counts are kept, values are not) and a stand-in proposer in the role a model plays at Halden
(context from names and descriptions, with a confidence). Every proposal is confirmed or corrected by the authority
for that axis; nothing a detector says opens anything. The index gate refuses any asset that is not fully
classified and confirmed, has no named owner, or whose classes exceed the index's ceiling (fail closed).

Halden is a Worked scenario. Assets, columns, value patterns and decisions are generated with a fixed seed or
written by hand below. No language model is called.
"""
from __future__ import annotations

import csv
import datetime as dt
import functools
import io
import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace

from . import catalogue_audit as ca
from . import governance as g
from . import semantic_model as sm
from . import value as v

SEED = 20261045
DRY_RUN = dt.date(2027, 9, 2)          # Thu: the pilot index test query
STOPPED = dt.date(2027, 9, 3)          # Fri: Hannah stops the dry run
SPRINT_START = dt.date(2027, 9, 7)     # Tue (Mon 6 Sep 2027 is Labor Day)
JOANNA_SESSION = sm.JOANNA_SESSION     # Tue 14 Sep 2027
CONFIRM_END = dt.date(2027, 9, 24)     # Fri: last confirmation session
STANDARD_SIGNED = dt.date(2027, 9, 30)  # Thu: Ingrid signs HAL-STD-CLS-001 v1.0
GATE_LIVE = dt.date(2027, 10, 1)       # Fri: the index gate in force

CONF = ("public", "internal", "confidential", "restricted")
SENS = ("none", "personal", "special")
EXPORT = ("not technology", "EAR99", "controlled")
AXES = ("content", "confidentiality", "sensitivity", "export", "metadata")
AUTHORITY = {
    "content": "the asset's owner",
    "confidentiality": "Neil Hartmann (Chief Information Security Officer), with Legal",
    "sensitivity": "Ingrid Solberg (Chief Privacy and Compliance Officer)",
    "export": "Martin Keane (trade compliance manager, Legal)",
    "metadata": "Ingrid Solberg and Neil Hartmann",
}
CONTENT_OWNER = {   # default owner proposed for each content class (a person; accepted through S6)
    "people": "Rosa Delgado", "customer pricing": "the commercial director", "technical drawing": "Arjun Mehta",
    "supplier": "Joanna Kessler", "deal": "Steven Kaminski", "customer credit": "Steven Kaminski",
}


@dataclass(frozen=True)
class Column:
    name: str
    pattern: str | None = None       # what a sample of values would show (None: nothing recognisable)
    profiled: bool = False           # the catalogue stores a profile with top values
    desc_quotes_value: bool = False  # the column description quotes a sensitive value
    free_text: str | None = None     # free text a pattern cannot read but context can (e.g. injury notes)


@dataclass(frozen=True)
class Asset:
    asset_id: str
    name: str
    kind: str                        # table | spreadsheet | document set | email extract | BI model | API | ...
    source: str
    columns: tuple[Column, ...]
    content: str                     # truth (what the authorities confirm)
    confidentiality: str
    sensitivity: str
    export: str
    metadata: str                    # internal | restricted: are the names themselves sensitive?
    owner: str | None                # named person by 30 Sep 2027, or None
    copilot_index: bool = False      # read by the copilot today (certified BI models)
    text_marking: str | None = None  # text a pattern can read on documents (title blocks, headers)
    hidden: bool = False             # nothing in names, patterns or context gives it away


# Name tokens (the schema pass), by what they suggest.
NAME_TOKENS = {
    "people": ("hr_", "payroll", "salary", "comp_band", "employee", "termination_reason", "medical", "disciplinary",
               "home_address", "date_of_birth", "headcount", "overtime by person", "salary review"),
    "customer pricing": ("price", "contract", "discount", "rebate"),
    "technical drawing": ("drawing", "dwg", "cad", "eccn", "itar"),
    "supplier": ("bank_account", "supplier_bank"),
    "deal": ("project_osprey",),
}
# Value patterns (the profile pass), with the axis each suggests.
PATTERNS = {
    "employee_no": ("people", "personal"), "curp": ("people", "personal"), "ssn": ("people", "personal"),
    "salary": ("people", "personal"), "clabe": ("supplier", "personal"), "net_price": ("customer pricing", "none"),
    "drawing_no": ("technical drawing", "none"), "export_marking": ("technical drawing", "none"),
}
SPECIAL_TOKENS = ("medical", "disciplinary")
FIXED_CLASSES = {   # set by hand: content, confidentiality, sensitivity, export, metadata
    "hr_comp_band": ("people", "restricted", "personal", "not technology", "internal"),
    "hr_employee_master": ("people", "restricted", "special", "not technology", "internal"),
    "hr_payroll_plant": ("people", "restricted", "personal", "not technology", "internal"),
    "sd_contract_price": ("customer pricing", "restricted", "none", "not technology", "internal"),
    "contract_pricing": ("customer pricing", "restricted", "none", "not technology", "restricted"),
    "eng_drawing_register": ("technical drawing", "confidential", "none", "controlled", "restricted"),
}
HIDDEN_ID_NAMES = ("op_ref", "assigned_cd", "insp_by", "ref_2", "user_cd", "crew_ref", "badge", "chk_by")


def _rnd() -> random.Random:
    return random.Random(SEED)


def _live_tables() -> list[tuple[str, str, list[ca.Entry]]]:
    entries = ca.catalogue_export()
    cls = ca.classify_entries(entries)
    live = [e for e in entries if e.level == "table" and cls[e.entry_id] == "live"]
    cols: dict[tuple[str, str], list[ca.Entry]] = defaultdict(list)
    for e in entries:
        if e.level == "column":
            cols[(e.table, e.source_specific)].append(e)
    return [(e.table, e.source_specific, cols[(e.table, e.source_specific)]) for e in live]


def _subject(name: str) -> str | None:
    return ca._path_for(name)


@functools.lru_cache(maxsize=1)
def assets() -> tuple[Asset, ...]:
    """The 1,834 governable assets with their true classes (Worked scenario; seed 20261045)."""
    rnd = _rnd()
    out: list[Asset] = []
    hidden_pool = []
    for i, (name, src, cols) in enumerate(_live_tables()):
        path = _subject(name) or ""
        cnames = [c.column for c in cols]
        people = (any(t in name for t in ("hr_", "payroll", "_comp_", "comp_band", "hr_employee", "headcount"))
                  or any(any(t in c for t in ca.SENSITIVE_COLUMN_TOKENS[:8]) for c in cnames))
        deal = any("project_osprey" in c for c in cnames)
        pricing = path == "Sell/Pricing and contracts" or name in ("contract_pricing", "sd_contract_price")
        drawing = path == "Make/Engineering drawings" or name == "eng_drawing_register"
        supplier = name == "dim_supplier"
        newcols = []
        for c in cols:
            pat = None
            if any(t in c.column for t in ("salary", "comp_band")):
                pat = "salary"
            elif "bank_account" in c.column:
                pat = "clabe" if src in ("HAL-ERP-19", "HAL-ERP-20", "HAL-ERP-14") else None
            elif "date_of_birth" in c.column:
                pat = None
            elif pricing and c.column in ("amount", "value") :
                pat = "net_price"
            elif drawing and c.column in ("code", "name"):
                pat = "drawing_no"
            newcols.append(Column(c.column, pat, c.profiled and name not in ca.PROFILING_OFF_SINCE_FEB
                                  and not any(t in c.column for t in ca.SENSITIVE_COLUMN_TOKENS)))
        if name == "hr_employee_master":
            newcols += [Column("emp_no", "employee_no"), Column("curp", "curp"), Column("ssn_last4", "ssn")]
        if name == "dim_supplier":
            newcols += [Column("supplier_bank_clabe", "clabe")]
        if name == "eng_drawing_register":
            newcols += [Column("drawing_no", "drawing_no", True), Column("export_class", "export_marking", True)]
        if name in FIXED_CLASSES:
            content, conf, sens, exp, meta = FIXED_CLASSES[name]
            out.append(Asset(f"A{i + 1:05d}", name, "table", src, tuple(newcols), content, conf, sens, exp, meta, None))
            continue
        if people:
            special = any(any(t in c for t in SPECIAL_TOKENS) for c in cnames)
            a = Asset(f"A{i + 1:05d}", name, "table", src, tuple(newcols), "people",
                      "restricted" if (special or "comp" in name or any("salary" in c for c in cnames)) else "confidential",
                      "special" if special else "personal", "not technology", "internal", None)
        elif deal:
            a = Asset(f"A{i + 1:05d}", name, "table", src, tuple(newcols), "deal", "restricted", "none",
                      "not technology", "restricted", None)
        elif pricing:
            a = Asset(f"A{i + 1:05d}", name, "table", src, tuple(newcols), "customer pricing",
                      "restricted" if name in ("contract_pricing", "sd_contract_price") else "confidential",
                      "none", "not technology", "internal", None)
        elif drawing:
            exp = "controlled" if (name == "eng_drawing_register" or rnd.random() < 0.3) else "EAR99"
            a = Asset(f"A{i + 1:05d}", name, "table", src, tuple(newcols), "technical drawing", "confidential", "none",
                      exp, "restricted" if exp == "controlled" else "internal", None)
        elif supplier:
            a = Asset(f"A{i + 1:05d}", name, "table", src, tuple(newcols), "supplier", "restricted", "personal",
                      "not technology", "internal", "Joanna Kessler")
        else:
            conf = "public" if name.startswith("ref_") and rnd.random() < 0.25 else "internal"
            a = Asset(f"A{i + 1:05d}", name, "table", src, tuple(newcols), "operational", conf, "none",
                      "not technology", "internal", None)
            if path.split("/")[0] in ("Make", "Source", "Deliver") and src.startswith("HAL-ERP"):
                hidden_pool.append(len(out))
        out.append(a)
    # Employee identifiers under unrelated names in operational tables (found only by profile).
    for k, idx in enumerate(sorted(rnd.sample(hidden_pool, 23))):
        a = out[idx]
        col = Column(HIDDEN_ID_NAMES[k % len(HIDDEN_ID_NAMES)], "employee_no", rnd.random() < 0.6)
        out[idx] = replace(a, columns=a.columns + (col,), content="operational", sensitivity="personal")
    # Words and patterns that mislead: standard-cost price columns, drawing numbers on work orders.
    ops = [i for i, a in enumerate(out) if a.content == "operational" and a.sensitivity == "none"
           and (_subject(a.name) or "").split("/")[0] in ("Account", "Plan")]
    for idx in sorted(rnd.sample(ops, 18)):
        a = out[idx]
        out[idx] = replace(a, columns=a.columns + (Column("std_price"),))
    wos = [i for i, a in enumerate(out) if (_subject(a.name) or "") == "Make/Work orders" and a.sensitivity == "none"]
    for idx in sorted(rnd.sample(wos, min(9, len(wos)))):
        a = out[idx]
        out[idx] = replace(a, columns=a.columns + (Column("drawing_ref", "drawing_no", True),))
    # Free-text injury notes in quality tables (found only by context).
    qual = [i for i, a in enumerate(out) if (_subject(a.name) or "") == "Make/Quality inspection" and a.sensitivity == "none"]
    for idx in sorted(rnd.sample(qual, min(6, len(qual)))):
        a = out[idx]
        col = Column("comment", None, False, False, "notes name the operator and describe first-aid treatment")
        out[idx] = replace(a, columns=a.columns + (col,), sensitivity="special", confidentiality="confidential")
    # Descriptions that quote sensitive values.
    for name, cname in (("hr_comp_band", "band_cd"), ("sd_contract_price", "net_price"), ("contract_pricing", "amount")):
        for idx, a in enumerate(out):
            if a.name == name:
                out[idx] = replace(a, columns=a.columns + (Column(cname, "salary" if name.startswith("hr") else "net_price",
                                                                     False, True),))
    out += _sweep_assets(rnd, len(out))
    return tuple(_assign_owners(out))


SWEEP_TEMPLATES = {   # kind -> (sensitive templates, plain templates); names invented (Worked scenario)
    "spreadsheets feeding a recurring decision": (
        [("P{p} overtime by person {y}.xlsx", "people", "confidential", "personal", None),
         ("Salary review {y} plant supervisors.xlsx", "people", "restricted", "personal", None),
         ("Key account price list {y} Q{q}.xlsx", "customer pricing", "confidential", "none", None),
         ("Rebate tracker region {r}.xlsx", "customer pricing", "confidential", "none", None)],
        ["P{p} scrap tracker.xlsx", "Freight accruals {y}.xlsx", "Cycle count variance P{p}.xlsx",
         "Capex request log {y}.xlsx", "Line changeover times P{p}.xlsx"]),
    "document sets": (
        [("Customer contracts {r} (signed)", "customer pricing", "restricted", "none", None),
         ("Engineering released drawings {fam}", "technical drawing", "confidential", "none", "export"),
         ("Workers' compensation case files P{p}", "people", "restricted", "special", None)],
        ["Quality procedures {fam}", "Safety data sheets P{p}", "Plant layouts P{p}"]),
    "scheduled email extracts": (
        [("Daily absence list P{p}", "people", "confidential", "personal", None),
         ("Weekly margin by customer {r}", "customer pricing", "confidential", "none", None)],
        ["Daily shipments P{p}", "Open purchase orders {r}"]),
    "BI semantic models and certified reports": (
        [("HR headcount and cost {r}", "people", "restricted", "personal", None),
         ("Customer profitability {r}", "customer pricing", "confidential", "none", None)],
        ["Plant performance {r}", "Inventory position {r}", "Supplier scorecard {r}", "Order book {r}"]),
    "APIs and integration services": (
        [("Payroll provider feed {r}", "people", "restricted", "personal", None),
         ("Price quote service {r}", "customer pricing", "confidential", "none", None)],
        ["Carrier tracking {r}", "Plant MES events P{p}"]),
    "external licensed data feeds": (
        [("Customer credit references", "customer credit", "confidential", "none", None),
         ("Supplier risk ratings", "supplier", "confidential", "none", None)],
        ["Steel price index", "Freight rate benchmark", "Weather by plant", "Tariff schedule"]),
    "AI services": (
        [("Copilot answer log", "people", "confidential", "personal", None),
         ("Contract summariser pilot", "customer pricing", "restricted", "none", None)],
        ["Translation service", "Forecast service"]),
}
FAMILIES = ("HM-2200 manifolds", "VX valve bodies", "cylinder rods", "actuator housings", "pump flanges",
            "fastener specs", "brackets", "gearbox covers", "seal kits")
REGIONS = ("North", "South", "Mexico", "Key accounts", "East", "West")


def _sweep_assets(rnd: random.Random, start: int) -> list[Asset]:
    out = []
    n = start
    for s in ca.SWEEP:
        sens_t, plain_t = SWEEP_TEMPLATES[s.kind]
        for j in range(s.found):
            sensitive = j < s.sensitive
            if sensitive:
                t, content, conf, sens, mark = sens_t[j % len(sens_t)]
            else:
                t, content, conf, sens, mark = plain_t[j % len(plain_t)], "operational", "internal", "none", None
            nm = t.format(p=rnd.choice(range(1, 27)), y=rnd.choice((2025, 2026, 2027)), q=rnd.choice((1, 2, 3, 4)),
                          r=REGIONS[j % len(REGIONS)], fam=FAMILIES[j % len(FAMILIES)])
            if s.kind == "external licensed data feeds":
                order = ("ext_customer_credit", "ext_supplier_risk_scores") + tuple(
                    t for t, _, _ in ca.LICENCES if t not in ("ext_supplier_risk_scores", "ext_customer_credit"))
                nm = order[j]
            else:
                nm = f"{nm} #{j + 1}"
            exp, meta, text = "not technology", "internal", None
            cols: tuple[Column, ...] = ()
            if mark == "export":
                exp = "controlled" if j % 3 != 2 else "EAR99"
                meta = "restricted" if exp == "controlled" else "internal"
                text = "EXPORT CONTROLLED: ECCN marked in title block" if exp == "controlled" else "EAR99 in title block"
            if s.kind in ("spreadsheets feeding a recurring decision", "scheduled email extracts", "BI semantic models and certified reports",
                          "APIs and integration services") and sensitive:
                pat = {"people": "employee_no", "customer pricing": "net_price", "supplier": None}[content]
                cols = (Column("value", pat),)
            out.append(Asset(f"S{n + 1:05d}", nm, s.kind, s.source_generic, cols, content, conf, sens, exp, meta, None,
                             copilot_index=(s.kind == "BI semantic models and certified reports"), text_marking=text))
            n += 1
    # Workbooks whose names, sheets and values give nothing away (found only when owners reviewed their lists).
    plain_ws = [i for i, a in enumerate(out) if a.kind.startswith("spreadsheets") and a.content == "operational"]
    for idx in sorted(rnd.sample(plain_ws, 3)):
        a = out[idx]
        out[idx] = replace(a, name=f"Q3 planning {idx}.xlsx", content="people", confidentiality="restricted",
                           sensitivity="personal", hidden=True)
    return out


def _assign_owners(out: list[Asset]) -> list[Asset]:
    """Named owners by Thu 30 Sep 2027: every sensitive asset whose content class has an owner accepts it through
    S6, except spreadsheets and extracts whose authors have left (no candidate yet)."""
    res = []
    for k, a in enumerate(out):
        owner = a.owner
        if owner is None and _is_sensitive(a):
            left = a.kind in ("spreadsheets feeding a recurring decision", "scheduled email extracts") and k % 7 == 0
            owner = None if left else ("Hannah Voss" if a.kind == "AI services" else CONTENT_OWNER.get(a.content, "Marcus Odell"))
        if owner is None and a.name in OWNED_ALREADY:
            owner = OWNED_ALREADY[a.name]
        res.append(replace(a, owner=owner))
    return res


OWNED_ALREADY = {"rpt_board_inventory": "Walt Brubaker", "wh_inv_snapshot_daily": "Walt Brubaker",
                 "mart_inventory_net_by_plant": "Walt Brubaker", "stg_inventory_q_end": "Owen Brandt",
                 "copilot_query_log": "Hannah Voss", "ext_P19_onhand": "Javier Trevino", "fct_ship_line": "Marcus Odell",
                 "ref_plant": "Marcus Odell", "dim_supplier": "Joanna Kessler"}


def _is_sensitive(a: Asset) -> bool:
    return (a.sensitivity != "none" or CONF.index(a.confidentiality) >= 2 or a.export == "controlled"
            or a.metadata == "restricted")


# ---------------------------------------------------------------------------
# Detectors
# ---------------------------------------------------------------------------
def detect_by_name(a: Asset) -> dict[str, str]:
    """Schema pass: table, file and column names only."""
    text = " ".join([a.name.lower()] + [c.name.lower() for c in a.columns])
    out = {}
    for content, toks in NAME_TOKENS.items():
        if any(t in text for t in toks):
            out.setdefault("content", content)
    if "content" in out:
        c = out["content"]
        if c in ("people",):
            out["sensitivity"] = "special" if any(t in text for t in SPECIAL_TOKENS) else "personal"
        if c in ("technical drawing",):
            out["export"] = "review"
        out["confidentiality"] = "confidential"
    return out


def detect_by_profile(a: Asset) -> dict[str, str]:
    """Profile pass: patterns in a sample of 100 values per column (or the title-block text of a document set),
    read inside the warehouse; the pass keeps the pattern name and a count, never the values."""
    out = {}
    for c in a.columns:
        if c.pattern in PATTERNS:
            content, sens = PATTERNS[c.pattern]
            out.setdefault("content", content)
            if sens != "none":
                out["sensitivity"] = sens
            if c.pattern in ("drawing_no", "export_marking"):
                out["export"] = "review"
    if a.text_marking:
        out.setdefault("content", "technical drawing")
        out["export"] = "review"
    if out:
        out.setdefault("confidentiality", "confidential")
    return out


def propose(a: Asset) -> dict:
    """Stand-in proposer (the role a model plays at Halden): reads the asset's name, every column name, free-text
    descriptions and its neighbours' names, and proposes classes with a confidence. Deterministic; never a model.
    It reads context a pattern cannot (injury notes) and is fooled by words ('price' in an external index)."""
    text = " ".join([a.name.lower()] + [c.name.lower() for c in a.columns])
    prop: dict[str, str] = {}
    conf = 0.0
    if any(c.free_text for c in a.columns):
        prop.update(content="operational", sensitivity="special", confidentiality="confidential")
        conf = 0.71
    elif any(t in text for t in ("hr_", "payroll", "salary", "employee", "overtime by person", "absence", "headcount",
                                 "workers' compensation", "answer log")):
        prop.update(content="people", sensitivity="personal", confidentiality="confidential")
        conf = 0.93
    elif any(t in text for t in ("price", "rebate", "contract", "margin", "profitability", "credit")):
        prop.update(content="customer pricing", sensitivity="none", confidentiality="confidential")
        conf = 0.88
    elif any(t in text for t in ("drawing", "bom", "released")):
        prop.update(content="technical drawing", sensitivity="none", confidentiality="confidential", export="EAR99")
        conf = 0.64
    elif "project_osprey" in text:
        prop.update(content="deal", confidentiality="restricted")
        conf = 0.9
    elif any(c.pattern == "employee_no" for c in a.columns) and a.kind == "table" and a.content == "operational":
        # context gives nothing; the proposer sees an opaque code column and says so
        prop.update(content="operational", sensitivity="none", confidentiality="internal")
        conf = 0.58
    if prop:
        prop["confidence"] = conf
    return prop


@functools.lru_cache(maxsize=1)
def discovery() -> dict:
    """Run the three passes on every governable asset and count what each found."""
    rows = []
    for a in assets():
        n, p, m = detect_by_name(a), detect_by_profile(a), propose(a)
        m_flags = bool(m) and (m.get("sensitivity", "none") != "none" or CONF.index(m.get("confidentiality", "internal")) >= 2)
        rows.append({"asset": a, "name": bool(n), "profile": bool(p), "proposer": m_flags, "proposal": m,
                     "truth": _is_sensitive(a)})
    sens = [r for r in rows if r["truth"]]

    def how(r):
        k = (r["name"], r["profile"], r["proposer"])
        if not any(k):
            return "none (found by owner review)"
        if k == (False, True, False):
            return "profile only"
        if k == (False, False, True):
            return "proposer only"
        if k == (True, False, False):
            return "name only"
        if r["name"] and r["profile"] and r["proposer"]:
            return "all three"
        return "two of three"
    by_method = Counter(how(r) for r in sens)
    flagged_not_sensitive = [r for r in rows if not r["truth"] and (r["name"] or r["profile"] or r["proposer"])]
    return {"assets": len(rows), "tables": sum(1 for r in rows if r["asset"].kind == "table"),
            "other_assets": sum(1 for r in rows if r["asset"].kind != "table"),
            "sensitive": len(sens),
            "found_by": {"name": sum(r["name"] for r in sens), "profile": sum(r["profile"] for r in sens),
                         "proposer": sum(r["proposer"] for r in sens)},
            "by_method": dict(sorted(by_method.items())),
            "false_flags": {"total": len(flagged_not_sensitive),
                            "name": sum(r["name"] for r in flagged_not_sensitive),
                            "profile": sum(r["profile"] for r in flagged_not_sensitive),
                            "proposer": sum(r["proposer"] for r in flagged_not_sensitive)},
            "proposer_said_clear_on_sensitive": sum(1 for r in sens if r["proposal"] and not r["proposer"]),
            "rows": rows}


def discovery_summary() -> dict:
    d = discovery()
    return {k: x for k, x in d.items() if k != "rows"}


# ---------------------------------------------------------------------------
# Confirmation by the authority for each axis
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def confirmations() -> dict:
    """Every proposal on a flagged asset (from any pass) goes to the authority for its axis, who confirms it or
    corrects it. Assets nobody flagged are confirmed as proposed defaults by their owners where an owner exists."""
    d = discovery()
    per_axis = {ax: Counter() for ax in AXES}
    proposer = Counter()
    for r in d["rows"]:
        a: Asset = r["asset"]
        flagged = r["name"] or r["profile"] or r["proposer"]
        if not flagged:
            continue
        merged = {}
        for src in (detect_by_name(a), detect_by_profile(a), r["proposal"] or {}):
            for k, x in src.items():
                if k != "confidence":
                    merged.setdefault(k, x)
        truth = {"content": a.content, "confidentiality": a.confidentiality, "sensitivity": a.sensitivity,
                 "export": a.export, "metadata": a.metadata}
        for ax in AXES:
            prop = merged.get(ax)
            if prop is None:
                per_axis[ax]["set without a proposal"] += 1
            elif prop == "review":
                per_axis[ax]["referred"] += 1
            elif prop == truth[ax]:
                per_axis[ax]["confirmed"] += 1
            else:
                per_axis[ax]["corrected"] += 1
        if r["proposal"]:
            wrong = [ax for ax in ("content", "confidentiality", "sensitivity", "export")
                     if r["proposal"].get(ax, truth[ax]) != truth[ax]]
            proposer["confirmed" if not wrong else "corrected"] += 1
            if wrong == ["confidentiality"]:
                proposer["corrected: confidentiality level only"] += 1
            elif "sensitivity" in wrong:
                proposer["corrected: sensitivity"] += 1
    reviewed = sum(1 for r in d["rows"] if r["name"] or r["profile"] or r["proposer"])
    owner_lists = sum(1 for r in d["rows"] if r["truth"] and not (r["name"] or r["profile"] or r["proposer"]))
    return {"assets_reviewed": reviewed, "decisions": reviewed * len(AXES),
            "added_from_owners_lists": owner_lists,
            "per_axis": {ax: dict(c) for ax, c in per_axis.items()},
            "proposer": dict(proposer),
            "authorities": AUTHORITY}


# ---------------------------------------------------------------------------
# The register, metadata exposure and the visibility rule
# ---------------------------------------------------------------------------
def register() -> list[dict]:
    """The sensitive-asset register: every asset that is personal, confidential or above, export-controlled, or
    whose metadata is restricted, with its four classes, the metadata class, owner and how it was found."""
    out = []
    for r in discovery()["rows"]:
        a: Asset = r["asset"]
        if not r["truth"]:
            continue
        found = [m for m, f in (("name", r["name"]), ("profile", r["profile"]), ("proposer", r["proposer"])) if f] or ["owner review"]
        out.append({"asset_id": a.asset_id, "name": a.name, "kind": a.kind, "content": a.content,
                    "confidentiality": a.confidentiality, "sensitivity": a.sensitivity, "export": a.export,
                    "metadata": a.metadata, "owner": a.owner, "found_by": "+".join(found),
                    "status": "confirmed" if a.owner else "classified; owner pending"})
    return out


def register_summary() -> dict:
    reg = register()
    return {"sensitive_assets": len(reg),
            "by_content": dict(Counter(r["content"] for r in reg).most_common()),
            "by_confidentiality": {c: sum(r["confidentiality"] == c for r in reg) for c in CONF},
            "by_sensitivity": {s: sum(r["sensitivity"] == s for r in reg) for s in SENS},
            "export_controlled": sum(r["export"] == "controlled" for r in reg),
            "export_ear99": sum(r["export"] == "EAR99" for r in reg),
            "metadata_restricted": sum(r["metadata"] == "restricted" for r in reg),
            "with_owner": sum(bool(r["owner"]) for r in reg),
            "owner_pending": sum(not r["owner"] for r in reg),
            "owners": dict(Counter(r["owner"] for r in reg if r["owner"]).most_common()),
            "personal_not_confidential": sum(r["sensitivity"] != "none" and CONF.index(r["confidentiality"]) < 2 for r in reg),
            "confidential_not_personal": sum(r["sensitivity"] == "none" and CONF.index(r["confidentiality"]) >= 2 for r in reg)}


def independence() -> list[dict]:
    """Four assets that show the axes combine independently (R063's point, Halden's examples)."""
    picks = ("hr_comp_band", "sd_contract_price", "eng_drawing_register")
    rows = []
    for a in assets():
        if a.name in picks:
            rows.append({"asset": a.name, "content": a.content, "confidentiality": a.confidentiality,
                         "sensitivity": a.sensitivity, "export": a.export, "metadata": a.metadata})
    hid = next(a for a in assets() if a.kind == "table" and a.content == "operational" and a.sensitivity == "personal")
    rows.append({"asset": hid.name, "content": hid.content, "confidentiality": hid.confidentiality,
                 "sensitivity": hid.sensitivity, "export": hid.export, "metadata": hid.metadata})
    return rows


COPILOT_LOG_ROWS = 4210            # copilot answers logged 7 Jun 2027 to 3 Sep 2027 (90 days)
COPILOT_LOG_SENSITIVE = 37         # of which quote a value from an HR or pricing model (counted by the profile pass)


def metadata_exposure() -> dict:
    """Where sensitive values sat in metadata on Fri 3 Sep 2027: profiles with top values, descriptions that quote
    values, and the copilot's answer log. The three Chapter 8 tables have shown no profile since 1 Feb 2027 and the
    42 name-matched columns none since 11 Mar 2027."""
    prof = [(a.name, c.name) for a in assets() for c in a.columns
            if _is_sensitive(a) and c.profiled and c.pattern in ("employee_no", "curp", "ssn", "salary", "clabe", "net_price", "drawing_no", "export_marking")]
    desc = [(a.name, c.name) for a in assets() for c in a.columns if c.desc_quotes_value]
    return {"profiles_showing_sensitive_values": len(prof),
            "profiles_in_tables": len({t for t, _ in prof}),
            "profiles_by_pattern": dict(Counter(next(c.pattern for a in assets() if a.name == t for c in a.columns if c.name == cn)
                                                for t, cn in prof)),
            "descriptions_quoting_values": len(desc), "descriptions": [f"{t}.{c}" for t, c in desc],
            "copilot_log_rows": COPILOT_LOG_ROWS, "copilot_log_rows_quoting_sensitive_values": COPILOT_LOG_SENSITIVE,
            "classifier_samples_stored": 0,
            "actions": {"profiles": "switched off on 2027-09-03 (Hannah) for every column the profile pass flagged",
                        "descriptions": "rewritten without values by the owners by 2027-09-24",
                        "copilot_log": "classified confidential and personal; readable by Hannah's team and audit only",
                        "classifier": "profile pass keeps pattern names and counts only; no sample is written"}}


def visible_fields(a: Asset, entitled: bool = False) -> dict:
    """The visibility rule for a catalogue entry: names and owner follow the metadata's class; anything derived
    from values (profile, samples, a description that quotes values) follows the stricter of the data's
    confidentiality and the metadata's class. Unentitled readers see only what is internal or public."""
    meta_open = a.metadata == "internal"
    data_open = CONF.index(a.confidentiality) <= 1 and a.sensitivity == "none" and a.export != "controlled"
    if entitled:
        return {"name": True, "owner": True, "profile": True, "description": True}
    return {"name": meta_open, "owner": meta_open, "profile": meta_open and data_open, "description": meta_open and data_open}


# ---------------------------------------------------------------------------
# The index gate
# ---------------------------------------------------------------------------
INDEX_CEILING = {   # what each index may hold for unentitled readers (HAL-STD-CLS-001 section 5)
    "data assistant (catalogue entries)": {"metadata": "internal"},
    "copilot (data)": {"confidentiality": "internal", "sensitivity": "none", "export": "not controlled"},
}


def gate(a: Asset, index: str, classified: bool = True, owner_required: bool = True) -> tuple[str, str]:
    """Fail closed. Returns (decision, reason)."""
    if not classified:
        return "refused", "not classified"
    if owner_required and not a.owner and _is_sensitive(a):
        return "refused", "sensitive asset without a named owner"
    if index.startswith("data assistant"):
        if a.metadata == "restricted":
            return "not indexed", "metadata restricted"
        f = visible_fields(a)
        if not f["profile"]:
            return "name and owner only", "data above the index ceiling"
        return "indexed", "within ceiling"
    if CONF.index(a.confidentiality) > 1:
        return "refused", f"confidentiality {a.confidentiality}"
    if a.sensitivity != "none":
        return "refused", f"sensitivity {a.sensitivity}"
    if a.export == "controlled":
        return "refused", "export controlled"
    return "indexed", "within ceiling"


def gate_report(at: str = "gate live") -> dict:
    """Decisions on Fri 1 Oct 2027 for the data assistant's catalogue index (1,834 entries) and the copilot's data
    index (the 58 certified BI models it reads)."""
    out = {}
    for index in INDEX_CEILING:
        pop = assets() if index.startswith("data") else [a for a in assets() if a.copilot_index]
        dec = Counter()
        why = Counter()
        for a in pop:
            d, r = gate(a, index)
            dec[d] += 1
            if d != "indexed":
                why[r] += 1
        out[index] = {"population": len(pop), "decisions": dict(dec), "reasons": dict(why)}
    return out


def refusal_log() -> list[str]:
    """The first lines of the gate's refusal log, Fri 1 Oct 2027 (Worked scenario; times written by hand)."""
    times = ("07:02", "07:02", "07:03", "07:03", "07:04", "07:05", "07:05", "07:06")
    reg = {a.name: a for a in assets()}
    picks = []
    for want in ("HR headcount and cost", "hr_comp_band", "Engineering released drawings", "project_osprey",
                 "Customer profitability", "Q3 planning", "Daily absence list", "sd_contract_price"):
        for a in assets():
            if (a.name.startswith(want) or (want == "project_osprey" and a.content == "deal")) and a not in picks:
                picks.append(a)
                break
    lines = []
    for t, a in zip(times, picks):
        idx = "copilot" if a.copilot_index else "assistant"
        d, r = gate(a, "copilot (data)" if a.copilot_index else "data assistant (catalogue entries)")
        lines.append(f"2027-10-01 {t}  {idx:9}  {d:20}  {a.name[:48]:48}  {r}")
    return lines


# ---------------------------------------------------------------------------
# The three Chapter 8 tables, A4, the standard and the Scoreboard
# ---------------------------------------------------------------------------
def chapter8_tables() -> dict:
    """What the profiles of the three Chapter 8 tables had shown from 2023 to 1 Feb 2027 (Worked scenario)."""
    return {"hr_comp_band": {"profiled_columns": 4, "top_values": "band codes and the count of people in each band",
                             "names_or_ids_shown": False},
            "hr_employee_master": {"profiled_columns": 9, "top_values": "plant, job family, termination reason codes, "
                                   "most frequent postcodes", "names_or_ids_shown": False},
            "sd_contract_price": {"profiled_columns": 6, "top_values": "the ten most frequent net prices with customer "
                                  "numbers", "names_or_ids_shown": False},
            "log_retained_days": 90, "knowable_from": "2026-11-14",
            "decision": "employees told by note from Rosa Delgado, 2027-09-28; customers' pricing exposure "
                        "reviewed by the commercial director with Legal; no customer told"}


def a4_after_session() -> dict:
    """Joanna's session (Tue 14 Sep 2027): 'supplier on-time delivery (inbound)' = SOTD-PO; SOTD-RCV served as
    'receiving on-time (dock)'. A4 resolves both concepts and meets the index gate on dim_supplier."""
    names, reg = sm.names_after()
    names["supplier on-time delivery (inbound)"] = ["SOTD-PO"]
    reg["SOTD-PO"] = replace(reg["SOTD-PO"], status="approved")
    names["receiving on-time (dock)"] = ["SOTD-RCV"]
    reg["SOTD-RCV"] = replace(reg["SOTD-RCV"], concept="receiving on-time (dock)", status="approved",
                              formula="share of purchase-order lines booked in by the dock date agreed with the supplier")
    res = {c: g.resolve(c, names, reg) for c in sm.A4_CONCEPTS}
    blockers = [f"concept:{c} ({r.outcome})" for c, r in res.items() if r.outcome != "resolved"]
    sup = next(a for a in assets() if a.name == "dim_supplier")
    d, why = gate(sup, "copilot (data)")
    if d != "indexed":
        blockers.append(f"input:dim_supplier ({why}; bank columns; view without them requested by Joanna Kessler)")
    return {"agent": "A4", "resolutions": {c: {"outcome": r.outcome, "definition": r.definition_id} for c, r in res.items()},
            "blockers": blockers, "can_start": not blockers,
            "next": "readiness register (Chapter 18): A4's inputs field by field"}


STANDARD = (   # HAL-STD-CLS-001 v1.0, signed by Ingrid Solberg Thu 30 Sep 2027 (Worked scenario; section titles)
    ("1", "Scope", "every governable asset (catalogue entries, files, document sets, models, services), and every index"),
    ("2", "Four classes and their authorities", "content (owner); confidentiality (CISO with Legal); sensitivity "
     "(privacy); export (trade compliance); set independently"),
    ("3", "Metadata", "names and owner follow the metadata class; profiles, samples and descriptions that quote values "
     "follow the stricter of the data's and the metadata's class"),
    ("4", "Discovery", "by name, by profile and by proposal; proposals are never classes until the authority confirms"),
    ("5", "Index gate", "nothing is indexed unless classified, confirmed and owned; unclassified means refused"),
    ("6", "Classifiers", "run inside the data's boundary; keep pattern names and counts, never sample values"),
    ("7", "Change", "a new asset, a new column or a changed source reopens the asset's classes"),
    ("8", "Review", "every class reviewed by its authority at least yearly; first review 2028-09-30"),
)


def standard_markdown() -> str:
    lines = ["# HAL-STD-CLS-001 Classification standard, v1.0", "",
             f"Signed by Ingrid Solberg, {STANDARD_SIGNED.isoformat()}. Index gate in force from {GATE_LIVE.isoformat()}.",
             "Worked scenario (halden-kit v0.1.0, haldenkit.sensitive).", ""]
    for num, title, text in STANDARD:
        lines += [f"## {num}. {title}", "", text, ""]
    lines += ["## Levels", "", f"- confidentiality: {', '.join(CONF)}", f"- sensitivity: {', '.join(SENS)}",
              f"- export: {', '.join(EXPORT)}", "- metadata: internal, restricted", ""]
    lines += ["## Authorities", ""] + [f"- {ax}: {who}" for ax, who in AUTHORITY.items()] + [""]
    return "\n".join(lines)


def register_csv() -> str:
    buf = io.StringIO()
    reg = register()
    w = csv.DictWriter(buf, fieldnames=list(reg[0].keys()))
    w.writeheader()
    w.writerows(reg)
    return buf.getvalue()


def scoreboard(graph=None, names=None, registry=None) -> dict:
    out = sm.scoreboard(graph, names, registry)
    rs, gr = register_summary(), gate_report()
    a4 = a4_after_session()
    cop = gr["copilot (data)"]
    asst = gr["data assistant (catalogue entries)"]
    out["sensitive_assets"] = (f"{rs['sensitive_assets']} found and classified; {rs['with_owner']} with a named owner; "
                               f"{rs['owner_pending']} owner pending")
    out["index_gate"] = (f"in force {GATE_LIVE.isoformat()}; assistant {asst['decisions'].get('indexed', 0)} indexed, "
                         f"{asst['decisions'].get('name and owner only', 0)} name and owner only, "
                         f"{asst['decisions'].get('not indexed', 0)} not indexed, {asst['decisions'].get('refused', 0)} refused; "
                         f"copilot {cop['decisions'].get('refused', 0)} of {cop['population']} models refused")
    me = metadata_exposure()
    out["metadata_exposures_closed"] = (f"{me['profiles_showing_sensitive_values']} profiles, "
                                        f"{me['descriptions_quoting_values']} descriptions, copilot log classified")
    out["a4_blockers"] = a4["blockers"]
    out["agents_able_to_start"] = "3 of 5"
    return out


def copperfield() -> dict:
    """Copperfield Dairy before its ERP vendor's assistant is switched on (Worked scenario)."""
    return {"assets": 14, "sensitive": 4, "found": ["payroll export (Marta's own)", "customer price agreements folder",
                                                     "bill-and-hold register", "driver licence scans in the fleet folder"],
            "found_by_profile_only": 1, "owner": {"payroll export": "Paul Brenner", "price agreements": "Paul Brenner",
                                                  "bill-and-hold register": "Dana Whitfield", "driver licence scans": "Paul Brenner"},
            "assistant_scope": "10 of 14 indexed; 4 left out by Paul", "hours": 3}


# ---------------------------------------------------------------------------
# Failure injections
# ---------------------------------------------------------------------------
def inject_renamed_identifier(table: str = "fct_work_order", column: str = "src_ref") -> dict:
    """An employee number under an unrelated column name in an operational table: the name pass sees nothing; the
    profile pass sees the pattern in every sampled value; the gate refuses the copilot until it is classified."""
    a = next(x for x in assets() if x.name == table)
    b = replace(a, columns=a.columns + (Column(column, "employee_no", True),), sensitivity="personal")
    return {"table": table, "column": column, "by_name": detect_by_name(b), "by_profile": detect_by_profile(b),
            "proposer": propose(b), "copilot_gate_before": gate(a, "copilot (data)"),
            "copilot_gate_after_new_column": gate(b, "copilot (data)", classified=False),
            "copilot_gate_after_classified": gate(replace(b, owner="Marcus Odell"), "copilot (data)"),
            "profile_matches": "100 of 100 sampled values"}


def inject_model_says_clear(table: str = "hr_payroll_plant") -> dict:
    """The proposer says 'not sensitive, 0.97'. Under the standard a proposal opens nothing; under auto-accept the
    asset would be indexed by the copilot."""
    a = next(x for x in assets() if x.name == table)
    auto = replace(a, confidentiality="internal", sensitivity="none")
    return {"table": table, "proposal": {"sensitivity": "none", "confidentiality": "internal", "confidence": 0.97},
            "under_standard": gate(a, "copilot (data)", classified=True),
            "under_auto_accept": gate(auto, "copilot (data)")}


def inject_fail_open() -> dict:
    """The gate configured to let unclassified assets through, on Fri 3 Sep 2027 when nothing was classified."""
    sens = [a for a in assets() if _is_sensitive(a)]
    cop = [a for a in assets() if a.copilot_index]
    return {"assistant_entries_indexed_with_values": len(assets()),
            "of_which_sensitive": len(sens),
            "copilot_models_indexed": len(cop), "of_which_sensitive_models": sum(_is_sensitive(a) for a in cop),
            "fail_closed_instead": {"assistant_refused": len(assets()), "copilot_refused": len(cop)}}


def run_chapter(graph=None, names=None, registry=None) -> dict:
    return {"dates": {"dry_run": DRY_RUN.isoformat(), "stopped": STOPPED.isoformat(),
                      "sprint_start": SPRINT_START.isoformat(), "joanna_session": JOANNA_SESSION.isoformat(),
                      "confirm_end": CONFIRM_END.isoformat(), "standard_signed": STANDARD_SIGNED.isoformat(),
                      "gate_live": GATE_LIVE.isoformat()},
            "discovery": discovery_summary(), "confirmations": confirmations(),
            "register": register_summary(), "independence": independence(),
            "metadata_exposure": metadata_exposure(), "gate": gate_report(), "refusal_log": refusal_log(),
            "chapter8_tables": chapter8_tables(), "a4": a4_after_session(),
            "copperfield": copperfield(), "scoreboard": scoreboard(graph, names, registry)}

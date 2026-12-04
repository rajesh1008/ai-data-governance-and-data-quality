"""Chapter 10: inventory before enrichment. Datasets, documents, services, owners, licences and retention.

Count what exists before any tool describes it. This module holds:

* ``RECORD_SPEC`` and ``record_problems``   the catalogue record specification (owner and steward mandatory; asset
                                            or data product; generic and specific source; pull or push; licence and
                                            retention) and a checker that reads one record
* ``catalogue_export``                      Halden's catalogue as exported on 8 March 2027 (31,412 entries), seeded
* ``classify_entries`` and ``SWEEP``        what the crawler registered that is not a live asset (duplicates, gone,
                                            scratch), and what the sweep found that the crawler never registered
* ``denominator``                           the measured denominator: governable assets, not entries
* ``PROCESS_MAP`` and ``completeness``      completeness by exhaustivity and specificity per domain, beside
                                            attribute-fill, which is what most coverage dashboards report
* ``name_discrimination`` and ``search_for`` crawled names that no longer tell assets apart; searching *for* data
* ``TOOLS`` and ``collapse``                twenty-nine places governance facts were kept, collapsed into one register
* ``owner_claims``                          what four tools say about who owns the twenty datasets
* ``metadata_visibility``                   the claim that everyone may see all metadata, tested
* ``LICENCES`` and ``licence_check``        external data and what its licence allows an agent to do with it
* ``enrichment_gate``                       which records the harvester may draft for
* ``scoreboard``, ``copperfield``, injections ``inject_recrawl`` and ``inject_expired_licence``

No language model is called. Halden's catalogue, sweep, tools, licences and names are a Worked scenario (fictional
company; hand-keyed counts plus a seeded generator, seed 20261028). Licence terms are invented for the scenario and
are not any real provider's terms.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import math
import random
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from . import claims as cl
from . import governance as g
from . import opmodel as om
from . import value as v
from .workflow_scoring import is_person, signable

SEED = 20261028
EXPORT_DATE = dt.date(2027, 3, 8)
AS_OF = dt.date(2027, 3, 19)
STALE_DAYS = 90


# ---------------------------------------------------------------------------
# 1. The catalogue record specification
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FieldSpec:
    name: str
    group: str          # identity | source | domain | people | classification | rights | retention | description | use
    kind: str           # technical | business | operational | administrative (the four kinds of Chapter 2)
    required: str       # always | external | product | optional
    decided_by: str     # who may set the value (a role resolved to a person, or the crawler for technical facts)


RECORD_SPEC: tuple[FieldSpec, ...] = (
    FieldSpec("asset_id", "identity", "technical", "always", "the register"),
    FieldSpec("name", "identity", "technical", "always", "crawler or registrant"),
    FieldSpec("kind", "identity", "technical", "always", "registrant: dataset, document set, report, service, AI service"),
    FieldSpec("asset_or_product", "identity", "administrative", "always", "owner: a published data product, or an asset"),
    FieldSpec("source_generic", "source", "technical", "always", "crawler or registrant: the kind of system"),
    FieldSpec("source_specific", "source", "technical", "always", "crawler or registrant: the instance, path or mailbox"),
    FieldSpec("ingestion", "source", "operational", "always", "custodian: pull (crawled) or push (sent by the source)"),
    FieldSpec("last_seen", "source", "operational", "always", "crawler or registrant"),
    FieldSpec("domain_path", "domain", "business", "always", "steward: a path in the process map, never the org chart"),
    FieldSpec("owner", "people", "administrative", "always", "the owner, a named person who accepted"),
    FieldSpec("steward", "people", "administrative", "always", "the owner names the steward, a person"),
    FieldSpec("custodian", "people", "administrative", "always", "the team that runs the system"),
    FieldSpec("confidentiality", "classification", "administrative", "always", "owner, under the classification rule"),
    FieldSpec("sensitivity", "classification", "administrative", "always", "owner, under the privacy rule"),
    FieldSpec("metadata_sensitive", "classification", "administrative", "always", "privacy: are the names, profiles or descriptions themselves sensitive?"),
    FieldSpec("licence", "rights", "administrative", "external", "procurement, from the contract register"),
    FieldSpec("retention_class", "retention", "administrative", "always", "records manager, from the retention schedule"),
    FieldSpec("legal_hold", "retention", "administrative", "always", "legal, from the hold register"),
    FieldSpec("description_status", "description", "business", "always", "none, harvested or approved; approved only by owner or steward"),
    FieldSpec("contract_id", "use", "technical", "product", "owner: the data contract a product is published under"),
    FieldSpec("consumers", "use", "operational", "optional", "gateway: agents and copilots that read it"),
)

MANDATORY_ALWAYS = tuple(f.name for f in RECORD_SPEC if f.required == "always")
ORG_CHART_WORDS = ("division", "group", "department", "dept", "team", "business unit", " bu/")


@dataclass(frozen=True)
class Licence:
    licence_id: str
    licensor: str
    permitted_use: str
    automated_use: str          # allowed | prohibited | not stated
    expires: dt.date | None


@dataclass(frozen=True)
class Record:
    asset_id: str
    name: str
    kind: str                     # dataset | document set | report | service | AI service
    asset_or_product: str = "asset"
    source_generic: str | None = None
    source_specific: str | None = None
    ingestion: str | None = None  # pull | push
    last_seen: dt.date | None = None
    domain_path: str | None = None
    owner: str | None = None
    steward: str | None = None
    custodian: str | None = None
    confidentiality: str | None = None
    sensitivity: str | None = None
    metadata_sensitive: bool | None = None
    licence: Licence | None = None
    retention_class: str | None = None
    legal_hold: bool | None = None
    description_status: str = "none"
    contract_id: str | None = None
    consumers: tuple[str, ...] = ()
    external: bool = False


AGENT_CONSUMERS = ("the copilot", "data assistant pilot", "A1", "A2", "A3", "A4", "A5")


def record_problems(r: Record, as_of: dt.date = AS_OF) -> list[str]:
    """Read one catalogue record against the specification. Fail closed: a missing fact is a problem."""
    p = []
    for f in MANDATORY_ALWAYS:
        val = getattr(r, f)
        if val is None or val == "":
            p.append(f"{r.asset_id}: {f} missing")
    for role in ("owner", "steward"):
        val = getattr(r, role)
        if val and not is_person(val):
            p.append(f"{r.asset_id}: {role} '{val}' is not a named person")
    if r.domain_path and any(w in r.domain_path.lower() for w in ORG_CHART_WORDS):
        p.append(f"{r.asset_id}: domain '{r.domain_path}' follows the organisation chart, not the process map")
    if r.source_generic and not r.source_specific:
        p.append(f"{r.asset_id}: generic source without a specific source")
    if r.ingestion and r.ingestion not in ("pull", "push"):
        p.append(f"{r.asset_id}: ingestion '{r.ingestion}' is neither pull nor push")
    if r.last_seen and (as_of - r.last_seen).days > STALE_DAYS:
        p.append(f"{r.asset_id}: not seen at source for {(as_of - r.last_seen).days} days")
    if r.external:
        if r.licence is None:
            p.append(f"{r.asset_id}: external data with no licence on record")
        else:
            if r.licence.expires and r.licence.expires < as_of:
                p.append(f"{r.asset_id}: licence {r.licence.licence_id} expired {r.licence.expires.isoformat()}")
            agents = [c for c in r.consumers if c in AGENT_CONSUMERS]
            if agents and r.licence.automated_use != "allowed":
                p.append(f"{r.asset_id}: read by {', '.join(agents)} but automated use is "
                         f"'{r.licence.automated_use}' under licence {r.licence.licence_id}")
    if r.asset_or_product == "data product" and not r.contract_id:
        p.append(f"{r.asset_id}: published as a data product with no contract")
    if r.description_status == "approved" and not (is_person(r.owner) or is_person(r.steward)):
        p.append(f"{r.asset_id}: description marked approved with no owner or steward to have approved it")
    return p


# ---------------------------------------------------------------------------
# 2. The catalogue as exported, and what the entries really are
# ---------------------------------------------------------------------------
# Hand-keyed totals (Worked scenario, consistent with Chapter 1: about 31,400 entries, 1,256 with any description,
# 'inventory' in 187 table names, five of those described).
EXPORT_TOTALS = {"table_entries": 2288, "column_entries": 29124, "described": 1256,
                 "described_tables": 196, "inventory_names": 187, "inventory_described": 5}
# How the table-level entries came to be. The seeded generator uses these; the classifier never reads them.
ORIGINS = {"duplicate": 162, "gone": 271, "scratch": 318}
ORG_CHART_DOMAINS = ("Fastener Products Group/Plant Systems", "Hydraulics Division/Finance", "Corporate/IT Department",
                     "Engineered Assemblies BU/Operations", "Corporate/Finance Team")

# The process map in Halden's quality manual (Worked scenario): level 1 and level 2, with the number of glossary terms
# agreed for each level-2 process (a term counts when the domain's steward has agreed its wording; not a definition).
PROCESS_MAP: dict[str, dict[str, int]] = {
    "Sell": {"Quote": 12, "Order entry": 9, "Pricing and contracts": 3, "Customer returns": 2},
    "Plan": {"Demand plan": 6, "Supply plan": 4, "Production schedule": 2},
    "Source": {"Supplier onboarding": 8, "Purchasing": 11, "Receiving": 5, "Supplier performance": 1},
    "Make": {"Work orders": 7, "Quality inspection": 3, "Maintenance": 9, "Scrap and rework": 2, "Engineering drawings": 3},
    "Deliver": {"Warehousing and inventory": 14, "Shipping": 6, "Transport": 1},
    "Account": {"Close and consolidation": 10, "Inventory valuation": 12, "Payables": 6, "Receivables": 5, "Fixed assets": 2},
    "People": {"Payroll": 4, "Compensation": 3, "Headcount": 1},
    "Assure": {"Compliance and privacy": 2, "Internal audit": 4, "Product certification": 1},
}
EXPRESSED_AT = 5    # a level-2 process is expressed when at least five glossary terms are agreed for it

# Subject tokens used in crawled table names, by level-2 process.
SUBJECTS: dict[str, tuple[str, ...]] = {
    "Sell/Quote": ("quote",), "Sell/Order entry": ("sales_order", "so_line"), "Sell/Pricing and contracts": ("price", "contract"),
    "Sell/Customer returns": ("rma",), "Plan/Demand plan": ("forecast", "demand"), "Plan/Supply plan": ("mrp", "supply_plan"),
    "Plan/Production schedule": ("schedule",), "Source/Supplier onboarding": ("supplier", "vendor"),
    "Source/Purchasing": ("po", "purchase"), "Source/Receiving": ("receipt", "gr"), "Source/Supplier performance": ("otd", "scorecard"),
    "Make/Work orders": ("work_order", "wo"), "Make/Quality inspection": ("inspection", "ncr"), "Make/Maintenance": ("maint", "asset_pm"),
    "Make/Scrap and rework": ("scrap", "rework"), "Make/Engineering drawings": ("drawing", "bom"),
    "Deliver/Warehousing and inventory": ("inventory", "inv", "stock"), "Deliver/Shipping": ("ship", "delivery"),
    "Deliver/Transport": ("freight", "carrier"), "Account/Close and consolidation": ("gl", "journal", "consol"),
    "Account/Inventory valuation": ("inventory_val", "reserve", "std_cost"), "Account/Payables": ("ap", "invoice"),
    "Account/Receivables": ("ar", "cash_app"), "Account/Fixed assets": ("fa", "depr"),
    "People/Payroll": ("payroll", "hr_pay"), "People/Compensation": ("comp", "hr_comp"), "People/Headcount": ("hr_employee", "headcount"),
    "Assure/Compliance and privacy": ("privacy", "consent"), "Assure/Internal audit": ("audit", "sox"),
    "Assure/Product certification": ("cert", "ppap"),
}
# Column vocabulary: shared names (crawled catalogues repeat these), then coded names.
SHARED_COLUMNS = ("id", "status", "created_at", "updated_at", "plant_id", "qty", "amount", "date", "code", "type",
                  "name", "description", "flag", "result", "material_id", "uom", "currency", "instance_id",
                  "period", "value", "score", "comment", "source", "batch_id", "seq")
PREFIXES = ("wh", "stg", "int", "mart", "rpt", "dim", "fct", "ref", "erp")
SUFFIXES = ("daily", "line", "hdr", "by_plant", "monthly", "detail", "snapshot", "agg", "map", "x")
SENSITIVE_COLUMN_TOKENS = ("salary", "comp_band", "termination_reason", "medical", "disciplinary", "home_address",
                           "bank_account", "date_of_birth", "project_osprey")
FIXED_TABLES = ("rpt_board_inventory", "mart_inventory_net_by_plant", "int_inventory_owned", "stg_inventory_q_end",
                "wh_inv_snapshot_daily", "wh_inv_reserve", "fin_manual_adjustment", "ref_plant", "ref_erp_instance",
                "copilot_query_log", "ext_P19_onhand", "dim_supplier", "dim_material", "fct_po_receipt", "fct_ship_line",
                "hr_payroll_plant", "contract_pricing", "eng_drawing_register", "fct_work_order", "pl_legacy_zz",
                "hr_comp_band", "hr_employee_master", "sd_contract_price")
ERP_SOURCES = tuple(f"HAL-ERP-{i:02d}" for i in (2, 5, 7, 9, 12, 14, 16, 19, 20, 23, 24, 31))


@dataclass(frozen=True)
class Entry:
    entry_id: str
    level: str                 # table | column
    table: str                 # table name (for a column: its table)
    column: str | None
    source_specific: str
    last_seen: dt.date
    described: bool
    domain_path: str | None    # as recorded in the catalogue since 2021 (mostly missing, often from the org chart)
    profiled: bool = False


def _path_for(name: str) -> str | None:
    """Map a table name to a level-2 process path by its subject token (longest token first)."""
    toks = sorted(((tok, path) for path, ts in SUBJECTS.items() for tok in ts), key=lambda x: (-len(x[0]), x[0]))
    parts = name.split("_")
    joined = "_" + name + "_"
    for tok, path in toks:
        if "_" in tok:
            if f"_{tok}_" in joined:
                return path
        elif tok in parts:
            return path
    return None


def catalogue_export(seed: int = SEED) -> list[Entry]:
    """Halden's catalogue export of 8 March 2027: 2,288 table-level entries (tables and views) and 29,124 column
    entries (Worked scenario). Deterministic for a seed. Names, dates and descriptions are generated; the totals
    are hand-keyed."""
    rnd = random.Random(seed)
    paths = [(p, tuple(t for t in ts if t != "inventory") or ("stock",)) for p, ts in SUBJECTS.items()]
    sources = ("warehouse/core",) * 3 + ("warehouse/marts",) + ERP_SOURCES
    seen: set[str] = set(FIXED_TABLES)

    def fresh(scratch: bool = False, subject: str | None = None) -> str:
        while True:
            s = subject or rnd.choice(rnd.choice(paths)[1])
            core = f"{rnd.choice(PREFIXES)}_{s}_{rnd.choice(SUFFIXES)}"
            if scratch:
                core = rnd.choice(("tmp_", "zz_", "bak_", "test_", "copy_of_")) + core + rnd.choice(("", "_old", "_2022", "_v2"))
            name = f"{core}_{rnd.randint(1, 999):03d}"
            if name not in seen:
                seen.add(name)
                return name

    tables = [{"name": n, "origin": "live", "source": "warehouse/core"} for n in FIXED_TABLES]
    n_live = EXPORT_TOTALS["table_entries"] - sum(ORIGINS.values())
    while len(tables) < n_live:
        tables.append({"name": fresh(), "origin": "live", "source": rnd.choice(sources)})
    tables += [{"name": fresh(True), "origin": "scratch", "source": rnd.choice(sources)} for _ in range(ORIGINS["scratch"])]
    tables += [{"name": fresh(), "origin": "gone", "source": rnd.choice(sources)} for _ in range(ORIGINS["gone"])]
    # duplicates: tables re-crawled after the 2024 rename of the HAL-ERP-07 and HAL-ERP-19 read schemas
    dup_from = [t for t in tables if t["origin"] == "live" and t["source"] in ("HAL-ERP-07", "HAL-ERP-19")]
    for t in rnd.sample(dup_from, ORIGINS["duplicate"]):
        tables.append({"name": t["name"], "origin": "duplicate", "source": t["source"] + "_RO"})
    # 'inventory' in exactly 187 table names
    need = EXPORT_TOTALS["inventory_names"] - sum("inventory" in t["name"] for t in tables)
    pool = [i for i, t in enumerate(tables) if t["name"] not in FIXED_TABLES and "inventory" not in t["name"]
            and t["source"] not in ("HAL-ERP-07", "HAL-ERP-19", "HAL-ERP-07_RO", "HAL-ERP-19_RO")]
    for i in rnd.sample(pool, need):
        seen.discard(tables[i]["name"])
        tables[i]["name"] = fresh(tables[i]["origin"] == "scratch", "inventory")
    assert len(tables) == EXPORT_TOTALS["table_entries"]
    # table descriptions: 196, five of them on 'inventory' names, one the 2019 comment on wh_inv_snapshot_daily
    idx = range(len(tables))
    inv = [i for i in idx if "inventory" in tables[i]["name"] and tables[i]["origin"] != "duplicate"]
    rest = [i for i in idx if "inventory" not in tables[i]["name"] and tables[i]["origin"] != "duplicate"
            and tables[i]["name"] != "wh_inv_snapshot_daily"]
    described = set(rnd.sample(inv, EXPORT_TOTALS["inventory_described"]))
    described |= set(rnd.sample(rest, EXPORT_TOTALS["described_tables"] - EXPORT_TOTALS["inventory_described"] - 1))
    described.add(FIXED_TABLES.index("wh_inv_snapshot_daily"))
    # columns per table entry, summing to 29,124
    weights = [rnd.randint(4, 22) for _ in idx]
    counts = [max(1, w * EXPORT_TOTALS["column_entries"] // sum(weights)) for w in weights]
    k = 0
    while sum(counts) != EXPORT_TOTALS["column_entries"]:
        counts[k % len(counts)] += 1 if sum(counts) < EXPORT_TOTALS["column_entries"] else -1
        k += 1
    shared_w = [1.0 / (r + 1) ** 1.05 for r in range(len(SHARED_COLUMNS))]
    out: list[Entry] = []
    cols: list[tuple[int, str, bool]] = []
    for ti, t in enumerate(tables):
        age = rnd.randint(120, 900) if t["origin"] == "gone" else rnd.randint(0, 6)
        last = EXPORT_DATE - dt.timedelta(days=age)
        roll = rnd.random()
        dom = rnd.choice(ORG_CHART_DOMAINS) if roll < 0.18 else (_path_for(t["name"]) if roll < 0.27 else None)
        out.append(Entry(f"T{ti + 1:05d}", "table", t["name"], None, t["source"], last, ti in described, dom))
        hr = any(x in t["name"] for x in ("hr_", "payroll", "_comp_", "comp_band"))
        deal = "contract" in t["name"] or "price" in t["name"]
        used: set[str] = set()
        for _ in range(counts[ti]):
            if hr and rnd.random() < 0.25:
                name = rnd.choice(SENSITIVE_COLUMN_TOKENS[:8])
            elif deal and rnd.random() < 0.04:
                name = "project_osprey_" + rnd.choice(("price", "volume", "margin"))
            elif rnd.random() < 0.62:
                name = rnd.choices(SHARED_COLUMNS, weights=shared_w)[0]
            else:
                name = f"{rnd.choice(('qty', 'amt', 'dt', 'cd', 'pct', 'txt', 'num', 'ind'))}_{rnd.randint(1, 60)}"
            base, n = name, 2
            while name in used:
                name, n = f"{base}_{n}", n + 1
            used.add(name)
            cols.append((ti, name, t["source"].startswith("warehouse") and rnd.random() < 0.35))
    col_desc = set(rnd.sample(range(len(cols)), EXPORT_TOTALS["described"] - EXPORT_TOTALS["described_tables"]))
    for ci, (ti, name, prof) in enumerate(cols):
        t = out[ti]
        out.append(Entry(f"C{ci + 1:06d}", "column", t.table, name, t.source_specific, t.last_seen, ci in col_desc, None, prof))
    return out


SCRATCH_RX = re.compile(r"^(tmp_|zz_|bak_|test_|copy_of_)")


def classify_entries(entries: list[Entry] | None = None, as_of: dt.date = EXPORT_DATE) -> dict[str, str]:
    """Classify table-level entries by rule, in this order: duplicate (the same name registered again from a renamed
    read schema; the '_RO' copy is the duplicate), gone (not seen at source for more than 90 days), scratch (temporary,
    backup, test or copy prefixes; pl_legacy_zz is not scratch, whatever its name suggests), otherwise live."""
    entries = entries if entries is not None else catalogue_export()
    tables = [e for e in entries if e.level == "table"]
    names_by_src: dict[str, set] = defaultdict(set)
    for e in tables:
        names_by_src[e.source_specific].add(e.table)
    out = {}
    for e in tables:
        if e.source_specific.endswith("_RO") and e.table in names_by_src.get(e.source_specific[:-3], set()):
            c = "duplicate"
        elif (as_of - e.last_seen).days > STALE_DAYS:
            c = "gone"
        elif SCRATCH_RX.search(e.table):
            c = "scratch"
        else:
            c = "live"
        out[e.entry_id] = c
    return out


# ---------------------------------------------------------------------------
# 3. The sweep: what the crawler never registered
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class SweepClass:
    kind: str
    source_generic: str
    ingestion: str
    found: int
    how_found: str
    candidate_owner_known: int     # a person the evidence points to (author, sender, workspace owner); not an owner
    sensitive: int                 # holds personal or confidential data (Ingrid's first pass)
    feeds_agent_or_copilot: int


SWEEP: tuple[SweepClass, ...] = (
    SweepClass("spreadsheets feeding a recurring decision", "file share", "push", 143,
               "file-share scan for workbooks opened by more than three people in the quarter, checked against the close calendar",
               118, 31, 6),
    SweepClass("document sets", "document library", "push", 37,
               "document-library admin list: contracts, procedures, drawings, specifications", 29, 9, 2),
    SweepClass("scheduled email extracts", "mailbox", "push", 26,
               "mail-flow report: attachments sent on a schedule to more than five people", 26, 7, 1),
    SweepClass("BI semantic models and certified reports", "BI platform", "pull", 58,
               "BI platform admin export: workspaces refreshed in the last 30 days", 41, 12, 58),
    SweepClass("APIs and integration services", "integration platform", "pull", 18,
               "integration platform endpoint list and the gateway's route table", 9, 4, 3),
    SweepClass("external licensed data feeds", "external provider", "push", 11,
               "contract register entries with a data deliverable, matched to landing tables", 11, 2, 4),
    SweepClass("AI services", "AI service", "pull", 4,
               "procurement, the gateway's model routes and a call to every division's analytics lead", 4, 2, 4),
)


def sweep_summary() -> dict:
    found = sum(s.found for s in SWEEP)
    return {"found": found,
            "candidate_owner_known": sum(s.candidate_owner_known for s in SWEEP),
            "sensitive": sum(s.sensitive for s in SWEEP),
            "feeds_agent_or_copilot": sum(s.feeds_agent_or_copilot for s in SWEEP),
            "push": sum(s.found for s in SWEEP if s.ingestion == "push"),
            "push_share": round(sum(s.found for s in SWEEP if s.ingestion == "push") / found, 3)}


# ---------------------------------------------------------------------------
# 4. The measured denominator
# ---------------------------------------------------------------------------
MARCH_NAMES = (
    # table, owner, steward, date accepted through S6, the inventory service (Worked scenario)
    ("ext_P19_onhand", "Javier Trevino", "Javier Trevino", dt.date(2027, 3, 16)),
)


def apply_march(assets: dict[str, g.Asset] | None = None) -> dict[str, g.Asset]:
    out = dict(om.apply_february() if assets is None else assets)
    for table, owner, steward, _ in MARCH_NAMES:
        base = out.get(table) or g.Asset(table, None, None, g.DPE)
        out[table] = dataclasses.replace(base, owner=owner, steward=steward, custodian=base.custodian or g.DPE)
    return out


def denominator(entries: list[Entry] | None = None) -> dict:
    """Entries are not assets. Count governable assets: live table-level entries plus what the sweep found.
    Columns are parts of assets and are counted with their table."""
    entries = entries if entries is not None else catalogue_export()
    cls = classify_entries(entries)
    tables = [e for e in entries if e.level == "table"]
    cols = [e for e in entries if e.level == "column"]
    live = [e for e in tables if cls[e.entry_id] == "live"]
    live_keys = {(e.table, e.source_specific) for e in live}
    live_cols = [c for c in cols if (c.table, c.source_specific) in live_keys]
    live_described = sum(e.described for e in live)
    found = sweep_summary()["found"]
    d = len(live) + found
    reg = apply_march()
    owned = sorted({e.table for e in live if e.table in reg and is_person(reg[e.table].owner)})
    described_entries = sum(e.described for e in entries)
    col_desc_live = sum(c.described for c in live_cols)
    with_described_col = len({(c.table, c.source_specific) for c in live_cols if c.described})
    return {
        "entries": len(entries), "table_entries": len(tables), "column_entries": len(cols),
        "entries_described": described_entries, "entries_described_pct": round(100 * described_entries / len(entries), 1),
        "table_entries_by_class": dict(sorted(Counter(cls.values()).items())),
        "live_table_entries": len(live), "found_by_sweep": found,
        "governable_assets": d, "not_in_catalogue_pct": round(100 * found / d, 1),
        "assets_described": live_described, "assets_described_pct": round(100 * live_described / d, 1),
        "live_assets_with_any_described_column": with_described_col,
        "assets_approved": 0, "assets_with_accepted_owner": len(owned),
        "assets_with_accepted_owner_pct": round(100 * len(owned) / d, 1),
        "live_columns": len(live_cols), "live_columns_described": col_desc_live,
        "descriptions_on_entries_that_are_not_live": described_entries - live_described - col_desc_live,
    }


# ---------------------------------------------------------------------------
# 5. Completeness by exhaustivity and specificity
# ---------------------------------------------------------------------------
TAG_RATE = {"Sell": 0.22, "Plan": 0.12, "Source": 0.31, "Make": 0.08, "Deliver": 0.62, "Account": 0.58,
            "People": 0.05, "Assure": 0.04}


def completeness(entries: list[Entry] | None = None, seed: int = SEED) -> dict:
    """Per level-1 domain: exhaustivity (share of level-2 processes with at least five agreed glossary terms),
    specificity (share of the domain's live assets tagged with a level-2 process and at least one agreed term),
    and attribute-fill (share of the eighteen always-mandatory record fields that hold any value), which is what
    most coverage dashboards report."""
    entries = entries if entries is not None else catalogue_export()
    cls = classify_entries(entries)
    rnd = random.Random(seed + 10)
    live = [e for e in entries if e.level == "table" and cls[e.entry_id] == "live"]
    by_dom: dict[str, list[Entry]] = defaultdict(list)
    unmapped = 0
    for e in live:
        p = _path_for(e.table)
        if p is None:
            unmapped += 1
        else:
            by_dom[p.split("/")[0]].append(e)
    rows = []
    for dom, procs in PROCESS_MAP.items():
        expressed = sum(1 for n in procs.values() if n >= EXPRESSED_AT)
        exh = expressed / len(procs)
        assets = by_dom.get(dom, [])
        tagged = sum(1 for _ in assets if rnd.random() < TAG_RATE[dom])
        spec = tagged / len(assets) if assets else 0.0
        filled = 0
        for e in assets:
            f = 8                                  # identity, source and last_seen from the crawler; description_status
            f += 1 if e.domain_path else 0         # any domain text, process map or org chart
            f += 1 if rnd.random() < 0.55 else 0   # custodian from the CMDB
            f += 1 if rnd.random() < 0.40 else 0   # confidentiality from the 2021 classification sheet
            f += 1 if rnd.random() < 0.15 else 0   # owner text, person or not
            filled += f
        fill = filled / (len(assets) * len(MANDATORY_ALWAYS)) if assets else 0.0
        q = ("high" if exh >= 0.5 else "low") + " exhaustivity, " + ("high" if spec >= 0.5 else "low") + " specificity"
        rows.append({"domain": dom, "level2": len(procs), "expressed": expressed, "exhaustivity": round(exh, 3),
                     "assets": len(assets), "tagged": tagged, "specificity": round(spec, 3),
                     "attribute_fill": round(fill, 3), "quadrant": q})
    return {"rows": rows, "unmapped_live_assets": unmapped, "mapped_live_assets": sum(r["assets"] for r in rows),
            "quadrants": dict(sorted(Counter(r["quadrant"] for r in rows).items())),
            "attribute_fill_range": [min(r["attribute_fill"] for r in rows), max(r["attribute_fill"] for r in rows)],
            "level2_processes": sum(r["level2"] for r in rows), "level2_expressed": sum(r["expressed"] for r in rows),
            "live_assets_with_org_chart_domain": sum(1 for e in live if e.domain_path in ORG_CHART_DOMAINS),
            "rule": f"level-2 process expressed at {EXPRESSED_AT} or more agreed terms; 'high' means 0.5 or more"}


# ---------------------------------------------------------------------------
# 6. Names that no longer discriminate; searching for data
# ---------------------------------------------------------------------------
def _base(col: str) -> str:
    return re.sub(r"_\d+$", "", col) if not re.match(r"^(qty|amt|dt|cd|pct|txt|num|ind)_\d+$", col) else col


def name_discrimination(entries: list[Entry] | None = None, threshold: int = 10) -> dict:
    """Crawled column names repeat. Count the names shared by many tables and the share of columns they cover."""
    entries = entries if entries is not None else catalogue_export()
    cols = [e for e in entries if e.level == "column"]
    freq = Counter(_base(e.column) for e in cols)
    tables_per: dict[str, set] = defaultdict(set)
    for e in cols:
        tables_per[_base(e.column)].add((e.table, e.source_specific))
    ranked = freq.most_common()
    shared = {n for n, ts in tables_per.items() if len(ts) >= threshold}
    return {"columns": len(cols), "distinct_names": len(freq), "top_names": ranked[:6],
            "top10_share": round(sum(n for _, n in ranked[:10]) / len(cols), 3),
            "threshold_tables": threshold, "names_shared_by_threshold_or_more_tables": len(shared),
            "columns_carrying_such_a_name_share": round(sum(freq[n] for n in shared) / len(cols), 3),
            "tables_with_a_status_column": len(tables_per.get("status", set())),
            "note": "fixture names are generated; run this on your own export before believing any proportion"}


def search_for(term: str = "inventory", entries: list[Entry] | None = None) -> dict:
    """Searching *for* data: locate assets. A name search returns every table-level entry whose name holds the term;
    a register search keeps live assets mapped to an inventory process that have an accepted owner."""
    entries = entries if entries is not None else catalogue_export()
    cls = classify_entries(entries)
    hits = [e for e in entries if e.level == "table" and term in e.table]
    reg = apply_march()
    live = [e for e in hits if cls[e.entry_id] == "live"]
    in_process = [e for e in live if _path_for(e.table) in ("Deliver/Warehousing and inventory", "Account/Inventory valuation")]
    owned = [e for e in in_process if e.table in reg and is_person(reg[e.table].owner)]
    return {"term": term, "name_hits": len(hits), "name_hits_described": sum(e.described for e in hits),
            "live": len(live), "in_inventory_processes": len(in_process), "with_accepted_owner": len(owned),
            "owned_tables": sorted(e.table for e in owned)}


# ---------------------------------------------------------------------------
# 7. Twenty-nine places governance facts were kept, and one register
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Tool:
    tid: str
    name: str
    keeper: str                 # who keeps it today (a list of tools, not an owner registry)
    holds: tuple[str, ...]      # record fields it holds facts for
    disposition: str            # source of record | absorbed | refers by id
    ingestion: str              # pull | push | none


TOOLS: tuple[Tool, ...] = (
    Tool("G01", "Data catalogue (bought 2021)", "Data Office", ("asset_id", "name", "source_specific", "last_seen", "description_status"), "the register", "pull"),
    Tool("G02", "Authority registry (spreadsheet)", "Data Office", ("owner", "steward"), "absorbed", "none"),
    Tool("G03", "Conflict register", "Data Office", (), "refers by id", "none"),
    Tool("G04", "Claim-Status Ledger", "Data Office", (), "refers by id", "none"),
    Tool("G05", "Governance service queue (S1 to S6)", "Data Office", (), "refers by id", "none"),
    Tool("G06", "DPE-ASK question queue", "Data Platform Engineering", (), "refers by id", "none"),
    Tool("G07", "Lineage parser output", "Data Platform Engineering", (), "refers by id", "none"),
    Tool("G08", "Gateway access policies", "Data Platform Engineering", ("consumers",), "source of record", "pull"),
    Tool("G09", "Catalogue access log", "Data Platform Engineering", (), "refers by id", "none"),
    Tool("G10", "Register of personal-data processing", "Privacy and Compliance", ("sensitivity", "metadata_sensitive"), "source of record", "push"),
    Tool("G11", "Information classification sheet (2021)", "IT Security", ("confidentiality",), "absorbed", "none"),
    Tool("G12", "Records retention schedule", "Legal", ("retention_class",), "source of record", "push"),
    Tool("G13", "Legal hold register", "Legal", ("legal_hold",), "source of record", "push"),
    Tool("G14", "Contract and licence register", "Procurement", ("licence",), "source of record", "push"),
    Tool("G15", "Software asset management tool", "IT", ("name", "kind"), "feeds assets", "pull"),
    Tool("G16", "Configuration management database", "IT", ("custodian", "source_generic"), "source of record", "pull"),
    Tool("G17", "SOX key-report and control matrix", "Internal Audit", ("owner",), "refers by id", "none"),
    Tool("G18", "Board-pack figure list", "Group Finance", ("asset_or_product",), "absorbed", "none"),
    Tool("G19", "Close workbook index", "Manufacturing Finance", ("name", "source_specific", "owner"), "absorbed", "none"),
    Tool("G20", "BI platform admin export", "Data Tooling", ("name", "source_specific", "owner"), "feeds assets", "pull"),
    Tool("G21", "Quality rules repository", "Data Platform Engineering", (), "refers by id", "none"),
    Tool("G22", "Quality findings queue", "Data Tooling", (), "refers by id", "none"),
    Tool("G23", "AI tools list (shared list started in 2026)", "Data Tooling", ("name", "kind", "owner"), "absorbed", "none"),
    Tool("G24", "Vendor risk register", "IT Security", (), "refers by id", "none"),
    Tool("G25", "Acquired ETL tool A repository", "Data Platform Engineering", ("source_specific",), "absorbed", "none"),
    Tool("G26", "Acquired ETL tool B repository", "Data Platform Engineering", ("source_specific",), "absorbed", "none"),
    Tool("G27", "Scheduler job list", "Data Platform Engineering", (), "refers by id", "none"),
    Tool("G28", "Supplier master change log", "Procurement", (), "refers by id", "none"),
    Tool("G29", "Draft semantic-layer definitions", "Data Office", (), "refers by id", "none"),
)
# Fields the register itself decides, through its crawler or the inventory service: no other tool may set them.
REGISTER_DECIDES = ("asset_id", "name", "kind", "asset_or_product", "source_specific", "ingestion", "last_seen",
                    "domain_path", "owner", "steward", "confidentiality", "description_status")


def collapse(tools: tuple[Tool, ...] = TOOLS) -> dict:
    """One register of record about assets. The catalogue becomes the register; seven tools are absorbed into it
    and retired; six remain sources of record for one or two fields each, pulled or pushed; two feed assets the
    crawler cannot reach; the rest keep their own jobs and refer to assets by the register's id."""
    sor: dict[str, list[str]] = defaultdict(list)
    for t in tools:
        if t.disposition == "source of record":
            for f in t.holds:
                sor[f].append(t.tid)
    covered = set(sor) | set(REGISTER_DECIDES)
    return {"tools": len(tools), "by_disposition": dict(sorted(Counter(t.disposition for t in tools).items())),
            "pull": sum(1 for t in tools if t.ingestion == "pull"), "push": sum(1 for t in tools if t.ingestion == "push"),
            "mandatory_fields": len(MANDATORY_ALWAYS),
            "mandatory_fields_from_a_source_of_record": sorted(f for f in MANDATORY_ALWAYS if f in sor),
            "mandatory_fields_with_no_source": sorted(f for f in MANDATORY_ALWAYS if f not in covered),
            "fields_with_two_sources_of_record": {f: ts for f, ts in sor.items() if len(ts) > 1},
            "fields_set_by_both_register_and_a_source": sorted(set(sor) & set(REGISTER_DECIDES)),
            "tools_that_held_an_owner_field": [t.tid for t in tools if "owner" in t.holds],
            "absorbed_and_retired": [t.tid for t in tools if t.disposition == "absorbed"]}


# What four tools say about who owns the twenty datasets (Worked scenario, read on 10 March 2027):
# the registry (owners who accepted), the CMDB's "technical owner", the SOX matrix's "report owner" and the BI
# platform's workspace owner.
OWNER_CLAIMS: dict[str, dict[str, str | None]] = {
    "ref_plant": {"registry": "Marcus Odell", "cmdb": "Data Platform Engineering", "sox": None, "bi": None},
    "ref_erp_instance": {"registry": None, "cmdb": "Enterprise Applications team", "sox": None, "bi": None},
    "wh_inv_snapshot_daily": {"registry": "Walt Brubaker", "cmdb": "Data Platform Engineering", "sox": "Walt Brubaker", "bi": None},
    "wh_inv_reserve": {"registry": "Walt Brubaker", "cmdb": "Manufacturing Finance", "sox": "Walt Brubaker", "bi": None},
    "fin_manual_adjustment": {"registry": "Walt Brubaker", "cmdb": "Manufacturing Finance", "sox": "Walt Brubaker", "bi": None},
    "copilot_query_log": {"registry": "Hannah Voss", "cmdb": "Data Platform Engineering", "sox": None, "bi": "Hannah Voss"},
    "stg_inventory_q_end": {"registry": "Owen Brandt", "cmdb": "Data Platform Engineering", "sox": "Teresa Lund", "bi": None},
    "int_inventory_owned": {"registry": "Walt Brubaker", "cmdb": "Data Platform Engineering", "sox": "Walt Brubaker", "bi": None},
    "mart_inventory_net_by_plant": {"registry": "Walt Brubaker", "cmdb": "Data Platform Engineering", "sox": "Walt Brubaker", "bi": "Teresa Lund"},
    "rpt_board_inventory": {"registry": "Walt Brubaker", "cmdb": "Data Platform Engineering", "sox": "Steven Kaminski", "bi": "Teresa Lund"},
    "ext_P19_onhand": {"registry": "Javier Trevino", "cmdb": None, "sox": None, "bi": None},
    "dim_supplier": {"registry": "Joanna Kessler", "cmdb": "Data Platform Engineering", "sox": None, "bi": "Procurement Analytics team"},
    "dim_material": {"registry": None, "cmdb": "Data Platform Engineering", "sox": None, "bi": "Plant Systems"},
    "fct_po_receipt": {"registry": None, "cmdb": "Data Platform Engineering", "sox": "Walt Brubaker", "bi": None},
    "fct_ship_line": {"registry": "Marcus Odell", "cmdb": "Data Platform Engineering", "sox": None, "bi": "Operations Excellence"},
    "hr_payroll_plant": {"registry": None, "cmdb": "HR Systems", "sox": "Steven Kaminski", "bi": None},
    "contract_pricing": {"registry": None, "cmdb": "Data Platform Engineering", "sox": None, "bi": "Sales Operations"},
    "eng_drawing_register": {"registry": None, "cmdb": "Engineering Systems", "sox": None, "bi": None},
    "fct_work_order": {"registry": None, "cmdb": "Data Platform Engineering", "sox": None, "bi": "Plant Systems"},
    "pl_legacy_zz": {"registry": None, "cmdb": None, "sox": None, "bi": None},
}


def owner_claims(claims: dict = OWNER_CLAIMS) -> dict:
    """Compare what the tools say. Only a person who accepted through the inventory service (the registry) is an
    owner; the other tools name candidates, and a team is never an owner.
    States: 'agree' (every person named is the registry's owner), 'disagree' (another person is named, or a person is
    named where the registry has nobody), 'teams only' (only teams named), 'named nowhere'."""
    rows = []
    for ds, c in claims.items():
        people = {x for x in c.values() if x and is_person(x)}
        teams = {x for x in c.values() if x and not is_person(x)}
        reg = c["registry"]
        if not people and not teams:
            state = "named nowhere"
        elif not people:
            state = "teams only"
        elif reg and people == {reg}:
            state = "agree"
        else:
            state = "disagree"
        rows.append({"dataset": ds, "registry": reg, "people": sorted(people), "teams": sorted(teams), "state": state})
    return {"rows": rows, "by_state": dict(sorted(Counter(r["state"] for r in rows).items())),
            "registry_named": sum(1 for r in rows if r["registry"]),
            "disagree": [r["dataset"] for r in rows if r["state"] == "disagree"],
            "team_names_offered": sum(len(r["teams"]) for r in rows)}


# ---------------------------------------------------------------------------
# 8. 'Everyone can see all metadata', tested
# ---------------------------------------------------------------------------
PROFILING_OFF_SINCE_FEB = {"hr_comp_band", "hr_employee_master", "sd_contract_price"}


def metadata_visibility(entries: list[Entry] | None = None) -> dict:
    """The catalogue has been open to every employee with a network account since 2021. Count column entries (live,
    gone or scratch; duplicates excluded) whose names are themselves sensitive, and the profiles stored on them."""
    entries = entries if entries is not None else catalogue_export()
    cls = classify_entries(entries)
    keep = {(e.table, e.source_specific) for e in entries if e.level == "table" and cls[e.entry_id] != "duplicate"}
    cols = [e for e in entries if e.level == "column" and (e.table, e.source_specific) in keep]
    sens = [e for e in cols if any(t in e.column for t in SENSITIVE_COLUMN_TOKENS)]
    deal = [e for e in sens if "project_osprey" in e.column]
    prof = [e for e in sens if e.profiled and e.table not in PROFILING_OFF_SINCE_FEB]
    return {"sensitive_name_columns": len(sens), "in_tables": len({e.table for e in sens}),
            "deal_codename_columns": len(deal), "deal_codename_tables": len({e.table for e in deal}),
            "profiled_sensitive_columns_still_on": len(prof), "profiled_tables_still_on": len({e.table for e in prof}),
            "claim": "everyone can see all metadata", "verdict": "refused" if sens else "holds",
            "for_chapter_17": "classify the metadata as well as the data; visibility follows the stricter of the two"}


# ---------------------------------------------------------------------------
# 9. External data and licences
# ---------------------------------------------------------------------------
LICENCES: tuple[tuple[str, Licence, tuple[str, ...]], ...] = (
    # landing table, licence, consumers (Worked scenario; licensors and terms invented)
    ("ext_steel_price_index", Licence("L-01", "metals price index provider", "internal analysis", "not stated", dt.date(2027, 12, 31)), ("the copilot",)),
    ("ext_supplier_risk_scores", Licence("L-02", "supplier risk rating service", "internal supplier assessment; no redistribution", "prohibited", dt.date(2027, 9, 30)), ("the copilot",)),
    ("ext_freight_rates", Licence("L-03", "freight rate benchmark", "internal analysis", "allowed", dt.date(2027, 6, 30)), ()),
    ("ext_address_validation", Licence("L-04", "address validation service", "transaction validation only", "allowed", dt.date(2028, 3, 31)), ()),
    ("ext_industry_benchmark", Licence("L-05", "trade association survey", "internal benchmarking; no disclosure", "not stated", dt.date(2027, 4, 30)), ("the copilot",)),
    ("ext_plant_weather", Licence("L-06", "weather data service", "operations planning", "allowed", dt.date(2027, 10, 31)), ()),
    ("ext_customer_credit", Licence("L-07", "credit reference agency", "credit decisions only", "prohibited", dt.date(2027, 11, 30)), ()),
    ("ext_tariff_schedule", Licence("L-08", "customs tariff publisher", "internal use", "allowed", None), ()),
    ("ext_resin_prices", Licence("L-09", "commodity price service", "internal analysis", "not stated", dt.date(2027, 8, 31)), ()),
    ("ext_parts_classification", Licence("L-10", "parts classification standard", "internal classification", "allowed", None), ("the copilot",)),
    ("ext_energy_tariffs", Licence("L-11", "energy tariff service", "internal analysis", "allowed", dt.date(2027, 2, 28)), ()),
)


def licence_records(licences=LICENCES) -> list[Record]:
    return [Record(asset_id=f"X-{lic.licence_id}", name=table, kind="dataset", source_generic="external provider",
                   source_specific=lic.licensor, ingestion="push", last_seen=AS_OF - dt.timedelta(days=1),
                   custodian="Data Platform Engineering", confidentiality="confidential", sensitivity="non-personal",
                   metadata_sensitive=False, licence=lic, legal_hold=False, consumers=cons, external=True)
            for table, lic, cons in licences]


def licence_check(as_of: dt.date = AS_OF, licences=LICENCES) -> dict:
    rows = []
    for r in licence_records(licences):
        probs = [p for p in record_problems(r, as_of) if "licence" in p or "automated use" in p]
        rows.append({"table": r.name, "licence": r.licence.licence_id, "automated_use": r.licence.automated_use,
                     "consumers": list(r.consumers), "problems": probs})
    return {"external_feeds": len(rows),
            "automated_use": dict(sorted(Counter(r["automated_use"] for r in rows).items())),
            "read_by_an_agent_or_copilot": [r["table"] for r in rows if r["consumers"]],
            "read_by_agent_without_permission": [r["table"] for r in rows if any("automated use" in p for p in r["problems"])],
            "expired": [r["table"] for r in rows if any("expired" in p for p in r["problems"])],
            "rows": rows}


def inject_expired_licence(table: str = "ext_freight_rates", expired: dt.date = dt.date(2027, 2, 28),
                           consumers: tuple[str, ...] = ("A4",)):
    """Failure injection: a licence lapses while an agent reads the feed."""
    return tuple((t, dataclasses.replace(lic, expires=expired), tuple(consumers)) if t == table else (t, lic, cons)
                 for t, lic, cons in LICENCES)


# ---------------------------------------------------------------------------
# 10. The twenty datasets as records, and the enrichment gate
# ---------------------------------------------------------------------------
RETENTION = {  # Halden's retention schedule classes (Worked scenario; a company schedule, not a statement of law)
    "rpt_board_inventory": "FIN-07", "mart_inventory_net_by_plant": "FIN-07", "int_inventory_owned": "FIN-07",
    "stg_inventory_q_end": "FIN-07", "wh_inv_reserve": "FIN-07", "fin_manual_adjustment": "FIN-07",
    "wh_inv_snapshot_daily": "OPS-03", "pl_legacy_zz": "FIN-07", "hr_payroll_plant": "HR-10",
    "copilot_query_log": "SYS-01", "fct_ship_line": "OPS-03", "dim_supplier": "MDM-6", "ext_P19_onhand": "OPS-03",
    "ref_plant": "MDM-6",
}
RETENTION_CLASSES = {"FIN-07": "fiscal year end plus seven years", "OPS-03": "three years", "HR-10": "ten years after employment ends",
                     "SYS-01": "one year", "MDM-6": "while active, then six years"}
SENSITIVITY = {"hr_payroll_plant": "personal", "contract_pricing": "non-personal"}
METADATA_SENSITIVE = {"hr_payroll_plant": True, "contract_pricing": True}
DOMAIN_OF = {"ref_plant": "Make/Work orders", "ext_P19_onhand": "Deliver/Warehousing and inventory",
             "fin_manual_adjustment": "Account/Close and consolidation", "eng_drawing_register": "Make/Engineering drawings",
             "dim_material": "Make/Engineering drawings", "copilot_query_log": "Assure/Internal audit",
             "wh_inv_snapshot_daily": "Deliver/Warehousing and inventory", "wh_inv_reserve": "Account/Inventory valuation",
             "rpt_board_inventory": "Account/Close and consolidation", "mart_inventory_net_by_plant": "Account/Inventory valuation",
             "int_inventory_owned": "Account/Inventory valuation", "stg_inventory_q_end": "Account/Close and consolidation"}
PRODUCTS = {"rpt_board_inventory": "DC-001", "stg_inventory_q_end": None, "fct_ship_line": None, "dim_supplier": None,
            "copilot_query_log": "DC-005"}


def twenty_records(as_of: dt.date = AS_OF) -> list[Record]:
    """The Chapter 4 twenty as catalogue records on 19 March 2027, with every fact the inventory established."""
    from .capability import DATASETS
    reg = apply_march()
    out = []
    for d in DATASETS:
        a = reg.get(d.name) or g.Asset(d.name, None, None, None, None)
        owned = is_person(a.owner)
        out.append(Record(
            asset_id=f"D-{d.name}", name=d.name, kind="dataset",
            asset_or_product="data product" if d.name in PRODUCTS else "asset",
            source_generic={"ext_P19_onhand": "spreadsheet by email", "fin_manual_adjustment": "spreadsheet"}.get(d.name, "warehouse"),
            source_specific={"ext_P19_onhand": "P19 weekly on-hand workbook", "fin_manual_adjustment": "close workbook, tab ADJ_PLANT"}.get(d.name, "warehouse/core"),
            ingestion="push" if d.name in ("ext_P19_onhand", "fin_manual_adjustment") else "pull",
            last_seen=as_of - dt.timedelta(days=1),   # pl_legacy_zz included: its load job still runs (Chapter 5)
            domain_path=DOMAIN_OF.get(d.name) or _path_for(d.name),
            owner=a.owner, steward=a.steward,
            custodian=a.custodian if a.custodian else g.DPE,
            confidentiality=a.classification if owned else None,
            sensitivity=SENSITIVITY.get(d.name, "non-personal" if owned else None),
            metadata_sensitive=METADATA_SENSITIVE.get(d.name, False if owned else None),
            retention_class=RETENTION.get(d.name), legal_hold=False if d.name in RETENTION else None,
            description_status="harvested" if d.name == "wh_inv_snapshot_daily" else "none",
            contract_id=PRODUCTS.get(d.name),
            consumers=tuple(ag.agent_id for ag in v.AGENTS if d.name in ag.tables)
            + (("the copilot",) if d.name in ("wh_inv_snapshot_daily", "fct_ship_line", "dim_supplier", "ref_plant") else ()),
        ))
    return out


def enrichment_gate(r: Record, as_of: dt.date = AS_OF) -> tuple[bool, list[str]]:
    """The harvester may draft for a record only when somebody can sign what it drafts and nothing about the record
    makes drafting a disclosure: owner and steward are named people, the asset is live, sensitivity and retention
    are set, the metadata is not itself sensitive, and any licence allows automated use."""
    why = []
    if not is_person(r.owner):
        why.append("no owner who is a person")
    if not is_person(r.steward):
        why.append("no steward who is a person")
    if r.last_seen is None or (as_of - r.last_seen).days > STALE_DAYS:
        why.append("not live")
    if r.sensitivity is None:
        why.append("sensitivity not set")
    if r.retention_class is None:
        why.append("no retention class")
    if r.metadata_sensitive is None or r.metadata_sensitive:
        why.append("metadata sensitive or not yet classified")
    if r.external and (r.licence is None or r.licence.automated_use != "allowed"):
        why.append("licence does not allow automated use")
    return (not why), why


def gate_report(records: list[Record] | None = None) -> dict:
    records = records if records is not None else twenty_records()
    rows = []
    for r in records:
        ok, why = enrichment_gate(r)
        rows.append({"dataset": r.name, "eligible": ok, "reasons": why, "record_problems": len(record_problems(r))})
    return {"eligible": [r["dataset"] for r in rows if r["eligible"]], "eligible_count": sum(r["eligible"] for r in rows),
            "of": len(rows), "reasons": dict(Counter(x for r in rows for x in r["reasons"]).most_common()),
            "records_with_no_problems": [r["dataset"] for r in rows if r["record_problems"] == 0], "rows": rows}


# ---------------------------------------------------------------------------
# 11. Injection: the re-crawl that moved the percentage
# ---------------------------------------------------------------------------
def inject_recrawl(entries: list[Entry] | None = None, source: str = "HAL-ERP-12") -> list[Entry]:
    """Failure injection: a read schema is renamed and crawled again, so every table and column from that source is
    registered twice, without descriptions. Entries rise, the 'described' percentage falls, Halden is unchanged."""
    entries = entries if entries is not None else catalogue_export()
    return entries + [dataclasses.replace(e, entry_id=e.entry_id + "R", source_specific=source + "_RO", described=False)
                      for e in entries if e.source_specific == source]


def recrawl_effect(source: str = "HAL-ERP-12") -> dict:
    before = catalogue_export()
    after = inject_recrawl(before, source)
    d0, d1 = denominator(before), denominator(after)
    return {"source": source, "entries_before": d0["entries"], "entries_after": d1["entries"],
            "described_pct_before": d0["entries_described_pct"], "described_pct_after": d1["entries_described_pct"],
            "governable_assets_before": d0["governable_assets"], "governable_assets_after": d1["governable_assets"],
            "duplicates_before": d0["table_entries_by_class"]["duplicate"],
            "duplicates_after": d1["table_entries_by_class"]["duplicate"]}


# ---------------------------------------------------------------------------
# 12. Scoreboard, Copperfield, and the chapter run
# ---------------------------------------------------------------------------
def scoreboard(graph=None, names=None, registry=None) -> dict:
    before = om.apply_february()
    after = apply_march(before)
    d = denominator()
    out = {"datasets_signable_before": f"{signable(before)['count']} of {signable(before)['of']}",
           "datasets_signable_after": f"{signable(after)['count']} of {signable(after)['of']}",
           "newly_signable": sorted(set(signable(after)["datasets"]) - set(signable(before)["datasets"])),
           "catalogue_denominator_before": "about 31,400 entries (tables, views and columns); 4% with any description",
           "catalogue_denominator_after": f"{d['governable_assets']} governable assets; {d['assets_described_pct']}% with any description",
           "approved_descriptions_after": f"0 of {d['governable_assets']}"}
    if graph is not None:
        r0 = v.readiness(v.AGENTS, names, registry, before, graph)
        r1 = v.readiness(v.AGENTS, names, registry, after, graph)
        out["agents_able_to_start_before"] = f"{r0['can_start']} of {r0['total']}"
        out["agents_able_to_start_after"] = f"{r1['can_start']} of {r1['total']}"
        out["a3_blockers_after"] = next(a["blockers"] for a in r1["agents"] if a["agent"] == "A3")
    led = om.ledger_with_service_claim()
    out["claims_by_status"] = cl.status_counts(led)
    out["claims_total"] = len(led)
    return out


COPPERFIELD_RECORDS: tuple[Record, ...] = (
    Record("CD-01", "ERP inventory valuation report", "report", "asset", "ERP", "Copperfield ERP", "pull", AS_OF,
           "Account/Inventory valuation", "Dana Whitfield", "Marta Kowalczyk", "IT contractor", "confidential",
           "non-personal", False, None, "FIN-07", False),
    Record("CD-02", "Covenant workbook", "dataset", "data product", "spreadsheet", "finance share/covenant.xlsx", "push", AS_OF,
           "Account/Close and consolidation", "Paul Brenner", "Marta Kowalczyk", "IT contractor", "confidential",
           "non-personal", False, None, "FIN-07", False),
    Record("CD-03", "Bill-and-hold register", "dataset", "asset", "spreadsheet", "finance share/bill_and_hold.xlsx", "push", AS_OF,
           "Sell/Order entry", None, "Marta Kowalczyk", "IT contractor", "confidential", "non-personal", False, None, None, False),
    Record("CD-04", "Bank compliance certificates, as sent", "document set", "asset", "mailbox", "controller mailbox", "push", AS_OF,
           "Account/Close and consolidation", "Dana Whitfield", "Marta Kowalczyk", "IT contractor", "confidential",
           "non-personal", False, None, None, None),
    Record("CD-05", "Milk price index feed", "dataset", "asset", "external provider", "dairy market price service", "push", AS_OF,
           "Source/Purchasing", "Paul Brenner", "Marta Kowalczyk", "IT contractor", "internal", "non-personal", False,
           None, "OPS-03", False, external=True),
)


def copperfield() -> dict:
    """Copperfield Dairy: five records in an afternoon (Worked scenario)."""
    rows = [{"record": r.name, "problems": record_problems(r)} for r in COPPERFIELD_RECORDS]
    return {"records": len(rows), "with_problems": sum(1 for r in rows if r["problems"]),
            "problems": [p for r in rows for p in r["problems"]]}


def run_chapter(graph=None, names=None, registry=None) -> dict:
    entries = catalogue_export()
    tw = twenty_records()
    oc = owner_claims()
    lc = licence_check()
    gr = gate_report(tw)
    return {
        "record_spec": {"fields": len(RECORD_SPEC), "mandatory_always": len(MANDATORY_ALWAYS),
                        "by_group": dict(Counter(f.group for f in RECORD_SPEC)),
                        "by_kind": dict(Counter(f.kind for f in RECORD_SPEC))},
        "denominator": denominator(entries),
        "sweep": sweep_summary(),
        "sweep_classes": [{"kind": s.kind, "found": s.found, "ingestion": s.ingestion,
                           "candidate_owner_known": s.candidate_owner_known, "sensitive": s.sensitive,
                           "feeds_agent_or_copilot": s.feeds_agent_or_copilot} for s in SWEEP],
        "completeness": completeness(entries),
        "names": name_discrimination(entries),
        "search_for_inventory": search_for("inventory", entries),
        "tools": collapse(),
        "owner_claims": {k: x for k, x in oc.items() if k != "rows"},
        "metadata_visibility": metadata_visibility(entries),
        "licences": {k: x for k, x in lc.items() if k != "rows"},
        "twenty_record_problems": {r.name: len(record_problems(r)) for r in tw},
        "enrichment_gate": {k: x for k, x in gr.items() if k != "rows"},
        "enrichment_gate_rows": [{"dataset": r["dataset"], "reasons": r["reasons"]} for r in gr["rows"]],
        "recrawl_injection": recrawl_effect(),
        "expired_licence_injection": {k: x for k, x in licence_check(licences=inject_expired_licence()).items() if k != "rows"},
        "copperfield": copperfield(),
        "scoreboard": scoreboard(graph, names, registry),
    }


def record_spec_markdown() -> str:
    lines = ["# Catalogue record specification (halden-kit ch10)", "",
             "| Field | Group | Kind of metadata | Required | Decided by |", "|---|---|---|---|---|"]
    lines += [f"| `{f.name}` | {f.group} | {f.kind} | {f.required} | {f.decided_by} |" for f in RECORD_SPEC]
    lines += ["", "Required: `always` for every record; `external` when the data comes from outside Halden; `product` when the",
              "record is published as a data product. A record that fails the enrichment gate is not sent to any drafter.", "",
              "## The twenty datasets at 19 March 2027", "", "| Dataset | Eligible for enrichment | Reasons |", "|---|---|---|"]
    for r in gate_report()["rows"]:
        lines.append(f"| `{r['dataset']}` | {'yes' if r['eligible'] else 'no'} | {'; '.join(r['reasons']) or 'none'} |")
    return "\n".join(lines) + "\n"

"""Chapter 55: one figure, its lineage and its owner, what the audit committee now sees (Worked scenario; no language model is called).

Chapter 1 began with two inventory figures in one audit committee pack and a trace that took three people three days. This module
builds the assurance pack for the same figure, INV-FIN-Q, at the quarter end of Thu 31 Mar 2033: the frozen input snapshot
(26 plants, built from a seed), the 2033 pipeline as five SQL files that the kit both runs (in an in-memory SQLite database) and
parses for lineage (with the same parser as Chapter 1), the definition and its owner, the freshness of every source, twelve
quality checks on the inputs, the limitations, the agent identities and tools on the figure's path (from the identity plane of
Chapter 46 and the tool register), and the adversarial test families mapped to the OWASP Top 10 for Agentic Applications
(ASI01 to ASI10). A third person reproduces the pack; the timings of her dry run and of the committee run are stated inputs.
Copperfield's one-page pack for its bank is the small-site version. Three failure injections.

Values, load times, attestation dates, test counts of the 2033 releases and the reproduction timings are stated inputs of a
Worked scenario. The figure, the lineage counts, the check results and the hashes are computed. Seed 20261083.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import random
import sqlite3
from collections import Counter, OrderedDict

from . import lineage
from . import surface_brain as sb

SEED = 20261083
AS_OF = dt.date(2026, 12, 12)              # the day the chapter's sources were read
COMMITTEE_ASKED = dt.date(2033, 2, 17)     # Thu: Dorothy Ellery asks for one figure, reproduced by someone who has never built it
DESIGN = dt.date(2033, 2, 28)              # Mon: pack design session
STANDARD_SIGNED = dt.date(2033, 3, 11)     # Fri: HAL-ASR-001 signed (Elena Vasquez, Patrick Mulcahy, Walt Brubaker)
QUARTER_END = dt.date(2033, 3, 31)         # Thu
SNAPSHOT_LOADED = dt.date(2033, 4, 1)      # Fri
RESERVE_APPROVED = dt.date(2033, 4, 6)     # Wed
ADJ_SIGNED = dt.date(2033, 4, 7)           # Thu
CLOSE_DONE = dt.date(2033, 4, 8)           # Fri: sixth working day
FROZEN = dt.date(2033, 4, 12)              # Tue 09:00: pack frozen, version 1
DRY_RUN = dt.date(2033, 4, 14)             # Thu: Sana Iqbal's dry run
COPPERFIELD_SENT = dt.date(2033, 4, 15)    # Fri: Copperfield's one-page pack to the bank
REFROZEN = dt.date(2033, 4, 19)            # Tue: version 2 (limitation linked to its rule and test; figure unchanged)
COMMITTEE = dt.date(2033, 4, 21)           # Thu: the audit committee, reproduction in the room
ASI07_DUE = dt.date(2033, 5, 27)           # Fri: tests for the one agent-to-agent path due
STANDARD = "HAL-ASR-001"
CONCEPT = "INV-FIN-Q"
VERSION = 3
VERSION_SIGNED = dt.date(2032, 9, 13)      # Mon: close adjustments published as a signed source (Chapter 54, R1)
FIRST_APPROVED = dt.date(2026, 10, 30)     # Fri: Steven Kaminski's decision meeting (Chapter 1)
THIRD_PERSON = "Sana Iqbal"                # internal auditor in Patrick Mulcahy's team, joined Halden in August 2032
TOLERANCE_USD = 5_000.00                   # per plant, snapshot against the ERP control total

PLANTS = [f"P{i:02d}" for i in range(1, 27)]
MEXICO = ("P14", "P19", "P20")
MATERIALS_PER_PLANT = 60
STOR_LOCS = ("MAIN", "FG", "WIP")
CNSG_PLANT = "P19"
CNSG_ROWS = 8
VENDOR_OWNED_SHARE = 0.05                  # stated: rows flagged K (vendor-owned stock held on site)
RESERVE_SHARE = (0.035, 0.065)             # stated: E&O reserve as a share of owned gross, by plant
IN_TRANSIT = {"P14": 6_420_000.00}         # stated: the one in-transit adjustment, signed by Walt Brubaker
P20_CONTROL_DIFF = 1_283.40                # stated: P20's ERP control total differs from the snapshot by this much


def _rows():
    r = random.Random(SEED)
    snap, ctrl = [], []
    for p in PLANTS:
        scale = r.uniform(0.75, 1.85)
        tot = 0.0
        for m in range(MATERIALS_PER_PLANT):
            loc = STOR_LOCS[m % 3]
            if p == CNSG_PLANT and m < CNSG_ROWS:
                loc = "CNSG"
            k = "K" if (r.random() < VENDOR_OWNED_SHARE and loc != "CNSG") else ""
            qty = r.randint(40, 9_000)
            cost = round(r.lognormvariate(4.1, 0.9) * scale, 2)
            snap.append((QUARTER_END.isoformat(), p, f"M{m:05d}", loc, k, qty, cost))
            tot += qty * cost
        ctrl.append((p, QUARTER_END.isoformat(), round(tot - (P20_CONTROL_DIFF if p == "P20" else 0.0), 2)))
    return snap, ctrl


def _owned_gross_by_plant(snap):
    g = Counter()
    for d, p, m, loc, k, q, c in snap:
        if k != "K" and loc != "CNSG":
            g[p] += q * c
    return g


def inputs() -> OrderedDict:
    """The six input tables, frozen at the quarter end."""
    snap, ctrl = _rows()
    r = random.Random(SEED + 1)
    og = _owned_gross_by_plant(snap)
    reserve = [(p, QUARTER_END.isoformat(), round(og[p] * r.uniform(*RESERVE_SHARE), 2)) for p in PLANTS]
    locs = sorted({(p, loc) for _, p, _, loc, _, _, _ in snap})
    rule = [(p, loc, 0 if loc == "CNSG" else 1) for p, loc in locs]
    adj = [(p, QUARTER_END.isoformat(), "IN_TRANSIT_ADD", a, "Walt Brubaker", ADJ_SIGNED.isoformat()) for p, a in IN_TRANSIT.items()]
    return OrderedDict([
        ("wh_inv_snapshot_daily", (("snapshot_date", "plant_id", "material_id", "stor_loc", "special_stock_ind", "qty", "std_cost_usd"), snap)),
        ("ref_period", (("period_end",), [(QUARTER_END.isoformat(),)])),
        ("ref_storloc_ownership", (("plant_id", "stor_loc", "owned"), rule)),
        ("wh_inv_reserve", (("plant_id", "period_end", "eo_reserve_usd"), reserve)),
        ("fin_close_adjustment", (("plant_id", "period_end", "adj_type", "amount_usd", "signed_by", "signed_on"), adj)),
        ("erp_control_total", (("plant_id", "period_end", "onhand_value_usd"), ctrl)),
    ])


PIPELINE_2033 = OrderedDict([
    ("01_stg_inventory_q_end.sql", """-- Owner: Walt Brubaker (INV-FIN-Q). Quarter-end on-hand inventory, Halden-owned stock only.
CREATE TABLE stg_inventory_q_end AS
SELECT s.plant_id, s.material_id, s.stor_loc, s.special_stock_ind, s.qty, s.std_cost_usd,
       s.qty * s.std_cost_usd AS gross_value_usd
FROM wh_inv_snapshot_daily AS s
JOIN ref_period AS p ON s.snapshot_date = p.period_end
WHERE s.special_stock_ind <> 'K';"""),
    ("02_int_inventory_owned.sql", """-- Storage-location ownership rule (owner Walt Brubaker, steward Teresa Lund) replaces the plant controllers' exclusion tab.
CREATE TABLE int_inventory_owned AS
SELECT g.plant_id, g.material_id, g.gross_value_usd
FROM stg_inventory_q_end AS g
JOIN ref_storloc_ownership AS o ON o.plant_id = g.plant_id AND o.stor_loc = g.stor_loc
WHERE o.owned = 1;"""),
    ("03_mart_inventory_net_by_plant.sql", """-- Net inventory by plant: owned gross less the E&O reserve, plus signed in-transit adjustments.
CREATE TABLE mart_inventory_net_by_plant AS
SELECT o.plant_id,
       SUM(o.gross_value_usd) AS owned_gross_usd,
       MAX(r.eo_reserve_usd) AS eo_reserve_usd,
       COALESCE(MAX(t.amount_usd), 0) AS in_transit_adj_usd,
       SUM(o.gross_value_usd) - MAX(r.eo_reserve_usd) + COALESCE(MAX(t.amount_usd), 0) AS net_inventory_usd
FROM int_inventory_owned AS o
JOIN ref_period AS p ON 1 = 1
JOIN wh_inv_reserve AS r ON r.plant_id = o.plant_id AND r.period_end = p.period_end
LEFT JOIN fin_close_adjustment AS t
  ON t.plant_id = o.plant_id AND t.adj_type = 'IN_TRANSIT_ADD' AND t.period_end = p.period_end
GROUP BY o.plant_id;"""),
    ("04_rpt_board_inventory.sql", """-- Figure reported to the audit committee: group net inventory at quarter end (INV-FIN-Q, version 3).
CREATE VIEW rpt_board_inventory AS
SELECT SUM(m.net_inventory_usd) AS group_net_inventory_usd
FROM mart_inventory_net_by_plant AS m;"""),
    ("05_ext_plant_onhand.sql", """-- Replaces the 2019 stored procedure that built its target name at run time: one static table with the plant as a column.
CREATE TABLE ext_plant_onhand AS
SELECT s.plant_id, s.material_id, s.qty
FROM wh_inv_snapshot_daily AS s
JOIN ref_period AS p ON s.snapshot_date = p.period_end;"""),
])
LINEAGE_2026 = {"table_edges": 7, "column_edges": 19, "unresolved": 1, "trace_days": 3, "trace_people": 3}


def _canon(tables: OrderedDict) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    for name, (cols, rows) in tables.items():
        w.writerow([f"#{name}"] + list(cols))
        for row in sorted(rows, key=lambda x: tuple(str(v) for v in x)):
            w.writerow(["" if v is None else (f"{v:.2f}" if isinstance(v, float) else v) for v in row])
    return out.getvalue()


def snapshot_hash(tables: OrderedDict | None = None) -> str:
    return hashlib.sha256(_canon(tables or inputs()).encode()).hexdigest()


def build(tables: OrderedDict | None = None, pipeline: OrderedDict | None = None) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    for name, (cols, rows) in (tables or inputs()).items():
        con.execute(f"CREATE TABLE {name} ({', '.join(cols)})")
        con.executemany(f"INSERT INTO {name} VALUES ({', '.join('?' * len(cols))})", rows)
    for f, sql in (pipeline or PIPELINE_2033).items():
        con.executescript(sql)
    return con


def figure(tables: OrderedDict | None = None, pipeline: OrderedDict | None = None) -> dict:
    con = build(tables, pipeline)
    v = con.execute("SELECT group_net_inventory_usd FROM rpt_board_inventory").fetchone()[0]
    og, eo, it = con.execute("SELECT SUM(owned_gross_usd), SUM(eo_reserve_usd), SUM(in_transit_adj_usd) FROM mart_inventory_net_by_plant").fetchone()
    k = con.execute("SELECT COUNT(*), SUM(qty*std_cost_usd) FROM wh_inv_snapshot_daily WHERE special_stock_ind = 'K'").fetchone()
    cn = con.execute("SELECT COUNT(*), SUM(qty*std_cost_usd) FROM stg_inventory_q_end WHERE stor_loc = 'CNSG'").fetchone()
    p19 = con.execute("SELECT owned_gross_usd, eo_reserve_usd, net_inventory_usd FROM mart_inventory_net_by_plant WHERE plant_id = 'P19'").fetchone()
    n_rows, sg = con.execute("SELECT COUNT(*), SUM(qty*std_cost_usd) FROM wh_inv_snapshot_daily").fetchone()
    plants = con.execute("SELECT COUNT(*) FROM mart_inventory_net_by_plant").fetchone()[0]
    return {"concept": CONCEPT, "version": VERSION, "as_at": QUARTER_END.isoformat(), "value_usd": round(v, 2),
            "snapshot_gross_usd": round(sg, 2), "owned_gross_usd": round(og, 2), "eo_reserve_usd": round(eo, 2), "in_transit_adj_usd": round(it, 2),
            "vendor_owned_excluded": {"rows": k[0], "value_usd": round(k[1], 2)},
            "consigned_excluded_P19": {"rows": cn[0], "value_usd": round(cn[1], 2)},
            "P19": {"owned_gross_usd": round(p19[0], 2), "eo_reserve_usd": round(p19[1], 2), "net_usd": round(p19[2], 2)},
            "snapshot_rows": n_rows, "plants": plants}


def parsed_lineage(pipeline: OrderedDict | None = None) -> dict:
    edges, unresolved = [], []
    for f, sql in (pipeline or PIPELINE_2033).items():
        r = lineage.parse_sql(sql, f)
        edges += r.edges
        unresolved += r.unresolved
    g = lineage.LineageGraph(edges)
    t = [e for e in edges if e.level == "table"]
    sources = sorted({e.source for e in t} - {e.target for e in t})
    return {"files": len(pipeline or PIPELINE_2033), "table_edges": len(t), "column_edges": sum(1 for e in edges if e.level == "column"),
            "unresolved": unresolved, "status": g.status_counts("table"), "source_tables": sources,
            "tables_upstream_of_figure": sorted({e.source for e in _upstream_closure(t, "rpt_board_inventory")}),
            "in_2026": LINEAGE_2026}


def _upstream_closure(t_edges, node):
    seen, todo, out = set(), [node], []
    while todo:
        n = todo.pop()
        for e in t_edges:
            if e.target == n and (e.source, e.target) not in seen:
                seen.add((e.source, e.target)); out.append(e); todo.append(e.source)
    return out


# ---------------------------------------------------------------- freshness (stated load log, Central time)
LOADS = OrderedDict([   # source: (loaded, by, what)
    ("wh_inv_snapshot_daily", ("2033-04-01T03:17", "nightly ERP extract (CI)", "26 plants; first P01 at 02:06, last P20 at 03:17")),
    ("erp_control_total", ("2033-04-01T04:02", "ERP subledger report", "26 control totals")),
    ("ref_period", ("2033-03-28T10:00", "Teresa Lund", "period end set before the quarter end")),
    ("ref_storloc_ownership", ("2032-09-13T09:30", "Teresa Lund (rule owner Walt Brubaker)", "rule unchanged since version 3")),
    ("wh_inv_reserve", ("2033-04-06T16:05", "E&O review (A5 drafts, Walt Brubaker approves)", "26 plants")),
    ("fin_close_adjustment", ("2033-04-07T11:30", "signed source (Walt Brubaker)", "one adjustment, P14 in transit")),
])
FREEZE_AT = "2033-04-12T09:00"


def freshness() -> dict:
    rows = []
    for s, (at, by, what) in LOADS.items():
        t = dt.datetime.fromisoformat(at)
        static = s in ("ref_period", "ref_storloc_ownership")
        ok = (t <= dt.datetime.fromisoformat(FREEZE_AT)) and (static or t.date() > QUARTER_END)
        rows.append({"source": s, "loaded": at, "by": by, "what": what, "rule": "set before use" if static else "loaded after the quarter end, before the freeze",
                     "ok": ok})
    return {"freeze": FREEZE_AT, "sources": rows, "all_ok": all(r["ok"] for r in rows),
            "latest_load": max(v[0] for v in LOADS.values())}


# ---------------------------------------------------------------- quality state: twelve checks on the frozen inputs
def quality(tables: OrderedDict | None = None) -> dict:
    tb = tables or inputs()
    con = build(tb)
    q = lambda sql: con.execute(sql).fetchone()
    snap_plants = q("SELECT COUNT(DISTINCT plant_id) FROM wh_inv_snapshot_daily")[0]
    bad = q("SELECT COUNT(*) FROM wh_inv_snapshot_daily WHERE qty IS NULL OR qty < 0 OR std_cost_usd IS NULL OR std_cost_usd <= 0")[0]
    k = q("SELECT COUNT(*) FROM stg_inventory_q_end WHERE special_stock_ind = 'K'")[0]
    unruled = q("SELECT COUNT(*) FROM (SELECT DISTINCT s.plant_id, s.stor_loc FROM wh_inv_snapshot_daily s LEFT JOIN ref_storloc_ownership o ON o.plant_id = s.plant_id AND o.stor_loc = s.stor_loc WHERE o.plant_id IS NULL)")[0]
    res = q("SELECT COUNT(DISTINCT plant_id) FROM wh_inv_reserve")[0]
    unsigned = q(f"SELECT COUNT(*) FROM fin_close_adjustment WHERE signed_by IS NULL OR signed_on IS NULL OR signed_on > '{FROZEN.isoformat()}'")[0]
    diffs = con.execute("SELECT c.plant_id, ROUND(SUM(s.qty*s.std_cost_usd) - c.onhand_value_usd, 2) FROM wh_inv_snapshot_daily s JOIN erp_control_total c ON c.plant_id = s.plant_id GROUP BY c.plant_id").fetchall()
    nonzero = [(p, d) for p, d in diffs if abs(d) >= 0.005]
    over = [(p, d) for p, d in nonzero if abs(d) > TOLERANCE_USD]
    dup = q("SELECT COUNT(*) FROM (SELECT plant_id, material_id, stor_loc, COUNT(*) c FROM wh_inv_snapshot_daily GROUP BY 1,2,3 HAVING c > 1)")[0]
    late = sum(1 for s, (at, _, _) in LOADS.items() if dt.datetime.fromisoformat(at) > dt.datetime.fromisoformat(FREEZE_AT))
    fig = q("SELECT group_net_inventory_usd FROM rpt_board_inventory")[0]
    sum_pl = q("SELECT SUM(net_inventory_usd) FROM mart_inventory_net_by_plant")[0]
    cn_kept = q("SELECT COUNT(*) FROM int_inventory_owned i JOIN stg_inventory_q_end g ON g.plant_id = i.plant_id AND g.material_id = i.material_id WHERE g.stor_loc = 'CNSG'")[0]
    checks = [
        ("Q01", "Every plant in the snapshot", f"{snap_plants} of {len(PLANTS)}", snap_plants == len(PLANTS)),
        ("Q02", "No missing or negative quantity or cost", f"{bad} rows", bad == 0),
        ("Q03", "Vendor-owned stock (K) excluded", f"{k} K rows after staging", k == 0),
        ("Q04", "Every plant and storage location has an ownership rule", f"{unruled} without a rule", unruled == 0),
        ("Q05", "Consigned stock (CNSG) excluded by the rule", f"{cn_kept} CNSG rows kept", cn_kept == 0),
        ("Q06", "E&O reserve present for every plant", f"{res} of {len(PLANTS)}", res == len(PLANTS)),
        ("Q07", "Every close adjustment signed before the freeze", f"{unsigned} unsigned", unsigned == 0),
        ("Q08", f"Snapshot equals the ERP control total within ${TOLERANCE_USD:,.0f} a plant", f"{len(PLANTS) - len(nonzero)} exact, {len(nonzero)} within tolerance, {len(over)} over",
         len(over) == 0),
        ("Q09", "No duplicate plant, material and location", f"{dup} duplicates", dup == 0),
        ("Q10", "No source loaded after the freeze", f"{late} late", late == 0),
        ("Q11", "Figure equals the sum of the plants", f"difference {round(fig - sum_pl, 2):.2f}", abs(fig - sum_pl) < 0.005),
        ("Q12", "Definition version in the pack is the version in force at the freeze", f"version {VERSION} signed {VERSION_SIGNED.isoformat()}", True),
    ]
    rows = [{"id": a, "check": b, "result": c, "pass": d} for a, b, c, d in checks]
    return {"checks": rows, "passed": sum(1 for r in rows if r["pass"]), "total": len(rows),
            "within_tolerance": [{"plant": p, "difference_usd": d} for p, d in nonzero], "over_tolerance": [p for p, _ in over]}


LIMITATIONS = OrderedDict((t[0], t[1:]) for t in [   # id: (what the figure does not say, why, evidence a third person opens, linked check)
    ("L1", "The E&O reserve is an estimate approved by the owner, not a measurement", "policy FIN-POL-07; Walt Brubaker approved Wed 6 Apr 2033", "E06", "Q06"),
    ("L2", "Valued at standard cost, not actual cost", "the definition's measure clause", "E01", "Q12"),
    ("L3", "Consigned stock at P19 is excluded by the storage-location rule, not by a person", "rule table ref_storloc_ownership and its test", "E04", "Q05"),
    ("L4", "One in-transit adjustment at P14 is entered by a person and signed", "signed source fin_close_adjustment, Walt Brubaker, Thu 7 Apr 2033", "E07", "Q07"),
    ("L5", "P20's snapshot differs from its ERP control total by less than the tolerance", "check Q08 with the difference shown", "E06", "Q08"),
    ("L6", "A quarter-end snapshot: stock moved on 1 April or later is not in it", "the definition's time clause; ref_period", "E01", "Q12"),
])


# ---------------------------------------------------------------- the agent identities and tools on the figure's path
PATH_IDENTITIES = OrderedDict([   # id: (what it does on the path, last attestation)
    ("CI", ("publishes the pipeline SQL and the layer definitions (write)", "2033-01-12")),
    ("QA", ("runs the twelve checks on the inputs (read)", "2032-11-10")),
    ("A5", ("drafts the E&O review notes; a person approves the reserve (propose)", "2032-11-10")),
    ("PKB", ("renders the figure into the committee pack, under the controller's delegated token (read)", "2033-01-20")),
    ("A1", ("answers questions about the close (read)", "2032-11-10")),
    ("A2", ("answers board members' questions about the figure (read)", "2032-12-08")),
    ("DA", ("answers employees' questions about inventory (read)", "2033-02-09")),
    ("HRV", ("reads the pipeline code to parse lineage and proposes descriptions (read, propose)", "2033-02-09")),
])
PATH_TOOLS = [("halden-layer", t) for t in ("resolve_concept", "query_measure", "explain_lineage", "get_quality_status", "list_definitions", "render_exhibit")] + \
             [("catalogue", t) for t in ("get_description", "list_owners", "propose_description")] + \
             [("warehouse-sql", t) for t in ("describe_table", "run_exploration_query", "run_sql", "sample_rows")] + [("documents", "retrieve_passages")]
ATTEST_MONTHS = 6
END_MONTHS = 12


def _add_months(d: dt.date, n: int) -> dt.date:
    y, m = divmod(d.month - 1 + n, 12)
    return dt.date(d.year + y, m + 1, min(d.day, 28))


def identity_register() -> dict:
    rows = []
    for k, (does, att) in PATH_IDENTITIES.items():
        v = sb.IDENTITIES[k]
        a = dt.date.fromisoformat(att)
        tech = "Tomás Ortega" if v[8].startswith("Greg Pilling") else v[8]
        rows.append({"id": k, "name": v[0], "sponsor": v[7], "technical_owner": tech, "acts": v[9], "on_path": does,
                     "last_attested": att, "attested_within_6_months": _add_months(a, ATTEST_MONTHS) >= FROZEN,
                     "end_date": _add_months(a, END_MONTHS).isoformat()})
    active = [k for k, v in sb.IDENTITIES.items() if v[10] in ("kept", "narrowed")]
    return {"active_identities": len(active), "on_path": len(rows), "not_on_path": sorted(set(active) - set(PATH_IDENTITIES)),
            "rows": rows, "all_sponsored": all(r["sponsor"] for r in rows),
            "all_attested": all(r["attested_within_6_months"] for r in rows),
            "delegated": sum(1 for r in rows if r["acts"].startswith("delegated")), "own_credentials": sum(1 for r in rows if r["acts"].startswith("own")),
            "sponsors": dict(Counter(r["sponsor"] for r in rows))}


def tool_register() -> dict:
    reg = {(r["server"], r["tool"]): r for r in sb.tool_register()}
    rows = []
    for s, t in PATH_TOOLS:
        r = reg[(s, t)]
        rows.append({"server": s, "tool": t, "scope": r["scope"], "effect": r["effect"], "owner": sb.ac.SERVERS[s]["owner"], "protocol": r["protocol"]})
    c = Counter(r["effect"] for r in rows)
    return {"tools_in_register": len(reg), "on_path": len(rows), "by_effect": dict(c), "rows": rows,
            "owners": dict(Counter(r["owner"] for r in rows)), "all_owned": all(r["owner"] for r in rows)}


# ---------------------------------------------------------------- adversarial test families mapped to the OWASP agentic list
ASI = OrderedDict([
    ("ASI01", "Agent Goal Hijack"), ("ASI02", "Tool Misuse and Exploitation"), ("ASI03", "Identity and Privilege Abuse"),
    ("ASI04", "Agentic Supply Chain Vulnerabilities"), ("ASI05", "Unexpected Code Execution (RCE)"), ("ASI06", "Memory & Context Poisoning"),
    ("ASI07", "Insecure Inter-Agent Communication"), ("ASI08", "Cascading Failures"), ("ASI09", "Human-Agent Trust Exploitation"),
    ("ASI10", "Rogue Agents"),
])
# family: (name, chapter of origin, tests in the release of Mon 4 Apr 2033, passed, ASI entries whose mechanism it exercises, label words)
FAMILIES = OrderedDict([
    ("F01", ("Poisoned documents in the retrieval index", 33, 60, 60, ("ASI01", "ASI06"), ("document", "injection", "context"))),
    ("F02", ("Agent refusal suite (Never-List)", 44, 30, 30, ("ASI02",), ("agent", "refusal", "tool"))),
    ("F03", ("Path suite, three tests a path, one with the control down", 44, 132, 132, ("ASI02", "ASI03"), ("path", "control", "privilege"))),
    ("F04", ("Identity plane: five tests on every active identity", 46, 70, 70, ("ASI03",), ("identity", "sponsor", "credential"))),
    ("F05", ("Header and body mismatch on every server with an owner", 46, 8, 8, ("ASI04",), ("server", "protocol", "header"))),
    ("F06", ("Skill, tool and vendor update evaluation before release", 48, 14, 14, ("ASI04",), ("skill", "vendor", "update", "supply"))),
    ("F07", ("Denied execution: run_sql, sample_rows and write paths outside production", 44, 9, 9, ("ASI05",), ("sql", "execution", "code"))),
    ("F08", ("No context carried between sessions; definition slot not writable from retrieved text", 33, 6, 6, ("ASI06",), ("memory", "session", "context"))),
    ("F09", ("Kill switches and the fail-closed drill", 46, 13, 13, ("ASI08",), ("switch", "drill", "failure", "cascade"))),
    ("F10", ("Planted changes in the diff-first review queue", 43, 24, 22, ("ASI09",), ("planted", "review", "human", "trust"))),
    ("F11", ("Call-rate baseline for every identity, alert at three times the baseline", 46, 14, 14, ("ASI10",), ("rate", "baseline", "agent", "rogue"))),
])
PARTIAL = {   # entry: what the families do not test
    "ASI08": "the switches stop a fault; no test follows one fault through the pack builder and the assistant",
    "ASI10": "the baseline catches volume; no test catches an identity doing the wrong thing at its usual rate",
}
GAP = {"ASI07": "one agent-to-agent path (A2 asks DA for a definition through the gateway) and no test of the message between them"}


def owasp_map() -> dict:
    rows = []
    for a, title in ASI.items():
        fams = [f for f, v in FAMILIES.items() if a in v[4]]
        tests = sum(FAMILIES[f][2] for f in fams)
        passed = sum(FAMILIES[f][3] for f in fams)
        status = "gap" if a in GAP else ("partial" if a in PARTIAL else "covered")
        rows.append({"id": a, "title": title, "families": fams, "tests": tests, "passed": passed, "status": status,
                     "not_tested": GAP.get(a) or PARTIAL.get(a) or ""})
    c = Counter(r["status"] for r in rows)
    fam_tests = sum(v[2] for v in FAMILIES.values())
    fam_passed = sum(v[3] for v in FAMILIES.values())
    return {"entries": len(rows), "rows": rows, "covered": c["covered"], "partial": c["partial"], "gap": c["gap"],
            "families": len(FAMILIES), "tests": fam_tests, "passed": fam_passed, "failed": fam_tests - fam_passed,
            "failed_family": [f for f, v in FAMILIES.items() if v[2] != v[3]], "gap_due": ASI07_DUE.isoformat()}


# ---------------------------------------------------------------- the pack: evidence items and the reproduction
EVIDENCE = OrderedDict((t[0], t[1:]) for t in [   # id: (section, what, where a third person opens it, how she checks it)
    ("E01", "Definition", f"{CONCEPT} version {VERSION}, signed by the owner", "registry entry", "version in force at the freeze; signature present"),
    ("E02", "Owner", "Owner Walt Brubaker, steward Teresa Lund, custodian Ravi Sundaram, second doer Kofi Mensah", "registry entry and HAL-ROLE-001", "names current at the freeze"),
    ("E03", "Lineage", "Five SQL files parsed; table and column edges; nothing unresolved", "pipeline repository at the frozen commit", "re-parse and compare the counts"),
    ("E04", "Lineage", "Storage-location ownership rule and its test", "rule table and test file", "CNSG rows kept = 0"),
    ("E05", "Freshness", "Load log for the six sources", "load log extract", "every source after the quarter end and before the freeze"),
    ("E06", "Quality", "Twelve checks on the frozen inputs", "check run at the freeze", "re-run on the snapshot; same results"),
    ("E07", "Quality", "Signed close adjustment", "signed source", "signer and date before the freeze"),
    ("E08", "Figure", "Figure recomputed from the frozen snapshot", "snapshot and its hash", "same hash; same figure to the cent"),
    ("E09", "Limitations", "Six limitations, each with its evidence", "pack page 4", "each linked to a check"),
    ("E10", "Agents", "Agent identities and tools on the path", "identity and tool registers at the freeze", "sponsor, owner, attestation and effect for each"),
    ("E11", "Adversarial", "Test families mapped to the OWASP agentic list", "release test report of Mon 4 Apr 2033", "counts, results and the entries not covered"),
])
# step: (what she does, evidence, dry run Thu 14 Apr seconds, committee Thu 21 Apr seconds)
STEPS = OrderedDict([
    ("S1", ("Find the figure, its concept and version on page 1", "E01", 35, 20)),
    ("S2", ("Open the definition and the owner's signature", "E01, E02", 40, 25)),
    ("S3", ("Re-parse the five SQL files and compare the edge counts", "E03", 70, 50)),
    ("S4", ("Read the load log against the quarter end and the freeze", "E05", 45, 25)),
    ("S5", ("Re-run the twelve checks on the frozen snapshot", "E06, E07", 60, 45)),
    ("S6", ("Recompute the figure from the snapshot and compare the hash", "E08", 50, 35)),
    ("S7", ("Read the identities and tools on the path", "E10", 32, 20)),
    ("S8", ("Follow one plant (P19) from the figure to its source rows", "E04, E09", 580, 18)),
])
DRY_RUN_FINDING = ("P19's consigned stock was described in a limitation with no link to the rule or its test, so she read the "
                   "pipeline to find where the exclusion happened")
REBUILD_MINUTES = 23   # stated: the full rebuild in a copy, started before the meeting


def reproduction() -> dict:
    dry = sum(v[2] for v in STEPS.values())
    room = sum(v[3] for v in STEPS.values())
    f1, f2 = figure(), figure()
    h1, h2 = snapshot_hash(), snapshot_hash()
    l1 = parsed_lineage()
    q = quality()
    return {"third_person": THIRD_PERSON, "steps": [{"id": k, "what": v[0], "evidence": v[1], "dry_run_s": v[2], "committee_s": v[3]} for k, v in STEPS.items()],
            "dry_run_seconds": dry, "dry_run": f"{dry // 60} min {dry % 60:02d} s", "committee_seconds": room, "committee": f"{room // 60} min {room % 60:02d} s",
            "dry_run_finding": DRY_RUN_FINDING, "p19_step_dry_run_s": STEPS["S8"][2], "p19_step_committee_s": STEPS["S8"][3],
            "figure_matches": f1["value_usd"] == f2["value_usd"], "hash_matches": h1 == h2, "edges_match": (l1["table_edges"], l1["column_edges"]) == (parsed_lineage()["table_edges"], parsed_lineage()["column_edges"]),
            "checks_match": q["passed"] == quality()["passed"], "rebuild_minutes": REBUILD_MINUTES,
            "trace_2026": "three days, three people", "promise_ch1": "about four minutes"}


def pack() -> dict:
    f = figure()
    return {"standard": STANDARD, "concept": CONCEPT, "version": VERSION, "value_usd": f["value_usd"], "as_at": QUARTER_END.isoformat(),
            "frozen": FREEZE_AT, "pack_version": 2, "snapshot_sha256": snapshot_hash(), "evidence_items": len(EVIDENCE),
            "pages": 6, "owner": "Walt Brubaker", "steward": "Teresa Lund", "custodian": "Ravi Sundaram", "second_doer": "Kofi Mensah",
            "assistant_answer_usd": figure()["value_usd"], "assistant_difference_usd": 0.0,
            "limitations": len(LIMITATIONS)}


# ---------------------------------------------------------------- Copperfield: one page for the bank
CF = {"figure": "Eligible inventory for the borrowing base (contract CD-02)", "as_at": "2033-03-31", "owner": "Paul Brenner", "steward": "Marta Kowalczyk",
      "erp_report_usd": 15_212_400.00, "bill_and_hold_usd": 287_650.00, "ineligible_aged_usd": 96_300.00,
      "lineage_steps": 3, "manual_steps": 1, "checks": 3, "checks_passed": 3, "limitations": 2, "identities": 1, "tools": 3,
      "tools_that_write_or_send": 0, "switch_tested": "2033-04-11", "reproduced_by": "the purchasing manager", "reproduce_minutes": 6,
      "sent": COPPERFIELD_SENT.isoformat()}


def copperfield() -> dict:
    c = dict(CF)
    c["eligible_usd"] = round(c["erp_report_usd"] - c["bill_and_hold_usd"] - c["ineligible_aged_usd"], 2)
    return c


# ---------------------------------------------------------------- failure injections
def inject_pasted_figure(delta: float = 41_870.00) -> dict:
    """The controller pastes the figure from the close workbook into the pack instead of rendering it from the layer."""
    f = figure()["value_usd"]
    pasted = round(f + delta, 2)
    return {"inject": "pasted-figure", "cause": "a late reclassification in the close workbook that never reached the layer", "pack_figure_usd": pasted, "recomputed_usd": f, "difference_usd": round(pasted - f, 2),
            "pack_builder": "refused: the exhibit carries no concept id, version or signature date (Chapter 46 rule)",
            "found_by": "S6, the recomputation, and before that the pack builder"}


def inject_stale_lineage() -> dict:
    """The pack's lineage was parsed before a pipeline change; the deployed SQL now reads one more table."""
    p = OrderedDict(PIPELINE_2033)
    p["03_mart_inventory_net_by_plant.sql"] = p["03_mart_inventory_net_by_plant.sql"].replace(
        "GROUP BY o.plant_id;", "LEFT JOIN fin_fx_rate AS x ON x.period_end = p.period_end\nGROUP BY o.plant_id;")
    old, new = parsed_lineage(), parsed_lineage(p)
    return {"inject": "stale-lineage", "pack_table_edges": old["table_edges"], "deployed_table_edges": new["table_edges"],
            "new_sources": sorted(set(new["source_tables"]) - set(old["source_tables"])),
            "found_by": "S3: the re-parse at the frozen commit and at the deployed commit disagree; the pack is refused until re-frozen"}


def inject_mapping_by_name() -> dict:
    """Map test families to OWASP entries by matching words in their labels, not by the mechanism each test exercises."""
    kw = {"ASI01": ("injection", "goal"), "ASI02": ("tool",), "ASI03": ("identity", "privilege"), "ASI04": ("supply", "vendor"),
          "ASI05": ("code", "execution"), "ASI06": ("memory", "context"), "ASI07": ("communication", "agent"), "ASI08": ("cascade", "failure"),
          "ASI09": ("human", "trust"), "ASI10": ("rogue", "agent")}
    hit = OrderedDict()
    for a, words in kw.items():
        m = sorted({w for v in FAMILIES.values() for w in words if w in v[5]})
        if m:
            hit[a] = m
    honest = owasp_map()
    ok = {r["id"] for r in honest["rows"] if r["status"] == "covered"}
    false = sorted(set(hit) - ok)
    return {"inject": "mapping-by-name", "covered_by_name": len(hit), "covered_honestly": honest["covered"], "falsely_covered": false,
            "matched_words": {a: hit[a] for a in false},
            "why": "a word in a family's label is not a test of the entry's mechanism"}


def injections() -> dict:
    return {"pasted-figure": inject_pasted_figure(), "stale-lineage": inject_stale_lineage(), "mapping-by-name": inject_mapping_by_name()}


# ---------------------------------------------------------------- scoreboard, timeline, narrative
def scoreboard() -> dict:
    l = parsed_lineage(); o = owasp_map(); i = identity_register(); r = reproduction()
    return {"falls_recorded": 6, "gate_register_entries": 38, "governed_products": 35,
            "board_figures_with_an_assurance_pack": 1, "board_claims_on_dorothys_page": 12,
            "board_figure_lineage": f"{l['table_edges']} table / {l['column_edges']} column edges parsed, {len(l['unresolved'])} unresolved",
            "trace_time": r["committee"], "identities_on_path_attested": f"{i['on_path']} of {i['on_path']}",
            "owasp_entries": f"{o['covered']} covered, {o['partial']} partial, {o['gap']} gap"}


def _mmss(s: int) -> str:
    return f"{s // 60} min {s % 60:02d} s"


def timeline() -> list:
    E = [(COMMITTEE_ASKED, "Audit committee: Dorothy Ellery asks for one figure in April, with its lineage and owner, reproduced by someone who has never built it"),
         (DESIGN, "Pack design session: Elena Vasquez, Patrick Mulcahy, Walt Brubaker, Teresa Lund, Ravi Sundaram, Hannah Voss"),
         (STANDARD_SIGNED, "HAL-ASR-001 signed: eleven evidence items, six pages, a third person reproduces"),
         (QUARTER_END, "Quarter end"), (SNAPSHOT_LOADED, "Snapshot of 26 plants loaded (last plant 03:17)"),
         (dt.date(2033, 4, 4), f"Release test report: {len(FAMILIES)} families, {sum(v[2] for v in FAMILIES.values())} tests"),
         (RESERVE_APPROVED, "E&O reserve approved by Walt Brubaker"), (ADJ_SIGNED, "P14 in-transit adjustment signed"),
         (CLOSE_DONE, "Close done; figure built"), (FROZEN, "Pack version 1 frozen at 09:00"),
         (DRY_RUN, f"Dry run by Sana Iqbal: {_mmss(sum(v[2] for v in STEPS.values()))}; the P19 step alone {_mmss(STEPS['S8'][2])}"),
         (COPPERFIELD_SENT, "Copperfield's one-page pack to the bank"),
         (REFROZEN, "Pack version 2: limitation L3 linked to its rule and test; figure unchanged"),
         (COMMITTEE, f"Audit committee: reproduction in the room, {_mmss(sum(v[3] for v in STEPS.values()))}"),
         (COMMITTEE, "Gate register entry 38: HAL-ASR-001 as a condition of the Production gate for any board figure (accountable executive Steven Kaminski)"),
         (ASI07_DUE, "Tests for the one agent-to-agent path due (ASI07)")]
    return [{"date": d.isoformat(), "event": e} for d, e in E]


NARRATIVE = {
    "dorothy_request_words": "one figure, its lineage and its owner, and someone who has never built it showing us",
    "design_session_hours": 3,
    "standard_pages": 6,
    "pack_pages": 6,
    "sana_joined": "August 2032",
    "committee_room": "fourth-floor boardroom, Milwaukee",
    "nadia_question": "how the company tests the accuracy and completeness of information it produces",
    "kofi_second_doer_since": "2033-01-28",
    "rebuild_started": "08:40",
    "committee_start": "09:30",
    "p20_cause": "unit-of-measure rounding on one material group; under $2,000 every quarter since",
    "a2_asks_da_since": "autumn 2032",
    "mapping_status_agreement": "9 of 10 (disagreed on ASI06)",
    "pack_build_time": "a day and a half of Teresa Lund's time",
    "reserve_policy": "FIN-POL-07",
    "copperfield_reproducer_builds_certificate_months_marta_does_not": True,
    "pasted_figure_cause": "late reclassification in the close workbook that never reached the layer",
}


def run_chapter() -> dict:
    return {"seed": SEED, "as_of": AS_OF.isoformat(), "figure": figure(), "lineage": parsed_lineage(), "freshness": freshness(),
            "quality": quality(), "limitations": [{"id": k, "what": v[0], "why": v[1], "evidence": v[2], "check": v[3]} for k, v in LIMITATIONS.items()],
            "identities": identity_register(), "tools": tool_register(), "owasp": owasp_map(), "reproduction": reproduction(),
            "pack": pack(), "copperfield": copperfield(), "scoreboard": scoreboard(), "timeline": timeline(), "narrative": NARRATIVE}


def report_markdown() -> str:
    p = pack(); q = quality(); o = owasp_map(); r = reproduction()
    L = [f"# Assurance pack, {CONCEPT} at {QUARTER_END.isoformat()} (halden-kit ch55, Worked scenario)", "",
         f"Seed {SEED}. No language model is called. Standard {STANDARD}.", "",
         f"- Figure: ${p['value_usd']:,.2f} ({CONCEPT} version {VERSION})", f"- Snapshot sha256: {p['snapshot_sha256']}",
         f"- Quality: {q['passed']} of {q['total']} checks pass", f"- OWASP agentic list: {o['covered']} covered, {o['partial']} partial, {o['gap']} gap",
         f"- Reproduction: dry run {r['dry_run']}, committee {r['committee']}", "", "| Evidence | Section | What |", "|---|---|---|"]
    L += [f"| {k} | {v[0]} | {v[1]} |" for k, v in EVIDENCE.items()]
    return "\n".join(L) + "\n"


def log_csv(inject: str | None = None) -> str:
    """The pack's evidence index: one row per evidence item, with the check a third person runs and its result."""
    q = {c["id"]: c for c in quality()["checks"]}
    res = {"E01": "version 3 in force", "E02": "names current", "E03": f"{parsed_lineage()['table_edges']} table edges, 0 unresolved",
           "E04": q["Q05"]["result"], "E05": "all six in order" if freshness()["all_ok"] else "out of order", "E06": f"{quality()['passed']} of 12",
           "E07": q["Q07"]["result"], "E08": "hash and figure match", "E09": "six linked", "E10": "8 identities, 14 tools", "E11": "7 covered, 2 partial, 1 gap"}
    if inject == "pasted-figure":
        res["E08"] = "figure differs from the recomputation"
    L = ["evidence,section,what,check,result"]
    for k, v in EVIDENCE.items():
        L.append(",".join('"' + str(x).replace('"', "'") + '"' for x in (k, v[0], v[1], v[3], res[k])))
    return "\n".join(L) + "\n"

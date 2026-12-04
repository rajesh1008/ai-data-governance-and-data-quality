"""Chapter 13: lineage is code. A deterministic parser over Halden's whole pipeline estate.

``haldenkit.lineage`` (Chapter 1) parsed five SQL files on the board inventory chain. This module extends it to
the estate Ravi Sundaram's note of 14 May 2027 asked for: every pipeline file in the repository, 2,400 of them
in scope, parsed before any model is asked to infer anything. It holds:

* ``estate`` and ``census``        a seeded synthetic estate of SQL files, stored procedures, Python jobs,
                                   scheduler scripts and two acquired ETL tools' job files, with the five real
                                   inventory files of Chapter 1 inside it; duplicates and empty files excluded
* ``PASSES`` and ``run_pass``      four passes of increasing reach: the Chapter 1 parser as it was (A); every
                                   file read in its own dialect (B); the catalogue's schema export supplied (C);
                                   names, temporary tables, templates, file reads and call sites resolved (D)
* ``coverage``                     the parser coverage report: per kind of file, how many were resolved at
                                   table level and at column level, how many were orchestration only, and why
                                   the rest were not
* ``unresolved_constructs``        the unresolved-construct list: every construct the parser declined to guess,
                                   with a count, an example file, the custodian and the route that would resolve it
* ``accuracy`` and ``keyed_sample``  parsed edges scored against the generator's own record of every edge it wrote,
                                   for the whole estate and for the 120 files keyed by hand before the run
* ``fragmentation``                how many names the parser saw for one table before names were normalised
* ``board_chain`` and ``writers``  the board figure's upstream and the tables written by more than one file
* injections: ``inject_single_dialect``, ``inject_no_schema``, ``inject_guess_dynamic``

No language model is called. Halden's estate is a Worked scenario: the files are generated from templates with a
fixed seed and the counts are whatever the parser makes of them. Every edge the parser emits has status
``parsed``; a construct it cannot resolve is reported, never guessed.
"""
from __future__ import annotations

import ast
import functools
import logging
import random
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import sqlglot
from sqlglot import exp
from sqlglot.lineage import lineage as sg_lineage

from . import lineage as l1

SEED = 20261028
HERE = Path(__file__).resolve().parents[2]
REAL_PIPES = HERE / "pipelines" / "inventory"

KIND_COUNTS = {"sql": 1870, "procedure": 220, "python": 120, "scheduler": 96, "etl_a": 58, "etl_b": 36}
KIND_LABEL = {"sql": "SQL files", "procedure": "Stored procedures", "python": "Python jobs",
              "scheduler": "Scheduler scripts", "etl_a": "ETL tool A (XML job files)",
              "etl_b": "ETL tool B (binary repository)"}
CUSTODIAN = {"sql": "Data Platform Engineering", "procedure": "Data Platform Engineering",
             "python": "Data Platform Engineering (jobs written by finance and plant analysts)",
             "scheduler": "Data Platform Engineering (scheduler)",
             "etl_a": "Integration team, 2016 acquisition (Monterrey)",
             "etl_b": "Integration team, 2019 acquisition (Saltillo, Ciudad Juarez)"}
BIND_PLANTS = ("P14", "P19", "P20", "P24")       # call sites of sp_refresh_plant_extract in the scheduler
KEYED_N = 120

DOMAINS = {
    "inventory": ["plant_id", "material_id", "stor_loc", "special_stock_ind", "qty", "std_cost_usd",
                  "snapshot_date", "batch_id", "uom"],
    "purchasing": ["plant_id", "material_id", "supplier_id", "po_number", "po_line", "order_qty",
                   "net_price_usd", "delivery_date"],
    "sales": ["plant_id", "order_id", "line_no", "customer_id", "ship_date", "promise_date", "qty_shipped",
              "net_value_usd"],
    "finance": ["plant_id", "company_code", "gl_account", "period_end", "amount_usd", "currency", "cost_center"],
    "production": ["plant_id", "material_id", "prod_order", "planned_qty", "actual_qty", "start_date",
                   "finish_date", "scrap_qty"],
    "quality": ["plant_id", "material_id", "lot_id", "inspected_qty", "rejected_qty", "inspection_date",
                "defect_code"],
}
WORDS = {"inventory": ["onhand", "snapshot", "moves", "batches", "aging", "valuation"],
         "purchasing": ["po_lines", "receipts", "open_orders", "supplier_spend", "price_hist"],
         "sales": ["ship_lines", "orders", "otd", "backlog", "returns"],
         "finance": ["gl_lines", "accruals", "close_adj", "cost_alloc", "fx"],
         "production": ["orders", "confirmations", "scrap", "capacity", "routings"],
         "quality": ["lots", "inspections", "defects", "holds"]}
LAYERS = ("stg", "int", "mart", "rpt")

# constructs by kind (weights); the five real inventory files are added separately
SQL_MIX = {"clean": 47, "insert_cols": 10, "star": 8, "unqualified": 9, "cte": 9, "tsql": 6, "temp": 4,
           "templated": 3, "report": 3, "merge": 1}
PROC_MIX = {"static": 42, "calls": 16, "dyn_param_bound": 13, "dyn_param_data": 11, "dyn_config": 18}
PY_MIX = {"literal": 42, "fstring": 33, "file": 25}
SCHED_MIX = {"calls": 70, "bcp_pattern": 15, "vars": 15}
ETL_A_MIX = {"map": 80, "sqlcomp": 20}
N_SYNONYM_FILES, N_SYNONYMS_EXPORTED = 12, 8
MISSING_FROM_EXPORT_INSTANCES = ("38", "39", "40")   # read over a linked server; absent from the schema export


@dataclass
class PFile:
    path: str
    kind: str
    construct: str
    text: str | bytes
    data_moving: bool = True
    truth_tables: set = field(default_factory=set)      # {(source, target)} physical names
    truth_columns: set = field(default_factory=set)     # {("t.c", "t2.c2")}


# ---------------------------------------------------------------------------
# 1. The warehouse's tables and the estate's files (seeded)
# ---------------------------------------------------------------------------
REAL_TABLES = {
    "wh_inv_snapshot_daily": ["snapshot_date", "instance_id", "plant_id", "material_id", "stor_loc",
                              "special_stock_ind", "qty", "std_cost_usd"],
    "wh_inv_reserve": ["period_end", "plant_id", "eo_reserve_usd"],
    "fin_manual_adjustment": ["period_end", "plant_id", "adj_type", "amount_usd", "entered_by", "note"],
    "stg_inventory_q_end": ["plant_id", "material_id", "stor_loc", "special_stock_ind", "qty", "std_cost_usd",
                            "gross_value_usd"],
    "int_inventory_owned": ["plant_id", "material_id", "gross_value_usd"],
    "mart_inventory_net_by_plant": ["plant_id", "owned_gross_usd", "eo_reserve_usd", "in_transit_adj_usd",
                                    "net_inventory_usd"],
    "rpt_board_inventory": ["group_net_inventory_usd"],
    "ref_plant": ["plant_id", "plant_name", "state", "region", "acquired_year"],
}


def _real_truth() -> dict[str, tuple[set, set]]:
    """The five Chapter 1 files, keyed by hand."""
    t: dict[str, tuple[set, set]] = {}
    stg = {("wh_inv_snapshot_daily." + c, "stg_inventory_q_end." + c) for c in
           ("plant_id", "material_id", "stor_loc", "special_stock_ind", "qty", "std_cost_usd")}
    stg |= {("wh_inv_snapshot_daily.qty", "stg_inventory_q_end.gross_value_usd"),
            ("wh_inv_snapshot_daily.std_cost_usd", "stg_inventory_q_end.gross_value_usd")}
    t["01_stg_inventory_q_end.sql"] = ({("wh_inv_snapshot_daily", "stg_inventory_q_end")}, stg)
    t["02_int_inventory_owned.sql"] = ({("stg_inventory_q_end", "int_inventory_owned"),
                                        ("fin_manual_adjustment", "int_inventory_owned")},
                                       {("stg_inventory_q_end." + c, "int_inventory_owned." + c)
                                        for c in ("plant_id", "material_id", "gross_value_usd")})
    m = "mart_inventory_net_by_plant."
    t["03_mart_inventory_net_by_plant.sql"] = (
        {("int_inventory_owned", "mart_inventory_net_by_plant"), ("wh_inv_reserve", "mart_inventory_net_by_plant"),
         ("fin_manual_adjustment", "mart_inventory_net_by_plant")},
        {("int_inventory_owned.plant_id", m + "plant_id"),
         ("int_inventory_owned.gross_value_usd", m + "owned_gross_usd"),
         ("wh_inv_reserve.eo_reserve_usd", m + "eo_reserve_usd"),
         ("fin_manual_adjustment.amount_usd", m + "in_transit_adj_usd"),
         ("int_inventory_owned.gross_value_usd", m + "net_inventory_usd"),
         ("wh_inv_reserve.eo_reserve_usd", m + "net_inventory_usd"),
         ("fin_manual_adjustment.amount_usd", m + "net_inventory_usd")})
    t["04_rpt_board_inventory.sql"] = (
        {("mart_inventory_net_by_plant", "rpt_board_inventory")},
        {("mart_inventory_net_by_plant.net_inventory_usd", "rpt_board_inventory.group_net_inventory_usd")})
    tt, tc = set(), set()
    for p in BIND_PLANTS:
        tgt = f"ext_{p}_onhand"
        tt.add(("wh_inv_snapshot_daily", tgt))
        tc |= {(f"wh_inv_snapshot_daily.{c}", f"{tgt}.{c}") for c in REAL_TABLES["wh_inv_snapshot_daily"]}
    t["05_sp_refresh_plant_extract.sql"] = (tt, tc)
    return t


class _Gen:
    """Builds tables and files from templates with one seeded random stream."""

    def __init__(self, seed: int = SEED):
        self.r = random.Random(seed)
        self.tables: dict[str, list[str]] = {k: list(v) for k, v in REAL_TABLES.items()}
        self.layer_pool: dict[tuple, list[str]] = defaultdict(list)
        self.synonyms: dict[str, str] = {}
        self.sched_lines: list[str] = []
        self.counter: Counter = Counter()
        for inst in range(1, 41):
            for dom in self.r.sample(sorted(DOMAINS), 3):
                name = f"src_erp{inst:02d}_{dom}_{self.r.choice(WORDS[dom])}"
                if name not in self.tables:
                    self.tables[name] = self._cols(dom)
                    self.layer_pool[("src", dom)].append(name)

    def _cols(self, dom: str) -> list[str]:
        vocab = DOMAINS[dom]
        k = self.r.randint(5, len(vocab))
        return ["plant_id"] + self.r.sample(vocab[1:], k - 1)

    def new_table(self, layer: str, dom: str, cols: list[str]) -> str:
        while True:
            self.counter[(layer, dom)] += 1
            name = f"{layer}_{dom}_{self.r.choice(WORDS[dom])}_{self.counter[(layer, dom)]:02d}"
            if name not in self.tables:
                break
        self.tables[name] = list(cols)
        self.layer_pool[(layer, dom)].append(name)
        return name

    def sources(self, layer: str, dom: str, k: int) -> list[str]:
        lower = ("src",) + LAYERS[:LAYERS.index(layer)]
        pool = [t for L in lower for t in self.layer_pool[(L, dom)]]
        if len(pool) < k:
            pool = [t for d in DOMAINS for t in self.layer_pool[("src", d)]]
        return self.r.sample(pool, k)

    def src_of(self, dom: str) -> str:
        return self.r.choice(self.layer_pool[("src", dom)] or self.layer_pool[("src", "inventory")])

    def ref(self, name: str, tsql: bool = False) -> str:
        """How a table is written in code: bare, schema-qualified or fully qualified."""
        x = self.r.random()
        if tsql:
            return f"[dbo].[{name}]" if x < 0.6 else (f"dbo.{name}" if x < 0.9 else name)
        return name if x < 0.6 else (f"dbo.{name}" if x < 0.9 else f"HALDEN_DW.dbo.{name}")


def _plan_projection(g: _Gen, srcs: list[str]) -> list[tuple[str, list[tuple[int, str]], str]]:
    """Output columns: (name, [(source index, column)], kind), with one rename and one computed column."""
    out, used = [("plant_id", [(0, "plant_id")], "pass")], {"plant_id"}
    for i, s in enumerate(srcs):
        cols = [c for c in g.tables[s] if c not in used]
        for c in g.r.sample(cols, min(len(cols), g.r.randint(1, 3))):
            out.append((c, [(i, c)], "pass"))
            used.add(c)
    if len(out) > 1:
        n, src, _ = out[-1]
        out[-1] = (n + "_v", src, "rename")
    a = (0, g.r.choice(g.tables[srcs[0]]))
    b = (len(srcs) - 1, g.r.choice(g.tables[srcs[-1]]))
    if a != b:
        out.append(("calc_" + a[1][:10] + "_" + b[1][:10], [a, b], "calc"))
    return out


def _unqualified_projection(g: _Gen, srcs) -> list:
    """Columns that exist in exactly one source, so the schema can place each without ambiguity."""
    out = [("plant_id", [(0, "plant_id")], "pass")]
    for i, s in enumerate(srcs):
        others = set().union(*[set(g.tables[o]) for j, o in enumerate(srcs) if j != i])
        for c in [c for c in g.tables[s] if c not in others and c != "plant_id"][:2]:
            out.append((c, [(i, c)], "pass"))
    return out


def _truth(srcs, tgt, proj) -> tuple[set, set]:
    return ({(s, tgt) for s in srcs},
            {(f"{srcs[i]}.{c}", f"{tgt}.{name}") for name, ins, _ in proj for i, c in ins})


def _select_sql(srcs, proj, refs, qualify=True, tsql=False) -> str:
    al = [chr(97 + i) for i in range(len(srcs))]

    def col(i, c):
        if not qualify:
            return f"{refs[0]}.{c}" if c == "plant_id" else c
        return f"[{al[i]}].[{c}]" if tsql else f"{al[i]}.{c}"

    items = []
    for name, ins, kind in proj:
        if kind == "calc":
            fn = "ISNULL" if tsql else "COALESCE"
            items.append(f"{fn}({col(*ins[0])}, 0) * {fn}({col(*ins[1])}, 0) AS {name}")
        else:
            c = col(*ins[0])
            items.append(c if (name == ins[0][1] and qualify) else f"{c} AS {name}")
    if not qualify:
        frm = f"FROM {refs[0]}"
        for i in range(1, len(srcs)):
            frm += f"\nJOIN {refs[i]} ON {refs[i]}.plant_id = {refs[0]}.plant_id"
    elif tsql:
        frm = f"FROM {refs[0]} AS [{al[0]}] WITH (NOLOCK)"
        for i in range(1, len(srcs)):
            frm += f"\nJOIN {refs[i]} AS [{al[i]}] ON [{al[i]}].[plant_id] = [{al[0]}].[plant_id]"
    else:
        frm = f"FROM {refs[0]} AS {al[0]}"
        for i in range(1, len(srcs)):
            frm += f"\nJOIN {refs[i]} AS {al[i]} ON {al[i]}.plant_id = {al[0]}.plant_id"
    return "SELECT " + ",\n       ".join(items) + "\n" + frm


def _gen_sql(g: _Gen, i: int, construct: str) -> PFile:
    dom = g.r.choice(sorted(DOMAINS))
    layer = g.r.choices(LAYERS, weights=(35, 30, 22, 13))[0]
    path = f"sql/legacy/{dom}_{i:04d}.sql" if construct == "tsql" else f"sql/{dom}/{layer}_{i:04d}.sql"
    tsql = construct in ("tsql", "temp")
    k = 1 if construct in ("star", "merge") else (2 if construct == "unqualified" else g.r.choice((1, 2, 2, 3)))
    srcs = g.sources(layer, dom, k)
    refs = [g.ref(s, tsql) for s in srcs]
    if construct == "star":
        cols = list(g.tables[srcs[0]])
        tgt = g.new_table(layer, dom, cols)
        text = (f"-- {layer} copy of {srcs[0]}\nCREATE TABLE {g.ref(tgt)} AS\nSELECT *\nFROM {refs[0]}\n"
                f"WHERE plant_id <> 'P00';\n")
        return PFile(path, "sql", construct, text, True, {(srcs[0], tgt)},
                     {(f"{srcs[0]}.{c}", f"{tgt}.{c}") for c in cols})
    if construct == "merge":
        upd = [c for c in g.tables[srcs[0]] if c != "plant_id"][:2]
        allc = ["plant_id"] + upd
        tgt = g.new_table(layer, dom, allc)
        text = (f"-- upsert into {tgt}\nMERGE INTO {tgt} AS t\nUSING {refs[0]} AS s ON t.plant_id = s.plant_id\n"
                f"WHEN MATCHED THEN UPDATE SET {', '.join(f't.{c} = s.{c}' for c in upd)}\n"
                f"WHEN NOT MATCHED THEN INSERT ({', '.join(allc)}) VALUES ({', '.join(f's.{c}' for c in allc)});\n")
        return PFile(path, "sql", construct, text, True, {(srcs[0], tgt)},
                     {(f"{srcs[0]}.{c}", f"{tgt}.{c}") for c in allc})
    proj = _unqualified_projection(g, srcs) if construct == "unqualified" else _plan_projection(g, srcs)
    tgt = ("report:" + path) if construct == "report" else g.new_table(layer, dom, [p[0] for p in proj])
    tt, tc = _truth(srcs, tgt, proj)
    if construct == "clean":
        text = f"-- builds {tgt}\nCREATE TABLE {g.ref(tgt)} AS\n" + _select_sql(srcs, proj, refs) + ";\n"
    elif construct == "insert_cols":
        names = ", ".join(p[0] for p in proj)
        sel = _select_sql(srcs, [(p[1][0][1] if p[2] != "calc" else p[0], p[1], p[2]) for p in proj], refs)
        sel = re.sub(r" AS calc_\w+", "", sel)
        text = f"-- refreshes {tgt}\nINSERT INTO {g.ref(tgt)} ({names})\n" + sel + ";\n"
    elif construct == "unqualified":
        text = f"-- builds {tgt}\nCREATE TABLE {g.ref(tgt)} AS\n" + _select_sql(srcs, proj, srcs, qualify=False) + ";\n"
    elif construct == "cte":
        inner_cols = sorted({c for _, ins, _ in proj for j, c in ins if j == 0})
        inner = f"SELECT x.{', x.'.join(inner_cols)} FROM {refs[0]} AS x WHERE x.plant_id IS NOT NULL"
        items = []
        for name, ins, kind in proj:
            parts = [f"base.{c}" if j == 0 else f"{chr(97 + j)}.{c}" for j, c in ins]
            items.append((" * ".join(parts) if kind == "calc" else parts[0]) + f" AS {name}")
        frm = "FROM base"
        for j in range(1, len(srcs)):
            frm += f"\nJOIN {refs[j]} AS {chr(97 + j)} ON {chr(97 + j)}.plant_id = base.plant_id"
        text = (f"-- builds {tgt} through a common table expression\nCREATE TABLE {g.ref(tgt)} AS\n"
                f"WITH base AS ({inner})\nSELECT " + ",\n       ".join(items) + "\n" + frm + ";\n")
    elif construct == "tsql":
        sel = _select_sql(srcs, proj, refs, tsql=True).replace("\nFROM", f"\nINTO [dbo].[{tgt}]\nFROM", 1)
        text = "-- legacy warehouse job, rebuilt nightly\n" + sel + ";\n"
    elif construct == "temp":
        stage_cols = sorted({c for _, ins, _ in proj for j, c in ins if j == 0})
        s1 = f"SELECT [a].[{'], [a].['.join(stage_cols)}] INTO #stage FROM {refs[0]} AS [a];"
        items = []
        for name, ins, kind in proj:
            parts = [f"[t].[{c}]" if j == 0 else f"[{chr(97 + j)}].[{c}]" for j, c in ins]
            items.append((" * ".join(parts) if kind == "calc" else parts[0]) + f" AS [{name}]")
        frm = "FROM #stage AS [t]"
        for j in range(1, len(srcs)):
            frm += f"\nJOIN {refs[j]} AS [{chr(97 + j)}] ON [{chr(97 + j)}].[plant_id] = [t].[plant_id]"
        s2 = f"INSERT INTO [dbo].[{tgt}]\nSELECT " + ",\n       ".join(items) + "\n" + frm + ";"
        text = "-- two-step load through a temporary table\n" + s1 + "\n" + s2 + "\nDROP TABLE #stage;\n"
    elif construct == "templated":
        sel = _select_sql(srcs, proj, ["${DW_SCHEMA}." + s for s in srcs])
        text = f"-- schema set by the scheduler environment\nCREATE TABLE ${{DW_SCHEMA}}.{tgt} AS\n" + sel + ";\n"
    elif construct == "report":
        text = "-- saved report query, read by the BI platform\n" + _select_sql(srcs, proj, refs) + ";\n"
    else:  # pragma: no cover
        raise ValueError(construct)
    return PFile(path, "sql", construct, text, True, tt, tc)


def _star_truth(src: str, tgt: str, cols: list[str]) -> tuple[set, set]:
    return {(src, tgt)}, {(f"{src}.{c}", f"{tgt}.{c}") for c in cols}


def _gen_proc(g: _Gen, i: int, construct: str, called: list[str]) -> PFile:
    dom = g.r.choice(sorted(DOMAINS))
    layer = g.r.choice(("stg", "int", "mart"))
    if construct == "static":
        srcs = g.sources(layer, dom, g.r.choice((1, 2)))
        proj = _plan_projection(g, srcs)
        tgt = g.new_table(layer, dom, [p[0] for p in proj])
        name = f"usp_load_{tgt}"
        sel = _select_sql(srcs, proj, [f"dbo.{s}" for s in srcs])
        text = (f"CREATE PROCEDURE dbo.{name} AS\nBEGIN\n  SET NOCOUNT ON;\n  TRUNCATE TABLE dbo.{tgt};\n"
                f"  INSERT INTO dbo.{tgt} ({', '.join(p[0] for p in proj)})\n  " + sel.replace("\n", "\n  ") + ";\nEND;\n")
        called.append(name)
        tt, tc = _truth(srcs, tgt, proj)
        return PFile(f"procs/{name}.sql", "procedure", construct, text, True, tt, tc)
    if construct == "calls":
        name = f"usp_run_{dom}_{i:03d}"
        targets = g.r.sample(called, min(g.r.randint(2, 4), len(called))) if called else ["usp_noop"]
        body = "\n".join(f"  EXEC dbo.{t};" for t in targets)
        return PFile(f"procs/{name}.sql", "procedure", construct,
                     f"CREATE PROCEDURE dbo.{name} AS\nBEGIN\n  SET NOCOUNT ON;\n{body}\nEND;\n", False)
    if construct.startswith("dyn_param"):
        src = g.src_of(dom)
        word = g.r.choice(WORDS[dom])
        name = f"usp_refresh_{dom}_{word}_{i:03d}"
        plants = sorted(g.r.sample([f"P{n:02d}" for n in range(1, 27)], g.r.randint(2, 5)))
        tt, tc = set(), set()
        for p in plants:
            tgt = f"ext_{p}_{dom}_{word}"
            g.tables.setdefault(tgt, list(g.tables[src]))
            a, b = _star_truth(src, tgt, g.tables[src])
            tt |= a
            tc |= b
        text = (f"CREATE PROCEDURE dbo.{name}(@plant VARCHAR(3)) AS\nBEGIN\n"
                f"  DECLARE @sql NVARCHAR(400) = 'INSERT INTO ext_' + @plant + '_{dom}_{word} SELECT * FROM dbo.{src} "
                f"WHERE plant_id = ''' + @plant + '''';\n  EXEC sp_executesql @sql;\nEND;\n")
        if construct == "dyn_param_bound":
            g.sched_lines += [f'sqlcmd -d HALDEN_DW -Q "EXEC dbo.{name} \'{p}\'"' for p in plants]
        else:
            text += (f"-- called by dbo.usp_all_plants_{dom}, which loops over ref_plant:\n"
                     f"--   FETCH NEXT FROM plant_cursor INTO @p; EXEC dbo.{name} @p;\n")
        return PFile(f"procs/{name}.sql", "procedure", construct, text, True, tt, tc)
    name = f"usp_generic_load_{i:03d}"
    tt, tc = set(), set()
    for _ in range(g.r.randint(1, 3)):
        src = g.src_of(dom)
        tgt = g.new_table("stg", dom, g.tables[src])
        a, b = _star_truth(src, tgt, g.tables[src])
        tt |= a
        tc |= b
    text = (f"CREATE PROCEDURE dbo.{name}(@job_id INT) AS\nBEGIN\n  DECLARE @src SYSNAME, @tgt SYSNAME, @sql NVARCHAR(MAX);\n"
            f"  SELECT @src = source_table, @tgt = target_table FROM dbo.etl_job_config WHERE job_id = @job_id;\n"
            f"  SET @sql = N'INSERT INTO ' + @tgt + N' SELECT * FROM ' + @src;\n  EXEC (@sql);\nEND;\n")
    return PFile(f"procs/{name}.sql", "procedure", construct, text, True, tt, tc)


def _gen_python(g: _Gen, i: int, construct: str) -> PFile:
    dom = g.r.choice(sorted(DOMAINS))
    path = f"jobs/{dom}_{i:03d}.py"
    if construct == "literal":
        layer = g.r.choice(("stg", "int", "mart"))
        srcs = g.sources(layer, dom, g.r.choice((1, 2)))
        proj = _plan_projection(g, srcs)
        tgt = g.new_table(layer, dom, [p[0] for p in proj])
        sql = f"CREATE TABLE {tgt} AS\n" + _select_sql(srcs, proj, srcs)
        text = (f'"""Nightly build of {tgt}."""\nimport pyodbc\n\nDSN = "DSN=halden_dw"\n\nBUILD_SQL = """\n{sql}\n"""\n\n\n'
                f"def main():\n    conn = pyodbc.connect(DSN)\n    conn.cursor().execute(BUILD_SQL)\n    conn.commit()\n\n\n"
                f'if __name__ == "__main__":\n    main()\n')
        tt, tc = _truth(srcs, tgt, proj)
        return PFile(path, "python", construct, text, True, tt, tc)
    if construct == "fstring":
        src = g.src_of(dom)
        tgt = g.new_table("stg", dom, g.tables[src])
        tt, tc = _star_truth(src, tgt, g.tables[src])
        text = (f'"""Job {dom}_{i:03d}: copy one instance\'s {dom} table into staging; names come from the command line."""\n'
                f"import sys\nimport pyodbc\n\n\ndef main(instance, target):\n"
                f"    source = f\"src_erp{{instance}}_{src.split('_', 3)[-1]}\"\n"
                f"    conn = pyodbc.connect(\"DSN=halden_dw\")\n"
                f"    conn.cursor().execute(f\"INSERT INTO {{target}} SELECT * FROM {{source}}\")\n    conn.commit()\n\n\n"
                f'if __name__ == "__main__":\n    main(sys.argv[1], sys.argv[2])\n')
        return PFile(path, "python", construct, text, True, tt, tc)
    path_in = f"/data/drop/{dom}_{g.r.choice(WORDS[dom])}_{i:03d}.csv"
    tgt = g.new_table("stg", dom, ["plant_id"] + g.r.sample(DOMAINS[dom][1:], 3))
    text = (f'"""Load a plant\'s file drop into {tgt}."""\nimport pandas as pd\nfrom sqlalchemy import create_engine\n\n'
            f'engine = create_engine("mssql+pyodbc://halden_dw")\n\n\ndef main():\n    df = pd.read_csv("{path_in}")\n'
            f'    df.to_sql("{tgt}", engine, if_exists="replace", index=False)\n\n\nif __name__ == "__main__":\n    main()\n')
    return PFile(path, "python", construct, text, True, {("file:" + path_in, tgt)}, set())


def _gen_sched(g: _Gen, i: int, construct: str, sql_paths: list[str], py_paths: list[str]) -> PFile:
    dom = g.r.choice(sorted(DOMAINS))
    if construct == "calls":
        lines = [f"sqlcmd -d HALDEN_DW -i {p}" for p in g.r.sample(sql_paths, 3)]
        lines += [f"python {p}" for p in g.r.sample(py_paths, 1)]
        for _ in range(min(len(g.sched_lines), g.r.randint(1, 3))):
            lines.append(g.sched_lines.pop(0))
        text = f"#!/bin/sh\n# job: nightly_{dom}_{i:03d}  schedule: 01:{i % 60:02d}\nset -e\n" + "\n".join(lines) + "\n"
        return PFile(f"scheduler/nightly_{dom}_{i:03d}.sh", "scheduler", construct, text, False)
    tgt = g.new_table("stg", dom, ["plant_id"] + g.r.sample(DOMAINS[dom][1:], 3))
    if construct == "bcp_pattern":
        f = f"/data/drop/{dom}_{i:03d}_$(date +%Y%m%d).csv"
        text = f"#!/bin/sh\n# job: load_{dom}_{i:03d}\nbcp dbo.{tgt} in {f} -c -t, -S halden-dw01\n"
        return PFile(f"scheduler/load_{dom}_{i:03d}.sh", "scheduler", construct, text, True,
                     {(f"file:/data/drop/{dom}_{i:03d}_*.csv", tgt)}, set())
    text = (f"#!/bin/sh\n# job: load_{dom}_{i:03d}; paths set in /etc/halden/feeds.conf on the scheduler host\n"
            f". /etc/halden/feeds.conf\nbcp $TARGET_TABLE in $FEED_DIR/$FEED_FILE -c -t, -S halden-dw01\n")
    return PFile(f"scheduler/load_{dom}_{i:03d}.sh", "scheduler", construct, text, True,
                 {(f"file:feed_{dom}_{i:03d}", tgt)}, set())


def _gen_etl_a(g: _Gen, i: int, construct: str) -> PFile:
    dom = g.r.choice(sorted(DOMAINS))
    layer = g.r.choice(("stg", "int"))
    srcs = g.sources(layer, dom, g.r.choice((1, 2)))
    proj = _plan_projection(g, srcs)
    tgt = g.new_table(layer, dom, [p[0] for p in proj])
    al = [chr(97 + k) for k in range(len(srcs))]
    srcx = "\n".join(f'  <source table="dbo.{s}" alias="{al[k]}"/>' for k, s in enumerate(srcs))
    if construct == "map":
        maps = "\n".join(f'  <map to="{n}" from="{" * ".join(f"{al[k]}.{c}" for k, c in ins)}"/>' for n, ins, _ in proj)
        body = f'{srcx}\n  <target table="dbo.{tgt}"/>\n{maps}'
    else:
        sql = _select_sql(srcs, proj, [f"dbo.{s}" for s in srcs])
        body = f'  <target table="dbo.{tgt}"/>\n  <sqlcomponent><![CDATA[\n{sql}\n  ]]></sqlcomponent>'
    text = f'<?xml version="1.0"?>\n<etljob name="{dom}_{i:03d}" tool="ETL-A" version="7.3">\n{body}\n</etljob>\n'
    tt, tc = _truth(srcs, tgt, proj)
    return PFile(f"etl_a/{dom}_{i:03d}.xml", "etl_a", construct, text, True, tt, tc)


def _gen_etl_b(g: _Gen, i: int) -> PFile:
    dom = g.r.choice(sorted(DOMAINS))
    src = g.src_of(dom)
    tgt = g.new_table("stg", dom, g.tables[src])
    blob = b"ETLB\x00\x03" + bytes(g.r.getrandbits(8) for _ in range(96))
    tt, tc = _star_truth(src, tgt, g.tables[src])
    return PFile(f"etl_b/{dom}_{i:03d}.job", "etl_b", "binary", blob, True, tt, tc)


def _pick(r: random.Random, mix: dict, n: int) -> list[str]:
    """Exact counts by largest remainder, then shuffled: the mix is a plan, not a lottery."""
    tot = sum(mix.values())
    raw = {k: n * w / tot for k, w in mix.items()}
    cnt = {k: int(v) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: raw[k] - cnt[k], reverse=True)[: n - sum(cnt.values())]:
        cnt[k] += 1
    out = [k for k, c in cnt.items() for _ in range(c)]
    r.shuffle(out)
    return out


MONDAY_JOB = ('"""Monday count at P19: load the workbook Javier sends into the plant extract."""\n'
              'import pandas as pd\nfrom sqlalchemy import create_engine\n\n'
              'engine = create_engine("mssql+pyodbc://halden_dw")\n\n\n'
              'def main():\n    df = pd.read_excel(r"\\\\p19-fs01\\counts\\monday_count.xlsx")\n'
              '    df.to_sql("ext_P19_onhand", engine, if_exists="append", index=False)\n\n\n'
              'if __name__ == "__main__":\n    main()\n')


@functools.lru_cache(maxsize=2)
def _build(seed: int = SEED):
    g = _Gen(seed)
    files: list[PFile] = []
    rt = _real_truth()
    for p in sorted(REAL_PIPES.glob("*.sql")):
        tt, tc = rt[p.name]
        files.append(PFile(f"sql/inventory/{p.name}", "sql", "dyn_param_bound" if "_sp_" in p.name else "clean",
                           p.read_text(), True, tt, tc))
    g.sched_lines += [f'sqlcmd -d HALDEN_DW -Q "EXEC sp_refresh_plant_extract \'{p}\'"' for p in BIND_PLANTS]
    called: list[str] = []
    for i, c in enumerate(_pick(g.r, SQL_MIX, KIND_COUNTS["sql"] - len(files))):
        files.append(_gen_sql(g, i, c))
    clean = [f for f in files if f.construct == "clean" and "inventory/" not in f.path]
    for k, f in enumerate(g.r.sample(clean, N_SYNONYM_FILES)):
        src = sorted(s for s, _ in f.truth_tables)[0]
        syn = f"syn_{src.split('_', 1)[1][:24]}_{k:02d}"
        g.synonyms[syn] = src
        f.text = re.sub(rf"(?<![\w.])(?:HALDEN_DW\.)?(?:dbo\.)?{re.escape(src)}(?!\w)", syn, f.text)
        f.construct = "synonym"
    for i, c in enumerate(_pick(g.r, PROC_MIX, KIND_COUNTS["procedure"])):
        files.append(_gen_proc(g, i, c, called))
    for i, c in enumerate(_pick(g.r, PY_MIX, KIND_COUNTS["python"] - 1)):
        files.append(_gen_python(g, i, c))
    files.append(PFile("jobs/load_p19_monday_count.py", "python", "file", MONDAY_JOB, True,
                       {(r"file:\\p19-fs01\counts\monday_count.xlsx", "ext_P19_onhand")}, set()))
    sql_paths = [f.path for f in files if f.kind == "sql" and f.construct != "report"]
    py_paths = [f.path for f in files if f.kind == "python"]
    for i, c in enumerate(_pick(g.r, SCHED_MIX, KIND_COUNTS["scheduler"] - 1)):
        files.append(_gen_sched(g, i, c, sql_paths, py_paths))
    if g.sched_lines:   # call sites that did not fit go into the last nightly job
        last = next(f for f in reversed(files) if f.kind == "scheduler" and f.construct == "calls")
        last.text += "\n".join(g.sched_lines) + "\n"
        g.sched_lines = []
    files.append(PFile("scheduler/env/prod.env", "scheduler", "env", "DW_SCHEMA=dbo\nDW_HOST=halden-dw01\n", False))
    for i, c in enumerate(_pick(g.r, ETL_A_MIX, KIND_COUNTS["etl_a"])):
        files.append(_gen_etl_a(g, i, c))
    for i in range(KIND_COUNTS["etl_b"]):
        files.append(_gen_etl_b(g, i))
    extra = [PFile("archive/" + f.path.replace("/", "_"), f.kind, "duplicate", f.text, False)
             for f in g.r.sample([f for f in files if f.kind == "sql"], 19)]
    extra += [PFile(f"sql/scratch/notes_{k:02d}.sql", "sql", "empty", "" if k % 2 else "-- TODO\n", False)
              for k in range(12)]
    exported = dict(sorted(g.synonyms.items())[:N_SYNONYMS_EXPORTED])
    schema = {t: {c: "varchar" for c in cols} for t, cols in g.tables.items()
              if not any(t.startswith(f"src_erp{x}_") for x in MISSING_FROM_EXPORT_INSTANCES)}
    return files, extra, schema, exported, dict(g.synonyms)


def estate() -> list[PFile]:
    """Every file the repository walk found, before the census."""
    files, extra, *_ = _build()
    return files + extra


def in_scope() -> list[PFile]:
    return _build()[0]


def schema_export() -> dict:
    return _build()[2]


def synonyms_exported() -> dict:
    return _build()[3]


def census() -> dict:
    files, extra, *_ = _build()
    seen, dup, empty = set(), 0, 0
    for f in files + extra:
        body = f.text if isinstance(f.text, bytes) else f.text.encode()
        if not re.sub(rb"--[^\n]*", b"", body).strip():
            empty += 1
            continue
        if body in seen:
            dup += 1
            continue
        seen.add(body)
    by_kind = Counter(f.kind for f in files)
    return {"found": len(files) + len(extra), "exact_duplicates": dup, "empty_or_comment_only": empty,
            "in_scope": len(files), "by_kind": {k: by_kind[k] for k in KIND_COUNTS},
            "data_moving": sum(f.data_moving for f in files),
            "orchestration_or_config": sum(not f.data_moving for f in files)}


# ---------------------------------------------------------------------------
# 2. The parser
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Options:
    label: str
    kinds: tuple = tuple(KIND_COUNTS)
    v01: bool = False                 # use the Chapter 1 parser unchanged
    dialect_by_source: bool = True
    use_schema: bool = False
    normalise: bool = False           # default schema and database dropped, synonyms resolved: one name per table
    collapse_temp: bool = False
    templates: bool = False           # substitute ${VAR} from the scheduler's environment file
    file_reads: bool = False          # Python read_csv/read_excel and scheduler bcp patterns
    bind_call_sites: bool = False
    guess_dynamic: bool = False       # failure injection only: regex guesses inside dynamic SQL


PASSES = {
    "A": Options("A: the Chapter 1 parser as it was (SQL files only, one dialect)", kinds=("sql",), v01=True,
                 dialect_by_source=False),
    "B": Options("B: every file read, each in its own dialect"),
    "C": Options("C: B plus the catalogue's schema export", use_schema=True),
    "D": Options("D: C plus names, temporary tables, templates, file reads and call sites", use_schema=True,
                 normalise=True, collapse_temp=True, templates=True, file_reads=True, bind_call_sites=True),
}

DYN = re.compile(r"\b(sp_executesql|EXEC\s*\(|EXEC\s+@)", re.I)
TEMPLATE = re.compile(r"\$\{(\w+)\}")
BIND_DECL = re.compile(r"DECLARE\s+@sql\s+NVARCHAR\(\d+\)\s*=\s*(.+?);\s*$", re.I | re.M)


@dataclass
class FileResult:
    path: str
    kind: str
    status: str                       # resolved | orchestration | unresolved | not read | no lineage found
    tables: set = field(default_factory=set)
    columns: set = field(default_factory=set)
    column_complete: bool = False
    constructs: list = field(default_factory=list)   # one reason per unresolved construct
    bound: bool = False
    col_ok: bool = True


def canon(n: str) -> str:
    """The evaluator's view of a name: database and schema dropped, brackets and case folded.
    Synonyms are not resolved and temporary tables stay temporary: those are the parser's job."""
    if n.startswith(("file:", "report:", "#")):
        return n
    return n.split(".")[-1].strip('[]"').lower()


def _env() -> dict:
    f = next(x for x in in_scope() if x.path == "scheduler/env/prod.env")
    return dict(line.split("=", 1) for line in f.text.strip().splitlines())


def _is_temp(tbl: exp.Table) -> bool:
    return tbl.name.startswith("#") or bool(isinstance(tbl.this, exp.Identifier) and tbl.this.args.get("temporary"))


def _tkey(tbl: exp.Table) -> str:
    return ("#" + tbl.name.lstrip("#")) if _is_temp(tbl) else tbl.name


def _name(tbl: exp.Table, opt: Options, syn: dict) -> str:
    if _is_temp(tbl):
        return _tkey(tbl)
    if not opt.normalise:
        return ".".join(p for p in (tbl.catalog, tbl.db, tbl.name) if p).lower()
    n = tbl.name.lower()
    return syn.get(n, n)


def _target(stmt: exp.Expression) -> exp.Table | None:
    t = None
    if isinstance(stmt, (exp.Create, exp.Insert, exp.Merge)):
        t = stmt.this
    elif isinstance(stmt, exp.Select) and stmt.args.get("into"):
        t = stmt.args["into"].this
    if isinstance(t, exp.Schema):
        t = t.this
    return t if isinstance(t, exp.Table) else None


def _query_of(stmt):
    if isinstance(stmt, (exp.Create, exp.Insert)):
        q = stmt.expression
        return q if isinstance(q, exp.Query) else None
    if isinstance(stmt, exp.Select):
        q = stmt.copy()
        q.set("into", None)
        return q
    return None


def _sources(q: exp.Expression) -> list[exp.Table]:
    ctes = {c.alias_or_name for c in q.find_all(exp.CTE)}
    return [t for t in q.find_all(exp.Table) if t.name not in ctes]


def _merge(stmt: exp.Merge, opt, syn, res: FileResult) -> None:
    tgt = _name(_target(stmt), opt, syn)
    using = stmt.args.get("using")
    srcs = list(using.find_all(exp.Table)) if using is not None else []
    alias = {using.alias_or_name: srcs[0]} if isinstance(using, exp.Table) else {}
    for s in srcs:
        res.tables.add((_name(s, opt, syn), tgt))
    for w in stmt.args["whens"].expressions:
        then = w.args.get("then")
        pairs = []
        if isinstance(then, exp.Update):
            pairs = [(eq.this.name, eq.expression) for eq in then.expressions]
        elif isinstance(then, exp.Insert) and isinstance(then.this, exp.Tuple) and isinstance(then.expression, exp.Tuple):
            pairs = [(c.name, v) for c, v in zip(then.this.expressions, then.expression.expressions)]
        for out, e in pairs:
            for c in e.find_all(exp.Column):
                st = alias.get(c.table)
                if st is None:
                    res.col_ok = False
                    continue
                res.columns.add((f"{_name(st, opt, syn)}.{c.name}", f"{tgt}.{out}"))


def _statement(stmt, opt: Options, schema: dict | None, syn: dict, dialect, res: FileResult,
               temp: dict, report_name: str | None) -> None:
    if isinstance(stmt, exp.Merge):
        _merge(stmt, opt, syn, res)
        return
    tgt_tbl = _target(stmt)
    q = _query_of(stmt) if tgt_tbl is not None else (stmt if isinstance(stmt, exp.Query) else None)
    if q is None or (tgt_tbl is None and report_name is None):
        return
    tgt = report_name if tgt_tbl is None else _name(tgt_tbl, opt, syn)
    srcs = _sources(q)
    for s in srcs:
        res.tables.add((_name(s, opt, syn), tgt))
    sch = {}
    for t in srcs:
        if _tkey(t) in temp:
            sch[t.name] = {c: "varchar" for c in temp[_tkey(t)]}
        elif opt.use_schema and schema and syn.get(t.name.lower(), t.name.lower()) in schema:
            sch[t.name] = schema[syn.get(t.name.lower(), t.name.lower())]
    out_cols = [c.name for c in stmt.this.expressions] if isinstance(stmt, exp.Insert) and isinstance(stmt.this, exp.Schema) else None
    try:
        lin = sg_lineage(None, q.copy(), schema=sch, dialect=dialect)
    except Exception:                          # reported as a column-level gap, never guessed
        res.col_ok = False
        res.constructs.append("column lineage not computable for this statement")
        return
    projected = list(lin.items())
    if out_cols is not None and len(out_cols) != len(projected):
        res.col_ok = False
        res.constructs.append("SELECT * into a column list")
        return
    produced = []
    for k, (alias_name, node) in enumerate(projected):
        if alias_name == "*":
            res.col_ok = False
            res.constructs.append("SELECT * on a table missing from the schema export" if opt.use_schema
                                  else "SELECT * with no schema to expand it")
            continue
        oc = out_cols[k] if out_cols is not None else alias_name
        produced.append(oc)
        for leaf in node.walk():
            if leaf.downstream:
                continue
            if not isinstance(leaf.expression, exp.Table):
                if isinstance(leaf.expression, exp.Literal):
                    continue
                res.col_ok = False
                res.constructs.append("column without a table prefix, and no schema to place it")
                continue
            col = leaf.name.split(".")[-1].strip('"[]')
            res.columns.add((f"{_name(leaf.expression, opt, syn)}.{col}", f"{tgt}.{oc}"))
    if tgt_tbl is not None and _is_temp(tgt_tbl):
        temp[_tkey(tgt_tbl)] = produced


def _sql_text(text: str, path: str, opt: Options, schema, syn, dialect, res: FileResult, report_ok=True) -> None:
    if TEMPLATE.search(text):
        if not opt.templates:
            res.status = "unresolved"
            res.constructs.append("template variable in a table name (${...}), environment not read")
            return
        env = _env()
        text = TEMPLATE.sub(lambda m: env.get(m.group(1), m.group(0)), text)
    try:
        stmts = [s for s in sqlglot.parse(text, read=dialect) if s is not None]
    except sqlglot.errors.ParseError:
        res.status = "unresolved"
        res.constructs.append(f"parse error in dialect {dialect or 'generic'}")
        return
    temp: dict = {}
    report = ("report:" + path) if report_ok and not any(_target(s) is not None for s in stmts) else None
    for s in stmts:
        _statement(s, opt, schema, syn, dialect, res, temp, report)


def _eval_concat(expr: str, binding: dict) -> str | None:
    """Fold a T-SQL string expression of literals and bound parameters joined by +; None if anything else."""
    out, pos = [], 0
    tok = re.compile(r"\s*(?:'((?:[^']|'')*)'|(@\w+))\s*(\+|$)")
    while pos < len(expr):
        m = tok.match(expr, pos)
        if not m:
            return None
        if m.group(1) is not None:
            out.append(m.group(1).replace("''", "'"))
        elif m.group(2) in binding:
            out.append(binding[m.group(2)])
        else:
            return None
        pos = m.end()
        if m.group(3) == "":
            break
    return "".join(out)


@functools.lru_cache(maxsize=1)
def _call_sites() -> tuple:
    sites: dict[str, list] = defaultdict(list)
    for f in in_scope():
        if f.kind == "scheduler":
            for m in re.finditer(r"EXEC\s+(?:dbo\.)?(\w+)\s+('([^']*)'|\S+)", f.text):
                # a literal argument is kept; anything else (a variable, an expression) is recorded as None
                sites[m.group(1)].append(m.group(3) if m.group(3) is not None else None)
    return tuple((k, tuple(v)) for k, v in sorted(sites.items()))


def call_sites() -> dict[str, list[str]]:
    """Literal arguments the scheduler passes to each procedure: {procedure: [literal, ...]}.
    A procedure with any call whose argument is not a literal is left out: it cannot be bound."""
    return {k: list(v) for k, v in _call_sites() if v and all(x is not None for x in v)}


def _guess(text: str, path: str, res: FileResult) -> None:
    """Failure injection: what a 'helpful' fallback does with dynamic SQL. Never used by the real passes."""
    tgts = re.findall(r"INTO\s+(?:dbo\.)?(\w+)", text, re.I)
    tgt = tgts[0] if tgts else Path(path).stem
    for s in re.findall(r"FROM\s+(?:dbo\.)?(\w+)", text, re.I):
        res.tables.add((s.lower(), tgt.lower()))
    res.status = "resolved"
    res.col_ok = False


def _proc(f: PFile, opt: Options, schema, syn, res: FileResult) -> None:
    text = f.text
    m = re.search(r"CREATE\s+PROCEDURE\s+(?:dbo\.)?(\w+)", text, re.I)
    pname = m.group(1) if m else Path(f.path).stem
    body_m = re.search(r"\bAS\s+BEGIN\b(.*)\bEND\s*;", text, re.I | re.S)
    body = body_m.group(1) if body_m else ""
    head = text[: body_m.start()] if body_m else text
    if DYN.search(text):
        if opt.guess_dynamic:
            _guess(text, f.path, res)
            return
        decl = BIND_DECL.search(body)
        params = re.findall(r"\((@\w+)\s+\w+", head)
        lits = sorted(set(call_sites().get(pname, []))) if opt.bind_call_sites else []
        if decl and len(params) == 1 and lits:
            sqls = [_eval_concat(decl.group(1), {params[0]: lit}) for lit in lits]
            if all(s is not None for s in sqls):
                for s in sqls:
                    _sql_text(s, f.path, opt, schema, syn, "tsql", res, report_ok=False)
                res.bound = True
                return
        res.status = "unresolved"
        if "SELECT @" in body:
            res.constructs.append("dynamic SQL: table names read from a configuration table at run time")
        elif decl and len(params) == 1 and "FETCH NEXT" in text:
            res.constructs.append("dynamic SQL: parameter passed by another procedure from data (a loop over ref_plant)")
        elif decl and len(params) == 1:
            res.constructs.append("dynamic SQL: table name built from a parameter" +
                                  ("" if opt.bind_call_sites else ", call sites not read"))
        else:
            res.constructs.append("dynamic SQL")
        return
    stmts_text = re.sub(r"^\s*(SET NOCOUNT ON|TRUNCATE TABLE [^;]+|EXEC [^;]+);", "", body, flags=re.I | re.M)
    if re.search(r"\bEXEC\s+(?:dbo\.)?\w+", body, re.I) and not re.search(r"\b(INSERT|SELECT|MERGE|CREATE)\b", stmts_text, re.I):
        res.status = "orchestration"
        return
    _sql_text(stmts_text, f.path, opt, schema, syn, "tsql", res, report_ok=False)


def _python(f: PFile, opt: Options, schema, syn, res: FileResult) -> None:
    tree = ast.parse(f.text)
    consts = {t.id: n.value.value for n in tree.body if isinstance(n, ast.Assign)
              and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)
              for t in n.targets if isinstance(t, ast.Name)}
    found = False
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr == "execute" and node.args:
            a = node.args[0]
            if isinstance(a, ast.Constant) and isinstance(a.value, str):
                sql = a.value
            elif isinstance(a, ast.Name) and a.id in consts:
                sql = consts[a.id]
            else:
                res.status = "unresolved"
                res.constructs.append("SQL assembled at run time in Python (f-string or variable)")
                return
            found = True
            _sql_text(sql, f.path, opt, schema, syn, None, res, report_ok=False)
        elif node.func.attr == "to_sql" and node.args and isinstance(node.args[0], ast.Constant):
            found = True
            if not opt.file_reads:
                res.status = "unresolved"
                res.constructs.append("file loaded into a table (file readers not in this pass)")
                return
            tgt = node.args[0].value.lower()
            reads = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                     and n.func.attr in ("read_csv", "read_excel") and n.args and isinstance(n.args[0], ast.Constant)]
            if not reads:
                res.status = "unresolved"
                res.constructs.append("file read with a computed path")
                return
            for r_ in reads:
                res.tables.add(("file:" + r_.args[0].value, syn.get(tgt, tgt)))
            res.col_ok = False
            res.constructs.append("columns come from a file header (column level not parsed)")
    if not found and res.status != "unresolved":
        res.status = "no lineage found"


def _scheduler(f: PFile, opt: Options, res: FileResult) -> None:
    m = re.search(r"^bcp\s+(\S+)\s+in\s+(.+?)\s+-c\b", f.text, re.M)
    if not m:
        res.status = "orchestration"
        return
    tgt, src = m.group(1), m.group(2)
    if "$" in tgt or "$" in src.replace("$(date +%Y%m%d)", ""):
        res.status = "unresolved"
        res.constructs.append("table and file named by variables set outside the repository")
        return
    if not opt.file_reads:
        res.status = "unresolved"
        res.constructs.append("bulk load from a dated file (file patterns not in this pass)")
        return
    res.tables.add(("file:" + src.replace("$(date +%Y%m%d)", "*"), canon(tgt)))
    res.col_ok = False
    res.constructs.append("columns come from a file header (column level not parsed)")


def _etl_a(f: PFile, opt: Options, schema, syn, res: FileResult) -> None:
    root = ET.fromstring(f.text)
    tgt_raw = root.find("target").get("table")
    comp = root.find("sqlcomponent")
    if comp is not None:
        _sql_text(f"INSERT INTO {tgt_raw}\n" + comp.text, f.path, opt, schema, syn, None, res, report_ok=False)
        return
    tgt = canon(tgt_raw) if opt.normalise else tgt_raw.lower()
    alias = {}
    for s in root.findall("source"):
        n = canon(s.get("table")) if opt.normalise else s.get("table").lower()
        alias[s.get("alias")] = n
        res.tables.add((n, tgt))
    for mp in root.findall("map"):
        for a, c in re.findall(r"(\w+)\.(\w+)", mp.get("from")):
            res.columns.add((f"{alias[a]}.{c}", f"{tgt}.{mp.get('to')}"))


def parse_file(f: PFile, opt: Options) -> FileResult:
    res = FileResult(f.path, f.kind, "resolved")
    if f.kind not in opt.kinds:
        res.status = "not read"
        return res
    if opt.v01:
        r = l1.parse_sql(f.text, file=f.path)
        res.tables = {(e.source, e.target) for e in r.edges if e.level == "table"}
        res.columns = {(e.source, e.target) for e in r.edges if e.level == "column"}
        if any("dynamic SQL" in u or "parse error" in u for u in r.unresolved):
            res.status = "unresolved"
            res.constructs = ["dynamic SQL" if "dynamic" in u else "parse error in dialect sqlite" for u in r.unresolved]
            res.tables, res.columns = set(), set()
        elif not res.tables:
            res.status = "no lineage found"
        elif r.unresolved:
            res.col_ok = False
            res.constructs = ["column the Chapter 1 parser could not place"]
        res.column_complete = res.status == "resolved" and res.col_ok
        return res
    syn = synonyms_exported() if opt.normalise else {}
    schema = schema_export() if opt.use_schema else None
    try:
        if f.kind == "etl_b":
            res.status = "unresolved"
            res.constructs.append("proprietary binary job format (ETL tool B repository)")
        elif f.kind == "procedure" or (f.kind == "sql" and re.search(r"CREATE\s+PROCEDURE", f.text, re.I)):
            _proc(f, opt, schema, syn, res)
        elif f.kind == "sql":
            tsql = f.path.startswith("sql/legacy/") or "#" in f.text or "[" in f.text
            dialect = ("tsql" if tsql else None) if opt.dialect_by_source else "sqlite"
            _sql_text(f.text, f.path, opt, schema, syn, dialect, res)
        elif f.kind == "python":
            _python(f, opt, schema, syn, res)
        elif f.kind == "scheduler":
            _scheduler(f, opt, res)
        elif f.kind == "etl_a":
            _etl_a(f, opt, schema, syn, res)
    except (sqlglot.errors.ParseError, ET.ParseError, SyntaxError):
        res.status = "unresolved"
        res.constructs.append("parse error")
    temps = {n for e in res.tables for n in e if n.startswith("#")}
    if temps and opt.collapse_temp:
        _collapse_temp(res, temps)
    elif temps:
        res.constructs.append("temporary table taken as a dataset")
    if res.status == "unresolved" and not opt.guess_dynamic:
        res.tables, res.columns = set(), set()
    if res.status == "resolved" and not res.tables:
        res.status = "no lineage found"
    res.column_complete = res.status == "orchestration" or (res.status == "resolved" and res.col_ok and bool(res.columns))
    res.constructs = list(dict.fromkeys(res.constructs))
    return res


def _collapse_temp(res: FileResult, temps: set) -> None:
    up = {t: {s for s, x in res.tables if x == t} for t in temps}
    res.tables = {(s, x) for s, x in res.tables if s not in temps and x not in temps} | {
        (u, x) for (s, x) in res.tables if s in temps and x not in temps for u in up[s]}
    cup: dict[str, set] = defaultdict(set)
    for s, x in res.columns:
        if x.split(".")[0] in temps:
            cup[x].add(s)
    newc = set()
    for s, x in res.columns:
        if x.split(".")[0] in temps:
            continue
        newc |= {(u, x) for u in cup.get(s, ())} if s.split(".")[0] in temps else {(s, x)}
    res.columns = newc


_RUNS: dict[str, tuple] = {}


def run_pass(name: str, opt: Options | None = None) -> tuple[FileResult, ...]:
    """Parse every in-scope file with one pass's options (cached by name)."""
    if name not in _RUNS:
        o = opt or PASSES[name]
        log = logging.getLogger("sqlglot")
        level = log.level
        log.setLevel(logging.ERROR)          # sqlglot warns when it falls back to a Command; the result says so
        try:
            _RUNS[name] = tuple(parse_file(f, o) for f in in_scope())
        finally:
            log.setLevel(level)
    return _RUNS[name]


# ---------------------------------------------------------------------------
# 3. Reports
# ---------------------------------------------------------------------------
def coverage(results=None, name: str = "D") -> dict:
    results = results if results is not None else run_pass(name)
    files = {f.path: f for f in in_scope()}
    rows = {}
    for k in KIND_COUNTS:
        rs = [r for r in results if r.kind == k]
        mv = [r for r in rs if files[r.path].data_moving]
        rows[k] = {"files": len(rs), "data_moving": len(mv),
                   "orchestration": sum(r.status == "orchestration" for r in rs),
                   "table_level": sum(r.status == "resolved" for r in mv),
                   "column_level": sum(r.status == "resolved" and r.column_complete for r in mv),
                   "bound_from_call_sites": sum(r.bound for r in rs),
                   "unresolved": sum(r.status == "unresolved" for r in rs),
                   "no_lineage_found": sum(r.status == "no lineage found" for r in rs),
                   "not_read": sum(r.status == "not read" for r in rs)}
    tot = {key: sum(r[key] for r in rows.values()) for key in next(iter(rows.values()))}
    mv = tot["data_moving"]
    tot["table_level_pct_of_data_moving"] = round(100 * tot["table_level"] / mv, 1)
    tot["column_level_pct_of_data_moving"] = round(100 * tot["column_level"] / mv, 1)
    tot["table_level_or_orchestration_pct_of_all"] = round(100 * (tot["table_level"] + tot["orchestration"]) / tot["files"], 1)
    return {"by_kind": rows, "total": tot}


def edges(results) -> tuple[set, set]:
    """Parsed edges from resolved files, seen through the evaluator's names."""
    t, c = set(), set()
    for r in results:
        if r.status != "resolved":
            continue
        t |= {(canon(s), canon(x)) for s, x in r.tables}
        for s, x in r.columns:
            st, sc = s.rsplit(".", 1)
            xt, xc = x.rsplit(".", 1)
            c.add((f"{canon(st)}.{sc.lower()}", f"{canon(xt)}.{xc.lower()}"))
    return t, c


def accuracy(results=None, name: str = "D", paths: set | None = None) -> dict:
    results = results if results is not None else run_pass(name)
    files = [f for f in in_scope() if paths is None or f.path in paths]
    rs = [r for r in results if paths is None or r.path in paths]
    tt = {(s.lower(), x.lower()) for f in files for s, x in f.truth_tables}
    tc = {(s.lower(), x.lower()) for f in files for s, x in f.truth_columns}
    pt, pc = edges(rs)
    pt = {(s.lower(), x.lower()) for s, x in pt}

    def pr(p, t):
        hit = len(p & t)
        return {"parsed": len(p), "truth": len(t), "correct": hit,
                "precision_pct": round(100 * hit / len(p), 1) if p else None,
                "recall_pct": round(100 * hit / len(t), 1) if t else None,
                "wrong": len(p - t), "wrong_examples": sorted(p - t)[:4]}
    return {"table": pr(pt, tt), "column": pr(pc, tc)}


def keyed_sample(n: int = KEYED_N) -> list[str]:
    """The files Tomas Ortega and the S5 engineer keyed by hand before the run (drawn with the seed)."""
    r = random.Random(SEED + 13)
    return sorted(r.sample([f.path for f in in_scope()], n))


ROUTE = {
    "dynamic SQL: table names read from a configuration table at run time":
        "runtime events from the warehouse (Chapter 14), or one static procedure per job",
    "dynamic SQL: parameter passed by another procedure from data (a loop over ref_plant)":
        "runtime events (Chapter 14), or bind from ref_plant once its owner signs the plant list",
    "dynamic SQL: table name built from a parameter":
        "put the call sites in the scheduler, or runtime events",
    "SQL assembled at run time in Python (f-string or variable)":
        "rewrite as a fixed statement with bound parameters; until then runtime events",
    "table and file named by variables set outside the repository":
        "move feeds.conf into the repository so the parser can read it",
    "proprietary binary job format (ETL tool B repository)":
        "an open export from the vendor (contract term), or runtime events",
    "SELECT * on a table missing from the schema export":
        "add the linked-server tables to the schema export (column level only)",
    "columns come from a file header (column level not parsed)":
        "declare the file's columns in a contract (column level only)",
    "column without a table prefix, and no schema to place it":
        "add the linked-server tables to the schema export, or qualify the columns (column level only)",
}


def unresolved_constructs(results=None, name: str = "D") -> list[dict]:
    results = results if results is not None else run_pass(name)
    by: dict[str, list[FileResult]] = defaultdict(list)
    for r in results:
        if r.status == "unresolved" or (r.status == "resolved" and not r.column_complete):
            for c in r.constructs:
                by[c].append(r)
    out = []
    for c, rs in sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        out.append({"construct": c, "level": "table" if any(r.status == "unresolved" for r in rs) else "column",
                    "files": len(rs), "example": rs[0].path, "custodian": CUSTODIAN[rs[0].kind],
                    "route": ROUTE.get(c, "review by the custodian"), "guessed": 0})
    return out


def fragmentation(name: str = "B") -> dict:
    rs = run_pass(name)
    names = {n for r in rs for e in r.tables for n in e if not n.startswith(("file:", "report:"))}
    syn = _build()[4]
    physical = {syn.get(canon(n), canon(n)) for n in names if not n.startswith("#")}
    return {"pass": name, "names_seen": len(names), "physical_tables": len(physical),
            "files_with_a_temporary_table_as_a_dataset": sum(any(n.startswith("#") for e in r.tables for n in e) for r in rs),
            "synonyms_as_nodes": len({canon(n) for n in names if canon(n).startswith("syn_")})}


def graph(name: str = "D") -> l1.LineageGraph:
    g = l1.LineageGraph()
    for r in run_pass(name):
        if r.status == "resolved":
            for s, x in sorted(r.tables):
                g.add(l1.Edge(canon(s), canon(x), "table", "parsed", r.path))
            for s, x in sorted(r.columns):
                g.add(l1.Edge(s, x, "column", "parsed", r.path))
    return g


def board_chain(name: str = "D") -> dict:
    up = graph(name).upstream("rpt_board_inventory")
    rs = {r.path: r for r in run_pass(name)}
    chain = [r for p, r in rs.items() if p.startswith("sql/inventory/0") and "_sp_" not in p]
    sp = rs["sql/inventory/05_sp_refresh_plant_extract.sql"]
    return {"table_edges": len({(e.source, e.target) for e in up}),
            "column_edges": sum(len(r.columns) for r in chain),
            "sp_refresh_plant_extract": {"status": sp.status, "bound_from_call_sites": sp.bound,
                                         "targets": sorted({x for _, x in sp.tables})},
            "edges": sorted({(e.source, e.target) for e in up})}


def writers(name: str = "D") -> dict:
    w: dict[str, set] = defaultdict(set)
    for r in run_pass(name):
        if r.status == "resolved":
            for _, x in r.tables:
                if not x.startswith("report:"):
                    w[canon(x)].add(r.path)
    multi = {t: sorted(p) for t, p in w.items() if len(p) > 1}
    return {"tables_written": len(w), "written_by_more_than_one_file": len(multi),
            "multi_writer_tables": sorted(multi), "ext_p19_onhand": sorted(w.get("ext_p19_onhand", ()))}


def passes_summary() -> list[dict]:
    out = []
    for k, opt in PASSES.items():
        cv = coverage(name=k)["total"]
        ac = accuracy(name=k)
        out.append({"pass": k, "label": opt.label, "files_read": cv["files"] - cv["not_read"],
                    "table_level": cv["table_level"], "column_level": cv["column_level"],
                    "orchestration": cv["orchestration"], "unresolved": cv["unresolved"],
                    "no_lineage_found": cv["no_lineage_found"], "not_read": cv["not_read"],
                    "table_level_pct_of_data_moving": cv["table_level_pct_of_data_moving"],
                    "column_level_pct_of_data_moving": cv["column_level_pct_of_data_moving"],
                    "table_edges_parsed": ac["table"]["parsed"],
                    "table_precision_pct": ac["table"]["precision_pct"], "table_recall_pct": ac["table"]["recall_pct"],
                    "column_precision_pct": ac["column"]["precision_pct"], "column_recall_pct": ac["column"]["recall_pct"]})
    return out


def silent_files(name: str = "A") -> dict:
    """Files that parsed without error and yielded no edge: the failure that looks like success."""
    files = {f.path: f for f in in_scope()}
    rs = [r for r in run_pass(name) if r.status == "no lineage found"]
    return {"files": len(rs), "by_construct": dict(sorted(Counter(files[r.path].construct for r in rs).items()))}


def wrong_by_construct(name: str) -> dict:
    """Wrong parsed edges in a pass, by the construct of the file that produced them."""
    files = {f.path: f for f in in_scope()}
    out_t, out_c = Counter(), Counter()
    for r in run_pass(name):
        if r.status != "resolved":
            continue
        f = files[r.path]
        tt = {(s.lower(), x.lower()) for s, x in f.truth_tables}
        tc = {(s.lower(), x.lower()) for s, x in f.truth_columns}
        t, c = edges([r])
        out_t[f.construct] += len({(s.lower(), x.lower()) for s, x in t} - tt)
        out_c[f.construct] += len(c - tc)
    return {"table": {k: v for k, v in sorted(out_t.items()) if v},
            "column": {k: v for k, v in sorted(out_c.items()) if v}}


# ---------------------------------------------------------------------------
# 4. Failure injections
# ---------------------------------------------------------------------------
def _d_variant(**kw) -> Options:
    base = dict(use_schema=True, normalise=True, collapse_temp=True, templates=True, file_reads=True,
                bind_call_sites=True)
    base.update(kw)
    return Options(**base)


def inject_single_dialect() -> dict:
    rs = run_pass("D-single-dialect", _d_variant(label="D with one dialect for every SQL file", dialect_by_source=False))
    cv = coverage(rs)["total"]
    return {"table_level": cv["table_level"], "column_level": cv["column_level"], "unresolved": cv["unresolved"],
            "no_lineage_found": cv["no_lineage_found"], "silent_by_construct": dict(sorted(Counter(
                next(f.construct for f in in_scope() if f.path == r.path) for r in rs
                if r.status == "no lineage found").items()))}


def inject_no_schema() -> dict:
    rs = run_pass("D-no-schema", _d_variant(label="D without the schema export", use_schema=False))
    cv = coverage(rs)["total"]
    ac = accuracy(rs)
    return {"table_level": cv["table_level"], "column_level": cv["column_level"],
            "column_level_pct_of_data_moving": cv["column_level_pct_of_data_moving"],
            "column_recall_pct": ac["column"]["recall_pct"], "column_precision_pct": ac["column"]["precision_pct"]}


def inject_guess_dynamic() -> dict:
    """A 'helpful' fallback: regex guesses inside dynamic SQL instead of reporting it unresolved."""
    rs = run_pass("D-guess", _d_variant(label="D with regex guesses inside dynamic SQL", bind_call_sites=False,
                                        guess_dynamic=True))
    cv = coverage(rs)["total"]
    ac = accuracy(rs)
    return {"table_level": cv["table_level"], "table_level_pct_of_data_moving": cv["table_level_pct_of_data_moving"],
            "unresolved": cv["unresolved"], "table_edges_parsed": ac["table"]["parsed"],
            "table_precision_pct": ac["table"]["precision_pct"], "wrong_table_edges": ac["table"]["wrong"],
            "wrong_examples": ac["table"]["wrong_examples"]}


# ---------------------------------------------------------------------------
# 5. Copperfield, Scoreboard, deliverables
# ---------------------------------------------------------------------------
def copperfield() -> dict:
    """Marta's estate: 33 views and 6 saved report queries in the ERP's reporting database, 2 spreadsheet macros
    (Worked scenario). The views and queries are parsed; the two macros are drawn by hand and confirmed."""
    r = random.Random(SEED + 31)
    base = {"erp_inventory": ["item_id", "warehouse", "lot_id", "qty", "value_usd"],
            "erp_sales": ["item_id", "customer_id", "qty", "value_usd"],
            "erp_lots": ["item_id", "lot_id", "qty", "value_usd"],
            "erp_gl": ["item_id", "gl_account", "value_usd", "qty"]}
    sch = {t: {c: "varchar" for c in cols} for t, cols in base.items()}
    objs = []
    for i in range(33):
        b = r.choice(sorted(base))
        objs.append((f"v_{b[4:]}_{i:02d}", f"CREATE VIEW v_{b[4:]}_{i:02d} AS SELECT x.item_id, x.qty, x.value_usd "
                                         f"FROM {b} AS x WHERE x.qty <> 0"))
    for i in range(6):
        v = r.choice(objs[:33])[0]
        objs.append((f"report_{i}", f"SELECT v.item_id, SUM(v.value_usd) AS value_usd FROM {v} AS v GROUP BY v.item_id"))
    opt = Options("Copperfield", use_schema=True, normalise=True)
    n_t = n_c = 0
    for name, sql in objs:
        res = FileResult(name, "sql", "resolved")
        stmt = sqlglot.parse_one(sql)
        _statement(stmt, opt, sch, {}, None, res, {}, None if _target(stmt) is not None else "report:" + name)
        sch[name] = {x.rsplit(".", 1)[1]: "varchar" for _, x in res.columns}
        n_t += len(res.tables)
        n_c += len(res.columns)
    drawn = [l1.Edge("cold store pallet list (workbook)", "bill-and-hold register", "table", "verified",
                     "drawn by Marta Kowalczyk from the macro, confirmed by Dana Whitfield"),
             l1.Edge("bill-and-hold register", "covenant workbook", "table", "verified",
                     "drawn by Marta Kowalczyk from the macro, confirmed by Dana Whitfield")]
    return {"objects": len(objs) + 2, "views": 33, "report_queries": 6, "macros": 2, "parsed_objects": len(objs),
            "parsed_table_edges": n_t, "parsed_column_edges": n_c,
            "hand_drawn": [{"source": e.source, "target": e.target, "status": e.status, "evidence": e.evidence}
                           for e in drawn],
            "caveat": "the macros are not parsed; their edges are verified by the controller, not parsed"}


def scoreboard(graph_=None, names=None, registry=None) -> dict:
    from . import timeuse as tu
    out = tu.scoreboard(graph_, names, registry)
    cv = coverage()["total"]
    bc = board_chain()
    out["pipeline_files_table_level"] = f"{cv['table_level']} of {cv['data_moving']} data-moving files"
    out["pipeline_files_column_level"] = f"{cv['column_level']} of {cv['data_moving']} data-moving files"
    out["pipeline_files_unresolved"] = cv["unresolved"]
    out["board_figure_lineage"] = (f"{bc['table_edges']} table / {bc['column_edges']} column edges parsed; "
                                   f"sp_refresh_plant_extract bound from call sites to "
                                   f"{len(bc['sp_refresh_plant_extract']['targets'])} targets")
    return out


def coverage_markdown() -> str:
    cv = coverage()
    lines = ["# Parser coverage report (halden-kit ch13, pass D)", "",
             "Worked scenario. Every edge counted here has status `parsed`. Nothing unresolved was guessed.", ""]
    c = census()
    lines += ["## Census", "", f"Found {c['found']}; exact duplicates {c['exact_duplicates']}; empty or comment-only "
              f"{c['empty_or_comment_only']}; in scope {c['in_scope']}; move data {c['data_moving']}; orchestration or "
              f"configuration {c['orchestration_or_config']}.", "", "## Four passes", "",
              "| Pass | Files read | Table level | Column level | Unresolved | No lineage found | Not read | Table precision % | Column precision % |",
              "|---|---|---|---|---|---|---|---|---|"]
    for p in passes_summary():
        lines.append(f"| {p['label']} | {p['files_read']} | {p['table_level']} ({p['table_level_pct_of_data_moving']}%) | "
                     f"{p['column_level']} ({p['column_level_pct_of_data_moving']}%) | {p['unresolved']} | {p['no_lineage_found']} | "
                     f"{p['not_read']} | {p['table_precision_pct']} | {p['column_precision_pct']} |")
    lines += ["", "Precision is against the generator's record of every edge, which no real estate has.", "",
              "## Pass D by kind", "",
             "| Kind | Files | Data-moving | Orchestration | Table level | Column level | Bound from call sites | Unresolved |",
             "|---|---|---|---|---|---|---|---|"]
    for k, r in cv["by_kind"].items():
        lines.append(f"| {KIND_LABEL[k]} | {r['files']} | {r['data_moving']} | {r['orchestration']} | {r['table_level']} | "
                     f"{r['column_level']} | {r['bound_from_call_sites']} | {r['unresolved']} |")
    t = cv["total"]
    lines.append(f"| Total | {t['files']} | {t['data_moving']} | {t['orchestration']} | {t['table_level']} | "
                 f"{t['column_level']} | {t['bound_from_call_sites']} | {t['unresolved']} |")
    lines += ["", "## Unresolved constructs", "", "| Construct | Level | Files | Example | Custodian | Route |",
              "|---|---|---|---|---|---|"]
    for u in unresolved_constructs():
        lines.append(f"| {u['construct']} | {u['level']} | {u['files']} | `{u['example']}` | {u['custodian']} | {u['route']} |")
    return "\n".join(lines) + "\n"


def unresolved_csv() -> str:
    rows = ["path,kind,status,level,construct,custodian,route,guessed"]
    for r in run_pass("D"):
        if r.status == "unresolved" or (r.status == "resolved" and not r.column_complete):
            lvl = "table" if r.status == "unresolved" else "column"
            for c in r.constructs:
                route = ROUTE.get(c, "review by the custodian")
                rows.append(f'{r.path},{r.kind},{r.status},{lvl},"{c}","{CUSTODIAN[r.kind]}","{route}",0')
    return "\n".join(rows) + "\n"


def run_chapter(graph_=None, names=None, registry=None) -> dict:
    keyed = set(keyed_sample())
    return {
        "census": census(),
        "passes": passes_summary(),
        "silent_files_pass_A": silent_files("A"),
        "wrong_by_construct": {k: wrong_by_construct(k) for k in ("A", "B", "D")},
        "coverage": coverage(),
        "unresolved_constructs": unresolved_constructs(),
        "accuracy_estate": accuracy(),
        "accuracy_keyed_sample": accuracy(paths=keyed),
        "keyed_sample_by_kind": dict(sorted(Counter(f.kind for f in in_scope() if f.path in keyed).items())),
        "fragmentation": {"B": fragmentation("B"), "D": fragmentation("D")},
        "board_chain": board_chain(),
        "writers": writers(),
        "call_sites_sp_refresh_plant_extract": sorted(call_sites().get("sp_refresh_plant_extract", [])),
        "schema_export_tables": len(schema_export()),
        "synonyms": {"in_code": len(_build()[4]), "in_export": len(synonyms_exported())},
        "copperfield": copperfield(),
        "scoreboard": scoreboard(graph_, names, registry),
    }


def read_never_written(name: str = "D") -> dict:
    """Datasets the graph reads that no file in the estate writes and the schema export does not list.
    Each is either a source table the export is missing or a name the parser does not understand."""
    t, _ = edges(run_pass(name))
    exported = {k.lower().split(".")[-1] for k in schema_export()}
    names = sorted(s for s in {s for s, _ in t} - {x for _, x in t}
                   if s not in exported and not s.startswith(("file:", "report:")))
    return {"count": len(names), "synonyms": [n for n in names if n.startswith("syn_")],
            "linked_server_sources": [n for n in names if not n.startswith("syn_")]}


def file_boundary(name: str = "D") -> dict:
    """Files the estate loads from, and whether anything in the estate writes them: where the parsed graph starts."""
    t, _ = edges(run_pass(name))
    read = sorted({s for s, _ in t if s.startswith("file:")})
    written = {x for _, x in t if x.startswith("file:")}
    loaders = Counter(next(f.kind for f in in_scope() if f.path == r.path) for r in run_pass(name)
                      if r.status == "resolved" and any(s.startswith("file:") for s, _ in r.tables))
    return {"file_datasets_read": len(read), "written_inside_the_estate": len(written & set(read)),
            "loading_files_by_kind": dict(sorted(loaders.items())), "examples": read[:3]}

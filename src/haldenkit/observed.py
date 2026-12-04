"""Chapter 14: observed, declared and inferred lineage, with the uncertainty shown.

Chapter 13 parsed Halden's 2,400 pipeline files (``haldenkit.estate``) and left 153 data-moving files unresolved
by name. Chapter 11 switched on an OpenLineage emitter for six jobs (``haldenkit.interop``). This module builds the
fortnight of Chapter 14 on both:

* ``schedule`` and ``runs``          two weeks of runtime capture, Mon 7 to Sun 20 June 2027: the scheduler's
                                     emitter extended to every job it starts, plus a statement-capture session on
                                     the warehouse that records the statements a job actually executed (including
                                     dynamic SQL inside procedures and SQL assembled by Python jobs)
* ``openlineage_events``             any run as OpenLineage 2-0-2 run events, with the ``sql`` job facet and the
                                     ``columnLineage`` dataset facet built from the executed statement
* ``declared``                       lineage a person or a document asserts: the catalogue's hand-drawn lineage
                                     (entered 2021 to 2022) and the ETL tool B integration team's job register
* ``inferred_store``                 edges proposed by a STAND-IN PROPOSER (deterministic rules, never a language
                                     model) for the 153 unresolved files, each with a confidence, kept in their own
                                     store and never counted in coverage
* ``reconcile``                      every table edge with its evidence and one of five uncertainty bands
* ``contradictions``, ``first_contradiction``   declared edges that a runtime trace contradicts
* ``validation``                     a stratified sample of edges per band, checked against the generator's record
* ``calibration``                    the stand-in's stated confidence against what the traces showed
* ``p19_writers``, ``a3_after_signature``      the Monday load's move and Javier Trevino's signature
* injections: ``inject_short_window``, ``inject_count_inferred``, ``inject_trust_declared``

Halden is a Worked scenario. Runs are generated with a fixed seed from each file's record of what it moves (the
generator's record of Chapter 13); the kit's observations are whatever that model of the warehouse produces. No
language model is called anywhere in this module.
"""
from __future__ import annotations

import datetime as dt
import functools
import math
import random
import re
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from . import catalogue_audit as ca
from . import definitions as defs
from . import estate as es
from . import governance as g
from . import interop as io
from . import lineage as l1
from . import value as v

SEED = es.SEED + 14
WINDOW = tuple(dt.date(2027, 6, 7) + dt.timedelta(days=i) for i in range(14))      # Mon 7 to Sun 20 June 2027
CDT = dt.timezone(dt.timedelta(hours=-5))          # Milwaukee in June
SALTILLO = dt.timezone(dt.timedelta(hours=-6))     # Saltillo, no daylight saving
MONDAY_MOVE = dt.date(2027, 6, 14)                 # Tomas Ortega's change: the Monday load writes its own table
SIGNED = dt.date(2027, 6, 18)                      # Javier Trevino signs "on-hand available to build"
LAPSE_DAYS = 35                                    # a runtime verification lapses without a new observation
SCHEDULE_MIX = {"nightly": 72, "weekly": 10, "monthly": 9, "quarterly": 3, "dormant": 6}
N_DRIFT = {"extra_source": 15, "renamed_target": 8}
FAIL_RATE = 0.008
BANDS = ("1 parsed and observed", "2 observed, not parsed", "3 parsed, not observed",
         "4 declared only", "5 inferred only")
MONDAY_FILE = "jobs/load_p19_monday_count.py"
MONDAY_SRC = "file:\\\\p19-fs01\\counts\\monday_count.xlsx"


def _c(n: str) -> str:
    return es.canon(n)


def _ce(e):
    return (_c(e[0]), _c(e[1]))


def _cc(e):
    (st, sc), (xt, xc) = e[0].rsplit(".", 1), e[1].rsplit(".", 1)
    return (f"{_c(st)}.{sc.lower()}", f"{_c(xt)}.{xc.lower()}")


@functools.lru_cache(maxsize=1)
def _files() -> dict:
    return {f.path: f for f in es.in_scope()}


@functools.lru_cache(maxsize=1)
def _parsed() -> dict:
    return {r.path: r for r in es.run_pass("D")}


def _moving() -> list:
    return [f for f in es.in_scope() if f.data_moving]


# ---------------------------------------------------------------------------
# 1. When each file runs, and which deployed files differ from the repository
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def schedule() -> dict[str, str]:
    """Run class of every data-moving file (seeded). The board chain and the loop procedures run nightly; the
    Monday count runs weekly; everything else follows SCHEDULE_MIX."""
    r = random.Random(SEED)
    paths = sorted(f.path for f in _moving())
    out = {p: c for p, c in zip(paths, es._pick(r, SCHEDULE_MIX, len(paths)))}
    for p in paths:
        f = _files()[p]
        if p.startswith("sql/inventory/") or f.construct == "dyn_param_data":
            out[p] = "nightly"
    out[MONDAY_FILE] = "weekly"
    return out


@functools.lru_cache(maxsize=1)
def drift() -> dict[str, dict]:
    """Files whose deployed copy differs from the repository copy parsed on 28 May (changed in place). Found by
    the hash comparison in the June plan whether or not the file ran in the window."""
    r = random.Random(SEED + 1)
    P = _parsed()
    pool = sorted(p for p, x in P.items() if x.status == "resolved" and x.kind in ("sql", "procedure")
                  and not p.startswith("sql/inventory/") and _files()[p].truth_tables
                  and len({t for _, t in _files()[p].truth_tables}) == 1
                  and not next(iter(_files()[p].truth_tables))[1].startswith("report:"))
    picks = r.sample(pool, sum(N_DRIFT.values()))
    srcs = sorted({_c(s) for f in es.in_scope() for s, _ in f.truth_tables if _c(s).startswith("src_erp")})
    out, i = {}, 0
    for kind, n in N_DRIFT.items():
        for p in picks[i:i + n]:
            tgt = _c(next(iter(_files()[p].truth_tables))[1])
            if kind == "extra_source":
                out[p] = {"kind": kind, "extra": (r.choice(srcs), tgt)}
            else:
                out[p] = {"kind": kind, "from": tgt, "to": tgt + "_v2"}
        i += n
    return out


def hash_comparison() -> dict:
    d = drift()
    return {"files_compared": sum(1 for f in es.in_scope() if f.kind in ("sql", "procedure", "python")),
            "differ": len(d), "by_kind": dict(Counter(x["kind"] for x in d.values())),
            "board_chain_differ": sum(p.startswith("sql/inventory/") for p in d)}


def deployed_truth(path: str, day: dt.date | None = None) -> tuple[frozenset, frozenset]:
    """What the deployed file moves on ``day`` (table edges, column edges), in the evaluator's names."""
    f = _files()[path]
    tt = {_ce(e) for e in f.truth_tables}
    tc = {_cc(e) for e in f.truth_columns}
    d = drift().get(path)
    if d and d["kind"] == "extra_source":
        tt.add(d["extra"])
    elif d:
        tt = {(s, d["to"]) for s, _ in tt}
        tc = {(s, x.replace(d["from"] + ".", d["to"] + ".")) for s, x in tc}
    if path == MONDAY_FILE and day is not None and day >= MONDAY_MOVE:
        tt = {(MONDAY_SRC, "ext_p19_onhand_monday")}
    return frozenset(tt), frozenset(tc)


def _layer(path: str) -> int:
    tgts = {t for _, t in deployed_truth(path)[0]}
    t = min(tgts) if tgts else ""
    for k, pre in enumerate(("src", "stg", "ext", "int", "mart", "rpt")):
        if t.startswith(pre):
            return min(k, 4)
    return 1


# ---------------------------------------------------------------------------
# 2. Runtime capture: two weeks of runs
# ---------------------------------------------------------------------------
MECHANISM = {"sql": "emitter + statement capture", "procedure": "emitter + statement capture",
             "python": "emitter + statement capture", "etl_a": "emitter + statement capture",
             "etl_b": "statement capture (application name)", "scheduler": "emitter (resolved command line)"}


@dataclass(frozen=True)
class Run:
    path: str
    job: str
    day: dt.date
    start: dt.datetime
    end: dt.datetime
    state: str                   # COMPLETE | FAIL
    tables: frozenset
    columns: frozenset
    mechanism: str

    @property
    def run_id(self) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"halden-run/{self.path}/{self.start.isoformat()}"))


def _runs_on(cls: str, day: dt.date) -> bool:
    if cls == "nightly":
        return True
    if cls == "weekly":
        return day.weekday() == 0
    return False                 # monthly (working day 3), quarterly and dormant jobs do not run in the window


def _column_capturable(f) -> bool:
    return f.kind in ("sql", "procedure", "python", "etl_a") and not (f.kind == "python" and f.construct == "file")


@functools.lru_cache(maxsize=4)
def runs(days: tuple = WINDOW) -> tuple[Run, ...]:
    r = random.Random(SEED + 2)
    sch = schedule()
    out = []
    for f in sorted(_moving(), key=lambda x: x.path):
        cls = sch[f.path]
        lay = _layer(f.path)
        minute0 = {0: 5, 1: 15, 2: 70, 3: 150, 4: 240}[lay] + r.randint(0, 50)
        job = f.path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        if f.kind == "etl_b":
            job, minute0 = "ETLB:" + job, r.randint(5, 40)
        for day in days:
            if not _runs_on(cls, day):
                continue
            if f.path == MONDAY_FILE:
                start = dt.datetime.combine(day, dt.time(9, 12), tzinfo=SALTILLO)
            else:
                start = dt.datetime.combine(day, dt.time(0, 0), tzinfo=CDT) + dt.timedelta(minutes=minute0)
            dur = dt.timedelta(minutes=2 + r.randint(0, 12))
            state = "FAIL" if r.random() < FAIL_RATE else "COMPLETE"
            tt, tc = deployed_truth(f.path, day)
            if not _column_capturable(f):
                tc = frozenset()
            out.append(Run(f.path, job, day, start, start + dur, state,
                           tt if state == "COMPLETE" else frozenset(), tc if state == "COMPLETE" else frozenset(),
                           MECHANISM[f.kind]))
    return tuple(out)


def run_summary(rs=None) -> dict:
    rs = rs if rs is not None else runs()
    done = [x for x in rs if x.state == "COMPLETE"]
    files_run = {x.path for x in rs}
    return {"days": len({x.day for x in rs}), "runs": len(rs), "complete": len(done),
            "failed": len(rs) - len(done), "files_observed": len({x.path for x in done}),
            "files_run_but_never_completed": len(files_run - {x.path for x in done}),
            "events": 2 * len(rs), "by_mechanism": dict(sorted(Counter(x.mechanism for x in rs).items())),
            "schedule": dict(sorted(Counter(schedule().values()).items()))}


@functools.lru_cache(maxsize=4)
def observed(rs: tuple | None = None) -> dict:
    """Table edges seen in completed runs: edge -> runs, first and last time seen, files."""
    rs = rs if rs is not None else runs()
    seen: dict = {}
    for x in rs:
        if x.state != "COMPLETE":
            continue
        for e in x.tables:
            s = seen.setdefault(e, {"runs": 0, "first": x.start, "last": x.start, "files": set()})
            s["runs"] += 1
            s["first"], s["last"] = min(s["first"], x.start), max(s["last"], x.start)
            s["files"].add(x.path)
    return seen


@functools.lru_cache(maxsize=4)
def observed_columns(rs: tuple | None = None) -> frozenset:
    rs = rs if rs is not None else runs()
    return frozenset(e for x in rs if x.state == "COMPLETE" for e in x.columns)


def superseded(rs=None) -> dict:
    """Edges a job stopped producing during the window while it went on running: verified until a date only."""
    rs = rs if rs is not None else runs()
    by_file = defaultdict(list)
    for x in rs:
        if x.state == "COMPLETE":
            by_file[x.path].append(x)
    out = {}
    for p, xs in by_file.items():
        xs.sort(key=lambda x: x.start)
        last = xs[-1].tables
        for x in xs[:-1]:
            for e in x.tables - last:
                out[e] = {"file": p, "last_seen": max(out.get(e, {}).get("last_seen", x.day), x.day),
                          "replaced_by": sorted(last)}
    return out


# ---------------------------------------------------------------------------
# 3. OpenLineage events for a run (sql job facet, columnLineage dataset facet)
# ---------------------------------------------------------------------------
def column_lineage_facet(columns: frozenset, target: str) -> dict:
    fields = defaultdict(list)
    for s, x in sorted(columns):
        xt, xc = x.rsplit(".", 1)
        if xt != target:
            continue
        st, sc = s.rsplit(".", 1)
        fields[xc].append({"namespace": io.NS_WH, "name": st, "field": sc,
                           "transformations": [{"type": "DIRECT", "subtype": "IDENTITY" if sc == xc else "TRANSFORMATION",
                                                "description": "", "masking": False}]})
    return {"_producer": io.PRODUCER, "_schemaURL": "https://openlineage.io/spec/facets/1-2-0/ColumnLineageDatasetFacet.json",
            "fields": {k: {"inputFields": vv} for k, vv in sorted(fields.items())}}


def executed_sql(x: Run) -> str | None:
    """The statement the capture session recorded, reconstructed for the kit (dynamic SQL as it ran)."""
    if not x.tables or x.mechanism.startswith("emitter (resolved"):
        return None
    stmts = []
    for tgt in sorted({t for _, t in x.tables}):
        srcs = sorted({s for s, t in x.tables if t == tgt})
        if len(srcs) == 1 and all(s.split(".")[-1] == xx.split(".")[-1] for s, xx in x.columns if xx.startswith(tgt + ".")):
            stmts.append(f"INSERT INTO dbo.{tgt} SELECT * FROM dbo.{srcs[0]}")
        else:
            stmts.append(f"INSERT INTO dbo.{tgt} SELECT ... FROM " + " JOIN ".join(f"dbo.{s}" for s in srcs))
    return ";\n".join(stmts)


def openlineage_events(x: Run) -> list[dict]:
    ns = "halden.p19" if x.path == MONDAY_FILE else io.NS_JOB
    ins = sorted({(io.NS_P19 if s.startswith("file:") else io.NS_WH, s) for s, _ in x.tables})
    outs = sorted({(io.NS_WH, t) for _, t in x.tables})
    ev = [io._evt("START", x.start, ns, x.job, x.run_id, ins, [])]
    end = io._evt(x.state, x.end, ns, x.job, x.run_id, ins, outs if x.state == "COMPLETE" else [])
    q = executed_sql(x)
    if q:
        end["job"]["facets"] = {"sql": {"_producer": io.PRODUCER,
                                        "_schemaURL": "https://openlineage.io/spec/facets/1-1-0/SQLJobFacet.json", "query": q}}
    for o in end["outputs"]:
        cl = column_lineage_facet(x.columns, o["name"])
        if cl["fields"]:
            o["facets"] = {"columnLineage": cl}
    ev.append(end)
    return ev


def event_check(n: int = 200) -> dict:
    """Validate a seeded sample of runs as OpenLineage events with the Chapter 11 checks."""
    rs = runs()
    sample = random.Random(SEED + 3).sample(rs, n)
    evs = [e for x in sample for e in openlineage_events(x)]
    rc = io.run_cycle_check(evs)
    return {"runs_sampled": n, "events": len(evs), "problems": sum(len(io.event_problems(e)) for e in evs),
            "malformed_runs": rc["malformed_runs"], "open_runs": len(rc["open_runs"]),
            "with_column_lineage": sum(1 for e in evs for o in e["outputs"] if "columnLineage" in o.get("facets", {}))}


# ---------------------------------------------------------------------------
# 4. Declared lineage: the catalogue's hand-drawn edges and the ETL tool B register
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Declared:
    source: str
    target: str
    origin: str          # catalogue (hand-drawn) | ETL tool B register
    entered: str
    path: str            # the file whose output the declaration describes
    defect: str = ""     # generator's note: "" | stale source | omitted source | old target name


def _swap_source(r: random.Random, s: str, names: list[str]) -> str:
    m = re.match(r"src_erp(\d\d)_(\w+)$", s)
    if m:
        alts = [n for n in names if n.endswith("_" + m.group(2)) and n.startswith("src_erp") and n != s]
        if alts:
            return r.choice(alts)
    dom = s.split("_")[1] if "_" in s else ""
    alts = [n for n in names if n.startswith("src_erp") and f"_{dom}_" in n and n != s]
    return r.choice(alts) if alts else s + "_old"


@functools.lru_cache(maxsize=1)
def declared() -> tuple[Declared, ...]:
    r = random.Random(SEED + 4)
    files = _files()
    names = sorted(set(es.schema_export()))
    dynamic = [f.path for f in _moving() if f.construct in ("dyn_config", "dyn_param_data", "fstring", "vars")]
    others = sorted(f.path for f in _moving() if f.kind in ("sql", "procedure", "python", "etl_a")
                    and f.path not in dynamic)
    cat_paths = sorted(set(dynamic) | set(r.sample(others, len(others) // 5)) |
                       {p for p in others if p.startswith("sql/inventory/")})
    out = []
    for p in cat_paths:
        tt = sorted(_ce(e) for e in files[p].truth_tables)
        if not tt:
            continue
        roll = r.random()
        year = r.choice(("2021-09", "2021-11", "2022-02", "2022-05"))
        if p.startswith("sql/inventory/"):
            roll = 0.99
        if roll < 0.08:
            k = r.randrange(len(tt))
            s, t = tt[k]
            tt[k] = (_swap_source(r, s, names), t)
            defect = "stale source"
        elif roll < 0.15 and len(tt) > 1:
            tt.pop(r.randrange(len(tt)))
            defect = "omitted source"
        elif roll < 0.19:
            tt = [(s, t + "_2019") for s, t in tt]
            defect = "old target name"
        else:
            defect = ""
        out += [Declared(s, t, "catalogue (hand-drawn)", year, p, defect) for s, t in tt]
    for p in sorted(f.path for f in _moving() if f.kind == "etl_b"):
        (s, t), = [_ce(e) for e in files[p].truth_tables]
        roll = r.random()
        if roll < 0.12:
            out.append(Declared(_swap_source(r, s, names), t, "ETL tool B register", "2022-03", p, "stale source"))
        elif roll < 0.18:
            out.append(Declared(s, t + "_2019", "ETL tool B register", "2022-03", p, "old target name"))
        else:
            out.append(Declared(s, t, "ETL tool B register", "2022-03", p))
    return tuple(out)


def declared_summary() -> dict:
    d = declared()
    return {"edges": len(d), "by_origin": dict(sorted(Counter(x.origin for x in d).items())),
            "files_described": len({x.path for x in d}),
            "targets": len({x.target for x in d})}


# ---------------------------------------------------------------------------
# 5. The inferred store: a deterministic stand-in proposer, never a language model
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def _parsed_edges() -> frozenset:
    return frozenset(es.edges(es.run_pass("D"))[0])


@functools.lru_cache(maxsize=1)
def _written_by_parsed() -> frozenset:
    return frozenset(t for _, t in _parsed_edges())


def _propose(f) -> tuple[list, str]:
    """Rules standing in for a model that reads the file and the catalogue's schema export. Returns (proposals,
    reason). Confidences are the stand-in's own scores, as a model's would be; they are not probabilities."""
    schema = {k.lower(): tuple(v) for k, v in es.schema_export().items()}
    text = f.text if isinstance(f.text, str) else ""
    if f.construct == "dyn_param_data":
        m = re.search(r"INSERT INTO ext_' \+ @plant \+ '_(\w+?) SELECT \* FROM dbo\.(\w+)", text)
        if not m:
            return [], "abstain: pattern not found"
        suffix, src = m.group(1), m.group(2).lower()
        tg = sorted(t for t in schema if re.fullmatch(rf"ext_p\d\d_{re.escape(suffix)}", t)
                    and t not in _written_by_parsed())
        return [(src, t, 0.9) for t in tg], "pattern in the file; unwritten targets that exist in the schema export"
    if f.construct == "fstring":
        m = re.search(r'f"src_erp\{instance\}_(\w+)"', text)
        if not m:
            return [], "abstain: pattern not found"
        suffix = m.group(1)
        dom = f.path.split("/")[1].split("_")[0]
        cands = sorted(t for t in schema if re.fullmatch(rf"src_erp\d\d_{dom}_\w*{re.escape(suffix)}", t))
        if not cands:
            return [], "abstain: no source matches the pattern"
        src = cands[0]
        tg = sorted(t for t, cols in schema.items() if t.startswith(f"stg_{dom}_") and cols == schema[src]
                    and t not in _written_by_parsed())
        if not tg:
            return [], "abstain: no target found"
        return [(src, tg[0], 0.85)], "first instance with a matching table; an unwritten staging table with the same columns"
    if f.construct == "vars":
        dom = f.path.split("load_")[1].split("_")[0]
        tg = sorted(t for t, cols in schema.items() if t.startswith(f"stg_{dom}_") and len(cols) == 4
                    and t not in _written_by_parsed())
        if not tg:
            return [], "abstain: no candidate table"
        return [(f"file:feed_{f.path.split('load_')[1].rsplit('.', 1)[0]}", tg[0], 0.7)], \
            "an unwritten staging table of the job's domain with four columns"
    if f.construct == "dyn_config":
        return [], "abstain: table names come from a configuration table, not the file"
    if f.kind == "etl_b":
        return [], "abstain: binary job file"
    return [], "abstain"


@functools.lru_cache(maxsize=1)
def inferred_store() -> dict:
    P = _parsed()
    edges, abst = [], Counter()
    for f in sorted(_moving(), key=lambda x: x.path):
        if P[f.path].status != "unresolved":
            continue
        props, why = _propose(f)
        if not props:
            abst[why] += 1
        for s, t, c in props:
            edges.append(l1.Edge(s, t, "table", "inferred", f"stand-in proposer: {f.path}; {why}", c))
    return {"edges": tuple(edges), "files_with_proposals": len({e.evidence.split(";")[0] for e in edges}),
            "abstentions": dict(sorted(abst.items())), "abstained_files": sum(abst.values())}


def _path_of(e: l1.Edge) -> str:
    return e.evidence.split("stand-in proposer: ", 1)[1].split(";", 1)[0]


# ---------------------------------------------------------------------------
# 6. Reconciliation: one band per table edge
# ---------------------------------------------------------------------------
def _band(p: bool, o: bool, d: bool) -> str:
    if p and o:
        return BANDS[0]
    if o:
        return BANDS[1]
    if p:
        return BANDS[2]
    return BANDS[3]


def verified_until(last_seen: dt.date) -> dt.date:
    """A runtime verification is dated: it lapses LAPSE_DAYS after the last observation unless a new run renews it."""
    return last_seen + dt.timedelta(days=LAPSE_DAYS)


@functools.lru_cache(maxsize=4)
def reconcile(rs: tuple | None = None) -> dict:
    """Merge parsed, observed and declared table edges. Status: verified (runtime trace, dated) where observed;
    parsed where only parsed; declared edges are claims recorded beside the graph, never in it. Inferred edges
    are reported from their own store and never merged."""
    obs = observed(rs)
    P = _parsed_edges()
    D = {(x.source, x.target) for x in declared()}
    sup = superseded(rs)
    rows = {}
    for e in sorted(P | set(obs) | D):
        p, o, d = e in P, e in obs, e in D
        band = _band(p, o, d)
        status = ("verified" if o else "parsed" if p else "declared (claim)")
        rows[e] = {"band": band, "status": status, "declared": d, "runs": obs[e]["runs"] if o else 0,
                   "last_seen": obs[e]["last"].date().isoformat() if o else None,
                   "superseded": e in sup,
                   "verified_until": verified_until(obs[e]["last"].date()).isoformat() if o else None}
    graph_edges = [e for e, r in rows.items() if r["band"] != BANDS[3]]
    inf = inferred_store()["edges"]
    counts = Counter(r["band"] for r in rows.values())
    counts[BANDS[4]] = len({(x.source, x.target) for x in inf} - set(rows))
    return {"rows": rows, "by_band": {b: counts.get(b, 0) for b in BANDS},
            "graph_edges": len(graph_edges), "verified_by_trace": sum(rows[e]["status"] == "verified" for e in graph_edges),
            "parsed_only": sum(rows[e]["status"] == "parsed" for e in graph_edges),
            "superseded": sorted(e for e in graph_edges if rows[e]["superseded"])}


def coverage(rs: tuple | None = None, count_inferred: bool = False) -> dict:
    """Files with lineage, parsed or observed, at table and column level. Inferred edges never count; the
    argument exists only for the failure injection."""
    rs = rs if rs is not None else runs()
    P = _parsed()
    done = {x.path for x in rs if x.state == "COMPLETE" and x.tables}
    col_obs = {x.path for x in rs if x.state == "COMPLETE" and x.columns}
    inf_paths = {_path_of(e) for e in inferred_store()["edges"]} if count_inferred else set()
    mv = _moving()
    tbl = {f.path for f in mv if P[f.path].status == "resolved" or f.path in done or f.path in inf_paths}
    col = {f.path for f in mv if (P[f.path].status == "resolved" and P[f.path].column_complete)
           or (P[f.path].status == "unresolved" and f.path in col_obs)}
    unres = [f for f in mv if P[f.path].status == "unresolved"]
    left = [f for f in unres if f.path not in done and f.path not in inf_paths]
    by_c = defaultdict(lambda: {"unresolved_28_may": 0, "observed": 0, "not_run_in_window": 0, "column_level_observed": 0})
    label = {"dyn_config": "dynamic SQL from a configuration table", "fstring": "Python job assembling SQL",
             "binary": "ETL tool B binary job", "dyn_param_data": "loop over ref_plant",
             "vars": "variables outside the repository (feeds.conf)"}
    for f in unres:
        row = by_c[label[f.construct]]
        row["unresolved_28_may"] += 1
        row["observed"] += f.path in done
        row["not_run_in_window"] += f.path not in done
        row["column_level_observed"] += f.path in col_obs
    return {"data_moving": len(mv), "table_level": len(tbl), "column_level": len(col),
            "table_level_pct": round(100 * len(tbl) / len(mv), 1), "column_level_pct": round(100 * len(col) / len(mv), 1),
            "unresolved_28_may": len(unres), "unresolved_observed": len(unres) - len(left),
            "unresolved_not_yet_observed": len(left),
            "not_yet_observed_by_schedule": dict(sorted(Counter(schedule()[f.path] for f in left).items())),
            "by_construct": dict(by_c), "inferred_counted": bool(count_inferred), "guessed": 0}


def parsed_vs_observed(rs=None) -> dict:
    """Files the parser resolved and that ran: where the trace and the parse disagree."""
    rs = rs if rs is not None else runs()
    P = _parsed()
    by_file = defaultdict(set)
    for x in rs:
        if x.state == "COMPLETE":
            by_file[x.path] |= x.tables
    agree, differ = 0, []
    for p, ot in sorted(by_file.items()):
        r = P[p]
        if r.status != "resolved":
            continue
        pt = {_ce(e) for e in r.tables}
        if pt == ot:
            agree += 1
        else:
            why = drift()[p]["kind"] if p in drift() else ("synonym missing from the export" if _files()[p].construct == "synonym"
                                                           else "deployed after the parse" if p == MONDAY_FILE else "other")
            differ.append({"file": p, "parsed_not_observed": sorted(pt - ot), "observed_not_parsed": sorted(ot - pt), "why": why})
    resolved_ran = agree + len(differ)
    return {"resolved_files_observed": resolved_ran, "agree": agree, "differ": len(differ),
            "by_reason": dict(sorted(Counter(d["why"] for d in differ).items())), "rows": differ}


# ---------------------------------------------------------------------------
# 7. Declared against observed
# ---------------------------------------------------------------------------
def contradictions(rs=None) -> dict:
    rs = rs if rs is not None else runs()
    obs = observed(rs)
    P = _parsed_edges()
    written = defaultdict(set)
    for (s, t) in obs:
        written[t].add(s)
    pw = defaultdict(set)
    for s, t in P:
        pw[t].add(s)
    schema = {k.lower() for k in es.schema_export()}
    out = {"agree": [], "contradicted": [], "target_absent": [], "unchecked": []}
    for x in declared():
        e = (x.source, x.target)
        if e in obs or e in P:
            out["agree"].append(x)
        elif x.target in written:
            out["contradicted"].append(x)
        elif x.target not in schema and x.target not in written:
            out["target_absent"].append(x)
        else:
            out["unchecked"].append(x)
    incomplete = sorted({x.target for x in out["agree"]
                         if (written.get(x.target, set()) | pw.get(x.target, set())) - {d.source for d in declared() if d.target == x.target}})
    return {"declared": len(declared()), **{k: len(vv) for k, vv in out.items()},
            "contradicted_by_origin": dict(sorted(Counter(x.origin for x in out["contradicted"]).items())),
            "outcomes_by_origin": {o: {k: sum(x.origin == o for x in vv) for k, vv in out.items()}
                                   for o in sorted({x.origin for x in declared()})},
            "targets_declared_incomplete": len(incomplete), "lists": out}


def first_contradiction(rs=None) -> dict:
    rs = rs if rs is not None else runs()
    cons = contradictions(rs)["lists"]["contradicted"]
    by_t = defaultdict(list)
    for x in cons:
        by_t[x.target].append(x)
    best = None
    for x in sorted(rs, key=lambda x: x.start):
        if x.state == "COMPLETE" and any(t in by_t for _, t in x.tables):
            best = x
            break
    t = next(t for _, t in sorted(best.tables) if t in by_t)
    d = by_t[t][0]
    return {"declared": {"source": d.source, "target": d.target, "origin": d.origin, "entered": d.entered, "file": d.path},
            "run": {"job": best.job, "file": best.path, "start": best.start.isoformat(), "end": best.end.isoformat(),
                    "state": best.state, "mechanism": best.mechanism, "edges": sorted(best.tables),
                    "executed_sql": executed_sql(best), "run_id": best.run_id,
                    "parsed_28_may": _parsed()[best.path].status, "schedule": schedule()[best.path]},
            "events": openlineage_events(best)}


# ---------------------------------------------------------------------------
# 8. Sampled-edge validation and the stand-in's calibration
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def live_truth() -> frozenset:
    """The generator's record of what moves in production as of Mon 21 June 2027 (not dormant; deployed copy)."""
    s = set()
    for f in _moving():
        if schedule()[f.path] != "dormant":
            s |= deployed_truth(f.path, WINDOW[-1])[0]
    return frozenset(s)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (max(0.0, round((c - h) / d, 3)), min(1.0, round((c + h) / d, 3)))


def validation(n: int = 30, rs=None) -> dict:
    """Thirty edges drawn at random from each of bands 1 to 4, keyed by Tomas Ortega and the S5 engineer (code,
    run record, and the owner where an edge was only declared). Scored here against the generator's record."""
    rows = reconcile(rs)["rows"]
    live = live_truth()
    r = random.Random(SEED + 5)
    out = {}
    for b in BANDS[:4]:
        pool = sorted(e for e, x in rows.items() if x["band"] == b)
        smp = r.sample(pool, min(n, len(pool)))
        k = sum(e in live for e in smp)
        out[b] = {"population": len(pool), "sampled": len(smp), "correct": k, "wrong": len(smp) - k,
                  "wilson_95": wilson(k, len(smp)), "wrong_examples": sorted(e for e in smp if e not in live)[:3]}
    return out


def calibration(rs=None) -> dict:
    """Score each inferred edge whose file ran in the window against what the run showed."""
    rs = rs if rs is not None else runs()
    seen = defaultdict(set)
    for x in rs:
        if x.state == "COMPLETE":
            seen[x.path] |= x.tables
    rows = []
    for e in inferred_store()["edges"]:
        p = _path_of(e)
        if p not in seen:
            continue
        rows.append((p, _files()[p].construct, e.confidence, (e.source, e.target) in seen[p]))
    bins = defaultdict(list)
    for _, _, c, ok in rows:
        bins[f"{math.floor(c * 10) / 10:.1f}"].append(ok)
    kinds = defaultdict(list)
    for _, k, c, ok in rows:
        kinds[k].append((c, ok))
    total = inferred_store()["edges"]
    return {"proposed": len(total), "scorable": len(rows), "unscorable_not_run": len(total) - len(rows),
            "correct": sum(ok for *_, ok in rows),
            "mean_confidence": round(sum(c for _, _, c, _ in rows) / len(rows), 3) if rows else None,
            "observed_precision": round(sum(ok for *_, ok in rows) / len(rows), 3) if rows else None,
            "by_bin": {b: {"n": len(x), "correct": sum(x), "precision": round(sum(x) / len(x), 3)} for b, x in sorted(bins.items())},
            "by_construct": {k: {"n": len(x), "stated": round(sum(c for c, _ in x) / len(x), 3), "correct": sum(o for _, o in x),
                                 "precision": round(sum(o for _, o in x) / len(x), 3), "wilson_95": wilson(sum(o for _, o in x), len(x))}
                             for k, x in sorted(kinds.items())}}


# ---------------------------------------------------------------------------
# 9. P19: the Monday move, the writers by day, and A3 after Javier's signature
# ---------------------------------------------------------------------------
def p19_writers(rs=None) -> list[dict]:
    rs = rs if rs is not None else runs()
    out = []
    for x in sorted(rs, key=lambda x: x.start):
        for s, t in sorted(x.tables):
            if t in ("ext_p19_onhand", "ext_p19_onhand_monday") and x.day in (WINDOW[0], WINDOW[1], WINDOW[7], WINDOW[8]):
                out.append({"day": x.day.isoformat(), "time": x.start.strftime("%H:%M %z"), "job": x.job, "source": s, "target": t})
    return out


OHAB = defs.Definition(concept="on-hand available to build", definition_id="P19-OHAB",
                       formula="SUM(qty) over the Monday count, owned stock plus consignment stock P19 may draw",
                       grain="plant, material, week", time_basis="Monday count", unit="units", owner="Javier Trevino",
                       users=("A3", "P19 production planning"), source="ext_P19_onhand_monday", status="approved")


def a3_after_signature(graph=None, names=None, registry=None) -> dict:
    """Javier Trevino signed P19-OHAB against ext_P19_onhand_monday on Fri 18 June 2027, after the trace showed
    one writer for each table. A3 is re-pointed at the concept and the table it now names."""
    assets = dict(ca.apply_march())
    base = assets["ext_P19_onhand"]
    assets["ext_P19_onhand_monday"] = g.Asset("ext_P19_onhand_monday", base.owner, base.steward, base.custodian)
    names = dict(names or {})
    registry = dict(registry or {})
    names["on-hand available to build"] = ["P19-OHAB"]
    registry["P19-OHAB"] = OHAB
    a3 = next(a for a in v.AGENTS if a.agent_id == "A3")
    import dataclasses
    a3n = dataclasses.replace(a3, concepts=("on-hand available to build",), tables=("ext_P19_onhand_monday",),
                              unresolved_tables=())
    agents = tuple(a3n if a.agent_id == "A3" else a for a in v.AGENTS)
    from . import capability as cap
    e = io.verified_edge(io.week_of_runs(graph)) if graph is not None else None
    before = tuple(cap.agent_after_edge(a, e) if (a.agent_id == "A3" and e is not None) else a for a in v.AGENTS)
    r0 = v.readiness(before, names, registry, assets, graph)
    r1 = v.readiness(agents, names, registry, assets, graph)
    return {"before": f"{r0['can_start']} of {r0['total']}", "after": f"{r1['can_start']} of {r1['total']}",
            "a3_before": next(a["blockers"] for a in r0["agents"] if a["agent"] == "A3"),
            "a3_after": next(a["blockers"] for a in r1["agents"] if a["agent"] == "A3"),
            "startable_after": [a["agent"] for a in r1["agents"] if a["can_start"]],
            "claimed_usd_startable_after": r1["claimed_usd_startable"], "signed": SIGNED.isoformat(),
            "definition": OHAB.definition_id, "owner": OHAB.owner, "table": OHAB.source}


def board_chain(rs=None) -> dict:
    rs = rs if rs is not None else runs()
    bc = es.board_chain()
    obs = observed(rs)
    edges = [tuple(e) for e in bc["edges"]]
    plant = [("wh_inv_snapshot_daily", t) for t in bc["sp_refresh_plant_extract"]["targets"]]
    chain_files = [p for p in _files() if p.startswith("sql/inventory/0") and "_sp_" not in p]
    cols = {e for p in chain_files for e in deployed_truth(p)[1]}
    return {"table_edges": len(edges), "table_edges_observed": sum(e in obs for e in edges),
            "min_runs_per_edge": min(obs[e]["runs"] for e in edges if e in obs),
            "column_edges": bc["column_edges"], "column_edges_observed": len(cols & observed_columns(rs)),
            "plant_extract_targets_observed": sum(e in obs for e in plant), "plant_extract_targets": len(plant)}


# ---------------------------------------------------------------------------
# 10. Failure injections
# ---------------------------------------------------------------------------
def inject_short_window(days: int = 3) -> dict:
    """Capture for three days (Tue 8 to Thu 10 June) instead of two weeks: weekly jobs never run."""
    rs = runs(WINDOW[1:1 + days])
    cv = coverage(rs)
    rec = reconcile(rs)
    return {"days": days, "table_level": cv["table_level"], "column_level": cv["column_level"],
            "unresolved_not_yet_observed": cv["unresolved_not_yet_observed"],
            "parsed_not_observed_edges": rec["by_band"][BANDS[2]],
            "p19_monday_writer_seen": any(x.path == MONDAY_FILE for x in rs)}


def inject_count_inferred() -> dict:
    """Count the stand-in's proposals toward coverage, as if inferred were found."""
    base, bad = coverage(), coverage(count_inferred=True)
    cal = calibration()
    return {"table_level_honest": base["table_level"], "table_level_with_inferred": bad["table_level"],
            "unresolved_not_yet_observed_with_inferred": bad["unresolved_not_yet_observed"],
            "inferred_edges_wrong_where_checkable": cal["scorable"] - cal["correct"],
            "inferred_edges_uncheckable": cal["unscorable_not_run"]}


def inject_trust_declared() -> dict:
    """Load every declared edge into the graph as verified, the way a catalogue diagram is usually read."""
    live = live_truth()
    D = {(x.source, x.target) for x in declared()}
    G = set(reconcile()["rows"]) - {e for e, r in reconcile()["rows"].items() if r["band"] == BANDS[3]}
    added = D - G
    return {"declared_edges_added": len(added), "added_and_wrong": len(added - live),
            "wrong_examples": sorted(added - live)[:3]}


# ---------------------------------------------------------------------------
# 11. Copperfield, the Scoreboard and the chapter
# ---------------------------------------------------------------------------
COPPERFIELD_UNUSED = ("v_bank_q_2023_template", "v_aging_old_bank", "v_holdover_cheese_2022")


def copperfield() -> dict:
    """Marta turns on the reporting database's query history for June, close included (Worked scenario)."""
    c = es.copperfield()
    parsed = c["parsed_objects"]
    return {"objects": 41, "parsed": parsed, "observed_in_june": parsed - len(COPPERFIELD_UNUSED),
            "parsed_not_observed": list(COPPERFIELD_UNUSED), "macros_verified_by_owner": 2,
            "declared_in_bank_template": "ERP inventory valuation report -> covenant figure", "declared_agrees": True}


def scoreboard(graph=None, names=None, registry=None) -> dict:
    out = es.scoreboard(graph, names, registry)
    cv = coverage()
    rec = reconcile()
    con = contradictions()
    bc = board_chain()
    out["pipeline_files_table_level"] = f"{cv['table_level']} of {cv['data_moving']} data-moving files (parsed or observed)"
    out["pipeline_files_column_level"] = f"{cv['column_level']} of {cv['data_moving']} data-moving files"
    out["pipeline_files_unresolved"] = f"{cv['unresolved_not_yet_observed']} not yet observed (of 153); none guessed"
    out["table_edges_verified_by_trace"] = f"{rec['verified_by_trace']} of {rec['graph_edges']} graph edges"
    out["declared_edges_contradicted"] = f"{con['contradicted']} of {con['declared']}"
    out["inferred_edges_in_coverage"] = f"0 ({len(inferred_store()['edges'])} in the inferred store)"
    out["board_figure_lineage"] = (f"{bc['table_edges']} table / {bc['column_edges']} column edges, "
                                   f"{bc['table_edges_observed']} and {bc['column_edges_observed']} observed nightly; "
                                   f"plant extract {bc['plant_extract_targets_observed']} of {bc['plant_extract_targets']} targets observed")
    if graph is not None:
        a3 = a3_after_signature(graph, names, registry)
        out["agents_able_to_start"] = a3["after"]
        out["a3_blockers"] = a3["a3_after"]
    return out


def uncertainty_markdown() -> str:
    cv, rec, con, val, cal = coverage(), reconcile(), contradictions(), validation(), calibration()
    L = ["# Lineage with uncertainty (halden-kit ch14)", "",
         "Worked scenario. Runtime capture Mon 7 to Sun 20 June 2027. Inferred edges are in their own store and are "
         "not counted anywhere below except where the inferred store is reported.", "",
         f"Files with table-level lineage, parsed or observed: {cv['table_level']} of {cv['data_moving']} ({cv['table_level_pct']}%)",
         f"Files with column-level lineage: {cv['column_level']} of {cv['data_moving']} ({cv['column_level_pct']}%)",
         f"Unresolved on 28 May and not yet observed: {cv['unresolved_not_yet_observed']} (none guessed)", "",
         "| Band | Edges | Sampled | Correct | Wilson 95% |", "|---|---|---|---|---|"]
    for b in BANDS[:4]:
        x = val[b]
        L.append(f"| {b} | {rec['by_band'][b]} | {x['sampled']} | {x['correct']} | {x['wilson_95'][0]:.3f} to {x['wilson_95'][1]:.3f} |")
    L.append(f"| {BANDS[4]} | {rec['by_band'][BANDS[4]]} | (see calibration) | | |")
    L += ["", f"Declared edges: {con['declared']}; agree {con['agree']}; contradicted by a runtime trace {con['contradicted']}; "
              f"target absent {con['target_absent']}; not checkable {con['unchecked']}.",
          f"Stand-in proposals: {cal['proposed']}; scorable {cal['scorable']}; correct {cal['correct']}; "
          f"mean stated confidence {cal['mean_confidence']}; observed precision {cal['observed_precision']}.", ""]
    return "\n".join(L) + "\n"


def edges_csv() -> str:
    rows = reconcile()["rows"]
    lines = ["source,target,band,status,declared,runs,last_seen,superseded"]
    for (s, t), r in sorted(rows.items()):
        lines.append(f'"{s}","{t}","{r["band"]}","{r["status"]}",{int(r["declared"])},{r["runs"]},{r["last_seen"] or ""},{int(r["superseded"])}')
    for e in inferred_store()["edges"]:
        lines.append(f'"{e.source}","{e.target}","{BANDS[4]}","inferred {e.confidence}",0,0,,0')
    return "\n".join(lines) + "\n"


def run_chapter(graph=None, names=None, registry=None) -> dict:
    fc = first_contradiction()
    return {
        "window": [WINDOW[0].isoformat(), WINDOW[-1].isoformat()],
        "run_summary": run_summary(),
        "hash_comparison": hash_comparison(),
        "event_check": event_check(),
        "coverage": coverage(),
        "parsed_vs_observed": {k: x for k, x in parsed_vs_observed().items() if k != "rows"},
        "parsed_vs_observed_rows": parsed_vs_observed()["rows"][:6],
        "reconcile": {k: x for k, x in reconcile().items() if k != "rows"},
        "declared": declared_summary(),
        "contradictions": {k: x for k, x in contradictions().items() if k != "lists"},
        "first_contradiction": {k: x for k, x in fc.items() if k != "events"},
        "inferred_store": {"edges": len(inferred_store()["edges"]), "files_with_proposals": inferred_store()["files_with_proposals"],
                           "abstentions": inferred_store()["abstentions"]},
        "validation": validation(),
        "calibration": calibration(),
        "board_chain": board_chain(),
        "p19_writers": p19_writers(),
        "a3": a3_after_signature(graph, names, registry) if graph is not None else None,
        "copperfield": copperfield(),
        "scoreboard": scoreboard(graph, names, registry),
    }

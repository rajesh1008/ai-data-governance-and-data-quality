"""Deterministic lineage parsing with explicit edge status.

Every edge carries one of three statuses (see the book's terminology register):

* ``parsed``   derived deterministically from code by this parser;
* ``inferred`` proposed by a model or heuristic, with a confidence, never trusted alone;
* ``verified`` confirmed by a steward or by a runtime trace.

Constructs the parser cannot resolve (dynamic SQL, procedures that build table
names at run time) are reported as *unresolved* rather than guessed.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Iterable

import sqlglot
from sqlglot import exp

from . import EDGE_STATUSES

DYNAMIC_SQL = re.compile(r"\b(sp_executesql|EXECUTE\s+IMMEDIATE|EXEC\s*\(|EXEC\s+@)\b", re.I)


@dataclass(frozen=True)
class Edge:
    source: str
    target: str
    level: str  # "table" or "column"
    status: str
    evidence: str
    confidence: float | None = None

    def __post_init__(self) -> None:
        if self.status not in EDGE_STATUSES:
            raise ValueError(f"unknown edge status {self.status!r}")
        if self.status == "inferred" and self.confidence is None:
            raise ValueError("an inferred edge must carry a confidence")
        if self.status == "parsed" and self.confidence is not None:
            raise ValueError("a parsed edge is deterministic and carries no confidence")


@dataclass
class ParseResult:
    file: str
    edges: list[Edge] = field(default_factory=list)
    unresolved: list[str] = field(default_factory=list)


def _target_of(stmt: exp.Expression) -> str | None:
    if isinstance(stmt, exp.Create):
        t = stmt.this
        if isinstance(t, exp.Schema):
            t = t.this
        return t.name if isinstance(t, exp.Table) else None
    if isinstance(stmt, exp.Insert):
        t = stmt.this
        if isinstance(t, exp.Schema):
            t = t.this
        return t.name if isinstance(t, exp.Table) else None
    return None


def _select_of(stmt: exp.Expression) -> exp.Select | None:
    node = stmt.expression if isinstance(stmt, (exp.Create, exp.Insert)) else stmt
    return node if isinstance(node, exp.Select) else (node.find(exp.Select) if node else None)


def parse_sql(text: str, file: str = "<string>", dialect: str = "sqlite") -> ParseResult:
    """Parse one SQL file into table- and column-level edges marked ``parsed``."""
    result = ParseResult(file=file)
    if DYNAMIC_SQL.search(text):
        result.unresolved.append(f"{file}: dynamic SQL (target built at run time)")
        return result
    try:
        statements = sqlglot.parse(text, read=dialect)
    except sqlglot.errors.ParseError as err:  # pragma: no cover - reported, not raised
        result.unresolved.append(f"{file}: parse error {err.__class__.__name__}")
        return result
    for stmt in filter(None, statements):
        target = _target_of(stmt)
        select = _select_of(stmt)
        if not target or select is None:
            continue
        ctes = {c.alias_or_name for c in stmt.find_all(exp.CTE)}
        alias_to_table: dict[str, str] = {}
        for tbl in select.find_all(exp.Table):
            if tbl.name in ctes:
                continue
            alias_to_table[tbl.alias_or_name] = tbl.name
            alias_to_table[tbl.name] = tbl.name
        for src in sorted(set(alias_to_table.values())):
            result.edges.append(Edge(src, target, "table", "parsed", file))
        for proj in select.expressions:
            out_col = proj.alias_or_name
            for col in proj.find_all(exp.Column):
                tbl = alias_to_table.get(col.table) if col.table else (
                    next(iter(set(alias_to_table.values()))) if len(set(alias_to_table.values())) == 1 else None)
                if tbl is None:
                    result.unresolved.append(f"{file}: ambiguous column {col.sql()} in {target}.{out_col}")
                    continue
                result.edges.append(Edge(f"{tbl}.{col.name}", f"{target}.{out_col}", "column", "parsed", file))
    return result


class LineageGraph:
    def __init__(self, edges: Iterable[Edge] = ()) -> None:
        self.edges: list[Edge] = []
        self._up: dict[str, set[Edge]] = defaultdict(set)
        for e in edges:
            self.add(e)

    def add(self, edge: Edge) -> None:
        self.edges.append(edge)
        self._up[edge.target].add(edge)

    def upstream(self, node: str, level: str = "table") -> list[Edge]:
        seen: set[Edge] = set()
        stack = [node]
        while stack:
            n = stack.pop()
            for e in self._up.get(n, ()):
                if e.level == level and e not in seen:
                    seen.add(e)
                    stack.append(e.source)
        return sorted(seen, key=lambda e: (e.target, e.source))

    def status_counts(self, level: str | None = None) -> dict[str, int]:
        counts = {s: 0 for s in EDGE_STATUSES}
        for e in self.edges:
            if level is None or e.level == level:
                counts[e.status] += 1
        return counts

    def to_dot(self, level: str = "table") -> str:
        style = {"parsed": 'color="#0F766E" penwidth=2',
                 "inferred": 'color="#4338CA" style=dashed penwidth=2',
                 "verified": 'color="#1D4ED8" style=bold penwidth=3'}
        lines = ["digraph lineage {", "  rankdir=LR; node [shape=box fontname=\"IBM Plex Sans\"];"]
        for e in self.edges:
            if e.level == level:
                lines.append(f'  "{e.source}" -> "{e.target}" [{style[e.status]} label="{e.status}"];')
        lines.append("}")
        return "\n".join(lines)


def parse_directory(path: Path | str, dialect: str = "sqlite") -> tuple[LineageGraph, list[str]]:
    graph = LineageGraph()
    unresolved: list[str] = []
    for f in sorted(Path(path).glob("*.sql")):
        r = parse_sql(f.read_text(), file=f.name, dialect=dialect)
        for e in r.edges:
            graph.add(e)
        unresolved.extend(r.unresolved)
    return graph, unresolved


def edge_dicts(edges: Iterable[Edge]) -> list[dict]:
    return [asdict(e) for e in edges]

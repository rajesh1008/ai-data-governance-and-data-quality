"""Definitions as data, and a deterministic definition-conflict detector.

A definition is recorded with the attributes that make two figures with the same
name differ in practice: formula, filters, grain, time basis, calendar and unit.
Two definitions conflict when any of those attributes differ after
normalisation; the detector reports *which* attributes, because the reason for a
conflict decides who must resolve it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict

COMPARED = ("formula", "filters", "grain", "time_basis", "calendar", "unit")


def _norm(text: str) -> str:
    text = re.sub(r"\s+", " ", text.strip().lower())
    return text.replace("( ", "(").replace(" )", ")")


@dataclass(frozen=True)
class Definition:
    concept: str
    definition_id: str
    formula: str
    filters: tuple[str, ...] = ()
    grain: str = ""
    time_basis: str = ""
    calendar: str = "gregorian"
    unit: str = "USD"
    owner: str | None = None
    users: tuple[str, ...] = ()
    source: str = ""
    status: str = "in conflict"  # or "approved"

    def normalised(self) -> dict[str, object]:
        return {
            "formula": _norm(self.formula),
            "filters": tuple(sorted(_norm(f) for f in self.filters)),
            "grain": _norm(self.grain),
            "time_basis": _norm(self.time_basis),
            "calendar": _norm(self.calendar),
            "unit": _norm(self.unit),
        }


@dataclass
class ConflictRecord:
    concept: str
    definitions: list[str]
    differing_attributes: dict[str, list[str]] = field(default_factory=dict)
    owners_named: dict[str, str | None] = field(default_factory=dict)
    decision_needed_from: str = ""
    consequence: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


def compare(a: Definition, b: Definition) -> dict[str, tuple[object, object]]:
    na, nb = a.normalised(), b.normalised()
    return {k: (na[k], nb[k]) for k in COMPARED if na[k] != nb[k]}


def conflict_record(defs: list[Definition], consequence: str = "") -> ConflictRecord | None:
    """Return a conflict record if any pair of definitions of one concept differ."""
    if len({d.concept for d in defs}) != 1:
        raise ValueError("conflict records compare definitions of a single concept")
    diffs: dict[str, set[str]] = {}
    for i, a in enumerate(defs):
        for b in defs[i + 1:]:
            for attr in compare(a, b):
                diffs.setdefault(attr, set()).update({a.definition_id, b.definition_id})
    if not diffs:
        return None
    owners = {d.definition_id: d.owner for d in defs}
    who = "the named owner of the concept" if all(owners.values()) else (
        "the accountable executive, because at least one definition has no owner")
    return ConflictRecord(
        concept=defs[0].concept,
        definitions=[d.definition_id for d in defs],
        differing_attributes={k: sorted(v) for k, v in sorted(diffs.items())},
        owners_named=owners,
        decision_needed_from=who,
        consequence=consequence,
    )


def inventory_definitions() -> list[Definition]:
    """The two definitions of 'inventory value' behind the Chapter 1 board pack."""
    return [
        Definition(
            concept="group inventory value", definition_id="INV-FIN-Q",
            formula="sum(qty * std_cost_usd) - eo_reserve_usd + in_transit_adj_usd",
            filters=("special_stock_ind <> 'K'", "exclude stor_loc 'CNSG' at P19"),
            grain="group, quarter", time_basis="quarter-end close snapshot (2026-09-30)",
            owner="Walt Brubaker (Director of Manufacturing Finance)",
            users=("CFO", "audit committee"), source="rpt_board_inventory",
        ),
        Definition(
            concept="group inventory value", definition_id="INV-COPILOT",
            formula="sum(qty * std_cost_usd)",
            filters=("special_stock_ind <> 'K'",),
            grain="group", time_basis="latest daily snapshot at time of question",
            owner=None, users=("operations analyst via BI copilot",), source="wh_inv_snapshot_daily",
        ),
    ]

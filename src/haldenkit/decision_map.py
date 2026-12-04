"""Decision-to-data map: the Chapter 1 artefact that starts with the decision, not the table."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DecisionRow:
    decision: str
    decided_by: str
    figure: str
    definition_id: str | None
    definition_owner: str | None
    sources: list[str] = field(default_factory=list)
    lineage_status: str = "unknown"   # unknown / parsed / verified / partly inferred
    consequence_if_wrong: str = ""

    @property
    def governed(self) -> bool:
        return bool(self.definition_id and self.definition_owner and self.lineage_status in {"parsed", "verified"})


def to_markdown(rows: list[DecisionRow]) -> str:
    head = "| Decision | Decided by | Figure | Definition | Owner | Lineage | Governed | If wrong |\n|---|---|---|---|---|---|---|---|"
    body = [
        f"| {r.decision} | {r.decided_by} | {r.figure} | {r.definition_id or 'none'} | "
        f"{r.definition_owner or 'none'} | {r.lineage_status} | {'yes' if r.governed else 'no'} | {r.consequence_if_wrong} |"
        for r in rows
    ]
    return "\n".join([head, *body])


def halden_q3_map() -> list[DecisionRow]:
    return [
        DecisionRow("Accept Q3 inventory balance for the 10-Q", "CFO, audit committee", "group net inventory",
                    "INV-FIN-Q", "Walt Brubaker", ["rpt_board_inventory"], "parsed",
                    "misstatement; disclosure-controls finding"),
        DecisionRow("Answer an ad hoc board question on inventory", "COO via BI copilot", "inventory value",
                    None, None, ["wh_inv_snapshot_daily"], "unknown",
                    "a second figure in the same pack"),
        DecisionRow("Set Q4 production plan at P19", "plant manager P19", "on-hand owned stock",
                    None, None, ["ext_P19_onhand (built by sp_refresh_plant_extract)"], "unknown",
                    "over-production against vendor-owned stock"),
    ]

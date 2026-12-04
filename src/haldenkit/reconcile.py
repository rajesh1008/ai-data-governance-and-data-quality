"""Chapter 1: trace two inventory figures and build the reconciliation bridge."""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .fixtures import QUARTER_END, LATER_SNAPSHOT
from .lineage import DYNAMIC_SQL


@dataclass(frozen=True)
class Bridge:
    finance_figure_usd: float
    copilot_figure_usd: float
    timing_usd: float          # copilot read a later snapshot than quarter end
    consigned_cnsg_usd: float  # vendor stock at P19 marked by storage location, not by 'K'
    eo_reserve_usd: float      # finance reports net of excess-and-obsolete reserve
    in_transit_usd: float      # finance adds goods in transit from a manual adjustment

    @property
    def explained_gap_usd(self) -> float:
        return self.timing_usd + self.consigned_cnsg_usd + self.eo_reserve_usd - self.in_transit_usd

    @property
    def unexplained_usd(self) -> float:
        return round(self.copilot_figure_usd - self.finance_figure_usd - self.explained_gap_usd, 2) + 0.0


def run_pipelines(db: Path | str, pipeline_dir: Path | str) -> list[str]:
    """Execute every parseable pipeline in order; return the files skipped as dynamic."""
    con = sqlite3.connect(db)
    skipped = []
    for f in sorted(Path(pipeline_dir).glob("*.sql")):
        text = f.read_text()
        if DYNAMIC_SQL.search(text):
            skipped.append(f.name)
            continue
        # idempotent re-runs: drop whatever this file creates before creating it again
        for kind, name in re.findall(r"CREATE\s+(TABLE|VIEW)\s+(\w+)", text, flags=re.I):
            con.execute(f"DROP {kind.upper()} IF EXISTS {name}")
        con.executescript(text)
    con.commit()
    con.close()
    return skipped


def bridge(db: Path | str, *, rerun_copilot: bool = False) -> Bridge:
    """Bridge the finance figure to the copilot figure.

    By default the copilot figure is the answer recorded in its query log. With
    rerun_copilot=True the logged SQL is executed again against the current data,
    which is what the Chapter 1 failure injection needs after the data changes."""
    con = sqlite3.connect(db)
    q = lambda sql, *a: con.execute(sql, a).fetchone()[0] or 0.0  # noqa: E731
    finance = q("SELECT group_net_inventory_usd FROM rpt_board_inventory")
    if rerun_copilot:
        copilot = q(q("SELECT generated_sql FROM copilot_query_log ORDER BY asked_at LIMIT 1"))
    else:
        copilot = q("SELECT answer_usd FROM copilot_query_log ORDER BY asked_at LIMIT 1")
    excl_k = "special_stock_ind <> 'K'"
    later = q(f"SELECT SUM(qty*std_cost_usd) FROM wh_inv_snapshot_daily WHERE snapshot_date=? AND {excl_k}", LATER_SNAPSHOT)
    q_end = q(f"SELECT SUM(qty*std_cost_usd) FROM wh_inv_snapshot_daily WHERE snapshot_date=? AND {excl_k}", QUARTER_END)
    cnsg = q("SELECT SUM(qty*std_cost_usd) FROM wh_inv_snapshot_daily WHERE snapshot_date=? AND plant_id='P19' AND stor_loc='CNSG'", QUARTER_END)
    reserve = q("SELECT SUM(eo_reserve_usd) FROM wh_inv_reserve WHERE period_end=?", QUARTER_END)
    transit = q("SELECT SUM(amount_usd) FROM fin_manual_adjustment WHERE adj_type='IN_TRANSIT_ADD' AND period_end=?", QUARTER_END)
    con.close()
    return Bridge(round(finance, 2), round(copilot, 2), round(later - q_end, 2), round(cnsg, 2),
                  round(reserve, 2), round(transit, 2))


def find_unfiltered_flags(db: Path | str) -> list[tuple[str, str, int]]:
    """Failure-injection helper: list (plant, stor_loc, lines) where storage locations other than
    the standard '0001' hold stock that the 'K' filter does not catch."""
    con = sqlite3.connect(db)
    rows = con.execute(
        "SELECT plant_id, stor_loc, COUNT(*) FROM wh_inv_snapshot_daily "
        "WHERE snapshot_date=? AND special_stock_ind<>'K' AND stor_loc<>'0001' "
        "GROUP BY plant_id, stor_loc ORDER BY plant_id", (QUARTER_END,)).fetchall()
    con.close()
    return rows

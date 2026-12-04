"""Failure injections used by the Try It Yourself tutorials."""
from __future__ import annotations

import sqlite3
from pathlib import Path


def consignment_by_location(db: Path | str, plant_id: str = "P24") -> int:
    """Chapter 1: make *plant_id* mark its consigned stock the way the acquired Saltillo ERP does,
    with storage location 'CNSG' and a blank special-stock flag, so that a filter on
    special_stock_ind = 'K' no longer catches it. Returns the number of rows changed."""
    con = sqlite3.connect(db)
    n = con.execute(
        "UPDATE wh_inv_snapshot_daily SET stor_loc = 'CNSG', special_stock_ind = '' "
        "WHERE plant_id = ? AND special_stock_ind = 'K'", (plant_id,)).rowcount
    con.commit()
    con.close()
    return n

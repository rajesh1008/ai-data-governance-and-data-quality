"""Deterministic synthetic fixtures for Halden Manufacturing.

The generator is seeded, so every reader who runs it gets the same database and
the same figures that are printed in the book. Assumptions are deliberately
simple and disclosed here rather than hidden:

* 26 plants, 40 ERP instances (some plants run two or three instances after
  acquisitions), 11 charts of accounts.
* Each plant stocks 520 materials. Quantities and standard costs are drawn from
  log-normal distributions scaled so that group gross inventory lands near
  eight hundred million US dollars, about one eighth of revenue, a plausible
  ratio for an industrial components maker. This is an illustrative
  assumption, not a benchmark.
* Vendor-owned consignment stock is marked with special_stock_ind = 'K' in
  every plant except plant P19 (Saltillo), an acquisition whose ERP marks it
  with storage location 'CNSG' instead. That inconsistency is the Chapter 1
  failure injection.
"""
from __future__ import annotations

import random
import sqlite3
from dataclasses import dataclass
from pathlib import Path

SEED = 20261028
QUARTER_END = "2026-09-30"
LATER_SNAPSHOT = "2026-10-05"

PLANTS = [
    # plant_id, name, state/country, region, acquired (year or None)
    ("P01", "Milwaukee", "WI", "Midwest", None),
    ("P02", "Racine", "WI", "Midwest", None),
    ("P03", "Kenosha", "WI", "Midwest", None),
    ("P04", "Waukesha", "WI", "Midwest", None),
    ("P05", "Rockford", "IL", "Midwest", 2009),
    ("P06", "Peoria", "IL", "Midwest", 2009),
    ("P07", "Fort Wayne", "IN", "Midwest", 2011),
    ("P08", "Toledo", "OH", "Midwest", 2011),
    ("P09", "Dayton", "OH", "Midwest", 2013),
    ("P10", "Grand Rapids", "MI", "Midwest", 2013),
    ("P11", "Cedar Rapids", "IA", "Midwest", 2014),
    ("P12", "Wichita", "KS", "Midwest", 2015),
    ("P13", "Tulsa", "OK", "South", 2015),
    ("P14", "Monterrey", "NL", "Mexico", 2016),
    ("P15", "Chattanooga", "TN", "South", 2016),
    ("P16", "Huntsville", "AL", "South", 2017),
    ("P17", "Greenville", "SC", "South", 2017),
    ("P18", "Shreveport", "LA", "South", 2018),
    ("P19", "Saltillo", "CO", "Mexico", 2019),
    ("P20", "Ciudad Juarez", "CH", "Mexico", 2019),
    ("P21", "Little Rock", "AR", "South", 2020),
    ("P22", "Jackson", "MS", "South", 2021),
    ("P23", "Lexington", "KY", "South", 2021),
    ("P24", "Querétaro", "QT", "Mexico", 2022),
    ("P25", "San Antonio", "TX", "South", 2023),
    ("P26", "Fort Smith", "AR", "South", 2024),
]


@dataclass(frozen=True)
class KitPaths:
    root: Path

    @property
    def db(self) -> Path:
        return self.root / "halden.sqlite"


def _instances() -> list[tuple[str, str, str]]:
    """Return (instance_id, plant_id, chart_of_accounts) for 40 instances."""
    rng = random.Random(SEED + 1)
    coas = [f"COA{n:02d}" for n in range(1, 12)]
    rows = []
    n = 1
    for plant_id, *_ in PLANTS:
        rows.append((f"HAL-ERP-{n:02d}", plant_id, coas[(n - 1) % 11]))
        n += 1
    # 14 extra instances on acquired plants (legacy systems still live)
    extra_plants = [p[0] for p in PLANTS if p[4] is not None]
    rng.shuffle(extra_plants)
    for plant_id in extra_plants[:14]:
        rows.append((f"HAL-ERP-{n:02d}", plant_id, coas[rng.randrange(11)]))
        n += 1
    return rows


def build(root: Path | str, *, materials_per_plant: int = 520) -> KitPaths:
    """Create the SQLite fixture database under *root* and return its paths."""
    paths = KitPaths(Path(root))
    paths.root.mkdir(parents=True, exist_ok=True)
    if paths.db.exists():
        paths.db.unlink()
    rng = random.Random(SEED)
    con = sqlite3.connect(paths.db)
    cur = con.cursor()
    cur.executescript(
        """
        CREATE TABLE ref_plant (plant_id TEXT PRIMARY KEY, plant_name TEXT, state TEXT,
            region TEXT, acquired_year INTEGER);
        CREATE TABLE ref_erp_instance (instance_id TEXT PRIMARY KEY, plant_id TEXT, coa_id TEXT);
        CREATE TABLE wh_inv_snapshot_daily (
            snapshot_date TEXT, instance_id TEXT, plant_id TEXT, material_id TEXT,
            stor_loc TEXT, special_stock_ind TEXT, qty REAL, std_cost_usd REAL);
        CREATE TABLE wh_inv_reserve (period_end TEXT, plant_id TEXT, eo_reserve_usd REAL);
        CREATE TABLE fin_manual_adjustment (period_end TEXT, plant_id TEXT, adj_type TEXT,
            amount_usd REAL, entered_by TEXT, note TEXT);
        CREATE TABLE copilot_query_log (asked_at TEXT, asked_by_role TEXT, question TEXT,
            generated_sql TEXT, answer_usd REAL);
        """
    )
    cur.executemany("INSERT INTO ref_plant VALUES (?,?,?,?,?)", PLANTS)
    instances = _instances()
    cur.executemany("INSERT INTO ref_erp_instance VALUES (?,?,?)", instances)
    primary_instance = {p: i for i, p, _ in instances[:26]}

    rows = []
    for plant_id, *_ in PLANTS:
        inst = primary_instance[plant_id]
        for m in range(materials_per_plant):
            material = f"M{m:05d}"
            std_cost = round(rng.lognormvariate(3.6, 1.0), 2)
            qty_q = round(rng.lognormvariate(6.35, 1.1))
            # consignment: about 6% of lines are vendor-owned stock held on site
            consigned = rng.random() < 0.06
            if consigned and plant_id == "P19":
                stor_loc, ssi = "CNSG", ""  # the acquired ERP's convention
            elif consigned:
                stor_loc, ssi = "0001", "K"
            else:
                stor_loc, ssi = "0001", ""
            rows.append((QUARTER_END, inst, plant_id, material, stor_loc, ssi, qty_q, std_cost))
            # five days later: consumption and receipts move quantities a little
            drift = rng.gauss(1.03, 0.05)
            rows.append((LATER_SNAPSHOT, inst, plant_id, material, stor_loc, ssi,
                         max(0, round(qty_q * drift)), std_cost))
    cur.executemany("INSERT INTO wh_inv_snapshot_daily VALUES (?,?,?,?,?,?,?,?)", rows)

    reserves = []
    for plant_id, *_ in PLANTS:
        gross = cur.execute(
            "SELECT SUM(qty*std_cost_usd) FROM wh_inv_snapshot_daily WHERE plant_id=? "
            "AND snapshot_date=? AND special_stock_ind<>'K' AND stor_loc<>'CNSG'",
            (plant_id, QUARTER_END),
        ).fetchone()[0]
        reserves.append((QUARTER_END, plant_id, round(gross * rng.uniform(0.03, 0.07), 2)))
    cur.executemany("INSERT INTO wh_inv_reserve VALUES (?,?,?)", reserves)

    cur.executemany(
        "INSERT INTO fin_manual_adjustment VALUES (?,?,?,?,?,?)",
        [
            (QUARTER_END, "P19", "EXCLUDE_STORLOC", 0.0, "plant controller P19",
             "Exclude stor_loc CNSG (vendor consignment, legacy ERP convention)"),
            (QUARTER_END, "P14", "IN_TRANSIT_ADD", 6_850_000.00, "plant controller P14",
             "Intercompany goods shipped from P20 not yet goods-receipted at P14"),
        ],
    )
    copilot_sql = (
        "SELECT SUM(qty * std_cost_usd) AS inventory_value FROM wh_inv_snapshot_daily "
        "WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM wh_inv_snapshot_daily) "
        "AND special_stock_ind <> 'K'"
    )
    answer = cur.execute(copilot_sql).fetchone()[0]
    cur.execute(
        "INSERT INTO copilot_query_log VALUES (?,?,?,?,?)",
        ("2026-10-06T09:14:00", "operations analyst",
         "What is total group inventory value at the end of Q3?", copilot_sql, round(answer, 2)),
    )
    con.commit()
    con.close()
    return paths

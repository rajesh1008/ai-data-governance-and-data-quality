-- Owner: group finance systems. Quarter-end on-hand inventory, Halden-owned stock only.
CREATE TABLE stg_inventory_q_end AS
SELECT s.plant_id, s.material_id, s.stor_loc, s.special_stock_ind, s.qty, s.std_cost_usd,
       s.qty * s.std_cost_usd AS gross_value_usd
FROM wh_inv_snapshot_daily AS s
WHERE s.snapshot_date = '2026-09-30'
  AND s.special_stock_ind <> 'K';

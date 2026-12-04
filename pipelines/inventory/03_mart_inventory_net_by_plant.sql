-- Net inventory by plant: owned gross value less excess-and-obsolete reserve, plus in-transit adjustments.
CREATE TABLE mart_inventory_net_by_plant AS
SELECT o.plant_id,
       SUM(o.gross_value_usd) AS owned_gross_usd,
       MAX(r.eo_reserve_usd) AS eo_reserve_usd,
       COALESCE(MAX(t.amount_usd), 0) AS in_transit_adj_usd,
       SUM(o.gross_value_usd) - MAX(r.eo_reserve_usd) + COALESCE(MAX(t.amount_usd), 0) AS net_inventory_usd
FROM int_inventory_owned AS o
JOIN wh_inv_reserve AS r ON r.plant_id = o.plant_id AND r.period_end = '2026-09-30'
LEFT JOIN fin_manual_adjustment AS t
  ON t.plant_id = o.plant_id AND t.adj_type = 'IN_TRANSIT_ADD' AND t.period_end = '2026-09-30'
GROUP BY o.plant_id;

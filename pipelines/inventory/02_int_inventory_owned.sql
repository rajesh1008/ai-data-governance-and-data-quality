-- Applies plant exclusions entered by plant controllers on the adjustments tab.
CREATE TABLE int_inventory_owned AS
SELECT g.plant_id, g.material_id, g.gross_value_usd
FROM stg_inventory_q_end AS g
LEFT JOIN fin_manual_adjustment AS a
  ON a.plant_id = g.plant_id AND a.adj_type = 'EXCLUDE_STORLOC' AND a.period_end = '2026-09-30'
WHERE NOT (a.plant_id IS NOT NULL AND g.stor_loc = 'CNSG');

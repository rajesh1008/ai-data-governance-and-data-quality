-- Figure reported to the audit committee: group net inventory at quarter end.
CREATE VIEW rpt_board_inventory AS
SELECT SUM(net_inventory_usd) AS group_net_inventory_usd
FROM mart_inventory_net_by_plant;

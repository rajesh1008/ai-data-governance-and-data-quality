-- Legacy stored procedure from the 2019 acquisition. The target table name is built at run time,
-- so no parser can know which table it writes without reading the configuration it is called with.
CREATE PROCEDURE sp_refresh_plant_extract(@plant VARCHAR(3)) AS
BEGIN
  DECLARE @sql NVARCHAR(400) = 'INSERT INTO ext_' + @plant + '_onhand SELECT * FROM wh_inv_snapshot_daily WHERE plant_id = ''' + @plant + '''';
  EXEC sp_executesql @sql;
END;

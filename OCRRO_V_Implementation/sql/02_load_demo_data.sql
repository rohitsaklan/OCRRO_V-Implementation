-- Demo data only. Generates 2,000 customers and 100,000 orders.
-- Run while connected as OCRRO_TEST. Re-running truncates and reloads.
TRUNCATE TABLE ocrro_orders;
TRUNCATE TABLE ocrro_customers;
INSERT INTO ocrro_customers(customer_id, customer_name, region, segment)
SELECT level,
       'Customer_' || TO_CHAR(level),
       CASE MOD(level, 5) WHEN 0 THEN 'NORTH' WHEN 1 THEN 'SOUTH'
            WHEN 2 THEN 'EAST' WHEN 3 THEN 'WEST' ELSE 'CENTRAL' END,
       CASE MOD(level, 3) WHEN 0 THEN 'SMALL' WHEN 1 THEN 'MEDIUM' ELSE 'LARGE' END
FROM dual CONNECT BY level <= 2000;
INSERT INTO ocrro_orders(order_id, customer_id, order_date, status, amount)
SELECT level,
       MOD(level * 37, 2000) + 1,
       DATE '2022-01-01' + MOD(level * 13, 1460),
       CASE MOD(level, 4) WHEN 0 THEN 'NEW' WHEN 1 THEN 'SHIPPED'
            WHEN 2 THEN 'CLOSED' ELSE 'CANCELLED' END,
       ROUND(MOD(level * 7919, 100000) / 100, 2)
FROM dual CONNECT BY level <= 100000;
COMMIT;
BEGIN
  DBMS_STATS.GATHER_TABLE_STATS(USER, 'OCRRO_CUSTOMERS', cascade => TRUE);
  DBMS_STATS.GATHER_TABLE_STATS(USER, 'OCRRO_ORDERS', cascade => TRUE);
END;
/

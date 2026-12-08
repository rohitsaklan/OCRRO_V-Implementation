from pathlib import Path
import sys

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR / "src"))

from db import connect


with connect() as conn:
    with conn.cursor() as cur:
        print("Step 1: Clearing demo tables...")
        cur.execute("TRUNCATE TABLE ocrro_orders")
        cur.execute("TRUNCATE TABLE ocrro_customers")

        print("Step 2: Loading 2,000 customers...")
        cur.execute("""
            INSERT INTO ocrro_customers
                (customer_id, customer_name, region, segment)
            SELECT level,
                   'Customer_' || TO_CHAR(level),
                   CASE MOD(level, 5)
                       WHEN 0 THEN 'NORTH'
                       WHEN 1 THEN 'SOUTH'
                       WHEN 2 THEN 'EAST'
                       WHEN 3 THEN 'WEST'
                       ELSE 'CENTRAL'
                   END,
                   CASE MOD(level, 3)
                       WHEN 0 THEN 'SMALL'
                       WHEN 1 THEN 'MEDIUM'
                       ELSE 'LARGE'
                   END
            FROM dual
            CONNECT BY level <= 2000
        """)
        print("Customers inserted:", cur.rowcount)

        print("Step 3: Loading 100,000 orders...")
        cur.execute("""
            INSERT INTO ocrro_orders
                (order_id, customer_id, order_date, status, amount)
            SELECT level,
                   MOD(level * 37, 2000) + 1,
                   DATE '2022-01-01' + MOD(level * 13, 1460),
                   CASE MOD(level, 4)
                       WHEN 0 THEN 'NEW'
                       WHEN 1 THEN 'SHIPPED'
                       WHEN 2 THEN 'CLOSED'
                       ELSE 'CANCELLED'
                   END,
                   ROUND(MOD(level * 7919, 100000) / 100, 2)
            FROM dual
            CONNECT BY level <= 100000
        """)
        print("Orders inserted:", cur.rowcount)

    conn.commit()
    print("Data committed successfully.")

    with conn.cursor() as cur:
        print("Step 4: Gathering optimizer statistics...")
        cur.execute("""
            BEGIN
                DBMS_STATS.GATHER_TABLE_STATS(
                    ownname => USER,
                    tabname => 'OCRRO_CUSTOMERS',
                    cascade => TRUE
                );
                DBMS_STATS.GATHER_TABLE_STATS(
                    ownname => USER,
                    tabname => 'OCRRO_ORDERS',
                    cascade => TRUE
                );
            END;
        """)
    conn.commit()

    print("Optimizer statistics gathered successfully.")

print("Demo data loading completed.")
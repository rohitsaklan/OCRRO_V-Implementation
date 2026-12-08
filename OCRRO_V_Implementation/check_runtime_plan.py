import oracledb
from src.config import ORACLE_USER, ORACLE_PASSWORD, ORACLE_DSN

sql = """
SELECT /*+ GATHER_PLAN_STATISTICS */
       c.region,
       COUNT(*) AS order_count,
       SUM(o.amount) AS total_amount
FROM ocrro_orders o
JOIN ocrro_customers c
  ON c.customer_id = o.customer_id
WHERE o.order_date >= DATE '2024-01-01'
  AND o.order_date < DATE '2025-01-01'
GROUP BY c.region
"""

with oracledb.connect(
    user=ORACLE_USER,
    password=ORACLE_PASSWORD,
    dsn=ORACLE_DSN
) as connection:
    with connection.cursor() as cursor:
        cursor.execute(sql)
        rows = cursor.fetchall()
        print("Query result rows:", len(rows))

        cursor.execute("""
            SELECT *
            FROM TABLE(
                DBMS_XPLAN.DISPLAY_CURSOR(
                    NULL, NULL, 'ALLSTATS LAST'
                )
            )
        """)

        for row in cursor:
            print(row[0])
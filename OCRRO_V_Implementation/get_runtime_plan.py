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
) as conn:
    with conn.cursor() as cur:
        cur.execute(sql)
        print("Q1 result rows:", len(cur.fetchall()))
        sql_id = cur.statement

        cur.execute("""
            SELECT sql_id, child_number, plan_hash_value,
                   id, operation, options, object_name,
                   cardinality, last_output_rows,
                   last_cr_buffer_gets
            FROM SYS.V_$SQL_PLAN_STATISTICS_ALL
            WHERE sql_id = (
                SELECT prev_sql_id
                FROM SYS.V_$SESSION
                WHERE sid = SYS_CONTEXT('USERENV', 'SID')
            )
            ORDER BY child_number, id
        """)

        rows = cur.fetchall()
        print("Runtime plan rows:", len(rows))
        for row in rows:
            print(row)

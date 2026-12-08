import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from config import WORKLOAD
from db import connect

query = next(
    q for q in WORKLOAD
    if q["query_id"] == "Q2_customer_segment"
)

sql = query["variants"]["NESTED_LOOP_CANDIDATE"]

sql = sql.replace(
    "/*+ USE_NL(o) INDEX(o IDX_OCRRO_ORDERS_CUSTOMER) */",
    "/*+ GATHER_PLAN_STATISTICS USE_NL(o) "
    "INDEX(o IDX_OCRRO_ORDERS_CUSTOMER) */",
    1,
)

with connect() as conn:
    with conn.cursor() as cur:
        cur.execute(sql)
        rows = cur.fetchall()
        print("Rows returned:", len(rows))

        cur.execute("""
            SELECT *
            FROM TABLE(
                DBMS_XPLAN.DISPLAY_CURSOR(
                    NULL,
                    NULL,
                    'ALLSTATS LAST +PREDICATE'
                )
            )
        """)

        print("\nRuntime execution plan:")
        for row in cur:
            print(row[0])

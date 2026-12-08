import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from db import connect

sql_ids = [
    ("Q1_CBO", "6yxnuut0hn1ar"),
    ("Q1_INDEX", "fa0n3kpktqj50"),
    ("Q1_FULL_SCAN", "4w4hc1x23wbjn"),
    ("Q2_CBO", "7b41dchhpxf4b"),
    ("Q2_NESTED_LOOP", "7j93bxvupbqwy"),
    ("Q2_HASH_JOIN", "cr2czxy24n54y"),
]

output = Path("results") / "actual_execution_plans.txt"
output.parent.mkdir(parents=True, exist_ok=True)

with connect() as conn:
    with conn.cursor() as cur, output.open("w", encoding="utf-8") as f:
        for label, sql_id in sql_ids:
            f.write(f"\n{'=' * 80}\n{label} | SQL_ID={sql_id}\n{'=' * 80}\n")

            cur.execute("""
                SELECT child_number, plan_hash_value, id, operation,
                       options, object_owner, object_name, cardinality,
                       cost
                FROM v$sql_plan
                WHERE sql_id = :sql_id
                ORDER BY child_number, id
            """, sql_id=sql_id)

            rows = cur.fetchall()
            if not rows:
                f.write("No plan rows found in V$SQL_PLAN.\n")
                continue

            for row in rows:
                f.write(f"{row}\n")

print(f"Execution plans saved to: {output.resolve()}")

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from db import connect

sql_ids = [
    ("Q1_CBO", "6yxnuut0hn1ar"),
    ("Q1_INDEX", "fa0n3kpktqj50"),
    ("Q2_CBO", "7b41dchhpxf4b"),
    ("Q2_NESTED_LOOP", "7j93bxvupbqwy"),
    ("Q2_HASH_JOIN", "cr2czxy24n54y"),
]

with connect() as conn:
    with conn.cursor() as cur:
        for label, sql_id in sql_ids:
            print(f"\n--- {label}: {sql_id} ---")
            cur.execute("""
                SELECT child_number, plan_hash_value,
                       executions, rows_processed,
                       buffer_gets, disk_reads,
                       elapsed_time, is_bind_sensitive,
                       is_bind_aware
                FROM v$sql
                WHERE sql_id = :sql_id
                ORDER BY child_number
            """, sql_id=sql_id)

            rows = cur.fetchall()
            for row in rows:
                print(row)
            if not rows:
                print("Cursor not found in shared pool.")

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from db import connect

with connect() as conn:
    with conn.cursor() as cur:
        try:
            cur.execute("""
                SELECT plan_table_output
                FROM TABLE(
                    DBMS_XPLAN.DISPLAY_CURSOR(
                        '7j93bxvupbqwy',
                        0,
                        'TYPICAL'
                    )
                )
            """)
            for row in cur:
                print(row[0])
        except Exception as exc:
            print("DISPLAY_CURSOR access failed:", exc)

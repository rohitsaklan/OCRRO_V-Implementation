import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from db import connect

with connect() as conn:
    with conn.cursor() as cur:
        cur.execute("""
            SELECT table_name
            FROM user_tables
            WHERE table_name IN ('OCRRO_CUSTOMERS', 'OCRRO_ORDERS')
            ORDER BY table_name
        """)
        tables = cur.fetchall()

        for table in tables:
            print(table[0])

        if len(tables) != 2:
            print("WARNING: Expected both benchmark tables.")
        else:
            print("Both benchmark tables verified.")

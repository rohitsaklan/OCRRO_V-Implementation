import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from db import connect

with connect() as conn:
    with conn.cursor() as cur:
        for table in ("OCRRO_CUSTOMERS", "OCRRO_ORDERS"):
            cur.execute(f"SELECT COUNT(*) FROM {table}")
            count = cur.fetchone()[0]
            print(f"{table}: {count:,} rows")

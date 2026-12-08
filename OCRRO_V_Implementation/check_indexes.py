import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from db import connect

conn = connect()
try:
    cur = conn.cursor()

    cur.execute("""
        SELECT index_name, table_name, status
        FROM user_indexes
        WHERE index_name IN (
            'IDX_OCRRO_ORDERS_DATE',
            'IDX_OCRRO_ORDERS_CUSTOMER'
        )
        ORDER BY index_name
    """)
    print("Indexes:", cur.fetchall())

    cur.execute("SELECT COUNT(*) FROM OCRRO_CUSTOMERS")
    print("Customers:", cur.fetchone()[0])

    cur.execute("SELECT COUNT(*) FROM OCRRO_ORDERS")
    print("Orders:", cur.fetchone()[0])

    cur.close()
finally:
    conn.close()

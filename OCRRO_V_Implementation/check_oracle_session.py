import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from db import connect

conn = connect()
try:
    cur = conn.cursor()

    cur.execute("""
        SELECT
            SYS_CONTEXT('USERENV', 'SESSION_USER'),
            SYS_CONTEXT('USERENV', 'SERVICE_NAME')
        FROM dual
    """)
    print("Session:", cur.fetchone())

    cur.execute("""
        SELECT banner
        FROM v$version
        WHERE banner LIKE 'Oracle Database%'
    """)
    print("Database:", cur.fetchall())

    cur.close()
finally:
    conn.close()

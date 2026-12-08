import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from db import connect

conn = connect()
try:
    cur = conn.cursor()

    cur.execute("""
        SELECT privilege
        FROM session_privs
        WHERE privilege IN (
            'SELECT ANY DICTIONARY',
            'SELECT ANY TABLE'
        )
        ORDER BY privilege
    """)
    print("Relevant session privileges:", cur.fetchall())

    cur.execute("""
        SELECT name, value
        FROM v$parameter
        WHERE name IN (
            'statistics_level',
            'control_management_pack_access'
        )
        ORDER BY name
    """)
    print("Parameters:", cur.fetchall())

    cur.close()
finally:
    conn.close()

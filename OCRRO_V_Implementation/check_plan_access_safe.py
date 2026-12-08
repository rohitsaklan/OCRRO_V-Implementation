import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from db import connect

conn = connect()
try:
    cur = conn.cursor()
    cur.execute("""
        SELECT parameter, value
        FROM nls_session_parameters
        WHERE parameter IN ('NLS_DATE_FORMAT', 'NLS_TIMESTAMP_FORMAT')
        ORDER BY parameter
    """)
    print("Session parameters:", cur.fetchall())

    cur.execute("""
        SELECT privilege
        FROM session_privs
        ORDER BY privilege
    """)
    print("Session privileges:", cur.fetchall())

    cur.close()
finally:
    conn.close()

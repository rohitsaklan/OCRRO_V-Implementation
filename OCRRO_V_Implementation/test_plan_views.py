import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from db import connect

conn = connect()
try:
    cur = conn.cursor()

    tests = {
        "V$SQL": """
            SELECT sql_id, plan_hash_value
            FROM v$sql
            WHERE ROWNUM <= 5
        """,
        "V$SESSION": """
            SELECT username, status
            FROM v$session
            WHERE username = 'OCRRO_TEST'
        """,
        "V$SQL_PLAN": """
            SELECT sql_id, plan_hash_value
            FROM v$sql_plan
            WHERE ROWNUM <= 5
        """
    }

    for name, sql in tests.items():
        try:
            cur.execute(sql)
            print(f"{name}: ACCESS OK; sample rows = {cur.fetchmany(5)}")
        except Exception as exc:
            print(f"{name}: ACCESS FAILED; {exc}")

    cur.close()
finally:
    conn.close()

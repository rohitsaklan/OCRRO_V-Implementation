from src.config import ORACLE_USER, ORACLE_PASSWORD, ORACLE_DSN
import oracledb

with oracledb.connect(
    user=ORACLE_USER,
    password=ORACLE_PASSWORD,
    dsn=ORACLE_DSN
) as conn:
    with conn.cursor() as cur:
        cur.execute("""
            SELECT SYS_CONTEXT('USERENV', 'SESSION_USER'),
                   SYS_CONTEXT('USERENV', 'CON_NAME')
            FROM dual
        """)
        print("Session:", cur.fetchone())

        cur.execute("""
            SELECT COUNT(*)
            FROM SYS.V_$SQL_PLAN_STATISTICS_ALL
        """)
        print("Plan statistics view rows:", cur.fetchone()[0])

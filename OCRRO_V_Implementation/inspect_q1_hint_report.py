import oracledb
from src.config import ORACLE_USER, ORACLE_PASSWORD, ORACLE_DSN

sql_id = "8tcm4qrnqfdta"  # Q1 INDEX_CANDIDATE

def main():
    with oracledb.connect(
        user=ORACLE_USER,
        password=ORACLE_PASSWORD,
        dsn=ORACLE_DSN
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT *
                FROM TABLE(
                    DBMS_XPLAN.DISPLAY_CURSOR(
                        :sql_id,
                        0,
                        'ALLSTATS LAST +HINT_REPORT'
                    )
                )
            """, sql_id=sql_id)

            for row in cur:
                print(row[0])

if __name__ == "__main__":
    main()

from src.config import ORACLE_USER, ORACLE_PASSWORD, ORACLE_DSN
import oracledb

sql_id = "1wtpdw06v7hrk"  # Q2 NESTED_LOOP_CANDIDATE

with oracledb.connect(
    user=ORACLE_USER,
    password=ORACLE_PASSWORD,
    dsn=ORACLE_DSN
) as conn:
    with conn.cursor() as cur:
        cur.execute("""
            SELECT sql_id,
                   child_number,
                   id,
                   parent_id,
                   operation,
                   options,
                   object_name,
                   cardinality,
                   last_output_rows,
                   last_cr_buffer_gets,
                   other_tag
            FROM SYS.V_$SQL_PLAN_STATISTICS_ALL
            WHERE sql_id = :sql_id
            ORDER BY child_number, id
        """, sql_id=sql_id)

        columns = [d[0] for d in cur.description]
        print(" | ".join(columns))

        for row in cur:
            print(" | ".join(str(v) if v is not None else "" for v in row))

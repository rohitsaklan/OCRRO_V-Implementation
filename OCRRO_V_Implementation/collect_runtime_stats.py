import sys
import csv
import re
import time
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from config import WORKLOAD, RESULTS
from db import connect

RESULTS.mkdir(parents=True, exist_ok=True)

plan_file = RESULTS / "runtime_execution_plans.txt"
stats_file = RESULTS / "runtime_statistics.csv"

records = []

def add_statistics_hint(sql):
    # Merge with an existing Oracle hint if one is present.
    pattern = re.compile(
        r"(?is)\bSELECT\s*/\*\+(.*?)\*/"
    )
    match = pattern.search(sql)

    if match:
        hints = match.group(1).strip()
        replacement = (
            "SELECT /*+ GATHER_PLAN_STATISTICS " + hints + " */"
        )
        return sql[:match.start()] + replacement + sql[match.end():]

    return re.sub(
        r"(?i)\bSELECT\b",
        "SELECT /*+ GATHER_PLAN_STATISTICS */",
        sql,
        count=1
    )

with connect() as conn:
    with plan_file.open("w", encoding="utf-8") as pf:
        for query in WORKLOAD:
            qid = query["query_id"]

            for variant, original_sql in query["variants"].items():
                marker = re.sub(
                    r"[^A-Za-z0-9_]",
                    "_",
                    f"OCRROV_RUNTIME_{qid}_{variant}"
                )[:120]

                sql = add_statistics_hint(original_sql.rstrip().rstrip(";"))
                sql += f" /* {marker} */"

                print(f"Collecting runtime stats: {qid} / {variant}")

                started = datetime.now(timezone.utc).isoformat()
                start = time.perf_counter()

                try:
                    with conn.cursor() as cur:
                        cur.arraysize = 1000
                        cur.execute(sql)
                        rows = cur.fetchall()

                    elapsed_ms = round(
                        (time.perf_counter() - start) * 1000, 4
                    )

                    # Find the exact marked statement in the shared pool.
                    with conn.cursor() as cur:
                        cur.execute("""
                            SELECT sql_id, child_number, plan_hash_value
                            FROM (
                                SELECT sql_id, child_number, plan_hash_value
                                FROM v$sql
                                WHERE parsing_schema_name = USER
                                  AND INSTR(sql_text, :marker) > 0
                                ORDER BY last_active_time DESC
                            )
                            WHERE ROWNUM = 1
                        """, marker=marker)

                        cursor_info = cur.fetchone()

                    if not cursor_info:
                        raise RuntimeError(
                            "Marked SQL not found in V$SQL"
                        )

                    sql_id, child_number, plan_hash = cursor_info

                    # Read the last execution's actual row-source statistics.
                    with conn.cursor() as cur:
                        cur.execute("""
                            SELECT plan_table_output
                            FROM TABLE(
                                DBMS_XPLAN.DISPLAY_CURSOR(
                                    :sql_id,
                                    :child_number,
                                    'ALLSTATS LAST +PREDICATE'
                                )
                            )
                        """, sql_id=sql_id, child_number=child_number)

                        plan_lines = [r[0] for r in cur.fetchall()]

                    pf.write("\n" + "=" * 100 + "\n")
                    pf.write(f"{qid} | {variant}\n")
                    pf.write(f"Timestamp UTC: {started}\n")
                    pf.write(f"SQL ID: {sql_id}\n")
                    pf.write(f"Child number: {child_number}\n")
                    pf.write(f"Plan hash: {plan_hash}\n")
                    pf.write(f"Elapsed ms: {elapsed_ms}\n")
                    pf.write(f"Rows returned: {len(rows)}\n")
                    pf.write("=" * 100 + "\n")
                    pf.write("\n".join(plan_lines) + "\n")

                    records.append({
                        "timestamp_utc": started,
                        "query_id": qid,
                        "variant": variant,
                        "sql_id": sql_id,
                        "child_number": child_number,
                        "plan_hash_value": plan_hash,
                        "elapsed_ms": elapsed_ms,
                        "row_count": len(rows),
                        "status": "OK",
                        "error": ""
                    })

                    print(
                        f"  OK | rows={len(rows)} | "
                        f"sql_id={sql_id} | plan_hash={plan_hash}"
                    )

                except Exception as exc:
                    records.append({
                        "timestamp_utc": started,
                        "query_id": qid,
                        "variant": variant,
                        "sql_id": "",
                        "child_number": "",
                        "plan_hash_value": "",
                        "elapsed_ms": "",
                        "row_count": "",
                        "status": "ERROR",
                        "error": str(exc)
                    })
                    pf.write(f"\nERROR: {exc}\n")
                    print("  ERROR:", exc)

with stats_file.open("w", newline="", encoding="utf-8") as f:
    fields = list(records[0].keys()) if records else []
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(records)

print("\nSaved runtime plans:", plan_file.resolve())
print("Saved runtime summary:", stats_file.resolve())
print("This was one diagnostic execution per variant, not a repeated benchmark.")

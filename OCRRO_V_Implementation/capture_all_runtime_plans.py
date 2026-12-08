
import csv
import re
import sys
from pathlib import Path
from datetime import datetime, timezone

import oracledb
from src.config import ORACLE_USER, ORACLE_PASSWORD, ORACLE_DSN, WORKLOAD, RESULTS


# Output files
DETAILS_FILE = RESULTS / "runtime_plan_details.csv"
COMPARISON_FILE = RESULTS / "runtime_plan_comparison.csv"
ERRORS_FILE = RESULTS / "runtime_plan_errors.csv"


def instrument_sql(sql, tag):
    """
    Add GATHER_PLAN_STATISTICS and preserve existing optimizer hints
    inside one valid hint comment immediately after SELECT.
    """
    pattern = re.compile(
        r"(\bSELECT\s+)(/\*\+.*?\*/\s*)?",
        flags=re.IGNORECASE | re.DOTALL,
    )

    match = pattern.search(sql)
    if not match:
        raise ValueError("Could not find SELECT in SQL statement.")

    prefix = match.group(1)
    existing_hint_comment = match.group(2) or ""

    # Remove the existing hint comment from the SQL body.
    sql_body = sql[match.end():]

    existing_hints = ""
    if existing_hint_comment:
        existing_hints = existing_hint_comment[
            existing_hint_comment.find("/*+") + 3:
            existing_hint_comment.rfind("*/")
        ].strip()

    hints = ["GATHER_PLAN_STATISTICS"]

    if existing_hints:
        hints.append(existing_hints)

    combined_hint = " ".join(hints)

    instrumented_sql = (
        sql[:match.start()]
        + prefix
        + f"/*+ {combined_hint} */ "
        + f"/* OCRRO_RUNTIME_{tag} */ "
        + sql_body
    )

    return instrumented_sql


def fetch_runtime_plan(cursor, tag):
    """
    Find the executed statement in V$SQL and collect its last
    execution statistics from V$SQL_PLAN_STATISTICS_ALL.
    """
    cursor.execute(
        """
        SELECT sql_id, child_number, plan_hash_value
        FROM (
            SELECT sql_id, child_number, plan_hash_value, last_active_time
            FROM SYS.V_$SQL
            WHERE sql_text LIKE :tag_pattern
              AND parsing_schema_name = :schema_name
            ORDER BY last_active_time DESC
        )
        WHERE ROWNUM = 1
        """,
        tag_pattern=f"%OCRRO_RUNTIME_{tag}%",
        schema_name=ORACLE_USER.upper(),
    )

    statement = cursor.fetchone()

    if statement is None:
        raise RuntimeError(
            f"Could not find executed SQL in V$SQL for tag {tag}."
        )

    sql_id, child_number, plan_hash_value = statement

    cursor.execute(
        """
        SELECT
            id,
            parent_id,
            operation,
            options,
            object_name,
            cardinality,
            last_starts,
            last_output_rows,
            last_cr_buffer_gets
        FROM SYS.V_$SQL_PLAN_STATISTICS_ALL
        WHERE sql_id = :sql_id
          AND child_number = :child_number
        ORDER BY id
        """,
        sql_id=sql_id,
        child_number=child_number,
    )

    plan_rows = cursor.fetchall()

    if not plan_rows:
        raise RuntimeError(
            f"No runtime plan statistics found for SQL_ID {sql_id}."
        )

    return sql_id, child_number, plan_hash_value, plan_rows


def main():
    RESULTS.mkdir(parents=True, exist_ok=True)

    detail_rows = []
    comparison_rows = []
    error_rows = []
    metadata = []

    print("Connecting to Oracle...")

    with oracledb.connect(
        user=ORACLE_USER,
        password=ORACLE_PASSWORD,
        dsn=ORACLE_DSN,
    ) as connection:

        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT USER, SYS_CONTEXT('USERENV','CON_NAME'), "
                "SYS_CONTEXT('USERENV','SERVICE_NAME') FROM DUAL"
            )
            print("Connected:", cursor.fetchone())

            for workload in WORKLOAD:
                query_id = workload["query_id"]

                for variant_name, original_sql in workload["variants"].items():
                    tag = f"{query_id}_{variant_name}"
                    tag = re.sub(r"[^A-Za-z0-9_]", "_", tag).upper()

                    print(f"\nRunning {query_id} / {variant_name} ...")

                    try:
                        sql = instrument_sql(original_sql, tag)

                        # Execute and fully fetch results so the statement
                        # completes and runtime statistics are collected.
                        cursor.execute(sql)
                        result_rows = cursor.fetchall()
                        result_count = len(result_rows)

                        (
                            sql_id,
                            child_number,
                            plan_hash_value,
                            plan_rows,
                        ) = fetch_runtime_plan(cursor, tag)

                        total_buffers = None

                        # The SELECT STATEMENT row generally summarizes
                        # buffer gets for the completed execution.
                        for row in plan_rows:
                            if row[0] == 0:
                                total_buffers = row[8]
                                break

                        for row in plan_rows:
                            (
                                operation_id,
                                parent_id,
                                operation,
                                options,
                                object_name,
                                estimated_rows,
                                starts,
                                actual_rows,
                                buffer_gets,
                            ) = row

                            detail_rows.append({
                                "query_id": query_id,
                                "variant": variant_name,
                                "tag": tag,
                                "sql_id": sql_id,
                                "child_number": child_number,
                                "plan_hash_value": plan_hash_value,
                                "operation_id": operation_id,
                                "parent_id": parent_id,
                                "operation": operation,
                                "options": options,
                                "object_name": object_name,
                                "estimated_rows": estimated_rows,
                                "starts": starts,
                                "actual_rows": actual_rows,
                                "buffer_gets": buffer_gets,
                                "result_row_count": result_count,
                            })

                        comparison_rows.append({
                            "query_id": query_id,
                            "variant": variant_name,
                            "sql_id": sql_id,
                            "child_number": child_number,
                            "plan_hash_value": plan_hash_value,
                            "result_row_count": result_count,
                            "total_buffer_gets": total_buffers,
                            "plan_operation_count": len(plan_rows),
                            "status": "OK",
                        })

                        metadata.append({
                            "query_id": query_id,
                            "variant": variant_name,
                            "tag": tag,
                            "sql_id": sql_id,
                            "child_number": child_number,
                            "plan_hash_value": plan_hash_value,
                        })

                        print(
                            f"Rows={result_count}, SQL_ID={sql_id}, "
                            f"child={child_number}, "
                            f"plan_hash={plan_hash_value}, "
                            f"operations={len(plan_rows)}, "
                            f"buffers={total_buffers}"
                        )

                    except Exception as exc:
                        error_message = str(exc)
                        error_rows.append({
                            "query_id": query_id,
                            "variant": variant_name,
                            "tag": tag,
                            "error": error_message,
                        })

                        comparison_rows.append({
                            "query_id": query_id,
                            "variant": variant_name,
                            "sql_id": "",
                            "child_number": "",
                            "plan_hash_value": "",
                            "result_row_count": "",
                            "total_buffer_gets": "",
                            "plan_operation_count": "",
                            "status": "ERROR",
                        })

                        print("ERROR:", error_message)

    # Write the detailed runtime plan.
    detail_columns = [
        "query_id", "variant", "tag", "sql_id", "child_number",
        "plan_hash_value", "operation_id", "parent_id", "operation",
        "options", "object_name", "estimated_rows", "starts",
        "actual_rows", "buffer_gets", "result_row_count",
    ]

    with open(DETAILS_FILE, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=detail_columns)
        writer.writeheader()
        writer.writerows(detail_rows)

    # Compare each candidate against the CBO plan hash for its query.
    cbo_hashes = {
        row["query_id"]: row["plan_hash_value"]
        for row in comparison_rows
        if row["variant"] == "CBO" and row["status"] == "OK"
    }

    for row in comparison_rows:
        cbo_hash = cbo_hashes.get(row["query_id"])
        if row["status"] == "OK":
            row["cbo_plan_hash_value"] = cbo_hash
            row["same_plan_hash_as_cbo"] = (
                row["plan_hash_value"] == cbo_hash
            )
        else:
            row["cbo_plan_hash_value"] = cbo_hash or ""
            row["same_plan_hash_as_cbo"] = ""

    comparison_columns = [
        "query_id", "variant", "sql_id", "child_number",
        "plan_hash_value", "cbo_plan_hash_value",
        "same_plan_hash_as_cbo", "result_row_count",
        "total_buffer_gets", "plan_operation_count", "status",
    ]

    with open(COMPARISON_FILE, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=comparison_columns)
        writer.writeheader()
        writer.writerows(comparison_rows)

    if error_rows:
        with open(ERRORS_FILE, "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(
                file,
                fieldnames=["query_id", "variant", "tag", "error"],
            )
            writer.writeheader()
            writer.writerows(error_rows)
        print(f"\nErrors recorded in: {ERRORS_FILE}")
    elif ERRORS_FILE.exists():
        ERRORS_FILE.unlink()

    print("\nRuntime-plan collection finished.")
    print(f"Detailed plans: {DETAILS_FILE}")
    print(f"Plan comparison: {COMPARISON_FILE}")
    print(f"Successful variants: {sum(r['status'] == 'OK' for r in comparison_rows)}")
    print(f"Failed variants: {len(error_rows)}")

    if error_rows:
        print(
            "\nSome variants failed. Review the error file before "
            "using the collected results."
        )


if __name__ == "__main__":
    main()

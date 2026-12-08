
import argparse
import csv
import json
import platform
import re
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import oracledb
from config import WORKLOAD, RESULTS, ORACLE_DSN
from db import connect


def percentile(values, q):
    vals = sorted(values)
    if not vals:
        return None
    pos = (len(vals) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (pos - lo)


def make_marker(query_id, variant):
    # One stable marker per query variant, reused for every run.
    # This avoids creating a different SQL statement for each repetition.
    text = re.sub(r"[^A-Za-z0-9_]", "_", f"OCRROV_{query_id}_{variant}")
    return text[:120]


def get_plan_info(conn, marker):
    """Find the SQL ID and plan hash for the marked SQL statement."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT sql_id, plan_hash_value
            FROM (
                SELECT sql_id, plan_hash_value
                FROM v$sql
                WHERE parsing_schema_name = USER
                  AND INSTR(sql_text, :marker) > 0
                ORDER BY last_active_time DESC
            )
            WHERE ROWNUM = 1
            """,
            marker=marker,
        )
        row = cur.fetchone()

    if row:
        return row[0], row[1], ""

    return "", "", "Marked SQL not found in V$SQL"


def execute_once(
    conn, query_id, description, variant, sql,
    marker, run_no, phase
):
    start_utc = datetime.now(timezone.utc).isoformat()

    # Append a stable marker to distinguish this query variant.
    executable_sql = sql.rstrip().rstrip(";")
    executable_sql += f" /* {marker} */"

    try:
        start = time.perf_counter()

        with conn.cursor() as cur:
            cur.arraysize = 1000
            cur.execute(executable_sql)
            rows = cur.fetchall()

        # Stop the timer before querying V$SQL.
        elapsed_ms = (time.perf_counter() - start) * 1000

        sql_id, plan_hash, plan_error = get_plan_info(conn, marker)

        return {
            "timestamp_utc": start_utc,
            "query_id": query_id,
            "description": description,
            "variant": variant,
            "run_no": run_no,
            "phase": phase,
            "elapsed_ms": round(elapsed_ms, 4),
            "row_count": len(rows),
            "status": "OK",
            "error": "",
            "sql_id": sql_id,
            "plan_hash_value": plan_hash,
            "plan_lookup_error": plan_error,
        }

    except Exception as exc:
        return {
            "timestamp_utc": start_utc,
            "query_id": query_id,
            "description": description,
            "variant": variant,
            "run_no": run_no,
            "phase": phase,
            "elapsed_ms": "",
            "row_count": "",
            "status": "ERROR",
            "error": str(exc),
            "sql_id": "",
            "plan_hash_value": "",
            "plan_lookup_error": "",
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repetitions", type=int, default=7)
    parser.add_argument("--warmups", type=int, default=2)
    args = parser.parse_args()

    if args.repetitions < 1 or args.warmups < 0:
        raise SystemExit("repetitions must be >=1 and warmups >=0")

    RESULTS.mkdir(parents=True, exist_ok=True)
    records = []
    marker_map = {}

    with connect() as conn:
        print("Connected. Oracle driver:", oracledb.__version__)

        for query in WORKLOAD:
            qid = query["query_id"]

            for variant, sql in query["variants"].items():
                marker = make_marker(qid, variant)
                marker_map[(qid, variant)] = marker

                print(f"Running {qid} / {variant}")

                for i in range(args.warmups):
                    r = execute_once(
                        conn, qid, query["description"], variant,
                        sql, marker, i + 1, "warmup"
                    )
                    if r["status"] != "OK":
                        print("Warmup error:", r["error"])

                for i in range(args.repetitions):
                    r = execute_once(
                        conn, qid, query["description"], variant,
                        sql, marker, i + 1, "measurement"
                    )
                    records.append(r)

                    print(
                        f'  run {i + 1}: {r["elapsed_ms"]} ms; '
                        f'status={r["status"]}; '
                        f'sql_id={r["sql_id"]}; '
                        f'plan_hash={r["plan_hash_value"]}'
                    )

    raw_path = RESULTS / "raw_runs_plan_attributed.csv"
    fields = list(records[0].keys()) if records else []

    with raw_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)

    valid = [
        r for r in records
        if r["status"] == "OK" and r["elapsed_ms"] != ""
    ]

    groups = {}
    for r in valid:
        key = (r["query_id"], r["variant"])
        groups.setdefault(key, []).append(float(r["elapsed_ms"]))

    summaries = []

    for (qid, variant), vals in sorted(groups.items()):
        summaries.append({
            "query_id": qid,
            "variant": variant,
            "n": len(vals),
            "median_ms": statistics.median(vals),
            "mean_ms": statistics.mean(vals),
            "stdev_ms": (
                statistics.stdev(vals) if len(vals) > 1 else 0.0
            ),
            "q1_ms": percentile(vals, 0.25),
            "q3_ms": percentile(vals, 0.75),
            "iqr_ms": percentile(vals, 0.75) - percentile(vals, 0.25),
            "p95_ms": percentile(vals, 0.95),
        })

    summary_path = RESULTS / "summary_plan_attributed.csv"
    summary_fields = (
        list(summaries[0].keys())
        if summaries
        else ["query_id", "variant", "n", "median_ms"]
    )

    with summary_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=summary_fields)
        writer.writeheader()
        writer.writerows(summaries)

    metadata = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(),
        "oracledb_driver": oracledb.__version__,
        "dsn": ORACLE_DSN,
        "repetitions": args.repetitions,
        "warmups": args.warmups,
        "query_count": len(WORKLOAD),
        "plan_attribution": (
            "SQL ID and plan hash looked up in V$SQL using a stable "
            "query-variant comment marker. Plan lookup occurs outside "
            "the measured execute-and-fetch interval."
        ),
        "caution": (
            "Wall-clock timings include execute and fetchall. They do not "
            "measure database CPU time or per-execution logical reads. "
            "Record hardware and database conditions separately."
        ),
    }

    metadata_path = RESULTS / "benchmark_metadata_plan_attributed.json"
    metadata_path.write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )

    print("\nSaved plan-attributed measurements:", raw_path)
    print("Saved summary:", summary_path)
    print("Saved metadata:", metadata_path)
    print(
        "Check that each query variant has a nonempty SQL ID and plan hash."
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("Benchmark failed:", repr(exc))
        raise

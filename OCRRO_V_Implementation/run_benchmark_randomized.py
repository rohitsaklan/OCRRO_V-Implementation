import csv
import json
import random
import re
import statistics
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from db import connect

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
RESULTS.mkdir(exist_ok=True)

WARMUPS = 5
REPETITIONS = 30
SEED = 20261029
BOOTSTRAP_SAMPLES = 5000
RUN_ID = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

RAW_FILE = RESULTS / "raw_runs_randomized_30.csv"
SUMMARY_FILE = RESULTS / "summary_randomized_30.csv"
PLAN_FILE = RESULTS / "runtime_plan_runs_randomized_30.csv"
PLAN_TEXT_FILE = RESULTS / "runtime_execution_plans_randomized_30.txt"
META_FILE = RESULTS / "benchmark_metadata_randomized_30.json"

# These are the six SQL variants from the existing OCRRO-V plans.
# Marker comments are stable so plan identity can be associated with each run.
VARIANTS = [
    {
        "query": "Q1_region_date_aggregate",
        "variant": "CBO",
        "marker": "OCRROV_BENCH_Q1_CBO",
        "sql": """
            SELECT /*+ GATHER_PLAN_STATISTICS */
                c.region,
                COUNT(*) AS order_count,
                SUM(o.amount) AS total_amount
            FROM ocrro_orders o
            JOIN ocrro_customers c
              ON c.customer_id = o.customer_id
            WHERE o.order_date >= DATE '2024-01-01'
              AND o.order_date <  DATE '2025-01-01'
            GROUP BY c.region
            /* OCRROV_BENCH_Q1_CBO */
        """,
    },
    {
        "query": "Q1_region_date_aggregate",
        "variant": "INDEX_CANDIDATE",
        "marker": "OCRROV_BENCH_Q1_INDEX",
        "sql": """
            SELECT /*+ GATHER_PLAN_STATISTICS
                       INDEX(o IDX_OCRRO_ORDERS_DATE) */
                c.region,
                COUNT(*) AS order_count,
                SUM(o.amount) AS total_amount
            FROM ocrro_orders o
            JOIN ocrro_customers c
              ON c.customer_id = o.customer_id
            WHERE o.order_date >= DATE '2024-01-01'
              AND o.order_date <  DATE '2025-01-01'
            GROUP BY c.region
            /* OCRROV_BENCH_Q1_INDEX */
        """,
    },
    {
        "query": "Q1_region_date_aggregate",
        "variant": "FULL_SCAN_CANDIDATE",
        "marker": "OCRROV_BENCH_Q1_FULL",
        "sql": """
            SELECT /*+ GATHER_PLAN_STATISTICS FULL(o) USE_HASH(c) */
                c.region,
                COUNT(*) AS order_count,
                SUM(o.amount) AS total_amount
            FROM ocrro_orders o
            JOIN ocrro_customers c
              ON c.customer_id = o.customer_id
            WHERE o.order_date >= DATE '2024-01-01'
              AND o.order_date <  DATE '2025-01-01'
            GROUP BY c.region
            /* OCRROV_BENCH_Q1_FULL */
        """,
    },
    {
        "query": "Q2_customer_segment",
        "variant": "CBO",
        "marker": "OCRROV_BENCH_Q2_CBO",
        "sql": """
            SELECT /*+ GATHER_PLAN_STATISTICS */
                c.segment,
                COUNT(*) AS order_count,
                SUM(o.amount) AS total_amount
            FROM ocrro_customers c
            JOIN ocrro_orders o
              ON o.customer_id = c.customer_id
            WHERE c.region = 'NORTH'
              AND o.status IN ('SHIPPED', 'CLOSED')
            GROUP BY c.segment
            /* OCRROV_BENCH_Q2_CBO */
        """,
    },
    {
        "query": "Q2_customer_segment",
        "variant": "NESTED_LOOP_CANDIDATE",
        "marker": "OCRROV_BENCH_Q2_NL",
        "sql": """
            SELECT /*+ GATHER_PLAN_STATISTICS
                       USE_NL(o)
                       INDEX(o IDX_OCRRO_ORDERS_CUSTOMER) */
                c.segment,
                COUNT(*) AS order_count,
                SUM(o.amount) AS total_amount
            FROM ocrro_customers c
            JOIN ocrro_orders o
              ON o.customer_id = c.customer_id
            WHERE c.region = 'NORTH'
              AND o.status IN ('SHIPPED', 'CLOSED')
            GROUP BY c.segment
            /* OCRROV_BENCH_Q2_NL */
        """,
    },
    {
        "query": "Q2_customer_segment",
        "variant": "HASH_JOIN_CANDIDATE",
        "marker": "OCRROV_BENCH_Q2_HASH",
        "sql": """
            SELECT /*+ GATHER_PLAN_STATISTICS USE_HASH(o) FULL(o) */
                c.segment,
                COUNT(*) AS order_count,
                SUM(o.amount) AS total_amount
            FROM ocrro_customers c
            JOIN ocrro_orders o
              ON o.customer_id = c.customer_id
            WHERE c.region = 'NORTH'
              AND o.status IN ('SHIPPED', 'CLOSED')
            GROUP BY c.segment
            /* OCRROV_BENCH_Q2_HASH */
        """,
    },
]


def canonical_rows(rows):
    """Order-independent, whole-result comparison."""
    return sorted(tuple(repr(value) for value in row) for row in rows)


def execute_query(cursor, variant):
    start = time.perf_counter_ns()
    cursor.execute(variant["sql"])
    rows = cursor.fetchall()
    elapsed_ms = (time.perf_counter_ns() - start) / 1_000_000
    return rows, elapsed_ms


def get_cursor_identity(cursor, marker):
    cursor.execute(
        """
        SELECT sql_id, child_number, plan_hash_value
        FROM (
            SELECT sql_id, child_number, plan_hash_value
            FROM v$sql
            WHERE sql_text LIKE '%' || :marker || '%'
            ORDER BY last_active_time DESC
        )
        WHERE ROWNUM = 1
        """,
        {"marker": marker},
    )
    row = cursor.fetchone()
    if not row:
        raise RuntimeError(
            f"Cannot find SQL cursor in V$SQL for marker {marker}. "
            "Check V$SQL privileges and whether the SQL remains cached."
        )
    return row[0], int(row[1]), int(row[2])


def capture_plan(cursor, sql_id, child_number):
    cursor.execute(
        """
        SELECT plan_table_output
        FROM TABLE(
            DBMS_XPLAN.DISPLAY_CURSOR(
                :sql_id, :child_number, 'ALLSTATS LAST +PREDICATE'
            )
        )
        """,
        {"sql_id": sql_id, "child_number": child_number},
    )
    return [row[0] or "" for row in cursor.fetchall()]


def root_plan_metrics(plan_lines):
    """Extract A-Rows and Buffers from operation ID 0, when available."""
    header = None
    for line in plan_lines:
        if (
            "|" in line
            and re.search(r"\bId\b", line)
            and re.search(r"\bOperation\b", line)
            and re.search(r"\bA-Rows\b", line)
            and re.search(r"\bBuffers\b", line)
        ):
            header = [x.strip() for x in line.strip().strip("|").split("|")]
            break

    if not header:
        return "", ""

    for line in plan_lines:
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [x.strip() for x in stripped.strip("|").split("|")]
        if not cells:
            continue
        match = re.match(r"^\s*\*?\s*(\d+)\s*$", cells[0])
        if not match or int(match.group(1)) != 0:
            continue
        values = {
            name: cells[i] if i < len(cells) else ""
            for i, name in enumerate(header)
        }
        return values.get("A-Rows", ""), values.get("Buffers", "")

    return "", ""


def percentile(values, p):
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * p
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    fraction = position - low
    return ordered[low] * (1 - fraction) + ordered[high] * fraction


def bootstrap_median_ci(values, rng):
    medians = []
    n = len(values)
    for _ in range(BOOTSTRAP_SAMPLES):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        medians.append(statistics.median(sample))
    return percentile(medians, 0.025), percentile(medians, 0.975)


def write_csv(path, records):
    if not records:
        raise RuntimeError(f"No records to write to {path.name}")
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0].keys()))
        writer.writeheader()
        writer.writerows(records)


def main():
    rng = random.Random(SEED)
    start_utc = datetime.now(timezone.utc).isoformat()
    raw = []
    plan_records = []
    equivalence = {}
    plan_blocks = []
    connection = connect()

    try:
        cursor = connection.cursor()

        # Preflight: compare the complete result of every variant against
        # its query's CBO result before measuring performance.
        for variant in VARIANTS:
            rows, _ = execute_query(cursor, variant)
            key = variant["query"]
            canonical = canonical_rows(rows)

            if variant["variant"] == "CBO":
                equivalence[key] = canonical
            elif key not in equivalence:
                raise RuntimeError(f"CBO preflight missing for {key}")
            elif canonical != equivalence[key]:
                raise RuntimeError(
                    f"RESULT MISMATCH: {key} / {variant['variant']}. "
                    "Benchmark stopped before measured runs."
                )

        print("Preflight result equivalence: PASS for all six variants.")

        # Randomized warm-ups: five rounds, each containing all six variants.
        for warmup_round in range(1, WARMUPS + 1):
            order = VARIANTS.copy()
            rng.shuffle(order)
            for variant in order:
                rows, _ = execute_query(cursor, variant)
                if canonical_rows(rows) != equivalence[variant["query"]]:
                    raise RuntimeError(
                        f"Warm-up result mismatch: {variant['query']} / "
                        f"{variant['variant']}"
                    )
            print(f"Warm-up round {warmup_round}/{WARMUPS} complete.")

        # Randomized measured rounds: 30 rounds x six variants = 180 runs.
        for round_number in range(1, REPETITIONS + 1):
            order = VARIANTS.copy()
            rng.shuffle(order)

            for variant in order:
                rows, elapsed_ms = execute_query(cursor, variant)
                if canonical_rows(rows) != equivalence[variant["query"]]:
                    raise RuntimeError(
                        f"Measured result mismatch: {variant['query']} / "
                        f"{variant['variant']} / round {round_number}"
                    )

                sql_id, child, plan_hash = get_cursor_identity(
                    cursor, variant["marker"]
                )
                plan_lines = capture_plan(cursor, sql_id, child)
                actual_rows, buffers = root_plan_metrics(plan_lines)

                timestamp = datetime.now(timezone.utc).isoformat()
                common = {
                    "run_id": RUN_ID,
                    "timestamp_utc": timestamp,
                    "round": round_number,
                    "query": variant["query"],
                    "variant": variant["variant"],
                    "elapsed_ms": round(elapsed_ms, 6),
                    "result_rows": len(rows),
                    "sql_id": sql_id,
                    "child_number": child,
                    "plan_hash": plan_hash,
                    "actual_rows_root": actual_rows,
                    "buffers_root": buffers,
                    "result_equivalence": "PASS",
                }
                raw.append(common)

                plan_records.append({
                    **common,
                    "plan_capture_status": (
                        "OK" if plan_lines else "EMPTY"
                    ),
                })

                plan_blocks.append(
                    "\n" + "=" * 100 + "\n"
                    + f"Run ID: {RUN_ID}\n"
                    + f"Round: {round_number}\n"
                    + f"Query: {variant['query']}\n"
                    + f"Variant: {variant['variant']}\n"
                    + f"SQL ID: {sql_id}\n"
                    + f"Child number: {child}\n"
                    + f"Plan hash: {plan_hash}\n"
                    + f"Measured latency ms: {elapsed_ms:.6f}\n"
                    + f"Result rows: {len(rows)}\n"
                    + "=" * 100 + "\n"
                    + "\n".join(plan_lines) + "\n"
                )

            print(
                f"Measured round {round_number}/{REPETITIONS} complete "
                f"({len(raw)}/{REPETITIONS * len(VARIANTS)} executions)."
            )

        cursor.close()

    finally:
        connection.close()

    # Raw run-level data and plan-to-run associations.
    write_csv(RAW_FILE, raw)
    write_csv(PLAN_FILE, plan_records)
    PLAN_TEXT_FILE.write_text(
        "\n".join(plan_blocks), encoding="utf-8"
    )

    # Summary statistics and percentile-bootstrap confidence intervals
    # for the median. The bootstrap RNG is deterministic for reproducibility.
    summary_rng = random.Random(SEED + 1)
    grouped = defaultdict(list)
    for record in raw:
        grouped[(record["query"], record["variant"])].append(
            float(record["elapsed_ms"])
        )

    summary = []
    for (query, variant), values in sorted(grouped.items()):
        median = statistics.median(values)
        mean = statistics.mean(values)
        stdev = statistics.stdev(values) if len(values) > 1 else 0.0
        ci_low, ci_high = bootstrap_median_ci(values, summary_rng)
        summary.append({
            "query": query,
            "variant": variant,
            "n": len(values),
            "median_ms": round(median, 6),
            "mean_ms": round(mean, 6),
            "stddev_ms": round(stdev, 6),
            "p95_ms": round(percentile(values, 0.95), 6),
            "median_bootstrap_95ci_low_ms": round(ci_low, 6),
            "median_bootstrap_95ci_high_ms": round(ci_high, 6),
            "confidence_method": "percentile bootstrap, 5000 resamples",
        })

    write_csv(SUMMARY_FILE, summary)

    metadata = {
        "run_id": RUN_ID,
        "started_utc": start_utc,
        "finished_utc": datetime.now(timezone.utc).isoformat(),
        "warmups_per_variant": WARMUPS,
        "measured_repetitions_per_variant": REPETITIONS,
        "variant_count": len(VARIANTS),
        "expected_measured_executions": REPETITIONS * len(VARIANTS),
        "actual_measured_executions": len(raw),
        "execution_order": "randomized each round",
        "random_seed": SEED,
        "cache_policy": (
            "normal database cache; no cache flushing; preflight and "
            "warm-up executions performed"
        ),
        "query_result_equivalence": "PASS",
        "result_comparison": (
            "complete order-independent result comparison against each "
            "query's CBO output, repeated for every measured execution"
        ),
        "timing_definition": (
            "Python wall-clock time from before execute() until fetchall() "
            "completes; plan retrieval is excluded"
        ),
        "plan_statistics": (
            "DBMS_XPLAN.DISPLAY_CURSOR('ALLSTATS LAST +PREDICATE') "
            "captured after each measured execution"
        ),
        "confidence_interval": (
            "95% percentile-bootstrap interval for the median, 5000 "
            "resamples; deterministic bootstrap seed"
        ),
        "notes": [
            "No original baseline file was overwritten.",
            "Oracle may ignore or transform hints; use recorded plan hashes "
            "and plan text to verify actual plans.",
            "Normal cache policy does not guarantee an identical cache state "
            "for every run.",
            "Bootstrap confidence intervals describe observed run variability "
            "and do not establish generalization to other workloads."
        ],
        "files": {
            "raw_runs": str(RAW_FILE),
            "summary": str(SUMMARY_FILE),
            "runtime_plan_runs": str(PLAN_FILE),
            "runtime_execution_plans": str(PLAN_TEXT_FILE),
        },
    }
    META_FILE.write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )

    print("\nBENCHMARK COMPLETE")
    print(f"Measured executions: {len(raw)}")
    print(f"Expected executions: {REPETITIONS * len(VARIANTS)}")
    print(f"Raw data: {RAW_FILE}")
    print(f"Summary: {SUMMARY_FILE}")
    print(f"Per-run plan metrics: {PLAN_FILE}")
    print(f"Plan text: {PLAN_TEXT_FILE}")
    print(f"Metadata: {META_FILE}")
    print("\nSummary:")
    for row in summary:
        print(
            f"{row['query']} / {row['variant']}: "
            f"n={row['n']}, median={row['median_ms']:.3f} ms, "
            f"SD={row['stddev_ms']:.3f} ms, "
            f"median 95% CI="
            f"[{row['median_bootstrap_95ci_low_ms']:.3f}, "
            f"{row['median_bootstrap_95ci_high_ms']:.3f}] ms"
        )


if __name__ == "__main__":
    main()

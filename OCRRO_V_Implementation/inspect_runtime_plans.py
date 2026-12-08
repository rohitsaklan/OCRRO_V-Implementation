import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DETAILS_FILE = ROOT / "results" / "runtime_plan_details.csv"


def main():
    if not DETAILS_FILE.exists():
        print(f"File not found: {DETAILS_FILE}")
        print("Run python capture_all_runtime_plans.py first.")
        return

    with open(DETAILS_FILE, "r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        rows = list(reader)

    if not reader.fieldnames:
        print("The CSV file has no header.")
        return

    required = {
        "query_id",
        "variant",
        "sql_id",
        "plan_hash_value",
        "operation_id",
        "operation",
    }

    missing = required - set(reader.fieldnames)
    if missing:
        print("CSV columns found:", reader.fieldnames)
        print("Missing required columns:", sorted(missing))
        print("Run python capture_all_runtime_plans.py again.")
        return

    if not rows:
        print("No runtime plan records found.")
        return

    # Group operations by query and candidate.
    groups = {}
    for row in rows:
        key = (row["query_id"], row["variant"])
        groups.setdefault(key, []).append(row)

    for (query_id, variant), plan_rows in groups.items():
        first = plan_rows[0]

        print("\n" + "=" * 90)
        print(f"Query: {query_id}")
        print(f"Variant: {variant}")
        print(f"SQL_ID: {first['sql_id']}")
        print(f"Plan hash: {first['plan_hash_value']}")
        print(f"Result rows: {first.get('result_row_count', '')}")
        print("-" * 90)

        print(
            f"{'ID':<5} {'PARENT':<7} {'OPERATION':<24} "
            f"{'OPTIONS':<20} {'OBJECT':<30} "
            f"{'E-ROWS':>8} {'A-ROWS':>8} {'BUFFERS':>9}"
        )

        for row in sorted(
            plan_rows,
            key=lambda r: int(r["operation_id"] or 0)
        ):
            operation = row.get("operation") or ""
            options = row.get("options") or ""
            object_name = row.get("object_name") or ""

            print(
                f"{row['operation_id']:<5} "
                f"{(row.get('parent_id') or ''):<7} "
                f"{operation:<24} "
                f"{options:<20} "
                f"{object_name:<30} "
                f"{(row.get('estimated_rows') or ''):>8} "
                f"{(row.get('actual_rows') or ''):>8} "
                f"{(row.get('buffer_gets') or ''):>9}"
            )

        operations = [
            (
                (row.get("operation") or "").upper(),
                (row.get("options") or "").upper(),
                (row.get("object_name") or "").upper(),
            )
            for row in plan_rows
        ]

        index_used = any(
            operation == "INDEX"
            and options == "RANGE SCAN"
            and object_name == "IDX_OCRRO_ORDERS_DATE"
            for operation, options, object_name in operations
        )

        nested_loops_present = any(
            operation == "NESTED LOOPS"
            for operation, _, _ in operations
        )

        print("\nPlan checks:")
        if query_id == "Q1_region_date_aggregate":
            print("Date index range scan present:", index_used)

        if variant == "NESTED_LOOP_CANDIDATE":
            print("Nested-loop operation present:", nested_loops_present)

    print("\nInspection completed.")


if __name__ == "__main__":
    main()
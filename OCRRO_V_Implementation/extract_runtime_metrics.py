import csv
import re
from pathlib import Path

source = Path("results/runtime_execution_plans.txt")
output = Path("results/runtime_plan_metrics.csv")

if not source.exists():
    raise SystemExit(f"Execution-plan file not found: {source.resolve()}")

lines = source.read_text(
    encoding="utf-8", errors="replace"
).splitlines()

records = []
query = ""
variant = ""
sql_id = ""
plan_hash = ""
elapsed_ms = ""
result_rows = ""
in_plan = False
columns = []

def clean(value):
    return value.strip() if value else ""

for line in lines:
    header = re.match(
        r"^\s*(Q[12]_[A-Za-z0-9_]+)\s*\|\s*([A-Z_]+)\s*$",
        line
    )

    if header:
        query, variant = header.groups()
        sql_id = plan_hash = elapsed_ms = result_rows = ""
        in_plan = False
        columns = []
        continue

    if not query:
        continue

    m = re.search(r"SQL ID:\s*(\S+)", line)
    if m:
        sql_id = m.group(1)

    m = re.search(r"Plan hash:\s*(\d+)", line)
    if m:
        plan_hash = m.group(1)

    m = re.search(r"Elapsed ms:\s*([\d.]+)", line)
    if m:
        elapsed_ms = m.group(1)

    m = re.search(r"Rows returned:\s*(\d+)", line)
    if m:
        result_rows = m.group(1)

    stripped = line.strip()

    # Locate the actual Oracle plan column header.
    if (
        stripped.startswith("|")
        and re.search(r"\bId\b", stripped)
        and re.search(r"\bOperation\b", stripped)
        and re.search(r"\bStarts\b", stripped)
        and re.search(r"\bBuffers\b", stripped)
    ):
        columns = [
            cell.strip()
            for cell in stripped.strip("|").split("|")
        ]
        in_plan = True
        continue

    if not in_plan:
        continue

    if (
        "Predicate Information" in line
        or stripped == "Note"
        or stripped.startswith("SQL_ID")
        or stripped.startswith("ERROR:")
    ):
        in_plan = False
        continue

    if not stripped.startswith("|"):
        continue

    # Ignore horizontal separator rows.
    if re.fullmatch(r"[|+\-= ]+", stripped):
        continue

    cells = [cell.strip() for cell in stripped.strip("|").split("|")]

    # An operation row must begin with an integer, optionally
    # preceded by '*' when Oracle reports predicate information.
    if not cells:
        continue

    match = re.match(r"^\s*(\*)?\s*(\d+)\s*$", cells[0])
    if not match:
        continue

    operation_id = int(match.group(2))
    predicate_flag = bool(match.group(1))

    # Map fields by header names, not by assumed column positions.
    values = {}
    for index, name in enumerate(columns):
        if index < len(cells):
            values[name] = cells[index]

    records.append({
        "query": query,
        "variant": variant,
        "sql_id": sql_id,
        "plan_hash": plan_hash,
        "elapsed_ms": elapsed_ms,
        "result_rows": result_rows,
        "operation_id": operation_id,
        "predicate_flag": predicate_flag,
        "operation": values.get("Operation", ""),
        "object_name": values.get("Name", ""),
        "starts": values.get("Starts", ""),
        "estimated_rows": values.get("E-Rows", ""),
        "actual_rows": values.get("A-Rows", ""),
        "actual_time": values.get("A-Time", ""),
        "buffers": values.get("Buffers", ""),
    })

if not records:
    raise SystemExit(
        "No plan operations found. Check the source file's plan format."
    )

output.parent.mkdir(parents=True, exist_ok=True)

fieldnames = list(records[0].keys())
with output.open("w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(records)

print(f"Parsed {len(records)} operation rows.")
print(f"Saved: {output.resolve()}")
print()

expected = {
    ("Q1_region_date_aggregate", "CBO"): 5,
    ("Q1_region_date_aggregate", "FULL_SCAN_CANDIDATE"): 5,
    ("Q1_region_date_aggregate", "INDEX_CANDIDATE"): 6,
    ("Q2_customer_segment", "CBO"): 5,
    ("Q2_customer_segment", "HASH_JOIN_CANDIDATE"): 5,
    ("Q2_customer_segment", "NESTED_LOOP_CANDIDATE"): 7,
}

for key, expected_count in expected.items():
    subset = [
        row for row in records
        if (row["query"], row["variant"]) == key
    ]
    ids = ", ".join(str(row["operation_id"]) for row in subset)
    status = "OK" if len(subset) == expected_count else (
        f"CHECK: expected {expected_count}"
    )
    print(
        f"{key[0]} / {key[1]}: "
        f"{len(subset)} operations; IDs: {ids} [{status}]"
    )


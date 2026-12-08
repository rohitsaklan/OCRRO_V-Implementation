from pathlib import Path
import re
import sys

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR / "src"))

from db import connect

sql_file = PROJECT_DIR / "sql" / "01_create_demo_schema.sql"
sql_text = sql_file.read_text(encoding="utf-8")

# Remove full-line SQL comments and split on SQL*Plus "/" lines.
lines = [
    line for line in sql_text.splitlines()
    if not line.strip().startswith("--")
]

blocks = re.split(r"(?m)^\s*/\s*$", "\n".join(lines))

statements = []

for block in blocks:
    block = block.strip()
    if not block:
        continue

    # A slash-delimited block is a complete PL/SQL unit.
    if re.match(r"(?is)^\s*BEGIN\b", block):
        statements.append(block)
    else:
        # Ordinary SQL statements in this script end with semicolons.
        statements.extend(
            s.strip() for s in block.split(";") if s.strip()
        )

with connect() as conn:
    with conn.cursor() as cur:
        for i, statement in enumerate(statements, start=1):
            print(f"Executing statement {i}...")
            cur.execute(statement)

    conn.commit()

print("Schema script executed successfully.")

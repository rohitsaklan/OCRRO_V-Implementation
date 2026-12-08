import sys
from pathlib import Path

from config import WORKLOAD, RESULTS
from db import connect


def fetch_results(cur, sql):
    cur.execute(sql)
    return cur.fetchall()


def capture_explain_plan(cur, sql, statement_id):
    cur.execute(
        f"EXPLAIN PLAN SET STATEMENT_ID = '{statement_id}' FOR {sql}"
    )
    cur.execute(
        """
        SELECT plan_table_output
        FROM TABLE(
            DBMS_XPLAN.DISPLAY(
                'PLAN_TABLE',
                :sid,
                'BASIC +PREDICATE'
            )
        )
        """,
        sid=statement_id
    )
    return [row[0] for row in cur.fetchall()]


def main():
    RESULTS.mkdir(exist_ok=True)
    plan_file = RESULTS / "estimated_execution_plans.txt"

    with connect() as conn:
        with conn.cursor() as cur, plan_file.open(
            "w", encoding="utf-8"
        ) as output:

            for query in WORKLOAD:
                print(f"\nChecking {query['query_id']}")

                reference_rows = None

                for variant, sql in query["variants"].items():
                    print(f"  Testing {variant}...")

                    rows = fetch_results(cur, sql)
                    normalized = sorted(repr(row) for row in rows)

                    if reference_rows is None:
                        reference_rows = normalized
                        equivalent = True
                    else:
                        equivalent = normalized == reference_rows

                    print(
                        f"    Rows: {len(rows)}; "
                        f"equivalent to CBO: {equivalent}"
                    )

                    if not equivalent:
                        raise RuntimeError(
                            f"Result mismatch: {query['query_id']} / "
                            f"{variant}"
                        )

                    statement_id = (
                        query["query_id"] + "_" + variant
                    )[:30].upper()

                    plan = capture_explain_plan(
                        cur, sql, statement_id
                    )

                    output.write(
                        f"\n{'=' * 72}\n"
                        f"Query: {query['query_id']}\n"
                        f"Variant: {variant}\n"
                        f"Statement ID: {statement_id}\n"
                        f"{'=' * 72}\n"
                    )
                    output.write("\n".join(plan) + "\n")

                print("  All variants returned equivalent results.")

    print(f"\nValidation passed.")
    print(f"Estimated plans saved to: {plan_file}")


if __name__ == "__main__":
    main()

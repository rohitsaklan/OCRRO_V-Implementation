import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / '.env')

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
RESULTS.mkdir(exist_ok=True)

ORACLE_USER = os.getenv("ORACLE_USER", "")
ORACLE_PASSWORD = os.getenv("ORACLE_PASSWORD", "")
ORACLE_DSN = os.getenv("ORACLE_DSN", "localhost:1521/FREEPDB1")

# Query variants must be semantically equivalent. Hints are candidates only;
# Oracle can ignore hints or produce the same plan.
WORKLOAD = [
    {
        "query_id": "Q1_region_date_aggregate",
        "description": "Regional order totals over a date range",
        "variants": {
            "CBO": """SELECT c.region, COUNT(*) AS order_count, SUM(o.amount) AS total_amount
FROM ocrro_orders o JOIN ocrro_customers c ON c.customer_id=o.customer_id
WHERE o.order_date >= DATE '2024-01-01'
  AND o.order_date < DATE '2025-01-01'
GROUP BY c.region""",
            "INDEX_CANDIDATE": """SELECT /*+ INDEX(o IDX_OCRRO_ORDERS_DATE) */ c.region, COUNT(*) AS order_count, SUM(o.amount) AS total_amount
FROM ocrro_orders o JOIN ocrro_customers c ON c.customer_id=o.customer_id
WHERE o.order_date >= DATE '2024-01-01'
  AND o.order_date < DATE '2025-01-01'
GROUP BY c.region""",
            "FULL_SCAN_CANDIDATE": """SELECT /*+ FULL(o) USE_HASH(c) */ c.region, COUNT(*) AS order_count, SUM(o.amount) AS total_amount
FROM ocrro_orders o JOIN ocrro_customers c ON c.customer_id=o.customer_id
WHERE o.order_date >= DATE '2024-01-01'
  AND o.order_date < DATE '2025-01-01'
GROUP BY c.region""",
        },
    },
    {
        "query_id": "Q2_customer_segment",
        "description": "Customer segment count and revenue",
        "variants": {
            "CBO": """SELECT c.segment, COUNT(*) AS order_count, SUM(o.amount) AS total_amount
FROM ocrro_customers c JOIN ocrro_orders o ON o.customer_id=c.customer_id
WHERE c.region = 'NORTH' AND o.status IN ('SHIPPED','CLOSED')
GROUP BY c.segment""",
            "NESTED_LOOP_CANDIDATE": """SELECT /*+ USE_NL(o) INDEX(o IDX_OCRRO_ORDERS_CUSTOMER) */ c.segment, COUNT(*) AS order_count, SUM(o.amount) AS total_amount
FROM ocrro_customers c JOIN ocrro_orders o ON o.customer_id=c.customer_id
WHERE c.region = 'NORTH' AND o.status IN ('SHIPPED','CLOSED')
GROUP BY c.segment""",
            "HASH_JOIN_CANDIDATE": """SELECT /*+ USE_HASH(o) FULL(o) */ c.segment, COUNT(*) AS order_count, SUM(o.amount) AS total_amount
FROM ocrro_customers c JOIN ocrro_orders o ON o.customer_id=c.customer_id
WHERE c.region = 'NORTH' AND o.status IN ('SHIPPED','CLOSED')
GROUP BY c.segment""",
        },
    },
]

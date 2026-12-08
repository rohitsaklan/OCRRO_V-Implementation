# OCRRO-V: executable research prototype

This project is a **measurement-oriented prototype**, not a claim of validated performance. It connects Python to a user-provided Oracle Database, runs explicitly configured SQL variants, records measured latency and row counts, applies a risk/uncertainty/VoE policy to previously measured variants, and generates tables/plots from collected CSV files.

## Important distinction
- The included local policy tests validate code behavior only.
- Real database results are produced only after you configure a working Oracle connection and run the benchmark against your database.
- The sample workload is a small demonstration schema, not TPC-H and not a substitute for a full benchmark.
- Do not run this on production. Use a disposable test schema and test data.
- Candidate SQL variants must be semantically equivalent. The tool cannot prove equivalence automatically.
- The prototype does not automatically alter Oracle SQL Plan Management baselines or force plans. That integration requires separate review and appropriate Oracle privileges/licensing.

## 1. Requirements (Windows)
Install Python 3.10+ and Oracle Database. In PowerShell:
```powershell
py -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```
`python-oracledb` Thin mode normally needs no Oracle Client installation. If your database configuration requires Thick mode, consult python-oracledb documentation.

## 2. Create a test user/schema
Connect as an authorized DBA in SQL Developer or SQL*Plus and create a dedicated test user. Example only; choose your own secure password and tablespace:
```sql
CREATE USER OCRRO_TEST IDENTIFIED BY "ChangeThis_OnlyForLocalTesting";
GRANT CREATE SESSION, CREATE TABLE, CREATE SEQUENCE, CREATE VIEW TO OCRRO_TEST;
ALTER USER OCRRO_TEST QUOTA UNLIMITED ON USERS;
```
Run `sql/01_create_demo_schema.sql` connected as OCRRO_TEST, then `sql/02_load_demo_data.sql`.
If the USERS tablespace is not present, use your local tablespace name.

## 3. Configure the connection
Copy `.env.example` to `.env` and set:
- `ORACLE_USER`
- `ORACLE_PASSWORD`
- `ORACLE_DSN`, e.g. `localhost:1521/FREEPDB1` or `localhost:1521/XEPDB1`

Do not commit or share `.env`. Alternatively set the variables in PowerShell:
```powershell
$env:ORACLE_USER="OCRRO_TEST"
$env:ORACLE_PASSWORD="your-password"
$env:ORACLE_DSN="localhost:1521/FREEPDB1"
```

## 4. Smoke-test connection
```powershell
python src/check_connection.py
```

## 5. Run the database benchmark
```powershell
python src/run_benchmark.py --repetitions 7 --warmups 2
```
This runs all configured variants, including warmups, and records elapsed wall-clock time, returned row count, query label, variant label, and errors. Queries run repeatedly and may affect database cache state; keep the machine otherwise idle and document hardware/database settings.

Output:
- `results/raw_runs.csv`: one record per run
- `results/summary.csv`: medians, IQR and p95 per query/variant
- `results/benchmark_metadata.json`: configuration metadata

The provided variants use Oracle optimizer hints as **candidate alternatives**, but Oracle may ignore hints or choose the same plan. Verify plans separately before interpreting results. For a research-grade test, use DBMS_XPLAN and/or SQL monitoring where licensed and authorized, record plan hashes and resource statistics, and verify semantic equivalence.

## 6. Run policy replay and create plots
```powershell
python src/analyze_results.py
```
This creates `results/table7_latency.csv`, `table8_regression_overhead.csv`, `table10_ablation_template.csv` and PNG plots. Table 9 recovery metrics require a time-stamped workload-shift experiment and are not fabricated by this script. If fewer than two valid variants exist, the script reports that the comparison is incomplete.

## 7. How this maps to OCRRO-V
- Oracle CBO baseline: the unhinted query variant.
- Candidate ranking: measured candidate latencies are used to build a simple latency/risk profile.
- Uncertainty: dispersion across repeated executions.
- VoE: run another candidate only when expected benefit of additional evidence exceeds the configured evidence cost; this prototype's offline benchmark measures all variants for evaluation, while `src/policy.py` exposes the online decision rule.
- Shift detection: `src/shift_detector.py` flags distribution changes in recent latency/features using a simple rolling z-score detector. This is a baseline implementation and should be replaced/evaluated with a pre-registered detector for publication.
- Recovery: measure time from shift injection to the policy returning to its configured performance target. This is not automatically asserted by the offline benchmark.

## 8. Research integrity checklist
Before reporting results:
1. Record Oracle version/edition, OS, CPU/RAM, schema size, indexes, optimizer settings, and Python/package versions.
2. Use a fixed query set and predefine warmups, repetitions, regression threshold and recovery criterion.
3. Run at least 5-10 independent repetitions or workload sessions; consider paired bootstrap confidence intervals.
4. Validate that each candidate returns the same result set as baseline (including NULL/order semantics).
5. Capture execution plans and confirm the candidates actually exercise meaningful plan alternatives.
6. Report all exclusions and failures. Do not copy illustrative/hypothetical values from manuscript drafts into measured results.

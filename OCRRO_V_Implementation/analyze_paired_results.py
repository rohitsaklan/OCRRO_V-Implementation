
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"

source = RESULTS / "raw_runs_randomized_30.csv"
output = RESULTS / "paired_statistical_analysis_randomized_30.csv"

df = pd.read_csv(source)

required = {
    "round", "query", "variant",
    "elapsed_ms", "result_equivalence"
}
missing = required - set(df.columns)

if missing:
    raise ValueError(f"Missing columns: {sorted(missing)}")

df["elapsed_ms"] = pd.to_numeric(df["elapsed_ms"], errors="raise")

if not df["result_equivalence"].astype(str).str.upper().eq("PASS").all():
    raise ValueError("Some runs failed result-equivalence validation.")

comparisons = [
    ("Q1_region_date_aggregate", "INDEX_CANDIDATE"),
    ("Q1_region_date_aggregate", "FULL_SCAN_CANDIDATE"),
    ("Q2_customer_segment", "HASH_JOIN_CANDIDATE"),
    ("Q2_customer_segment", "NESTED_LOOP_CANDIDATE"),
]

rng = np.random.default_rng(20261029)
records = []

for query, candidate in comparisons:
    subset = df[df["query"] == query]

    cbo = subset[subset["variant"] == "CBO"][
        ["round", "elapsed_ms"]
    ].rename(columns={"elapsed_ms": "cbo_ms"})

    cand = subset[subset["variant"] == candidate][
        ["round", "elapsed_ms"]
    ].rename(columns={"elapsed_ms": "candidate_ms"})

    paired = cbo.merge(
        cand, on="round", how="inner", validate="one_to_one"
    ).sort_values("round")

    if len(paired) != 30:
        raise ValueError(
            f"{query}/{candidate}: expected 30 paired rounds, "
            f"found {len(paired)}."
        )

    # Positive difference means candidate is faster.
    difference = (
        paired["cbo_ms"].to_numpy()
        - paired["candidate_ms"].to_numpy()
    )

    boot_indices = rng.integers(
        0, len(difference), size=(10000, len(difference))
    )

    boot_means = difference[boot_indices].mean(axis=1)
    boot_medians = np.median(difference[boot_indices], axis=1)

    mean_ci = np.quantile(boot_means, [0.025, 0.975])
    median_ci = np.quantile(boot_medians, [0.025, 0.975])

    test = wilcoxon(
        paired["cbo_ms"],
        paired["candidate_ms"],
        alternative="two-sided",
        zero_method="wilcox",
        method="approx"
    )

    cbo_median = paired["cbo_ms"].median()
    candidate_median = paired["candidate_ms"].median()

    records.append({
        "query": query,
        "candidate": candidate,
        "paired_rounds": len(paired),
        "cbo_median_ms": cbo_median,
        "candidate_median_ms": candidate_median,
        "median_latency_reduction_pct": (
            100 * (cbo_median - candidate_median) / cbo_median
        ),
        "mean_paired_reduction_ms": difference.mean(),
        "median_paired_reduction_ms": np.median(difference),
        "mean_ci95_low_ms": mean_ci[0],
        "mean_ci95_high_ms": mean_ci[1],
        "median_ci95_low_ms": median_ci[0],
        "median_ci95_high_ms": median_ci[1],
        "wilcoxon_p_raw": test.pvalue,
        "candidate_faster_rounds": int((difference > 0).sum()),
        "candidate_slower_rounds": int((difference < 0).sum()),
        "ties": int((difference == 0).sum())
    })

result = pd.DataFrame(records)

# Holm correction for the four comparisons.
p_values = result["wilcoxon_p_raw"].to_numpy()
order = np.argsort(p_values)
m = len(p_values)

adjusted_sorted = np.maximum.accumulate([
    min(1.0, (m - i) * p_values[order[i]])
    for i in range(m)
])

holm = np.empty(m)
holm[order] = adjusted_sorted

result["wilcoxon_p_holm"] = holm
result["significant_at_0_05"] = holm < 0.05

result.to_csv(output, index=False)

pd.set_option("display.max_columns", None)
pd.set_option("display.width", 220)

print("\nPAIRED STATISTICAL ANALYSIS")
print(result.to_string(
    index=False,
    float_format=lambda x: f"{x:.5f}"
))
print(f"\nResults saved to: {output}")
print("\nPositive reduction means the candidate was faster than CBO.")

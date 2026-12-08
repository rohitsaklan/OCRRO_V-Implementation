import csv, statistics
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from config import RESULTS

def read_csv(path):
    with path.open(newline="",encoding="utf-8") as f: return list(csv.DictReader(f))

def write_csv(path, rows):
    if not rows: return
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

def main():
    summary_path=RESULTS/"summary.csv"
    if not summary_path.exists():
        raise SystemExit("No summary.csv found. Run src/run_benchmark.py first.")
    summaries=read_csv(summary_path)
    byq={}
    for r in summaries: byq.setdefault(r["query_id"],{})[r["variant"]]=r
    table7=[]; table8=[]
    raw_path=RESULTS/"raw_runs.csv"
    raw=read_csv(raw_path) if raw_path.exists() else []
    for qid, variants in byq.items():
        if "CBO" not in variants:
            print("Skipping",qid,"because CBO baseline is missing"); continue
        base=float(variants["CBO"]["median_ms"])
        for name,s in variants.items():
            med=float(s["median_ms"])
            imp=(base-med)/base*100 if base else 0
            table7.append({"query_id":qid,"variant":name,"n":s["n"],"median_ms":round(med,4),
                           "iqr_ms":round(float(s["iqr_ms"]),4),"p95_ms":round(float(s["p95_ms"]),4),
                           "improvement_vs_CBO_pct":round(imp,3)})
            records=[r for r in raw if r["query_id"]==qid and r["variant"]==name and r["phase"]=="measurement" and r["status"]=="OK"]
            regressions=sum(float(r["elapsed_ms"])>base*1.10 for r in records)
            table8.append({"query_id":qid,"variant":name,"n":len(records),
                           "regression_threshold_pct":10,
                           "regression_rate_pct":round(100*regressions/len(records),3) if records else "",
                           "median_ms":round(med,4),"p95_ms":round(float(s["p95_ms"]),4),
                           "measurement_overhead_ms":""})
    write_csv(RESULTS/"table7_latency.csv",table7)
    write_csv(RESULTS/"table8_regression_overhead.csv",table8)
    # Charts from actual summaries only.
    for qid, variants in byq.items():
        names=list(variants)
        vals=[float(variants[n]["median_ms"]) for n in names]
        plt.figure(figsize=(8,4.5)); plt.bar(names,vals); plt.ylabel("Median elapsed time (ms)")
        plt.title(f"Measured latency: {qid}"); plt.xticks(rotation=20,ha="right"); plt.tight_layout()
        plt.savefig(RESULTS/f"latency_{qid}.png",dpi=180); plt.close()
    # Honest ablation placeholder: variants are not true component ablations unless separately implemented.
    note = [{"status":"NOT_MEASURED","reason":"Ablation requires separate runs with each OCRRO-V component disabled; do not infer from optimizer-hint variants."}]
    write_csv(RESULTS/"table10_ablation_template.csv",note)
    print("Generated measured-data tables/plots under",RESULTS)
    print("Table 9 recovery metrics are not generated: they require a controlled time-stamped shift-injection run.")
    print("Table 10 is intentionally a placeholder until genuine component ablation runs are implemented.")
    print("Regression threshold is currently >10% slower than the CBO median; pre-register/change it before final experiments.")

if __name__=="__main__": main()

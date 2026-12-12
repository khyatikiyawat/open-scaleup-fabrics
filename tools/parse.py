#!/usr/bin/env python3
"""Parse every planned run into results/all_runs.csv (one row per run).

Microbenchmarks: each workload layer is one blocking collective; its completion time is the layer's
"fwd total comm" column in ncclFlowModel_EndToEnd.csv (microseconds; notes/phase1_code_findings.md section 6).
time_us = median over the R repetitions (min/max/n kept). algbw_GBps = size_bytes / time (10^9 B/s).
No bus bandwidth is computed. E6 (full workload): total time, total compute, total exposed comm from the
"total exposed comm,...,total comp,...,total time,..." line, plus Expose TP / DP from the summary row.
Only runs whose folder is complete (tools/run_sweep.py completion check) get values.
"""
import csv
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import run_sweep  # noqa: E402

SIZE = {"K": 1 << 10, "M": 1 << 20, "G": 1 << 30}
FIELDS = ["run_id", "experiment", "fabric", "collective", "size_label", "size_bytes", "N", "R_sim_gbps",
          "link_latency_ns", "payload_B", "overhead_B", "nvls", "as_send_lat_us", "algorithm", "complete",
          "n_reps", "time_us", "time_us_min", "time_us_max", "algbw_GBps",
          "e6_total_time_us", "e6_total_comp_us", "e6_exposed_comm_us", "e6_expose_tp_us", "e6_expose_dp_us",
          "topology", "config", "workload", "output_dir"]


def describe(r):
    topo = os.path.basename(r["topology"])
    d = dict(N="", R_sim_gbps="", link_latency_ns="", payload_B="", overhead_B="")
    m = re.match(r"esun_N([\d.]+)_R(\d+)G_P(\d+)_O(\d+)_(\d+)ns", topo)
    if m:
        d.update(fabric="esun", N=m.group(1), R_sim_gbps=m.group(2), payload_B=m.group(3), overhead_B=m.group(4),
                 link_latency_ns=m.group(5))
    else:
        lat = re.match(r"nvlink_3600G_(\d+)ns", topo)
        d.update(fabric="nvlink", R_sim_gbps="3600", link_latency_ns=lat.group(1) if lat else "25",
                 payload_B=re.search(r"_(\d+)\.conf$", r["config"]).group(1))
    d["nvls"] = r["env"].get("AS_NVLS_ENABLE", "")
    d["as_send_lat_us"] = r["env"].get("AS_SEND_LAT", "unset")
    mm = re.search(r"micro_(\w+?)_(\d+)([KMG])(?:_gap)?\.txt$", r["workload"])
    if mm:
        d.update(collective=mm.group(1), size_label=mm.group(2) + mm.group(3),
                 size_bytes=int(mm.group(2)) * SIZE[mm.group(3)])
    else:
        d.update(collective="llama7b_step", size_label="", size_bytes="")
    return d


def parse_e2e(path):
    lines = open(path).read().splitlines()
    summary = lines[1].split(",")
    layers = [ln.split(",") for ln in lines[3:] if ln and not ln.startswith(("SUM,", "total exposed comm"))]
    tot = next(ln for ln in lines if ln.startswith("total exposed comm")).split(",")
    num = lambda s: float(s.strip().split(" ")[0])  # "413 (27.08%)" -> 413
    return dict(layers=layers, total_exposed=float(tot[1]), total_comp=float(tot[3]), total_time=float(tot[5]),
                expose_dp=num(summary[1]), expose_tp=num(summary[3]))


def main():
    import argparse
    ap = argparse.ArgumentParser(description="Parse run folders into one CSV row per planned run.")
    ap.add_argument("--runs-dir", default=run_sweep.RUNS,
                    help="folder holding <run_id>/ subfolders (default: runs/, or $RUNS_DIR); evidence/runs for the shipped copies")
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "all_runs.csv"))
    args = ap.parse_args()
    run_sweep.RUNS = os.path.abspath(args.runs_dir)
    runs = run_sweep.read_plan()
    out = []
    for r in runs.values():
        d = os.path.join(run_sweep.RUNS, r["run_id"])
        if not os.path.isdir(d):
            continue
        complete, ex, algo, wall = run_sweep.completion(r)
        row = dict(run_id=r["run_id"], experiment=";".join(r["experiment"]), algorithm=algo, complete=complete,
                   topology=r["topology"], config=r["config"], workload=r["workload"], output_dir=f"runs/{r['run_id']}")
        row.update(describe(r))
        if complete:
            e = parse_e2e(os.path.join(d, "ncclFlowModel_EndToEnd.csv"))
            if row["collective"] == "llama7b_step":
                row.update(e6_total_time_us=e["total_time"], e6_total_comp_us=e["total_comp"],
                           e6_exposed_comm_us=e["total_exposed"], e6_expose_tp_us=e["expose_tp"],
                           e6_expose_dp_us=e["expose_dp"])
            else:
                t = [float(x[8]) for x in e["layers"]]  # fwd total comm (us)
                med = statistics.median(t)
                row.update(n_reps=len(t), time_us=round(med, 3), time_us_min=min(t), time_us_max=max(t),
                           algbw_GBps=round(row["size_bytes"] / (med * 1e-6) / 1e9, 4))
        out.append(row)
    out.sort(key=lambda x: (x["run_id"].split("__")[0], x["collective"], x["size_bytes"] or 0))
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(out)
    print(f"{len(out)} runs -> {os.path.relpath(args.out)} ({sum(1 for x in out if x['complete'])} complete)")


if __name__ == "__main__":
    main()

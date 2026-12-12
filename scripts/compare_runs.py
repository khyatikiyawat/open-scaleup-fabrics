#!/usr/bin/env python3
"""Compare freshly simulated runs with the released results.

For every run that is complete in --runs-dir, ncclFlowModel_EndToEnd.csv is compared byte for byte with
evidence/runs/<run_id>/ and the parsed values with results/all_runs.csv. Verdicts:
  IDENTICAL  the EndToEnd file is byte-identical (expected for every ring collective and every NVLink 4 run)
  WITHIN     not identical, but the median collective time is within --rtol (default 0.2%) of the released median,
             inside the released min..max range of repetitions, and the repetition count matches (observed for
             ESUN all-to-all, whose packet ordering varies from run to run; see docs/MODIFICATIONS.md, I7)
  FAIL       anything else
Exit status 1 if any run fails or none is complete.

Usage: python scripts/compare_runs.py --runs-dir <folder with <run_id>/ subfolders> [--rtol 0.002]
"""
import argparse
import csv
import filecmp
import os
import subprocess
import sys
import tempfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs-dir", required=True)
    ap.add_argument("--rtol", type=float, default=2e-3)
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "fresh.csv")
        subprocess.run([sys.executable, os.path.join(ROOT, "tools", "parse.py"), "--runs-dir", a.runs_dir, "--out", out],
                       check=True, stdout=subprocess.DEVNULL)
        fresh = [r for r in csv.DictReader(open(out)) if r["complete"] == "True"]
    ref = {r["run_id"]: r for r in csv.DictReader(open(os.path.join(ROOT, "results", "all_runs.csv")))}
    if not fresh:
        print("no complete runs found in", a.runs_dir)
        return 1
    bad = n_same = 0
    print(f"{'run_id':45s} {'released_us':>14s} {'fresh_us':>14s} {'rel_diff':>10s}  verdict")
    for r in fresh:
        rid, g = r["run_id"], ref[r["run_id"]]
        same = filecmp.cmp(os.path.join(a.runs_dir, rid, "ncclFlowModel_EndToEnd.csv"),
                           os.path.join(ROOT, "evidence", "runs", rid, "ncclFlowModel_EndToEnd.csv"), shallow=False)
        key = "time_us" if g["time_us"] else "e6_total_time_us"
        x, y = float(g[key]), float(r[key])
        rel = abs(y - x) / x
        if same:
            verdict = "IDENTICAL"
        elif (key == "time_us" and rel <= a.rtol and r["n_reps"] == g["n_reps"]
              and float(g["time_us_min"]) <= y <= float(g["time_us_max"])):
            verdict = "WITHIN"
        else:
            verdict = "FAIL"
        bad += verdict == "FAIL"
        n_same += same
        print(f"{rid:45s} {x:14.3f} {y:14.3f} {rel:10.2e}  {verdict}")
    print(f"{len(fresh)} runs: {n_same} identical, {len(fresh) - n_same - bad} within tolerance, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

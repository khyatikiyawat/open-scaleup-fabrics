#!/usr/bin/env python3
"""Emit SimAI microbenchmark workloads: one file per (collective, size).

Format (notes/phase1_code_findings.md section 3): HYBRID_TRANSFORMER_FWD_IN_BCKWD header, layer count,
then one line per layer:
  name dep fwd_comp fwd_type fwd_size ig_comp ig_type ig_size wg_comp wg_type wg_size update
The collective sits in the forward column (TP group, blocking), so the R repetitions run back to back
and each layer's "fwd total comm" in ncclFlowModel_EndToEnd.csv is one collective's completion time.
Compute times are 1 ns (minimum non-zero tick); backward columns carry no communication.
Size = per-rank buffer in bytes (nccl-tests "size"); SimAI raises fwd sizes below 4096 to 4096.
"""
import argparse
import os

COLLECTIVES = ["ALLREDUCE", "ALLGATHER", "REDUCESCATTER", "ALLTOALL"]
SIZES = [4 * 1024 * 4 ** i for i in range(10)]  # 4K, 16K, ..., 1G
TP = 8


def label(n):
    for unit, div in (("G", 1 << 30), ("M", 1 << 20), ("K", 1 << 10)):
        if n % div == 0:
            return f"{n // div}{unit}"
    return str(n)


def reps_for(size):
    if size <= 4 << 20:
        return 10
    if size <= 64 << 20:
        return 5
    return 3


def workload_text(coll, size, reps):
    header = (f"HYBRID_TRANSFORMER_FWD_IN_BCKWD model_parallel_NPU_group: {TP} ep: 1 pp: 1 vpp: 1 "
              f"ga: 1 all_gpus: {TP} checkpoints: 0 checkpoint_initiates: 0")
    lines = [header, str(reps)]
    for i in range(reps):
        lines.append(f"micro_{coll.lower()}_{i}\t-1\t1\t{coll}\t{size}\t1\tNONE\t0\t1\tNONE\t0\t1")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "workloads", "micro"))
    ap.add_argument("--collectives", nargs="*", default=COLLECTIVES)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    n = 0
    for coll in args.collectives:
        for size in SIZES:
            path = os.path.join(args.out, f"micro_{coll.lower()}_{label(size)}.txt")
            with open(path, "w") as f:
                f.write(workload_text(coll, size, reps_for(size)))
            n += 1
    print(f"wrote {n} workload files to {os.path.normpath(args.out)}")


if __name__ == "__main__":
    main()

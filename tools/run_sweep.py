#!/usr/bin/env python3
"""Plan and execute the study's SimAI runs; maintain a manifest of executed commands (runs/manifest.csv, not tracked).

Every run executes in its own folder runs/<run_id>/ (the ns-3 binary writes ncclFlowModel_*.csv into the
current directory). A run is skipped when its folder already holds a complete result: exit status 0 AND
ncclFlowModel_EndToEnd.csv has one row per workload layer plus the "total exposed comm" line. (SimAI can exit
0 with an unfinished collective, so exit status alone is not trusted.)

Usage:
  tools/run_sweep.py plan                       # write runs/plan.csv (all experiments)
  tools/run_sweep.py run --jobs 14 [--exp E1 E2] [--only REGEX] [--dry-run]
  tools/run_sweep.py manifest                   # rebuild manifest rows for every planned run folder

Baseline (notes/phase3_configs.md): ESUN N=4, 200 ns, P=4096, O=54 (R_sim 3198 Gb/s), cfg/payload_4096.conf;
NVLink 3600 Gb/s / 25 ns; env AS_SEND_LAT=11.8 SIMAI_PAT_ENABLE=0 AS_NVLS_ENABLE=0; -t 1.
"""
import argparse
import csv
import fcntl
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import rates  # noqa: E402

SIMAI = os.path.normpath(os.environ.get("SIMAI_DIR", os.path.join(ROOT, "third_party", "SimAI")))  # setup/setup_simai.sh
BIN = os.path.join(SIMAI, "bin", "SimAI_simulator")
PLAN = os.path.join(ROOT, "runs", "plan.csv")
RUNS = os.path.abspath(os.environ.get("RUNS_DIR", os.path.join(ROOT, "runs")))  # run folders; RUNS_DIR keeps runs/ clean
MANIFEST = os.path.join(RUNS, "manifest.csv")
CFG_TOKEN = "@CFG_DIR@"  # configs name cfg/none.txt through this token; resolved per run (resolved_config)
THREADS = 1

SIZES = ["4K", "16K", "64K", "256K", "1M", "4M", "16M", "64M", "256M", "1G"]
COLLS = ["allreduce", "allgather", "reducescatter", "alltoall"]
BASE_ENV = {"AS_SEND_LAT": "11.8", "SIMAI_PAT_ENABLE": "0", "AS_NVLS_ENABLE": "0"}
NVLINK_TOPO = "topo/nvlink_3600G_25ns.txt"
E6_WORKLOAD = "workloads/aicb/llama7b_tp8_aiob_h100nvl_nodp.txt"
ALGO = {"0": "TREE", "1": "RING", "2": "COLLNET_DIRECT", "3": "COLLNET_CHAIN", "4": "NVLS", "5": "NVLS_TREE", "6": "PAT"}

MANIFEST_FIELDS = ["run_id", "experiment", "changed_params", "topology", "config", "workload", "env", "threads",
                   "output_dir", "exit_status", "algorithm", "notes", "complete", "wall_s", "command"]


def esun(n=4, p=4096, o=54, lat=200):
    rsim = rates.r_sim_gbps(n, p, o)
    return f"topo/esun_N{n}_R{rsim}G_P{p}_O{o}_{lat}ns.txt", f"cfg/payload_{p}.conf"


def plan():
    """Return {run_id: spec}; specs shared by several experiments carry all experiment tags."""
    runs = {}

    def add(exp, run_id, topo, cfg, workload, env, changed):
        if run_id in runs:
            runs[run_id]["experiment"].append(exp)
            return
        runs[run_id] = dict(run_id=run_id, experiment=[exp], topology=topo, config=cfg, workload=workload,
                            env=env, changed_params=changed)

    def micro(c, s):
        return f"workloads/micro/micro_{c}_{s}.txt"

    bt, bc = esun()
    for c in COLLS:
        for s in SIZES:
            add("E1", f"nvlink_base__{c}_{s}", NVLINK_TOPO, "cfg/payload_4096.conf", micro(c, s), dict(BASE_ENV),
                "fabric=nvlink")
            add("E1", f"esun_base__{c}_{s}", bt, bc, micro(c, s), dict(BASE_ENV), "fabric=esun (baseline)")
    for n in (2, 4, 8):
        t, cf = esun(n=n)
        for c in ("allreduce", "alltoall"):
            for s in SIZES:
                rid = "esun_base" if n == 4 else f"esun_N{n}"
                add("E2", f"{rid}__{c}_{s}", t, cf, micro(c, s), dict(BASE_ENV),
                    "fabric=esun (baseline)" if n == 4 else f"N={n} (R_sim={rates.r_sim_gbps(n, 4096, 54)}G)")
    for lat in (200, 300, 500):
        t, cf = esun(lat=lat)
        for s in SIZES:
            rid = "esun_base" if lat == 200 else f"esun_lat{lat}"
            add("E3", f"{rid}__allreduce_{s}", t, cf, micro("allreduce", s), dict(BASE_ENV),
                "fabric=esun (baseline)" if lat == 200 else f"link_latency={lat}ns")
    for p in (256, 1024, 4096):
        for o in (54, 82):
            t, cf = esun(p=p, o=o)
            for s in SIZES:
                base = (p, o) == (4096, 54)
                rid = "esun_base" if base else f"esun_P{p}_O{o}"
                changed = "fabric=esun (baseline)" if base else (
                    f"payload={p}; O={o} (R_sim={rates.r_sim_gbps(4, p, o)}G)" if p != 4096
                    else f"O={o} (R_sim={rates.r_sim_gbps(4, p, o)}G)")
                add("E4", f"{rid}__allreduce_{s}", t, cf, micro("allreduce", s), dict(BASE_ENV), changed)
    for nvls in ("0", "1"):
        for s in SIZES:
            rid = "nvlink_base" if nvls == "0" else "nvlink_nvls1"
            add("E5", f"{rid}__allreduce_{s}", NVLINK_TOPO, "cfg/payload_4096.conf", micro("allreduce", s),
                dict(BASE_ENV, AS_NVLS_ENABLE=nvls), "fabric=nvlink" if nvls == "0" else "AS_NVLS_ENABLE=1")
    for s in SIZES:  # E5b: NVLS chunk granularity sensitivity (vs E5 nvlink_nvls1, default 4 chunks)
        add("E5b", f"nvlink_nvls1_ck16__allreduce_{s}", NVLINK_TOPO, "cfg/payload_4096.conf", micro("allreduce", s),
            dict(BASE_ENV, AS_NVLS_ENABLE="1", AS_NVLS_CHUNK_COUNT="16"), "AS_NVLS_ENABLE=1; AS_NVLS_CHUNK_COUNT=16")
    for chunks, lat in ((64, "0.184"), (256, "0.046")):  # E5c: approximate streaming NVLS (patch 3)
        rid = "nvlink_nvls_stream" if chunks == 64 else f"nvlink_nvls_stream{chunks}"
        for s in SIZES[5:]:  # NVLS engages only at >= 2 MiB
            add("E5c", f"{rid}__allreduce_{s}", NVLINK_TOPO, "cfg/payload_4096.conf", micro("allreduce", s),
                dict(BASE_ENV, AS_NVLS_ENABLE="1", AS_NVLS_CHUNK_COUNT=str(chunks), AS_NVLS_SEND_LAT=lat),
                f"AS_NVLS_ENABLE=1; AS_NVLS_CHUNK_COUNT={chunks}; AS_NVLS_SEND_LAT={lat} (11.8 us / {chunks})")
    for chunks, lat in ((64, "0.184"), (256, "0.046")):  # E5d: E5c + per-chunk send-completion gate (patch 3)
        rid = "nvlink_nvls_pipe" if chunks == 64 else f"nvlink_nvls_pipe{chunks}"
        for s in SIZES[5:]:
            add("E5d", f"{rid}__allreduce_{s}", NVLINK_TOPO, "cfg/payload_4096.conf", micro("allreduce", s),
                dict(BASE_ENV, AS_NVLS_ENABLE="1", AS_NVLS_CHUNK_COUNT=str(chunks), AS_NVLS_SEND_LAT=lat,
                     AS_NVLS_PIPELINE="1"),
                f"E5c ({chunks} chunks, {lat} us) + AS_NVLS_PIPELINE=1")
    add("E6", "e6_nvlink", NVLINK_TOPO, "cfg/payload_4096.conf", E6_WORKLOAD, dict(BASE_ENV), "fabric=nvlink")
    for n in (2, 4, 8):
        t, cf = esun(n=n)
        add("E6", f"e6_esun_N{n}", t, cf, E6_WORKLOAD, dict(BASE_ENV),
            "fabric=esun (baseline)" if n == 4 else f"fabric=esun; N={n}")
    for s in SIZES:
        env = {k: v for k, v in BASE_ENV.items() if k != "AS_SEND_LAT"}
        add("S1", f"esun_sendlat_default__allreduce_{s}", bt, bc, micro("allreduce", s), env,
            "AS_SEND_LAT unset (SimAI NET table)")
    for s in SIZES:  # S1b: NVLink on SimAI's own default (NVLink) table, so S1 can be compared symmetrically
        env = {k: v for k, v in BASE_ENV.items() if k != "AS_SEND_LAT"}
        add("S1b", f"nvlink_sendlat_default__allreduce_{s}", NVLINK_TOPO, "cfg/payload_4096.conf",
            micro("allreduce", s), env, "AS_SEND_LAT unset (SimAI NVLink table)")
    # S3: smaller software delay per step (0, 1, 3 us) for small messages, both fabrics, three ESUN link latencies
    fabrics = [("nvlink", NVLINK_TOPO, "cfg/payload_4096.conf")] + [
        ("esun" if lat == 200 else f"esun_lat{lat}",) + esun(lat=lat) for lat in (200, 300, 500)]
    for d in ("0", "1", "3"):
        for name, topo, cfg in fabrics:
            for s in SIZES[:3]:
                add("S3", f"{name}_sl{d}__allreduce_{s}", topo, cfg, micro("allreduce", s),
                    dict(BASE_ENV, AS_SEND_LAT=d), f"AS_SEND_LAT={d}")
    # Follow-ups (2026-12). F1: NVLink 4 link latency 100 / 200 ns (baseline 25), small all-reduce, software delay
    # 11.8 us and 0 us. F2: iso-bandwidth ESUN (4.5 x 800G = 3.6 Tb/s raw, R_sim 3598). F3: F2 with NVLink's 25 ns
    # links (iso-bandwidth and iso-latency). F2/F3 also run the 7B training step.
    for lat in (100, 200):
        for d in ("11.8", "0"):
            for s in SIZES[:3]:
                rid = f"nvlink_lat{lat}" + ("" if d == "11.8" else "_sl0")
                add("F1", f"{rid}__allreduce_{s}", f"topo/nvlink_3600G_{lat}ns.txt", "cfg/payload_4096.conf",
                    micro("allreduce", s), dict(BASE_ENV, AS_SEND_LAT=d), f"nvlink link_latency={lat}ns; AS_SEND_LAT={d}")
    for exp, rid, lat in (("F2", "esun_iso3600", 200), ("F3", "esun_iso3600_lat25", 25)):
        t, cf = esun(n=4.5, lat=lat)
        for c in ("allreduce", "alltoall"):
            for s in SIZES:
                add(exp, f"{rid}__{c}_{s}", t, cf, micro(c, s), dict(BASE_ENV),
                    f"iso-bandwidth 3.6 Tb/s raw (R_sim={rates.r_sim_gbps(4.5, 4096, 54)}G); link_latency={lat}ns")
        add(exp, f"e6_{rid}", t, cf, E6_WORKLOAD, dict(BASE_ENV), f"fabric=esun; iso-bandwidth; link_latency={lat}ns")
    # F4 (diagnostic): 32 MiB all-reduce, the tensor-parallel message size of the 7B training step, to check whether
    # the F3 training-step slowdown also appears in a standalone collective.
    for rid, (t, cf) in (("nvlink_base", ("topo/nvlink_3600G_25ns.txt", "cfg/payload_4096.conf")),
                         ("esun_base", esun()), ("esun_iso3600", esun(n=4.5, lat=200)),
                         ("esun_iso3600_lat25", esun(n=4.5, lat=25))):
        add("F4", f"{rid}__allreduce_32M", t, cf, "workloads/micro/micro_allreduce_32M.txt", dict(BASE_ENV),
            "32 MiB all-reduce (training-step TP message size)")
    # D (diagnostics, 2026-12-05): config-only switches to locate the ESUN ring residual and the F3 training-step
    # anomaly. cfg/diag_*.conf differ from cfg/payload_*.conf in one line each (HAS_WIN 0 / ACK_HIGH_PRIO 1 /
    # ENABLE_QCN 0). micro_allreduce_32M_gap.txt = 32 MiB all-reduce with 1.48 ms compute before each repetition
    # (about the compute per layer in the 7B step).
    nv = ("topo/nvlink_3600G_25ns.txt", "cfg/payload_4096.conf")
    e_base, e_iso, e_iso25 = esun()[0], esun(n=4.5, lat=200)[0], esun(n=4.5, lat=25)[0]
    e_p256 = esun(p=256)[0]
    w256 = micro("allreduce", "256M")
    gap = "workloads/micro/micro_allreduce_32M_gap.txt"
    for rid, topo, cf, wl, note in [
            ("diag_nowin_nvlink_base", nv[0], "cfg/diag_nowin_4096.conf", w256, "HAS_WIN 0"),
            ("diag_nowin_esun_base", e_base, "cfg/diag_nowin_4096.conf", w256, "HAS_WIN 0"),
            ("diag_nowin_esun_iso3600_lat25", e_iso25, "cfg/diag_nowin_4096.conf", w256, "HAS_WIN 0"),
            ("diag_nowin_esun_P256_O54", e_p256, "cfg/diag_nowin_256.conf", w256, "HAS_WIN 0"),
            ("diag_ackprio_esun_base", e_base, "cfg/diag_ackprio_4096.conf", w256, "ACK_HIGH_PRIO 1"),
            ("diag_ackprio_esun_iso3600_lat25", e_iso25, "cfg/diag_ackprio_4096.conf", w256, "ACK_HIGH_PRIO 1"),
            ("diag_noqcn_esun_iso3600_lat25", e_iso25, "cfg/diag_noqcn_4096.conf", w256, "ENABLE_QCN 0"),
            ("diag_gap_nvlink_base", nv[0], nv[1], gap, "32 MiB with 1.48 ms compute gaps"),
            ("diag_gap_esun_iso3600", e_iso, "cfg/payload_4096.conf", gap, "32 MiB with 1.48 ms compute gaps"),
            ("diag_gap_esun_iso3600_lat25", e_iso25, "cfg/payload_4096.conf", gap, "32 MiB with 1.48 ms compute gaps"),
            ("diag_gap_nowin_esun_iso3600_lat25", e_iso25, "cfg/diag_nowin_4096.conf", gap, "gaps; HAS_WIN 0")]:
        add("D", f"{rid}__allreduce_{'32M' if wl == gap else '256M'}", topo, cf, wl, dict(BASE_ENV), f"diagnostic: {note}")
    return runs


def env_str(env):
    return " ".join(f"{k}={v}" for k, v in sorted(env.items()))


def write_plan(runs):
    os.makedirs(os.path.dirname(PLAN), exist_ok=True)
    with open(PLAN, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["run_id", "experiment", "changed_params", "topology", "config", "workload", "env"])
        for r in runs.values():
            w.writerow([r["run_id"], ";".join(r["experiment"]), r["changed_params"], r["topology"], r["config"],
                        r["workload"], env_str(r["env"])])


def read_plan():
    runs = {}
    with open(PLAN) as f:
        for row in csv.DictReader(f):
            row["experiment"] = row["experiment"].split(";")
            row["env"] = dict(kv.split("=", 1) for kv in row["env"].split()) if row["env"] else {}
            runs[row["run_id"]] = row
    return runs


def command(r):
    d = os.path.join(RUNS, r["run_id"])
    return (f"cd {d} && env -u AS_SEND_LAT {env_str(r['env'])} {BIN} -t {THREADS} "
            f"-w {os.path.join(ROOT, r['workload'])} -n {os.path.join(ROOT, r['topology'])} "
            f"-c {os.path.join(d, 'simai.conf')}  # simai.conf = {r['config']} with {CFG_TOKEN} resolved")


def resolved_config(r, d):
    """Write <run folder>/simai.conf: the planned config with the cfg/ directory token replaced by an absolute path."""
    txt = open(os.path.join(ROOT, r["config"])).read().replace(CFG_TOKEN, os.path.join(ROOT, "cfg"))
    path = os.path.join(d, "simai.conf")
    open(path, "w").write(txt)
    return path


def n_layers(workload):
    with open(os.path.join(ROOT, workload)) as f:
        f.readline()
        return int(f.readline().split()[0])


def completion(r):
    """(complete, exit_status, algorithm, wall_s) from the run folder."""
    d = os.path.join(RUNS, r["run_id"])
    ex = open(os.path.join(d, "exit_status")).read().strip() if os.path.exists(os.path.join(d, "exit_status")) else ""
    e2e = os.path.join(d, "ncclFlowModel_EndToEnd.csv")
    complete = False
    if ex == "0" and os.path.exists(e2e):
        lines = open(e2e).read().splitlines()
        layer_rows = [ln for ln in lines[3:] if ln and not ln.startswith(("SUM,", "total exposed comm"))]
        complete = len(layer_rows) == n_layers(r["workload"]) and any(ln.startswith("total exposed comm") for ln in lines)
    algos = set()
    flows = os.path.join(d, "ncclFlowModel_detailed_flows.csv")
    if not os.path.exists(flows) and os.path.exists(os.path.join(d, "algorithm.txt")):
        algos.update(a for a in open(os.path.join(d, "algorithm.txt")).read().strip().split("|") if a)  # evidence/ copy
    elif os.path.exists(flows):
        with open(flows) as f:
            next(f, None)
            for ln in f:
                parts = ln.split(",")
                if len(parts) > 3:
                    algos.add(ALGO.get(parts[3], parts[3]))
    wall = ""
    if os.path.exists(os.path.join(d, "wall_s")):
        wall = open(os.path.join(d, "wall_s")).read().strip()
    return complete, ex, "|".join(sorted(algos)), wall


def run_one(r, dry):
    d = os.path.join(RUNS, r["run_id"])
    if os.path.isdir(d) and completion(r)[0]:
        return r["run_id"], "skip (complete)"
    cmd = command(r)
    if dry:
        return r["run_id"], "dry-run: " + cmd
    if os.path.isdir(d):
        for fn in os.listdir(d):
            os.remove(os.path.join(d, fn))
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "cmd.txt"), "w").write(cmd + "\n")
    conf = resolved_config(r, d)
    env = {k: v for k, v in os.environ.items()
           if k not in ("AS_SEND_LAT", "AS_NVLS_ENABLE", "SIMAI_PAT_ENABLE", "AS_NVLS_CHUNK_COUNT", "AS_NVLS_SEND_LAT", "AS_NVLS_PIPELINE")}
    env.update(r["env"])
    t0 = time.time()
    with open(os.path.join(d, "stdout.log"), "w") as out:
        p = subprocess.run([BIN, "-t", str(THREADS), "-w", os.path.join(ROOT, r["workload"]),
                            "-n", os.path.join(ROOT, r["topology"]), "-c", conf],
                           cwd=d, env=env, stdout=out, stderr=subprocess.STDOUT)
    open(os.path.join(d, "exit_status"), "w").write(f"{p.returncode}\n")
    open(os.path.join(d, "wall_s"), "w").write(f"{time.time() - t0:.1f}\n")
    ok = completion(r)[0]
    return r["run_id"], f"exit={p.returncode} complete={ok} wall={time.time() - t0:.0f}s"


def update_manifest(runs):
    with open(MANIFEST + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # shards on several nodes share the manifest
        _update_manifest(runs)


def _update_manifest(runs):
    rows = {}
    if os.path.exists(MANIFEST):
        with open(MANIFEST) as f:
            for row in csv.DictReader(f):
                rows[row["run_id"]] = row
    for r in runs.values():
        if not os.path.isdir(os.path.join(RUNS, r["run_id"])):
            continue
        if rows.get(r["run_id"], {}).get("complete") == "True":
            continue  # keep the recorded row (its command is what actually ran, e.g. from another checkout)
        complete, ex, algo, wall = completion(r)
        rows[r["run_id"]] = dict(
            run_id=r["run_id"], experiment=";".join(r["experiment"]), changed_params=r["changed_params"],
            topology=r["topology"], config=r["config"], workload=r["workload"], env=env_str(r["env"]),
            threads=str(THREADS), output_dir=f"runs/{r['run_id']}", exit_status=ex, algorithm=algo,
            notes="" if complete else "INCOMPLETE", complete=str(complete), wall_s=wall, command=command(r))
    with open(MANIFEST, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS, extrasaction="ignore")
        w.writeheader()
        for row in rows.values():
            w.writerow({k: row.get(k, "") for k in MANIFEST_FIELDS})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan")
    pr = sub.add_parser("run")
    pr.add_argument("--jobs", type=int, default=os.cpu_count())
    pr.add_argument("--exp", nargs="*")
    pr.add_argument("--only", help="regex on run_id")
    pr.add_argument("--dry-run", action="store_true")
    pr.add_argument("--shard", default="0/1", help="i/n: take every n-th run (after heaviest-first sort)")
    sub.add_parser("manifest")
    a = ap.parse_args()

    if a.cmd == "plan":
        runs = plan()
        write_plan(runs)
        per = {}
        for r in runs.values():
            for e in r["experiment"]:
                per[e] = per.get(e, 0) + 1
        print(f"{len(runs)} unique runs -> {os.path.relpath(PLAN, ROOT)}; per experiment (incl. shared): {per}")
        return
    runs = read_plan()
    if a.cmd == "manifest":
        update_manifest(runs)
        return
    sel = [r for r in runs.values()
           if (not a.exp or set(a.exp) & set(r["experiment"])) and (not a.only or re.search(a.only, r["run_id"]))]
    # longest first: E6 and the largest sizes
    def weight(r):
        if r["run_id"].startswith("e6_"):
            return 1e12
        m = re.search(r"_(\d+)([KMG])$", r["run_id"])
        return int(m.group(1)) * {"K": 1 << 10, "M": 1 << 20, "G": 1 << 30}[m.group(2)] if m else 0
    sel.sort(key=weight, reverse=True)
    si, sn = (int(x) for x in a.shard.split("/"))
    sel = sel[si::sn]
    print(f"{len(sel)} runs selected, {a.jobs} parallel", flush=True)
    done = 0
    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        futs = {ex.submit(run_one, r, a.dry_run): r for r in sel}
        for fu in as_completed(futs):
            rid, msg = fu.result()
            done += 1
            print(f"[{done}/{len(sel)}] {rid}: {msg}", flush=True)
            if not a.dry_run and done % 10 == 0:
                update_manifest(runs)
    if not a.dry_run:
        update_manifest(runs)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Generate rate-corrected ESUN topologies (topo/) and per-payload SimAI configs (cfg/).

Topologies come from SimAI's gen_Topo_Template.py with the Phase 0 ESUN flags
(-topo Spectrum-X -g 8 -gps 1 -gt H100 -psn 1), varying the GPU-switch link rate (R_sim from
tools/rates.py), link latency and per-packet error rate. Configs are cfg/base.conf with
PACKET_PAYLOAD_SIZE changed and KMAX/KMIN/PMAX maps covering every rate any topology uses
(new entries scaled from the 1.6 Tb/s point: KMAX 2400, KMIN 600, PMAX 0.2).
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import rates  # noqa: E402

SIMAI = os.path.normpath(os.environ.get("SIMAI_DIR", os.path.join(ROOT, "..", "SimAI")))  # override from a git worktree
GEN = os.path.join(SIMAI, "astra-sim-alibabacloud", "inputs", "topo", "gen_Topo_Template.py")
BASELINE = dict(n=4, p=4096, o=54, lat_ns=200, er=0.0)

# (n, payload, overhead, latency_ns, error_rate): one per topology needed by E1-E6, S1-S2
ESUN_POINTS = [
    dict(BASELINE),                                         # baseline (E1, E2, E3, E4, E6, S1)
    dict(BASELINE, lat_ns=300), dict(BASELINE, lat_ns=500),  # E3
    dict(BASELINE, n=2), dict(BASELINE, n=8),              # E2, E6
    dict(BASELINE, p=256), dict(BASELINE, p=1024),         # E4, O = 54
    dict(BASELINE, p=256, o=82), dict(BASELINE, p=1024, o=82), dict(BASELINE, o=82),  # E4, O = 82
    dict(BASELINE, er=1e-6), dict(BASELINE, er=1e-4),      # S2
    # Follow-ups (2026-12): iso-bandwidth = 4.5 x 800G = 3.6 Tb/s raw, like NVLink 4; at 200 ns and at NVLink's 25 ns
    dict(BASELINE, n=4.5), dict(BASELINE, n=4.5, lat_ns=25),
]
NVLINK_BASE = "nvlink_3600G_25ns.txt"
NVLINK_LATENCIES = (100, 200)   # follow-up: NVLink 4 GPU-NVSwitch link latency sensitivity (baseline 25 ns)
PAYLOADS = (256, 1024, 4096)
OLD_MAPS = {  # rate_bps: (kmax, kmin, pmax) from upstream SimAI.conf
    25 * 10**9: (400, 100, 0.2), 50 * 10**9: (800, 200, 0.2), 100 * 10**9: (1600, 400, 0.2),
    200 * 10**9: (1200, 300, 0.8), 400 * 10**9: (3200, 800, 0.2), 1600 * 10**9: (2400, 600, 0.2),
}


def topo_name(pt):
    rsim = rates.r_sim_gbps(pt["n"], pt["p"], pt["o"])
    name = f"esun_N{pt['n']}_R{rsim}G_P{pt['p']}_O{pt['o']}_{pt['lat_ns']}ns"
    if pt["er"]:
        name += f"_er{pt['er']:.0e}"
    return name + ".txt", rsim


def gen_topo(pt):
    fname, rsim = topo_name(pt)
    args = [sys.executable, os.path.abspath(GEN), "-topo", "Spectrum-X", "-g", "8", "-gps", "1", "-gt", "H100",
            "-bw", f"{rsim}Gbps", "-l", f"{pt['lat_ns'] / 1e6:.7f}ms".rstrip("0"), "-psn", "1"]
    if pt["er"]:
        args += ["-er", f"{pt['er']:g}"]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(args, cwd=tmp, check=True, capture_output=True, text=True)
        (out,) = os.listdir(tmp)
        shutil.copy(os.path.join(tmp, out), os.path.join(ROOT, "topo", fname))
    return fname, rsim, " ".join(args[1:]).replace(os.path.abspath(GEN), "gen_Topo_Template.py")


def gen_nvlink(lat_ns):
    """NVLink 4 topology with a different GPU-NVSwitch link latency (only the 3600 Gb/s NVLink lines change)."""
    src = open(os.path.join(ROOT, "topo", NVLINK_BASE)).read()
    lat = f"{lat_ns / 1e6:.7f}ms".rstrip("0")
    out = re.sub(r"^(\d+ \d+ 3600Gbps) 0\.000025ms", rf"\g<1> {lat}", src, flags=re.M)
    assert out.count(f"3600Gbps {lat}") == 8, "expected 8 GPU-NVSwitch links"
    fname = f"nvlink_3600G_{lat_ns}ns.txt"
    open(os.path.join(ROOT, "topo", fname), "w").write(out)
    return fname


def map_lines(rates_gbps):
    m = dict(OLD_MAPS)
    for g in sorted(rates_gbps):
        bps = g * 10**9
        m.setdefault(bps, (int(round(1.5 * g)), int(round(0.375 * g)), 0.2))
    keys = sorted(m)
    kmax = " ".join(f"{k} {m[k][0]}" for k in keys)
    kmin = " ".join(f"{k} {m[k][1]}" for k in keys)
    pmax = " ".join(f"{k} {m[k][2]}" for k in keys)
    return (f"KMAX_MAP {len(keys)} {kmax}", f"KMIN_MAP {len(keys)} {kmin}", f"PMAX_MAP {len(keys)} {pmax}")


def main():
    os.makedirs(os.path.join(ROOT, "topo"), exist_ok=True)
    print("topologies:")
    for pt in ESUN_POINTS:
        fname, rsim, cmd = gen_topo(pt)
        print(f"  topo/{fname:<44} {cmd}")
    for lat in NVLINK_LATENCIES:
        print(f"  topo/{gen_nvlink(lat):<44} (from {NVLINK_BASE}, GPU-NVSwitch latency {lat} ns)")
    all_rates = ({r["R_sim_gbps"] for r in rates.table()} | {1600, 3200, 6400}
                 | {topo_name(pt)[1] for pt in ESUN_POINTS})
    kmax, kmin, pmax = map_lines(all_rates)
    base = open(os.path.join(ROOT, "cfg", "base.conf")).read()
    print("configs:")
    for p in PAYLOADS:
        txt = re.sub(r"^PACKET_PAYLOAD_SIZE .*$", f"PACKET_PAYLOAD_SIZE {p}", base, flags=re.M)
        txt = re.sub(r"^KMAX_MAP .*$", kmax, txt, flags=re.M)
        txt = re.sub(r"^KMIN_MAP .*$", kmin, txt, flags=re.M)
        txt = re.sub(r"^PMAX_MAP .*$", pmax, txt, flags=re.M)
        path = os.path.join(ROOT, "cfg", f"payload_{p}.conf")
        open(path, "w").write(txt)
        print(f"  cfg/payload_{p}.conf  (PACKET_PAYLOAD_SIZE {p}, {len(all_rates) + len(OLD_MAPS) - 1} map entries)")


if __name__ == "__main__":
    main()

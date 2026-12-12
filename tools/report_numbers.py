#!/usr/bin/env python3
"""Recompute every numerical claim of the simulation sections and check it against the value stated in the report.

Sources: results/all_runs.csv (collective and training-step times), evidence/runs/*/ncclFlowModel_EndToEnd.csv
(per-layer training-step times), evidence/flow_traces/*/fct.txt (per-flow completion times), evidence/*.csv.
Standard library only.

Each claim has an id, the report statement it supports, the value computed from data, the value as stated (with
its number of decimals) and the run ids it uses. A claim passes when the computed value, rounded half-up to the
stated number of decimals, equals the stated value.

Usage:
  python tools/report_numbers.py            # writes results/report_numbers.csv and results/report_numbers.md
  python tools/report_numbers.py --quiet    # only the summary line; exit status 1 if any claim fails
"""
import argparse
import csv
import os
import statistics
import sys
from decimal import ROUND_HALF_UP, Decimal

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
R = {r["run_id"]: r for r in csv.DictReader(open(os.path.join(ROOT, "results", "all_runs.csv")))}
CLAIMS = []


def t(rid):
    return float(R[rid]["time_us"])


def ms(rid, key):
    return float(R[rid][key]) / 1000.0


def ratio(a, b):
    return t(a) / t(b)


def pct(a, b):
    return 100.0 * (t(a) / t(b) - 1.0)


def claim(cid, group, text, value, stated, runs):
    """stated is a string such as "1.142" or "-3.1"; its decimals set the rounding."""
    CLAIMS.append(dict(id=cid, group=group, statement=text, computed=value, stated=stated, runs=runs))


def rounded(value, stated):
    q = Decimal(1).scaleb(-len(stated.split(".")[1])) if "." in stated else Decimal(1)
    return Decimal(repr(value)).quantize(q, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------- E1 baseline (Figure S1)
for c, s4, s1g in (("allreduce", "1.060", "1.142"), ("allgather", "1.059", "1.142"),
                   ("reducescatter", "1.059", "1.142"), ("alltoall", "1.058", "1.125")):
    claim(f"E1-{c}-4K", "E1", f"ESUN 4x800G / NVLink 4, {c}, 4 KiB", ratio(f"esun_base__{c}_4K", f"nvlink_base__{c}_4K"),
          s4, f"esun_base__{c}_4K; nvlink_base__{c}_4K")
    claim(f"E1-{c}-1G", "E1", f"ESUN 4x800G / NVLink 4, {c}, 1 GiB", ratio(f"esun_base__{c}_1G", f"nvlink_base__{c}_1G"),
          s1g, f"esun_base__{c}_1G; nvlink_base__{c}_1G")
for rid, s in (("nvlink_base__allreduce_4K", "166.8"), ("esun_base__allreduce_4K", "176.8"),
               ("nvlink_base__allreduce_1G", "4455.5"), ("esun_base__allreduce_1G", "5087.6")):
    claim(f"E1-abs-{rid}", "E1", f"absolute time (us), {rid}", t(rid), s, rid)
claim("E1-smallgap-us", "E1", "4 KiB all-reduce gap (us); 14 steps x 4 crossings x 175 ns = 9.8 us",
      t("esun_base__allreduce_4K") - t("nvlink_base__allreduce_4K"), "10.0", "esun_base__allreduce_4K; nvlink_base__allreduce_4K")
claim("E1-ring-vs-a2a", "E1", "ring / all-to-all ratio excess at 1 GiB (%)",
      100 * (ratio("esun_base__allreduce_1G", "nvlink_base__allreduce_1G") /
             ratio("esun_base__alltoall_1G", "nvlink_base__alltoall_1G") - 1), "1.5", "E1 1 GiB rows")

# ---------------------------------------------------------------- E2 bandwidth (Figure 2)
for fam, c, s in (("esun_N2", "allreduce", "2.207"), ("esun_N2", "alltoall", "2.245"),
                  ("esun_N8", "allreduce", "0.595"), ("esun_N8", "alltoall", "0.566")):
    claim(f"E2-{fam}-{c}-1G", "E2", f"{fam} / NVLink 4, {c}, 1 GiB", ratio(f"{fam}__{c}_1G", f"nvlink_base__{c}_1G"), s,
          f"{fam}__{c}_1G; nvlink_base__{c}_1G")
claim("E2-N8-AR-4M", "E2", "ESUN 8x800G still slower at 4 MiB all-reduce (%)", pct("esun_N8__allreduce_4M", "nvlink_base__allreduce_4M"),
      "1.9", "esun_N8__allreduce_4M")
claim("E2-N8-AR-16M", "E2", "ESUN 8x800G faster from 16 MiB all-reduce (ratio)", ratio("esun_N8__allreduce_16M", "nvlink_base__allreduce_16M"),
      "0.924", "esun_N8__allreduce_16M")
claim("E2-N8-A2A-1M", "E2", "ESUN 8x800G faster from 1 MiB all-to-all (ratio)", ratio("esun_N8__alltoall_1M", "nvlink_base__alltoall_1M"),
      "0.984", "esun_N8__alltoall_1M")
for fam, s in (("esun_N2", "1.060"), ("esun_N8", "1.060")):
    claim(f"E2-{fam}-AR-4K", "E2", f"{fam} / NVLink 4, all-reduce, 4 KiB", ratio(f"{fam}__allreduce_4K", "nvlink_base__allreduce_4K"), s,
          f"{fam}__allreduce_4K")

# ---------------------------------------------------------------- F2/F3 equal bandwidth and latency (Figures 2, S2)
for rid, s in (("esun_iso3600__allreduce_4K", "1.060"), ("esun_iso3600__allreduce_1G", "1.018"),
               ("esun_iso3600__alltoall_1G", "1.001"), ("esun_iso3600_lat25__allreduce_4K", "1.001"),
               ("esun_iso3600_lat25__alltoall_4K", "1.000"), ("esun_iso3600_lat25__alltoall_1G", "1.0005"),
               ("esun_iso3600_lat25__allreduce_1G", "1.043"), ("esun_iso3600_lat25__allreduce_256M", "1.047")):
    ref = "nvlink_base__" + rid.split("__")[1]
    claim(f"F23-{rid}", "F2/F3", f"{rid.split('__')[0]} / NVLink 4, {rid.split('__')[1]}", ratio(rid, ref), s, f"{rid}; {ref}")
for c, s in (("allreduce", "88"), ("alltoall", "99")):
    base = ratio(f"esun_base__{c}_1G", f"nvlink_base__{c}_1G") - 1
    iso = ratio(f"esun_iso3600__{c}_1G", f"nvlink_base__{c}_1G") - 1
    claim(f"F2-gapclosed-{c}", "F2", f"share of the 1 GiB {c} gap removed by equal bandwidth (%)", 100 * (1 - iso / base), s,
          f"esun_base__{c}_1G; esun_iso3600__{c}_1G")

# ---------------------------------------------------------------- E3, F1, S3 latency and software delay (Figures 3, S3)
for fam, s4, s1g in (("esun_lat300", "1.094", "1.144"), ("esun_lat500", "1.161", "1.146")):
    claim(f"E3-{fam}-4K", "E3", f"{fam} / NVLink 4, all-reduce 4 KiB", ratio(f"{fam}__allreduce_4K", "nvlink_base__allreduce_4K"), s4, fam)
    claim(f"E3-{fam}-1G", "E3", f"{fam} / NVLink 4, all-reduce 1 GiB", ratio(f"{fam}__allreduce_1G", "nvlink_base__allreduce_1G"), s1g, fam)
S3 = {("", "sl0"): "7.42", ("_lat300", "sl0"): "11.01", ("_lat500", "sl0"): "18.18", ("", "sl1"): "1.64",
      ("_lat300", "sl1"): "2.00", ("_lat500", "sl1"): "2.72", ("", "sl3"): "1.23", ("_lat300", "sl3"): "1.36",
      ("_lat500", "sl3"): "1.62"}
for (lat, d), s in S3.items():
    e, n = f"esun{lat}_{d}__allreduce_4K", f"nvlink_{d}__allreduce_4K"
    claim(f"S3-{e}", "S3", f"4 KiB ratio, ESUN{lat or '_200ns'} vs NVLink 4, software delay {d}", ratio(e, n), s, f"{e}; {n}")
for n, s in (("nvlink_lat100__allreduce_4K", "1.034"), ("nvlink_lat200__allreduce_4K", "1.001")):
    claim(f"F1-{n}", "F1", f"ESUN / NVLink 4 at {n.split('__')[0][-6:]} (11.8 us delay), 4 KiB", ratio("esun_base__allreduce_4K", n), s, n)
for n, s in (("nvlink_lat100_sl0__allreduce_4K", "2.01"), ("nvlink_lat200_sl0__allreduce_4K", "1.02")):
    claim(f"F1-{n}", "F1", f"ESUN / NVLink 4 at {n.split('__')[0]} (no delay), 4 KiB", ratio("esun_sl0__allreduce_4K", n), s, n)

# ---------------------------------------------------------------- S1/S1b software-delay defaults (Figure S4)
for size, s in (("4K", "0.850"), ("16M", "1.459"), ("1G", "1.175")):
    claim(f"S1-esunonly-{size}", "S1", f"SimAI defaults for ESUN only vs NVLink 4 at 11.8 us, {size}",
          ratio(f"esun_sendlat_default__allreduce_{size}", f"nvlink_base__allreduce_{size}"), s, "esun_sendlat_default")
for size, s in (("4K", "1.385"), ("16M", "1.171"), ("1G", "1.175")):
    claim(f"S1-both-{size}", "S1/S1b", f"SimAI defaults on both fabrics, {size}",
          ratio(f"esun_sendlat_default__allreduce_{size}", f"nvlink_sendlat_default__allreduce_{size}"), s,
          "esun_sendlat_default; nvlink_sendlat_default")

# ---------------------------------------------------------------- E4 packet size and overhead (Figure S5)
for fam, s in (("esun_P4096_O82", "1.006"), ("esun_P1024_O54", "1.114"), ("esun_P1024_O82", "1.117"),
               ("esun_P256_O54", "1.561"), ("esun_P256_O82", "1.489")):
    claim(f"E4-{fam}", "E4", f"{fam} / ESUN baseline, all-reduce 1 GiB", ratio(f"{fam}__allreduce_1G", "esun_base__allreduce_1G"), s, fam)
for rid, s in (("esun_P256_O82__allreduce_1G", "7575.7"), ("esun_P256_O54__allreduce_1G", "7940.9")):
    claim(f"E4-abs-{rid}", "E4", f"absolute time (us), {rid} (82 B faster than 54 B: unresolved)", t(rid), s, rid)
claim("E4-O82-max", "E4", "largest 82 B vs 54 B difference at 4096 B payload, any size (%)",
      max(abs(pct(f"esun_P4096_O82__allreduce_{z}", f"esun_base__allreduce_{z}")) for z in
          ["4K", "16K", "64K", "256K", "1M", "4M", "16M", "64M", "256M", "1G"]), "0.6", "esun_P4096_O82")
for fam, s in (("esun_base", "14"), ("esun_P256_O54", "78")):
    claim(f"E4-vsNVL-{fam}", "E4", f"{fam} slower than NVLink 4 at 1 GiB (%)", pct(f"{fam}__allreduce_1G", "nvlink_base__allreduce_1G"), s, fam)

# ---------------------------------------------------------------- E5 NVLS (Figure 4)
for fam, s in (("nvlink_nvls1", "1.079"), ("nvlink_nvls1_ck16", "0.996"), ("nvlink_nvls_stream256", "1.012"),
               ("nvlink_nvls_pipe", "0.569"), ("nvlink_nvls_pipe256", "0.563")):
    claim(f"E5-{fam}", "E5", f"{fam} / NVLink 4 ring, all-reduce 1 GiB", ratio(f"{fam}__allreduce_1G", "nvlink_base__allreduce_1G"), s, fam)
for fam, s in (("esun_base", "2.03"), ("esun_N8", "1.058")):
    claim(f"E5-{fam}-vs-pipe", "E5", f"{fam} ring / pipelined NVLS NVLink 4, 1 GiB",
          ratio(f"{fam}__allreduce_1G", "nvlink_nvls_pipe256__allreduce_1G"), s, f"{fam}; nvlink_nvls_pipe256")
claim("E5-speedup-time", "E5", "pipelined NVLS speed-up in time at 1 GiB (x)",
      1 / ratio("nvlink_nvls_pipe256__allreduce_1G", "nvlink_base__allreduce_1G"), "1.78", "nvlink_nvls_pipe256")

# ---------------------------------------------------------------- E6 training step (Figure 5)
for rid, s_tot, s_exp in (("e6_nvlink", "1037.4", "183.6"), ("e6_esun_N2", "1150.3", "296.5"), ("e6_esun_N4", "1056.0", "202.2"),
                          ("e6_esun_iso3600", "1045.0", "191.3"), ("e6_esun_N8", "1007.7", "154.0"),
                          ("e6_esun_iso3600_lat25", "1089.3", "235.5")):
    claim(f"E6-total-{rid}", "E6", f"step time (ms), {rid}" + (" (EXCLUDED artifact)" if "lat25" in rid else ""),
          ms(rid, "e6_total_time_us"), s_tot, rid)
    claim(f"E6-exposed-{rid}", "E6", f"exposed communication (ms), {rid}", ms(rid, "e6_exposed_comm_us"), s_exp, rid)
for rid, s in (("e6_esun_N2", "10.9"), ("e6_esun_N4", "1.8"), ("e6_esun_iso3600", "0.7"), ("e6_esun_N8", "-2.9"),
               ("e6_esun_iso3600_lat25", "5.0")):
    claim(f"E6-pct-{rid}", "E6", f"step time vs NVLink 4 (%), {rid}",
          100 * (ms(rid, "e6_total_time_us") / ms("e6_nvlink", "e6_total_time_us") - 1), s, rid)
claim("E6-compute", "E6", "compute per step (ms), identical in all six runs", ms("e6_nvlink", "e6_total_comp_us"), "853.7", "e6_*")
claim("E6-compute-identical", "E6", "number of distinct compute values across the six training runs",
      len({R[r]["e6_total_comp_us"] for r in R if r.startswith("e6_")}), "1", "e6_*")
claim("E6-comm-share", "E6", "communication share of the NVLink 4 step (%)",
      100 * ms("e6_nvlink", "e6_exposed_comm_us") / ms("e6_nvlink", "e6_total_time_us"), "17.7", "e6_nvlink")
claim("E6-exposed-growth-N4", "E6", "exposed communication growth, ESUN 3.2 Tb/s vs NVLink 4 (%)",
      100 * (ms("e6_esun_N4", "e6_exposed_comm_us") / ms("e6_nvlink", "e6_exposed_comm_us") - 1), "10.1", "e6_esun_N4")

# F4: the step's 32 MiB all-reduce alone, and inside the step
for rid, s in (("nvlink_base__allreduce_32M", "300.3"), ("esun_iso3600__allreduce_32M", "313.0"),
               ("esun_iso3600_lat25__allreduce_32M", "308.6"), ("esun_base__allreduce_32M", "330.3")):
    claim(f"F4-{rid}", "F4", f"32 MiB all-reduce alone (us), {rid}", t(rid), s, rid)
claim("F4-esunbase-pct", "F4", "32 MiB all-reduce, ESUN 3.2 Tb/s slower than NVLink 4 (%)",
      pct("esun_base__allreduce_32M", "nvlink_base__allreduce_32M"), "10.0", "esun_base__allreduce_32M")


def layer_comm(rid):
    """Per-layer forward communication times (us) of a training-step run, from the shipped EndToEnd.csv."""
    lines = open(os.path.join(ROOT, "evidence", "runs", rid, "ncclFlowModel_EndToEnd.csv")).read().splitlines()[3:]
    rows = [ln.split(",") for ln in lines if ln and not ln.startswith(("SUM", "total exposed"))]
    return [(x[0], float(x[8])) for x in rows if x[8].strip() and float(x[8]) > 0]


lat25 = layer_comm("e6_esun_iso3600_lat25")
claim("F4-lat25-min", "F4", "25 ns step: smallest per-layer all-reduce time (us; below NVLink 4 = not physical)",
      min(v for n, v in lat25 if n in ("attention_layer", "mlp_layer")), "263.9", "e6_esun_iso3600_lat25")
claim("F4-lat25-max", "F4", "25 ns step: largest per-layer all-reduce time (us)",
      max(v for n, v in lat25 if n in ("attention_layer", "mlp_layer")), "689.3", "e6_esun_iso3600_lat25")
claim("F4-lat25-median", "F4", "25 ns step: median over all 591 layers with communication (us)",
      statistics.median(v for n, v in lat25), "365.7", "e6_esun_iso3600_lat25")
claim("F4-lat25-n", "F4", "25 ns step: layers with communication", len(lat25), "591", "e6_esun_iso3600_lat25")
for rid, s in (("e6_nvlink", "300.4"), ("e6_esun_iso3600", "313.1")):
    v = [x for n, x in layer_comm(rid) if n in ("attention_layer", "mlp_layer")]
    claim(f"F4-{rid}-const", "F4", f"{rid}: per-layer all-reduce (us), constant (max - min < 0.1 us)",
          statistics.median(v) if max(v) - min(v) < 0.1 else float("nan"), s, rid)

# ---------------------------------------------------------------- D diagnostics (Figures S6, S7)
for d, b, s in (("diag_nowin_nvlink_base__allreduce_256M", "nvlink_base__allreduce_256M", "0.0"),
                ("diag_nowin_esun_base__allreduce_256M", "esun_base__allreduce_256M", "0.0"),
                ("diag_nowin_esun_iso3600_lat25__allreduce_256M", "esun_iso3600_lat25__allreduce_256M", "-3.1"),
                ("diag_nowin_esun_P256_O54__allreduce_256M", "esun_P256_O54__allreduce_256M", "-0.1"),
                ("diag_ackprio_esun_base__allreduce_256M", "esun_base__allreduce_256M", "0.0"),
                ("diag_ackprio_esun_iso3600_lat25__allreduce_256M", "esun_iso3600_lat25__allreduce_256M", "0.0"),
                ("diag_noqcn_esun_iso3600_lat25__allreduce_256M", "esun_iso3600_lat25__allreduce_256M", "0.0")):
    claim(f"D-{d.split('__')[0]}", "D", f"change when one setting changes (%): {d.split('__')[0]}", pct(d, b), s, f"{d}; {b}")
claim("D-gap-before", "D", "ESUN 3.6 Tb/s 25 ns vs NVLink 4, 256 MiB, window on (%)",
      pct("esun_iso3600_lat25__allreduce_256M", "nvlink_base__allreduce_256M"), "4.7", "esun_iso3600_lat25")
claim("D-gap-after", "D", "same, window off (%)", pct("diag_nowin_esun_iso3600_lat25__allreduce_256M", "nvlink_base__allreduce_256M"),
      "1.4", "diag_nowin_esun_iso3600_lat25")
for d, b in (("diag_gap_nvlink_base__allreduce_32M", "nvlink_base__allreduce_32M"),
             ("diag_gap_esun_iso3600__allreduce_32M", "esun_iso3600__allreduce_32M"),
             ("diag_gap_esun_iso3600_lat25__allreduce_32M", "esun_iso3600_lat25__allreduce_32M")):
    claim(f"D-{d.split('__')[0]}", "D", f"idle gaps change the 32 MiB all-reduce by (us): {d.split('__')[0]}", t(d) - t(b), "0.000", f"{d}; {b}")
win = {r["run_id"]: r for r in csv.DictReader(open(os.path.join(ROOT, "evidence", "window_bdp.csv")))}
for rid, s in (("nvlink_base__allreduce_256M", "53100"), ("esun_base__allreduce_256M", "327795"),
               ("esun_iso3600_lat25__allreduce_256M", "53070")):
    claim(f"D-maxBdp-{rid.split('__')[0]}", "D", f"global window maxBdp (B), {rid.split('__')[0]}", int(win[rid]["maxBdp_B"]), s, rid)


def fct_ratio(rid, share=1):
    rows = [ln.split() for ln in open(os.path.join(ROOT, "evidence", "flow_traces", rid, "fct.txt")) if ln.strip()]
    return statistics.mean(float(x[6]) / float(x[7]) / share for x in rows)


for rid, share, s in (("nvlink_base__allreduce_256M", 8, "1.003"), ("esun_iso3600__allreduce_256M", 1, "1.029"),
                      ("esun_base__allreduce_256M", 1, "1.031"), ("esun_iso3600_lat25__allreduce_256M", 1, "1.067"),
                      ("diag_nowin_esun_iso3600_lat25__allreduce_256M", 1, "1.030"), ("esun_N8__allreduce_256M", 1, "1.040"),
                      ("esun_P256_O54__allreduce_256M", 1, "1.359"), ("diag_nowin_esun_P256_O54__allreduce_256M", 1, "1.359")):
    claim(f"T-{rid.split('__')[0]}", "Trace", f"mean flow completion / ideal (per flow-share), {rid.split('__')[0]}",
          fct_ratio(rid, share), s, rid)

# ---------------------------------------------------------------- Inventory and flow control
coll = [r for r in R.values() if r["collective"] != "llama7b_step"]
claim("INV-runs", "Inventory", "unique planned and completed runs", sum(1 for r in R.values() if r["complete"] == "True"), "359", "all")
claim("INV-coll", "Inventory", "collective runs", len(coll), "353", "all")
claim("INV-train", "Inventory", "training-step runs", len(R) - len(coll), "6", "all")
claim("INV-configs", "Inventory", "distinct collective configurations", len({r["run_id"].split("__")[0] for r in coll}), "48", "all")
claim("INV-reps", "Inventory", "repetitions inside collective runs (deterministic)", sum(int(r["n_reps"]) for r in coll), "2697", "all")
for c, s in (("allreduce", "253"), ("alltoall", "60"), ("allgather", "20"), ("reducescatter", "20")):
    claim(f"INV-{c}", "Inventory", f"{c} runs", sum(1 for r in coll if r["collective"] == c), s, "all")
claim("INV-spread", "Inventory", "collective runs with repetition spread <= 0.5 us",
      sum(1 for r in coll if float(r["time_us_max"]) - float(r["time_us_min"]) <= 0.5), "322", "all")
claim("INV-maxspread", "Inventory", "largest relative repetition spread (%)",
      max(100 * (float(r["time_us_max"]) - float(r["time_us_min"])) / float(r["time_us"]) for r in coll), "16.8",
      "esun_P256_O54__allreduce_64M")
pfc = list(csv.DictReader(open(os.path.join(ROOT, "evidence", "pfc_pause_log_sizes.csv"))))
claim("FC-pfc", "Flow control", "planned runs with a non-empty PFC pause log", sum(1 for p in pfc if p["pfc_txt_bytes"] not in ("", "0")),
      "0", "evidence/pfc_pause_log_sizes.csv")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    fails = 0
    for c in CLAIMS:
        ok = c["computed"] == c["computed"] and rounded(c["computed"], c["stated"]) == Decimal(c["stated"])
        c["check"] = "PASS" if ok else "FAIL"
        fails += not ok
    out = os.path.join(ROOT, "results")
    with open(os.path.join(out, "report_numbers.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "group", "statement", "computed", "stated", "check", "runs"])
        for c in CLAIMS:
            w.writerow([c["id"], c["group"], c["statement"], f"{c['computed']:.6g}", c["stated"], c["check"], c["runs"]])
    with open(os.path.join(out, "report_numbers.md"), "w") as f:
        f.write("# Report numbers recomputed from the released data\n\n")
        f.write("Generated by `python tools/report_numbers.py`. Each row recomputes one number stated in the simulation "
                "sections from `results/all_runs.csv` or `evidence/`. PASS = the computed value, rounded half-up to the "
                f"stated decimals, equals the stated value. Five values differ in the last digit from `notes/report_handoff.md` of the development repository (double rounding there): all-to-all 4 KiB 1.058 (not 1.059), 8x800G all-reduce 1 GiB 0.595 (not 0.596), all-reduce gap closed 88% (not 87%), S3 1 us delay 1.64 and 2.00 (not 1.65 and 2.01).\n\n{len(CLAIMS) - fails} of {len(CLAIMS)} PASS.\n\n")
        f.write("| id | group | statement | computed | stated | check |\n| --- | --- | --- | --- | --- | --- |\n")
        for c in CLAIMS:
            f.write(f"| {c['id']} | {c['group']} | {c['statement']} | {c['computed']:.6g} | {c['stated']} | {c['check']} |\n")
    if not a.quiet:
        for c in CLAIMS:
            if c["check"] == "FAIL":
                print(f"FAIL {c['id']}: computed {c['computed']:.6g}, stated {c['stated']}  ({c['statement']})")
    print(f"{len(CLAIMS) - fails}/{len(CLAIMS)} claims PASS -> results/report_numbers.csv, results/report_numbers.md")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

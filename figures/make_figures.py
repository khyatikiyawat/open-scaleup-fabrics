"""Report figures (vector PDF, two-column paper format) for the NVLink 4 vs ESUN study, plus PNG previews.

Data source: results/all_runs.csv only (median of repetitions per run). Each figure also writes the exact numbers it
plots to figures/data/<figure>.csv. No figure uses the closed-form model.

Sizes: full width 7.0 in (two-column span), single column 3.4 in. Fonts 8-9 pt, TrueType embedded (pdf.fonttype 42).
Palette: NVLink 4 green family (#4a8500), ESUN purple family (#7c4ddb), grays for compute and references
(figures/style.py).

Run: python figures/make_figures.py   (needs only matplotlib; PNG previews go to figures/png/)
"""
import csv
import os
import logging
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import style  # noqa: E402
import matplotlib  # noqa: E402

logging.getLogger("fontTools").setLevel(logging.ERROR)  # font-embedding notice, harmless
import matplotlib.pyplot as plt  # noqa: E402

DATA = os.path.join(HERE, "data")
PNG = os.path.join(HERE, "png")
os.makedirs(DATA, exist_ok=True)
os.makedirs(PNG, exist_ok=True)
COL_W, FULL_W = 3.4, 7.0
NVL, ESN, GRAY, INK = style.NVL, style.ESN, style.GRAY, style.INK
SIZES, SB = style.SIZES, style.SIZE_BYTES
SHORT = ["4K", "16K", "64K", "256K", "1M", "4M", "16M", "64M", "256M", "1G"]


def paper_style():
    style.apply()
    matplotlib.rcParams.update({
        "font.size": 8, "axes.titlesize": 8.5, "axes.labelsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7,
        "legend.fontsize": 7, "axes.linewidth": 0.6, "lines.linewidth": 1.2, "lines.markersize": 3.5,
        "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.major.size": 2.5, "ytick.major.size": 2.5,
        "pdf.fonttype": 42, "ps.fonttype": 42, "axes.titleweight": "normal", "axes.titlelocation": "left",
    })


paper_style()
R = style.load_runs()


def t(rid):
    return float(R[rid]["time_us"])


def pct(e, n):
    return 100.0 * (t(e) / t(n) - 1.0)


def size_axis(ax):
    ax.set_xscale("log", base=2)
    ax.set_xticks(SB)
    ax.set_xticklabels(SHORT, rotation=45, ha="right", rotation_mode="anchor")
    ax.minorticks_off()
    ax.set_xlim(SB[0] / 1.5, SB[-1] * 1.5)
    ax.set_xlabel("Message size per GPU (bytes)")


def zero_line(ax, label="NVLink 4"):
    ax.axhline(0, color=style.NVLINK, lw=1.2, zorder=2)
    if label:
        ax.annotate(label, (0.01, 0.0), xycoords=("axes fraction", "data"), xytext=(0, -2),
                    textcoords="offset points", color=style.NVLINK, fontsize=7, ha="left", va="top")


def write_csv(name, header, rows):
    with open(os.path.join(DATA, name + ".csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def save(fig, name):
    p = os.path.join(HERE, name + ".pdf")
    fig.savefig(p, format="pdf", facecolor="white", metadata={"CreationDate": None})
    fig.savefig(os.path.join(PNG, name + ".png"), dpi=200, facecolor="white")
    plt.close(fig)
    print(p)


# ------------------------------------------------------------------ Fig 1: framework (reuse the slide diagrams)
def fig1():
    orig = style.save

    def pdf_save(fig, path):
        name = "fig1a_simai_pipeline" if "diagram1" in path else "fig1b_fabrics"
        out = os.path.join(HERE, name + ".pdf")
        fig.savefig(out, format="pdf", facecolor="white", metadata={"CreationDate": None})
        fig.savefig(os.path.join(PNG, name + ".png"), dpi=200, facecolor="white")
        print(out)
        return fig.get_size_inches()

    style.save = pdf_save
    try:
        for d in ("diagram1_pipeline.py", "diagram2_fabrics.py"):
            runpy.run_path(os.path.join(HERE, "diagrams", d), run_name="__main__")
            plt.close("all")
    finally:
        style.save = orig
        paper_style()


# ------------------------------------------------------------------ Fig 2: baseline collectives vs size
def fig2():
    fig, (a, b) = plt.subplots(1, 2, figsize=(FULL_W, 2.4), layout="constrained")
    rows = []
    for coll, m, ls in (("allreduce", "o", "-"), ("alltoall", "s", "--")):
        nv = [t(f"nvlink_base__{coll}_{s}") for s in SIZES]
        es = [t(f"esun_base__{coll}_{s}") for s in SIZES]
        lab = "All-reduce" if coll == "allreduce" else "All-to-all"
        a.plot(SB, nv, color=style.NVLINK, marker=m, ls=ls, label=f"NVLink 4, {lab.lower()}")
        a.plot(SB, es, color=style.ESUN_N4, marker=m, ls=ls, label=f"ESUN, {lab.lower()}")
        rows += [[coll, s, x, y] for s, x, y in zip(SIZES, nv, es)]
    a.set_yscale("log")
    size_axis(a)
    a.set_ylabel("Collective time (µs, log scale)")
    a.set_title("(a) Time per collective")
    a.legend(frameon=False, loc="upper left")
    write_csv("fig2a_baseline_times", ["collective", "size", "nvlink4_us", "esun_3p2T_us"], rows)

    rows = []
    spec = [("allreduce", "All-reduce", ESN["base"], "o", "-"), ("allgather", "All-gather", ESN["dark"], "^", "-"),
            ("reducescatter", "Reduce-scatter", ESN["light"], "v", "--"),
            ("alltoall", "All-to-all", ESN["darkest"], "s", ":")]
    for coll, lab, c, m, ls in spec:
        y = [pct(f"esun_base__{coll}_{s}", f"nvlink_base__{coll}_{s}") for s in SIZES]
        b.plot(SB, y, color=c, marker=m, ls=ls, label=lab)
        rows += [[coll, s, round(v, 3)] for s, v in zip(SIZES, y)]
    zero_line(b)
    size_axis(b)
    b.set_ylim(-3, 18)
    b.set_ylabel("ESUN slower than NVLink 4 (%)")
    b.set_title("(b) ESUN 4×800G relative to NVLink 4")
    b.legend(frameon=False, loc="upper left", ncol=2)
    write_csv("fig2b_baseline_pct", ["collective", "size", "esun_slower_pct"], rows)
    save(fig, "fig2_baseline_collectives")


# ------------------------------------------------------------------ Fig 3: ESUN port count (bandwidth)
def fig3():
    fig, axs = plt.subplots(1, 2, figsize=(FULL_W, 2.3), layout="constrained", sharey=True)
    rows = []
    fams = [("esun_N2", "2×800G (1.6 Tb/s)", style.ESUN_N2, "v"), ("esun_base", "4×800G (3.2 Tb/s)", style.ESUN_N4, "o"),
            ("esun_N8", "8×800G (6.4 Tb/s)", style.ESUN_N8, "^")]
    for ax, coll, title in zip(axs, ("allreduce", "alltoall"), ("(a) All-reduce", "(b) All-to-all")):
        for fam, lab, c, m in fams:
            y = [pct(f"{fam}__{coll}_{s}", f"nvlink_base__{coll}_{s}") for s in SIZES]
            ax.plot(SB, y, color=c, marker=m, label="ESUN " + lab)
            rows += [[coll, fam, s, round(v, 3)] for s, v in zip(SIZES, y)]
        zero_line(ax, "NVLink 4 (3.6 Tb/s)")
        size_axis(ax)
        ax.set_title(title)
    axs[0].set_ylabel("ESUN slower than NVLink 4 (%)")
    axs[0].legend(frameon=False, loc="upper left")
    write_csv("fig3_bandwidth", ["collective", "fabric", "size", "esun_slower_pct"], rows)
    save(fig, "fig3_bandwidth")


# ------------------------------------------------------------------ Fig 4: equal bandwidth and link latency
def fig4():
    fig, axs = plt.subplots(1, 2, figsize=(FULL_W, 2.3), layout="constrained", sharey=True)
    rows = []
    fams = [("esun_base", "ESUN 3.2 Tb/s, 200 ns links", ESN["base"], "o", "-"),
            ("esun_iso3600", "ESUN 3.6 Tb/s, 200 ns links", ESN["dark"], "s", "-"),
            ("esun_iso3600_lat25", "ESUN 3.6 Tb/s, 25 ns links", ESN["light"], "D", "--")]
    for ax, coll, title in zip(axs, ("allreduce", "alltoall"), ("(a) All-reduce", "(b) All-to-all")):
        for fam, lab, c, m, ls in fams:
            y = [pct(f"{fam}__{coll}_{s}", f"nvlink_base__{coll}_{s}") for s in SIZES]
            ax.plot(SB, y, color=c, marker=m, ls=ls, label=lab)
            rows += [[coll, fam, s, round(v, 3)] for s, v in zip(SIZES, y)]
        zero_line(ax, "NVLink 4 (3.6 Tb/s, 25 ns links)")
        ax.set_ylim(-2.5, 15)
        size_axis(ax)
        ax.set_title(title)
    axs[0].set_ylabel("ESUN slower than NVLink 4 (%)")
    axs[0].legend(frameon=False, loc="upper left")
    write_csv("fig4_equal_bandwidth", ["collective", "fabric", "size", "esun_slower_pct"], rows)
    save(fig, "fig4_equal_bandwidth_latency")


# ------------------------------------------------------------------ Fig 5: software delay x link latency (4 KiB)
def fig5():
    pts = {  # (fabric, link latency ns, software delay us) -> run family
        ("NVLink 4", 25, 0): "nvlink_sl0", ("NVLink 4", 25, 1): "nvlink_sl1", ("NVLink 4", 25, 3): "nvlink_sl3",
        ("NVLink 4", 25, 11.8): "nvlink_base", ("NVLink 4", 100, 0): "nvlink_lat100_sl0",
        ("NVLink 4", 100, 11.8): "nvlink_lat100", ("NVLink 4", 200, 0): "nvlink_lat200_sl0",
        ("NVLink 4", 200, 11.8): "nvlink_lat200",
        ("ESUN", 200, 0): "esun_sl0", ("ESUN", 200, 1): "esun_sl1", ("ESUN", 200, 3): "esun_sl3",
        ("ESUN", 200, 11.8): "esun_base", ("ESUN", 300, 0): "esun_lat300_sl0", ("ESUN", 300, 1): "esun_lat300_sl1",
        ("ESUN", 300, 3): "esun_lat300_sl3", ("ESUN", 300, 11.8): "esun_lat300", ("ESUN", 500, 0): "esun_lat500_sl0",
        ("ESUN", 500, 1): "esun_lat500_sl1", ("ESUN", 500, 3): "esun_lat500_sl3", ("ESUN", 500, 11.8): "esun_lat500"}
    rows = [[f, lat, d, fam, t(f"{fam}__allreduce_4K")] for (f, lat, d), fam in pts.items()]
    write_csv("fig5_latency_software_delay", ["fabric", "link_latency_ns", "software_delay_us", "run_family",
                                              "allreduce_4KiB_us"], rows)
    fig, axs = plt.subplots(1, 2, figsize=(FULL_W, 2.3), layout="constrained")
    for ax, d, title in zip(axs, (0, 11.8), ("(a) No software delay", "(b) 11.8 µs software delay per ring step")):
        for f, c, m in (("NVLink 4", style.NVLINK, "o"), ("ESUN", style.ESUN_N4, "s")):
            xs = sorted(lat for (ff, lat, dd) in pts if ff == f and dd == d)
            ys = [t(f"{pts[(f, x, d)]}__allreduce_4K") for x in xs]
            ax.plot(xs, ys, color=c, marker=m, ms=7 if f == "ESUN" else 4, mfc="none" if f == "ESUN" else c,
                    mew=1.2, label=f + (" (25 ns is the H100 value)" if f == "NVLink 4"
                                                                 else " (200 ns is the baseline)"))
        ax.set_xlabel("Link latency per hop (ns)")
        ax.set_xticks([25, 100, 200, 300, 500])
        ax.set_title(title)
    axs[0].set_ylabel("4 KiB all-reduce time (µs)")
    axs[0].set_ylim(0, 32)
    axs[1].set_ylim(160, 200)
    axs[0].legend(frameon=False, loc="upper left")
    save(fig, "fig5_latency_software_delay")


# ------------------------------------------------------------------ Fig 6: payload size and header overhead
def fig6():
    fig, ax = plt.subplots(figsize=(COL_W, 2.3), layout="constrained")
    ref = "nvlink_base__allreduce_1G"
    rows, w = [], 0.36
    for i, p in enumerate((256, 1024, 4096)):
        for j, (o, c, h) in enumerate(((54, ESN["base"], None), (82, ESN["pale"], "////"))):
            rid = "esun_base__allreduce_1G" if (p, o) == (4096, 54) else f"esun_P{p}_O{o}__allreduce_1G"
            v = pct(rid, ref)
            ax.bar(i + (j - 0.5) * w, v, w, color=c, hatch=h, edgecolor=ESN["darkest"], lw=0.5,
                   label=f"{o} B overhead per packet" if i == 0 else None)
            ax.text(i + (j - 0.5) * w, v + 1.5, f"{v:+.0f}%", ha="center", va="bottom", fontsize=6.5)
            rows.append([p, o, rid, t(rid), t(ref), round(v, 3)])
    zero_line(ax)
    ax.set_xticks(range(3))
    ax.set_xticklabels(["256 B", "1024 B", "4096 B"])
    ax.set_xlabel("Payload per packet")
    ax.set_ylabel("1 GiB all-reduce: ESUN slower\nthan NVLink 4 (%)")
    ax.set_ylim(-5, 95)
    ax.legend(frameon=False, loc="upper right")
    write_csv("fig6_packet_header", ["payload_B", "overhead_B", "run_id", "esun_us", "nvlink4_us", "esun_slower_pct"],
              rows)
    save(fig, "fig6_packet_header")


# ------------------------------------------------------------------ Fig 7: NVLS
def fig7():
    ref = "nvlink_base__allreduce_1G"
    bars = [("nvlink_base", "NVLink 4, ring", style.NVLINK, None),
            ("nvlink_nvls1", "NVLink 4, NVLS (SimAI default, 4 chunks)", NVL["light"], None),
            ("nvlink_nvls1_ck16", "NVLink 4, NVLS (16 chunks)", NVL["light"], None),
            ("nvlink_nvls_pipe256", "NVLink 4, NVLS pipelined (our patch, upper bound)", NVL["pale"], "////"),
            ("esun_base", "ESUN 4×800G, ring", style.ESUN_N4, None),
            ("esun_N8", "ESUN 8×800G, ring", style.ESUN_N8, None)]
    fig, ax = plt.subplots(figsize=(COL_W, 2.2), layout="constrained")
    rows = []
    for i, (fam, lab, c, h) in enumerate(bars):
        v = t(f"{fam}__allreduce_1G") / t(ref)
        ax.barh(i, v, 0.65, color=c, hatch=h, edgecolor=INK, lw=0.4)
        ax.text(v + 0.02, i, f"{v:.2f}", va="center", fontsize=6.5)
        rows.append([fam, lab, t(f"{fam}__allreduce_1G"), round(v, 4)])
    ax.axvline(1, color=GRAY, lw=0.6, ls=":")
    ax.set_yticks(range(len(bars)))
    ax.set_yticklabels([b[1] for b in bars], fontsize=6.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.45)
    ax.set_xlabel("1 GiB all-reduce time\n(relative to NVLink 4 ring)")
    write_csv("fig7_nvls", ["run_family", "label", "time_us", "relative_to_nvlink4_ring"], rows)
    save(fig, "fig7_nvls")


# ------------------------------------------------------------------ Fig 8: training step breakdown
def fig8():
    bars = [("e6_nvlink", "NVLink 4\n3.6 Tb/s", style.NVLINK), ("e6_esun_N2", "ESUN\n1.6 Tb/s", style.ESUN_N2),
            ("e6_esun_N4", "ESUN\n3.2 Tb/s", style.ESUN_N4), ("e6_esun_iso3600", "ESUN\n3.6 Tb/s", ESN["dark"]),
            ("e6_esun_N8", "ESUN\n6.4 Tb/s", style.ESUN_N8)]
    ms = lambda rid, k: float(R[rid][k]) / 1000.0  # noqa: E731
    ref = ms("e6_nvlink", "e6_total_time_us")
    fig, ax = plt.subplots(figsize=(COL_W, 2.4), layout="constrained")
    rows = []
    for i, (rid, lab, c) in enumerate(bars):
        comp, comm, tot = ms(rid, "e6_total_comp_us"), ms(rid, "e6_exposed_comm_us"), ms(rid, "e6_total_time_us")
        ax.bar(i, comp, 0.62, color=style.LIGHT_GRAY, edgecolor=INK, lw=0.4, label="Compute" if i == 0 else None)
        ax.bar(i, comm, 0.62, bottom=comp, color=c, edgecolor=INK, lw=0.4,
               label="Exposed communication" if i == 0 else None)
        rel = "ref." if i == 0 else f"{100 * (tot / ref - 1):+.1f}%"
        ax.text(i, tot + 12, f"{tot:.0f}\n({rel})", ha="center", va="bottom", fontsize=6.5)
        rows.append([rid, comp, comm, tot, round(100 * (tot / ref - 1), 3)])
    ax.set_xticks(range(len(bars)))
    ax.set_xticklabels([b[1] for b in bars], fontsize=6.5)
    ax.set_ylabel("Training step time (ms)")
    ax.set_ylim(0, 1550)
    ax.legend(frameon=False, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.02))
    write_csv("fig8_training_step", ["run_id", "compute_ms", "exposed_comm_ms", "total_ms", "vs_nvlink4_pct"], rows)
    save(fig, "fig8_training_step")


# ------------------------------------------------------------------ Supplementary
def figS1():
    """Software delay assumption: SimAI default delays vs equal delays (all-reduce)."""
    cfg = [("esun_base", "nvlink_base", "Same delay on both (11.8 µs per step)", style.ESUN_N4, "o", "-"),
           ("esun_sendlat_default", "nvlink_base", "SimAI default delays for ESUN only", INK, "s", "--"),
           ("esun_sendlat_default", "nvlink_sendlat_default", "SimAI default delays on both", GRAY, "^", ":")]
    fig, ax = plt.subplots(figsize=(COL_W, 2.3), layout="constrained")
    rows = []
    for e, n, lab, c, m, ls in cfg:
        y = [pct(f"{e}__allreduce_{s}", f"{n}__allreduce_{s}") for s in SIZES]
        ax.plot(SB, y, color=c, marker=m, ls=ls, label=lab)
        rows += [[e, n, s, round(v, 3)] for s, v in zip(SIZES, y)]
    zero_line(ax)
    size_axis(ax)
    ax.set_ylabel("ESUN slower than NVLink 4 (%)")
    ax.set_ylim(-25, 60)
    ax.legend(frameon=False, loc="upper left")
    write_csv("figS1_software_delay_defaults", ["esun_family", "nvlink_family", "size", "esun_slower_pct"], rows)
    save(fig, "figS1_software_delay_defaults")


def figS2():
    """ESUN link latency 200/300/500 ns vs NVLink 4 (all-reduce)."""
    fig, ax = plt.subplots(figsize=(COL_W, 2.3), layout="constrained")
    rows = []
    for fam, lab, c, m in (("esun_base", "200 ns", ESN["base"], "o"), ("esun_lat300", "300 ns", ESN["dark"], "s"),
                           ("esun_lat500", "500 ns", ESN["darkest"], "D")):
        y = [pct(f"{fam}__allreduce_{s}", f"nvlink_base__allreduce_{s}") for s in SIZES]
        ax.plot(SB, y, color=c, marker=m, label=f"ESUN 3.2 Tb/s, {lab} links")
        rows += [[fam, s, round(v, 3)] for s, v in zip(SIZES, y)]
    zero_line(ax)
    size_axis(ax)
    ax.set_ylabel("ESUN slower than NVLink 4 (%)")
    ax.set_ylim(-2, 20)
    ax.legend(frameon=False, loc="upper left")
    write_csv("figS2_esun_latency", ["fabric", "size", "esun_slower_pct"], rows)
    save(fig, "figS2_esun_latency")


def figS3():
    """Simulator diagnostics (experiment D): change in 256 MiB all-reduce time when one setting is changed."""
    pairs = [("diag_nowin_nvlink_base__allreduce_256M", "nvlink_base__allreduce_256M", "NVLink 4: no window"),
             ("diag_nowin_esun_base__allreduce_256M", "esun_base__allreduce_256M", "ESUN 3.2 Tb/s: no window"),
             ("diag_nowin_esun_iso3600_lat25__allreduce_256M", "esun_iso3600_lat25__allreduce_256M",
              "ESUN 3.6 Tb/s, 25 ns: no window"),
             ("diag_nowin_esun_P256_O54__allreduce_256M", "esun_P256_O54__allreduce_256M",
              "ESUN 256 B payload: no window"),
             ("diag_ackprio_esun_base__allreduce_256M", "esun_base__allreduce_256M", "ESUN 3.2 Tb/s: ACK priority"),
             ("diag_ackprio_esun_iso3600_lat25__allreduce_256M", "esun_iso3600_lat25__allreduce_256M",
              "ESUN 3.6 Tb/s, 25 ns: ACK priority"),
             ("diag_noqcn_esun_iso3600_lat25__allreduce_256M", "esun_iso3600_lat25__allreduce_256M",
              "ESUN 3.6 Tb/s, 25 ns: no DCQCN")]
    pairs = [p for p in pairs if p[0] in R and R[p[0]]["time_us"]]
    if not pairs:
        print("figS3 skipped: diagnostic runs not in results/all_runs.csv")
        return
    fig, ax = plt.subplots(figsize=(COL_W, 2.4), layout="constrained")
    rows = []
    for i, (d, b, lab) in enumerate(pairs):
        v = pct(d, b)
        c = style.NVLINK if "nvlink" in d else style.ESUN_N4
        ax.barh(i, v, 0.6, color=c, edgecolor=INK, lw=0.4)
        ax.text(v + (0.1 if v >= 0 else -0.1), i, f"{v:+.1f}%", va="center", ha="left" if v >= 0 else "right",
                fontsize=6.5)
        rows.append([d, b, t(d), t(b), round(v, 3)])
    ax.axvline(0, color=GRAY, lw=0.6)
    ax.set_xlim(-4.3, 1.0)
    ax.set_yticks(range(len(pairs)))
    ax.set_yticklabels([p[2] for p in pairs], fontsize=6.5)
    ax.invert_yaxis()
    ax.set_xlabel("Change in 256 MiB all-reduce time (%)")
    write_csv("figS3_diagnostics", ["diagnostic_run", "baseline_run", "diag_us", "baseline_us", "change_pct"], rows)
    save(fig, "figS3_diagnostics")


def figS4():
    """Lightweight trace: per-flow completion time relative to ns-3's ideal standalone time (256 MiB all-reduce).

    Source: evidence/flow_traces/<run>/fct.txt (columns: src dst sport dport size start_ns fct_ns ideal_ns). NVLink 4 runs 8 ring
    channels, so 8 flows share each GPU link: its ratio is divided by 8 (fair share)."""
    spec = [("nvlink_base", "NVLink 4 (8 flows per link)", style.NVLINK, 8),
            ("esun_iso3600", "ESUN 3.6 Tb/s, 200 ns", ESN["dark"], 1),
            ("esun_iso3600_lat25", "ESUN 3.6 Tb/s, 25 ns", ESN["light"], 1),
            ("diag_nowin_esun_iso3600_lat25", "ESUN 3.6 Tb/s, 25 ns, no window", ESN["pale"], 1),
            ("esun_base", "ESUN 3.2 Tb/s, 200 ns", ESN["base"], 1),
            ("esun_N8", "ESUN 6.4 Tb/s, 200 ns", style.ESUN_N8, 1),
            ("esun_P256_O54", "ESUN 3.2 Tb/s, 256 B payload", ESN["darkest"], 1)]
    rows = []
    for fam, lab, c, share in spec:
        f = os.path.join(ROOT, "evidence", "flow_traces", f"{fam}__allreduce_256M", "fct.txt")
        rat = [float(x.split()[6]) / float(x.split()[7]) / share for x in open(f) if x.strip()]
        rows.append([fam, lab, len(rat), share, round(sum(rat) / len(rat), 4), round(max(rat), 4)])
    write_csv("figS4_flow_trace", ["run_family", "label", "flows", "flows_per_link", "mean_fct_over_ideal",
                                   "max_fct_over_ideal"], rows)
    fig, ax = plt.subplots(figsize=(COL_W, 2.3), layout="constrained")
    for i, (r, (fam, lab, c, share)) in enumerate(zip(rows, spec)):
        v = 100 * (r[4] - 1)
        ax.barh(i, v, 0.6, color=c, edgecolor=INK, lw=0.4)
        ax.text(v + 0.5, i, f"{v:.1f}%", va="center", fontsize=6.5)
    ax.set_yticks(range(len(spec)))
    ax.set_yticklabels([s[1] for s in spec], fontsize=6.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 42)
    ax.set_xlabel("Flow completion time above ideal (%)")
    save(fig, "figS4_flow_trace")


if __name__ == "__main__":
    for f in (fig1, fig2, fig3, fig4, fig5, fig6, fig7, fig8, figS1, figS2, figS3, figS4):
        f()

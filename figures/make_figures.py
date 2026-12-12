"""Figures for the NVLink 4 vs ESUN study: vector PDF plus PNG preview.

Figures 1-5 are the figures of report/final_report.pdf, with the same numbering. Figures S1-S7 show results that
the report states in the text without a figure.

Data source: results/all_runs.csv only (median of repetitions per run); figure S7 also reads
evidence/flow_traces/. Each figure writes the numbers it plots to figures/data/<figure>.csv.

Sizes: full width 7.0 in, single column 3.4 in. Fonts 6.5-8.5 pt, TrueType embedded (pdf.fonttype 42).
Palette: NVLink 4 green family (#4a8500), ESUN purple family (#7c4ddb), grays (figures/style.py).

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


# ================================================================== Report figures (numbering as in report/final_report.pdf)

# ------------------------------------------------------------------ Figure 1: SimAI workflow (diagram)
def fig1():
    orig = style.save

    def pdf_save(fig, path):
        out = os.path.join(HERE, "fig1_simai_workflow.pdf")
        fig.savefig(out, format="pdf", facecolor="white", metadata={"CreationDate": None})
        fig.savefig(os.path.join(PNG, "fig1_simai_workflow.png"), dpi=200, facecolor="white")
        print(out)
        return fig.get_size_inches()

    style.save = pdf_save
    try:
        runpy.run_path(os.path.join(HERE, "diagrams", "diagram1_pipeline.py"), run_name="__main__")
        plt.close("all")
    finally:
        style.save = orig
        paper_style()


# ------------------------------------------------------------------ Figure 2: port count and iso-BW, normalized time
def fig2():
    fams = [("esun_N2", "ESUN 2×800G", style.ESUN_N2, "s", "-"),
            ("esun_base", "ESUN 4×800G", style.ESUN_N4, "o", "-"),
            ("esun_N8", "ESUN 8×800G", style.ESUN_N8, "^", "-"),
            ("esun_iso3600", "ESUN (iso-BW)", ESN["base"], "D", "--")]
    fig, axs = plt.subplots(1, 2, figsize=(FULL_W, 2.2), layout="constrained", sharey=True)
    rows = []
    for ax, coll, title in zip(axs, ("allreduce", "alltoall"), ("(a) All-reduce", "(b) All-to-all")):
        ax.axhline(1.0, color=style.NVLINK, lw=1.6, zorder=2, label="NVLink 4")
        for fam, lab, c, m, ls in fams:
            y = [t(f"{fam}__{coll}_{s}") / t(f"nvlink_base__{coll}_{s}") for s in SIZES]
            ax.plot(SB, y, color=c, marker=m, ls=ls, label=lab, zorder=3)
            rows += [[coll, fam, s, round(v, 4)] for s, v in zip(SIZES, y)]
        ax.set_xscale("log", base=2)
        ax.set_xticks(SB[::2][:-1] + [SB[-1]])
        ax.set_xticklabels(["4 KiB", "64 KiB", "1 MiB", "16 MiB", "1 GiB"])
        ax.minorticks_off()
        ax.set_xlim(SB[0] / 1.5, SB[-1] * 1.5)
        ax.set_xlabel("Message size")
        ax.set_title(title, loc="center")
        ax.grid(axis="y", color=style.FAINT, lw=0.8, zorder=0)
    axs[0].set_ylabel("Normalized time")
    axs[0].set_ylim(0.45, 2.35)
    axs[0].set_yticks([0.5, 1.0, 1.5, 2.0])
    h, lab = axs[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="outside upper center", ncol=5, frameon=False)
    write_csv("fig2_bandwidth", ["collective", "fabric", "size", "time_over_nvlink4"], rows)
    save(fig, "fig2_bandwidth")


# ------------------------------------------------------------------ Figure 3: 4 KiB sensitivity to software and link delay
def fig3():
    from matplotlib.ticker import FixedLocator, NullLocator
    r = lambda e, n: t(f"{e}__allreduce_4K") / t(f"{n}__allreduce_4K")  # noqa: E731
    rows = []
    fig, (a, b) = plt.subplots(1, 2, figsize=(FULL_W, 1.9), layout="constrained")
    # (a) software delay per ring step, same on both fabrics; NVLink 4 at 25 ns, ESUN 4x800G at 200 ns
    pa = [(0, "esun_sl0", "nvlink_sl0"), (1, "esun_sl1", "nvlink_sl1"), (3, "esun_sl3", "nvlink_sl3"),
          (11.8, "esun_base", "nvlink_base")]
    ya = [r(e, n) for _, e, n in pa]
    a.axhline(1.0, color=style.NVLINK, lw=1.6, zorder=2)
    a.plot([x for x, _, _ in pa], ya, color=style.ESUN_N4, marker="o", zorder=3)
    rows += [["a", "software_delay_us", x, e, n, round(v, 4)] for (x, e, n), v in zip(pa, ya)]
    a.set_xticks([0, 1, 3, 11.8])
    a.set_xticklabels(["0.0", "1.0", "3.0", "11.8"])
    a.set_xlabel("Software delay per step (µs)")
    a.set_title("(a) NVLink 25 ns; ESUN 200 ns", loc="center")
    # (b) NVLink 4 link delay; ESUN 4x800G fixed at 200 ns
    for d, sfx, c, m in ((0, "_sl0", ESN["dark"], "s"), (11.8, "", ESN["light"], "o")):
        pb = [(25, f"esun_{'sl0' if sfx else 'base'}", f"nvlink_{'sl0' if sfx else 'base'}"),
              (100, f"esun_{'sl0' if sfx else 'base'}", f"nvlink_lat100{sfx}"),
              (200, f"esun_{'sl0' if sfx else 'base'}", f"nvlink_lat200{sfx}")]
        yb = [r(e, n) for _, e, n in pb]
        b.plot([x for x, _, _ in pb], yb, color=c, marker=m, label=f"{d:g} µs", zorder=3)
        rows += [["b", f"nvlink_link_delay_ns (software delay {d:g} us)", x, e, n, round(v, 4)]
                 for (x, e, n), v in zip(pb, yb)]
    b.axhline(1.0, color=style.NVLINK, lw=1.6, zorder=2)
    b.set_xticks([25, 100, 200])
    b.set_xlabel("NVLink link delay (ns)")
    b.set_title("(b) ESUN link delay: 200 ns", loc="center")
    b.legend(title="Software delay", frameon=False, loc="upper right", title_fontsize=7)
    for ax in (a, b):
        ax.set_yscale("log", base=2)
        ax.set_ylim(0.9, 9.5)
        ax.yaxis.set_major_locator(FixedLocator([1, 2, 4, 8]))
        ax.yaxis.set_minor_locator(NullLocator())
        ax.set_yticklabels(["1", "2", "4", "8"])
    a.set_ylabel("ESUN / NVLink time")
    write_csv("fig3_small_message_sensitivity", ["panel", "x_axis", "x", "esun_run_family", "nvlink_run_family",
                                                 "esun_over_nvlink4_4KiB"], rows)
    save(fig, "fig3_small_message_sensitivity")


# ------------------------------------------------------------------ Figure 4: NVLS variants, 1 GiB all-reduce
def fig4():
    ref = "nvlink_base__allreduce_1G"
    bars = [("nvlink_base", "Ring", style.NVLINK),
            ("nvlink_nvls1", "Default (4 chunks)", style.LIGHT_GRAY),
            ("nvlink_nvls1_ck16", "16 chunks", style.LIGHT_GRAY),
            ("nvlink_nvls_stream256", "Delay only (256)", style.LIGHT_GRAY),
            ("nvlink_nvls_pipe", "Pipelined (64)", NVL["light"]),
            ("nvlink_nvls_pipe256", "Pipelined (256)", style.NVLINK)]
    fig, ax = plt.subplots(figsize=(COL_W, 1.75), layout="constrained")
    rows = []
    for i, (fam, lab, c) in enumerate(bars):
        v = t(f"{fam}__allreduce_1G") / t(ref)
        ax.barh(i, v, 0.72, color=c, zorder=2)
        ax.text(v + 0.015, i, f"{v:.3f}", va="center", fontsize=6.5)
        rows.append([fam, lab, t(f"{fam}__allreduce_1G"), round(v, 4)])
    ax.axvline(1, color=INK, lw=0.7, ls="--", zorder=3)
    ax.set_yticks(range(len(bars)))
    ax.set_yticklabels([b[1] for b in bars], fontsize=6.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.3)
    ax.set_xticks([0, 0.5, 1.0])
    ax.set_xlabel("Time normalized to ring")
    write_csv("fig4_nvls", ["run_family", "label", "time_us", "time_over_nvlink4_ring"], rows)
    save(fig, "fig4_nvls")


# ------------------------------------------------------------------ Figure 5: training step = compute + exposed comm.
def fig5():
    bars = [("e6_nvlink", "NVLink 4", NVL["pale"], NVL["dark"]),
            ("e6_esun_N2", "ESUN\n2×800G", ESN["pale"], ESN["base"]),
            ("e6_esun_N4", "ESUN\n4×800G", ESN["pale"], ESN["base"]),
            ("e6_esun_N8", "ESUN\n8×800G", ESN["pale"], ESN["base"])]
    ms = lambda rid, k: float(R[rid][k]) / 1000.0  # noqa: E731
    ref = ms("e6_nvlink", "e6_total_time_us")
    fig, ax = plt.subplots(figsize=(COL_W, 1.9), layout="constrained")
    rows = []
    for i, (rid, lab, c_comp, c_comm) in enumerate(bars):
        comp, comm, tot = ms(rid, "e6_total_comp_us"), ms(rid, "e6_exposed_comm_us"), ms(rid, "e6_total_time_us")
        ax.bar(i, comp, 0.72, color=c_comp, zorder=2)
        ax.bar(i, comm, 0.72, bottom=comp, color=c_comm, zorder=2)
        ax.text(i, comp / 2, f"{comp:.1f}", ha="center", va="center", fontsize=6.5, color=INK)
        ax.text(i, comp + comm / 2, f"{comm:.1f}", ha="center", va="center", fontsize=6.5, color="white")
        rel = 100 * (tot / ref - 1)
        ax.text(i, tot + 20, "Baseline" if i == 0 else f"{rel:+.1f}%".replace("-", "−"), ha="center", va="bottom",
                fontsize=6.5)
        rows.append([rid, round(comp, 3), round(comm, 3), round(tot, 3), round(rel, 3)])
    ax.bar(0, 0, color=ESN["pale"], label="Compute")
    ax.bar(0, 0, color=ESN["base"], label="Exposed comm.")
    ax.set_xticks(range(len(bars)))
    ax.set_xticklabels([b[1] for b in bars], fontsize=6.5)
    ax.set_ylabel("Step time (ms)")
    ax.set_ylim(0, 1300)
    ax.set_yticks([0, 500, 1000])
    ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2)
    write_csv("fig5_training_step", ["run_id", "compute_ms", "exposed_comm_ms", "total_ms", "vs_nvlink4_pct"], rows)
    save(fig, "fig5_training_step")


# ================================================================== Supplementary figures (support report text without a figure)

def figS1():
    """Baseline (E1): time vs size and ESUN slowdown for all four collectives."""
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
    write_csv("figS1a_baseline_times", ["collective", "size", "nvlink4_us", "esun_3p2T_us"], rows)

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
    write_csv("figS1b_baseline_pct", ["collective", "size", "esun_slower_pct"], rows)
    save(fig, "figS1_baseline_collectives")


def figS2():
    """Equal bandwidth (F2) and equal bandwidth plus 25 ns links (F3) vs NVLink 4."""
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
    write_csv("figS2_equal_bandwidth_latency", ["collective", "fabric", "size", "esun_slower_pct"], rows)
    save(fig, "figS2_equal_bandwidth_latency")


def figS3():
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
    write_csv("figS3_esun_link_latency", ["fabric", "size", "esun_slower_pct"], rows)
    save(fig, "figS3_esun_link_latency")


def figS4():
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
    write_csv("figS4_software_delay_defaults", ["esun_family", "nvlink_family", "size", "esun_slower_pct"], rows)
    save(fig, "figS4_software_delay_defaults")


def figS5():
    """Payload size x per-packet overhead (E4) at 1 GiB all-reduce."""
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
    write_csv("figS5_packet_header", ["payload_B", "overhead_B", "run_id", "esun_us", "nvlink4_us", "esun_slower_pct"],
              rows)
    save(fig, "figS5_packet_header")


def figS6():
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
        print("figS6 skipped: diagnostic runs not in results/all_runs.csv")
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
    write_csv("figS6_diagnostics", ["diagnostic_run", "baseline_run", "diag_us", "baseline_us", "change_pct"], rows)
    save(fig, "figS6_diagnostics")


def figS7():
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
    write_csv("figS7_flow_trace", ["run_family", "label", "flows", "flows_per_link", "mean_fct_over_ideal",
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
    save(fig, "figS7_flow_trace")


if __name__ == "__main__":
    for f in (fig1, fig2, fig3, fig4, fig5, figS1, figS2, figS3, figS4, figS5, figS6, figS7):
        f()

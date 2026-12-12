"""Shared style for presentation figures and diagrams.

- Width exactly 7.0 in (full) or 3.5 in (half), 300 dpi, PNG only; never bbox_inches="tight".
- Font: Calibri is the slide font but is not installed on the cluster; Lato (humanist sans) is used, DejaVu Sans
  as fallback.
- Palette: NVLink 4 green family (#4a8500) and ESUN purple family (#7c4ddb), see NVL / ESN below; neutral grays
  for reference lines. cividis() is kept only for diagram 1 (SimAI overview).
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.colors as mcolors  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import cm  # noqa: E402

DPI = 300
FULL_W = 7.0
HALF_W = 3.5

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def cividis(v):
    return mcolors.to_hex(cm.cividis(v))


# Fabric color families (user choice, 2026-11-28): NVLink green #4a8500, ESUN purple #7c4ddb, with shades/tints.
# "pale" tints are for fills only (contrast < 3:1 on white); the others are fine for lines and text.
NVL = {"darkest": "#213c00", "dark": "#325a00", "base": "#4a8500", "light": "#77a340", "pale": "#bad19e"}
ESN = {"darkest": "#382363", "dark": "#543495", "base": "#7c4ddb", "light": "#9d79e4", "pale": "#cdbbf1"}
NVLINK = NVL["base"]
ESUN_N2 = ESN["dark"]      # 2x800G (less bandwidth: darker)
ESUN_N4 = ESN["base"]      # 4x800G, the ESUN baseline
ESUN_N8 = ESN["light"]     # 8x800G
FABRIC = {"nvlink": NVLINK, 2: ESUN_N2, 4: ESUN_N4, 8: ESUN_N8}

# Neutral colors for outlines, arrows, reference lines and annotations
INK = "#222222"
GRAY = "#5a5a5a"
LIGHT_GRAY = "#bdbdbd"
FAINT = "#f2f2f2"


def tint(color, amount):
    """Blend `color` with white; amount = 0 gives white, 1 gives the color."""
    r, g, b = mcolors.to_rgb(color)
    return mcolors.to_hex((1 - amount + amount * r, 1 - amount + amount * g, 1 - amount + amount * b))


def apply():
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Calibri", "Carlito", "Lato", "DejaVu Sans"],
        "font.size": 12,
        "axes.titlesize": 13,
        "axes.labelsize": 12,
        "xtick.labelsize": 11,
        "ytick.labelsize": 11,
        "legend.fontsize": 12,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": GRAY,
        "axes.linewidth": 0.8,
        "xtick.color": INK,
        "ytick.color": INK,
        "axes.labelcolor": INK,
        "text.color": INK,
        "savefig.dpi": DPI,
        "figure.dpi": 100,
    })


# ---------------------------------------------------------------- data (results/all_runs.csv only)
SIZES = ["4K", "16K", "64K", "256K", "1M", "4M", "16M", "64M", "256M", "1G"]
SIZE_BYTES = [4 * 1024 * 4 ** i for i in range(10)]
SIZE_TEXT = ["4 KiB", "16 KiB", "64 KiB", "256 KiB", "1 MiB", "4 MiB", "16 MiB", "64 MiB", "256 MiB", "1 GiB"]
SIZE_AXIS_LABEL = "Message size per GPU (log scale)"
FIGS_DIR = os.path.join(ROOT, "figures")
RUNS_CSV = os.path.join(ROOT, "results", "all_runs.csv")


def load_runs():
    """{run_id: row} from results/all_runs.csv (the only data source for figures)."""
    import csv
    with open(RUNS_CSV) as f:
        return {r["run_id"]: r for r in csv.DictReader(f)}


def t_us(runs, run_id):
    return float(runs[run_id]["time_us"])


def pct_slower(runs, esun_id, ref_id):
    """100 * (time(esun_id) / time(ref_id) - 1): % slower than the reference (negative = faster)."""
    return 100.0 * (t_us(runs, esun_id) / t_us(runs, ref_id) - 1.0)


def series(runs, prefix, coll, ref_prefix):
    return [pct_slower(runs, f"{prefix}__{coll}_{s}", f"{ref_prefix}__{coll}_{s}") for s in SIZES]


def size_axis(ax, label=True, rotate=0):
    ax.set_xscale("log", base=2)
    ax.set_xticks(SIZE_BYTES)
    ax.set_xticklabels(SIZE_TEXT, rotation=rotate, ha="right" if rotate else "center",
                       rotation_mode="anchor" if rotate else "default")
    ax.minorticks_off()
    ax.set_xlim(SIZE_BYTES[0] / 1.5, SIZE_BYTES[-1] * 1.5)
    if label:
        ax.set_xlabel(SIZE_AXIS_LABEL)


def save(fig, path):
    """Save as PNG at 300 dpi without changing the figure size; return pixel size."""
    assert path.endswith(".png"), "PNG only"
    fig.savefig(path, dpi=DPI, facecolor="white")
    from PIL import Image
    with Image.open(path) as im:
        size = im.size
    w_in, h_in = fig.get_size_inches()
    expected = (round(w_in * DPI), round(h_in * DPI))
    assert size == expected, f"{path}: {size} != {expected}"
    return size

#!/usr/bin/env python3
"""Diagram 1: simulation pipeline (inputs -> SimAI -> outputs), slide 2.

7.0 in wide, 300 dpi PNG. Coordinates are in inches (axes span the whole figure). All text >= 14 pt.
Dashed outline = SimAI source code we fixed (key at bottom right); input boxes list our configuration values. Run: python figures/make_figures.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import style  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

style.apply()
W, H = style.FULL_W, 5.3
TITLE, BODY = 15, 14
fig = plt.figure(figsize=(W, H))
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W)
ax.set_ylim(0, H)
ax.axis("off")


def box(x, y, w, h, title, lines=(), fill="white", dashed=False, grey=False, title_size=TITLE):
    ec = style.LIGHT_GRAY if grey else style.GRAY
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.08", fc=fill, ec=ec,
                                lw=1.6 if dashed else 1.2, ls=(0, (4, 2.5)) if dashed else "-"))
    color = style.GRAY if grey else style.INK
    n = len(lines)
    top = y + h / 2 + (n * 0.235) / 2
    ax.text(x + w / 2, top, title, ha="center", va="center", fontsize=title_size, weight="bold", color=color)
    for i, ln in enumerate(lines):
        ax.text(x + w / 2, top - 0.25 * (i + 1), ln, ha="center", va="center", fontsize=BODY, color=color)


def arrow(p, q, grey=False, dotted=False):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=16, lw=1.4,
                                 color=style.LIGHT_GRAY if grey else style.GRAY,
                                 ls=(0, (2, 2)) if dotted else "-", shrinkA=0, shrinkB=0))


in_fill = style.tint(style.cividis(0.85), 0.25)
layer_fills = [style.tint(style.cividis(v), 0.22) for v in (0.15, 0.3, 0.45)]

# ---- column headers
ax.text(1.12, H - 0.18, "Inputs (our settings)", ha="center", va="center", fontsize=TITLE, weight="bold", color=style.GRAY)
ax.text(6.05, H - 0.18, "Outputs", ha="center", va="center", fontsize=TITLE, weight="bold", color=style.GRAY)

# ---- inputs (left column)
ix, iw, ih, gap = 0.08, 2.08, 0.98, 0.12
inputs = [
    ("Workload file", ["7B model (AICB) or", "our benchmarks"]),
    ("Topology file", ["SimAI generator,", "corrected link rates"]),
    ("Network settings", ["packet size,", "congestion settings"]),
    ("Run settings", ["same software delay", "on both fabrics"]),
]
iy0 = H - 0.40 - ih
in_centers = []
for k, (t, ls) in enumerate(inputs):
    y = iy0 - k * (ih + gap)
    box(ix, y, iw, ih, t, ls, fill=in_fill)
    in_centers.append(y + ih / 2)

# ---- SimAI container (middle column)
cx, cw = 2.52, 2.40
cy, ch = 1.36, H - 0.40 - 1.36
ax.add_patch(FancyBboxPatch((cx, cy), cw, ch, boxstyle="round,pad=0,rounding_size=0.1", fc=style.FAINT,
                            ec=style.GRAY, lw=1.4))
ax.text(cx + cw / 2, cy + ch - 0.22, "SimAI", ha="center", va="center", fontsize=16, weight="bold")
lx, lw_, lh = cx + 0.1, cw - 0.2, 0.86
layers = [
    ("Workload layer", ["ASTRA-sim: replays", "the step layer by layer"], False),
    ("Collective model", ["SimCCL: splits each", "collective into transfers"], False),
    ("Network (ns-3)", ["each packet: RDMA,", "PFC, DCQCN;", "2 bug fixes"], True),
]
heights = [lh, lh, 1.08]
layer_y = []
y = cy + ch - 0.42
for k, (t, ls, d) in enumerate(layers):
    y -= heights[k]
    box(lx, y, lw_, heights[k], t, ls, fill=layer_fills[k], dashed=d)
    layer_y.append(y)
    y -= 0.12
for k in range(2):
    arrow((cx + cw / 2, layer_y[k]), (cx + cw / 2, layer_y[k + 1] + heights[k + 1]))

# inputs -> SimAI
for yc in in_centers:
    yt = min(max(yc, cy + 0.15), cy + ch - 0.15)
    arrow((ix + iw, yc), (cx, yt))

# ---- analytical mode: built, not used (greyed side path)
ay, ah = 0.14, 0.95
box(cx + 0.1, ay, cw - 0.2, ah, "Analytical mode", ["one bandwidth value;", "built, not used"], fill="white",
    grey=True)
arrow((cx + cw / 2, cy), (cx + cw / 2, ay + ah), grey=True, dotted=True)

# ---- outputs (right column)
ox, ow, oh = 5.22, 1.70, 1.22
oy1 = H - 0.40 - oh
box(ox, oy1, ow, oh, "Results (CSV)", ["time per", "collective and", "per layer"], fill="white")
oy2 = oy1 - 0.35 - oh
box(ox, oy2, ow, oh, "Our analysis", ["parser, ratios,", "figures"], fill="white")
arrow((cx + cw, oy1 + oh / 2), (ox, oy1 + oh / 2))
arrow((ox + ow / 2, oy1), (ox + ow / 2, oy2 + oh))

# ---- key
ky = 0.32
ax.add_patch(FancyBboxPatch((ox + 0.02, ky - 0.13), 0.42, 0.26, boxstyle="round,pad=0,rounding_size=0.04",
                            fc="white", ec=style.GRAY, lw=1.6, ls=(0, (4, 2.5))))
ax.text(ox + 0.52, ky + 0.12, "SimAI code", ha="left", va="center", fontsize=BODY)
ax.text(ox + 0.52, ky - 0.13, "we fixed", ha="left", va="center", fontsize=BODY)

out = os.path.join(HERE, "diagram1_pipeline.png")
print(out, style.save(fig, out))

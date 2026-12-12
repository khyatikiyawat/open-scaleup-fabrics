#!/usr/bin/env python3
"""Diagram 2: how SimAI's ns-3 backend represents NVLink and ESUN, slide 5.

Two panels at the same scale plus a shared strip. 7.0 in wide, 300 dpi PNG, all text >= 14 pt.
No SimAI code changes appear here; the ESUN link rate is a configuration value (tools/rates.py). Facts: docs/LIMITATIONS.md and docs/MODIFICATIONS.md.
Run: python figures/diagrams/diagram2_fabrics.py (or figures/make_figures.py)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import style  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

style.apply()
W, H = style.FULL_W, 5.55
TITLE, BODY = 15, 14
LINE = 0.25
fig = plt.figure(figsize=(W, H))
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W)
ax.set_ylim(0, H)
ax.axis("off")
DASH = (0, (4, 2.5))


def rbox(x, y, w, h, fc="white", ec=style.GRAY, lw=1.2, ls="-", r=0.07, z=1):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=fc, ec=ec, lw=lw,
                                ls=ls, zorder=z))


def lines(xc, ytop, rows, size=BODY, color=style.INK, weights=None):
    for i, t in enumerate(rows):
        ax.text(xc, ytop - i * LINE, t, ha="center", va="center", fontsize=size, color=color,
                weight=(weights[i] if weights else "normal"), zorder=5)


def panel(x0, pw, color, header, one_gpu_servers, switch_name, params, modeled, modeled_dashed, not_modeled):
    xc = x0 + pw / 2
    # header band in the fabric color
    rbox(x0, H - 0.40, pw, 0.34, fc=color, ec=color, r=0.05)
    ax.text(xc, H - 0.23, header, ha="center", va="center", fontsize=TITLE, weight="bold", color="white")
    # GPUs and their server boxes
    n, gy, g = 8, 4.72, 0.24
    xs = [x0 + 0.22 + i * (pw - 0.44) / (n - 1) for i in range(n)]
    sw_y, sw_h, sw_w = 3.66, 0.44, 1.9
    if one_gpu_servers:
        for xg in xs:
            rbox(xg - 0.17, gy - 0.20, 0.34, 0.40, fc="white", ec=style.GRAY, lw=1.0, r=0.04)
    else:
        rbox(x0 + 0.04, sw_y - 0.10, pw - 0.08, gy + 0.24 - (sw_y - 0.10), fc=style.tint(color, 0.08),
             ec=style.GRAY, lw=1.0, r=0.06)
    for xg in xs:
        ax.add_patch(Rectangle((xg - g / 2, gy - g / 2), g, g, fc=color, ec=style.INK, lw=0.6, zorder=4))
        ax.plot([xg, xc + (xg - xc) * 0.35], [gy - g / 2 - (0.08 if one_gpu_servers else 0), sw_y + sw_h],
                color=style.GRAY, lw=1.1, zorder=2)
    # switch
    rbox(xc - sw_w / 2, sw_y, sw_w, sw_h, fc=style.tint(color, 0.45), ec=style.GRAY, lw=1.2, z=3)
    ax.text(xc, sw_y + sw_h / 2, switch_name, ha="center", va="center", fontsize=TITLE, weight="bold", zorder=5)
    # parameters
    lines(xc, 3.36, params)
    # "modeled as" box
    by, bh = 1.74, 0.90
    rbox(x0 + 0.04, by, pw - 0.08, bh, ls=DASH if modeled_dashed else "-", lw=1.6 if modeled_dashed else 1.2)
    lines(xc, by + bh - 0.22, modeled, weights=["bold"] + ["normal"] * (len(modeled) - 1))
    # "not modeled" box
    ny, nh = 0.76, 0.90
    rbox(x0 + 0.04, ny, pw - 0.08, nh, fc=style.FAINT, ec=style.LIGHT_GRAY)
    lines(xc, ny + nh - 0.20, not_modeled, color=style.GRAY, weights=["bold"] + ["normal"] * (len(not_modeled) - 1))


PW = 3.38
panel(0.08, PW, style.NVLINK, "NVLink 4: 1 server, 8 GPUs", False, "NVSwitch",
      ["3.6 Tb/s per GPU", "25 ns per link (no switch time)", "no PFC, no congestion marks"],
      ["Modeled as", "RDMA transfers through", "one store-and-forward switch"], False,
      ["Not modeled", "in-switch reduction and", "multicast (NVLS); NVLink framing"])
panel(W - 0.08 - PW, PW, style.ESUN_N4, "ESUN: 8 GPUs, 1 switch", True, "Ethernet switch",
      ["4 × 800G as one 3.2 Tb/s link", "200 ns per GPU–switch link", "PFC (no loss) and DCQCN"],
      ["Modeled as", "RoCEv2-style RDMA; link rate", "lowered for 54 B per packet"], False,
      ["Not modeled", "credit-based flow control,", "link-level retry, load/store"])

# shared strip
sx, sy, swid, sh = 0.08, 0.06, W - 0.16, 0.62
rbox(sx, sy, swid, sh, fc=style.tint(style.cividis(0.3), 0.15), ec=style.GRAY, lw=1.2)
lines(sx + swid / 2, sy + sh - 0.18, ["Both: same ns-3 packet model, one ACK per packet,",
                                      "same software delay; GPU reduction time not modeled"])

out = os.path.join(HERE, "diagram2_fabrics.png")
print(out, style.save(fig, out))

#!/usr/bin/env python3
"""Header rate correction for ESUN links.

SimAI always puts H = 52 header bytes on each data packet (PPP 14 + IPv4 20 + UDP 8 + seq 8 + pg 2;
notes/phase1_code_findings.md section 1). A real link of line rate R with per-packet wire overhead O
carries goodput R * P / (P + O). The simulated link carries R_sim * P / (P + H). Equal goodput gives

    R_sim = R * (P + H) / (P + O)

rounded to whole Gb/s. O = 42 (ESUN), 54 (ESUN + SUE-T reliability header + CRC), 82 (plain RoCEv2).
R = N x 800 Gb/s for N = 2, 4, 8 ports per GPU.
"""
H = 52
PORT_GBPS = 800
NS = (2, 4, 8)
PAYLOADS = (256, 1024, 4096)
OVERHEADS = {42: "ESUN", 54: "ESUN+SUE-T", 82: "RoCEv2"}


def r_sim_gbps(n_ports, payload, overhead, h=H):
    """Simulated link rate in whole Gb/s."""
    return int(round(n_ports * PORT_GBPS * (payload + h) / (payload + overhead)))


def table():
    rows = []
    for n in NS:
        for p in PAYLOADS:
            for o in OVERHEADS:
                rows.append({"N": n, "R_gbps": n * PORT_GBPS, "P": p, "O": o, "H": H,
                             "R_sim_gbps": r_sim_gbps(n, p, o)})
    return rows


if __name__ == "__main__":
    print(f"H = {H} B; R_sim = R*(P+H)/(P+O), rounded to Gb/s")
    print(f"{'N':>2} {'R(Gb/s)':>8} {'P':>5} {'O':>3} {'overhead':<11} {'R_sim(Gb/s)':>11}")
    for r in table():
        print(f"{r['N']:>2} {r['R_gbps']:>8} {r['P']:>5} {r['O']:>3} {OVERHEADS[r['O']]:<11} {r['R_sim_gbps']:>11}")

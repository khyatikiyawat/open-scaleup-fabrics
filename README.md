# open-scaleup-fabrics

Packet-level simulation study comparing an 8-GPU **NVLink 4** domain with an **Ethernet scale-up fabric modeled after
ESUN** (Ethernet for Scale-Up Networking), using [SimAI](https://github.com/aliyun/SimAI) with its ns-3 backend.

Course project for CS 6457 (Computer Networks), University of Virginia: *Investigating the Push for Open Standards
for Scale-up and Scale-out Fabrics*. Authors: Nebil Ozer, Khyati Kiyawat. Report:
[report/final_report.pdf](report/final_report.pdf).

> **Modeled ESUN, not native ESUN.** Both fabrics use SimAI's RDMA transport, the same ring algorithm and the same
> software delay. "ESUN" here means ESUN's port speeds (800G ports), link latency and per-packet overhead (by
> link-rate scaling). ESUN's own mechanisms (credit-based flow control, link-level retry, SUE-T transport,
> load/store) are not implemented, NVLink framing is not modeled, and latencies are not calibrated against hardware.
> The study compares parameters under one transport model; it does not show native ESUN advantages or
> disadvantages. See [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Research questions and main findings

Ratios are ESUN time / NVLink 4 time for all-reduce unless stated. Details and evidence:
[docs/FINDINGS.md](docs/FINDINGS.md).

| Question | Finding (in this model) |
|---|---|
| RQ1. When can Ethernet scale-up approach NVLink 4? | Baseline ESUN 4 × 800G is 6% slower at 4 KiB and 14.2% slower at 1 GiB (all-to-all 12.5%). Large messages follow bandwidth: 2 / 4 / 8 ports give 2.207 / 1.142 / 0.595 at 1 GiB; at equal bandwidth 1.018 (all-to-all 1.001). |
| RQ2. Which parameters and assumptions decide the gap? | Small messages follow link latency and software delay: with NVLink 4 at the same 200 ns per link the 4 KiB ratio is 1.001; without software delay the same latency difference gives 7.42×. SimAI's default delay tables can reverse the ranking (0.850 vs 1.385). Header size matters little at 4096 B packets (≤ 0.6%); 256 B packets cost +56%. |
| RQ3. How does in-switch reduction (NVLS) change the picture? | SimAI's default NVLS gives no large-message gain (1.079× ring time). Our optimistic pipelined approximation gives 0.563×, an upper bound. |
| RQ4. What does this mean for a training step? | 7B Llama-style step, tensor parallelism 8, H100 NVL compute (853.7 of 1037.4 ms): ESUN 1.6 / 3.2 / 3.6 / 6.4 Tb/s give +10.9% / +1.8% / +0.7% / −2.9% step time. |

Simulator issues found along the way (single ring channel on ESUN, per-flow window, an excluded 25 ns training
result) are documented in [docs/MODIFICATIONS.md](docs/MODIFICATIONS.md).

Figures 1–5 of the report are regenerated from `results/all_runs.csv` by `figures/make_figures.py`; three are shown
here.

<p align="center">
<img src="figures/png/fig2_bandwidth.png" width="760" alt="Figure 2: completion time normalized to NVLink 4 for 2, 4 and 8 ESUN ports and equal bandwidth"><br>
<em>Figure 2. All-reduce and all-to-all completion time normalized to NVLink 4. ESUN link delay is 200 ns.</em>
</p>
<p align="center">
<img src="figures/png/fig3_small_message_sensitivity.png" width="760" alt="Figure 3: 4 KiB all-reduce sensitivity to software delay and NVLink link delay"><br>
<em>Figure 3. 4 KiB all-reduce: sensitivity to (a) common software delay and (b) configured NVLink link delay.</em>
</p>
<p align="center">
<img src="figures/png/fig5_training_step.png" width="380" alt="Figure 5: training step time"><br>
<em>Figure 5. 7B training step (tensor parallelism 8): compute and exposed communication.</em>
</p>

## What is SimAI's, what is ours

- **SimAI (upstream, unchanged):** ASTRA-sim system layer, SimCCL collective flow models, ns-3 RDMA network (PFC,
  ECN/DCQCN, NVSwitch node), AICB workload generator and AIOB profiler.
- **Our fixes and extension** ([docs/MODIFICATIONS.md](docs/MODIFICATIONS.md)): send-latency units (SimAI), exact
  packet serialization time (ns-3), two AIOB fixes (AICB), and an opt-in NVLS approximation (SimAI).
- **Our methodology and findings:** topologies, rates and configs for both fabrics, workloads, run plan, parsing,
  diagnostics, figures and all conclusions.

## Repository layout

| Path | Content |
|---|---|
| `setup/` | `versions.lock` (pinned SimAI and submodule commits), `setup_simai.sh` (fetch, patch, build), `requirements.txt` |
| `patches/` | `simai/` (2), `ns-3-alibabacloud/` (1), `aicb/` (1) |
| `topo/`, `cfg/` | 15 topologies and the SimAI configs (`@CFG_DIR@` is resolved at run time) |
| `workloads/` | `micro/` (single-collective workloads), `aicb/` (training step and H100 NVL compute profile) |
| `tools/` | `run_sweep.py` (plan and run), `parse.py`, `report_numbers.py`, input generators, `slurm/` (optional wrappers) |
| `runs/plan.csv` | All 359 runs: topology, config, workload, environment |
| `results/all_runs.csv` | One row per run (median of the repetitions inside the run) |
| `evidence/` | SimAI's per-run summary output for all runs, 17 flow traces, window and PFC tables |
| `figures/` | `make_figures.py`, report Figures 1–5 and supplementary S1–S7 (PDF), plotted data (`data/`) |
| `scripts/` | `reproduce_figures.sh`, `smoke_test.sh`, `compare_runs.py` |
| `docs/` | `FINDINGS.md`, `REPORT_MAP.md`, `MODIFICATIONS.md`, `LIMITATIONS.md` |
| `report/` | Final report (PDF) |

## Requirements

| Level | Needs |
|---|---|
| A: figures and numbers from CSV | Python ≥ 3.10 and matplotlib ≥ 3.8 (`pip install -r setup/requirements.txt`). Tested with Python 3.12.16 and 3.14.7, matplotlib 3.11.2. |
| B, C: simulations | Linux x86-64, git, bash, CMake ≥ 3.10, a C++17 compiler, make, Python 3. Tested: GCC 14.2.0, CMake 4.0.3, Ubuntu 22.04. Build: about 5 minutes on 16 cores, 2 GB disk. The simulator needs the C++ runtime of the compiler that built it (on clusters with environment modules: `MODULES=gcc/14.2.0`). |
| Compute profile (optional) | One NVIDIA H100 NVL and the NGC PyTorch 25.05 container. Not needed for the simulations. |

## Reproducing

### Level A: figures and report numbers (about 15 s, no simulator)

```bash
pip install -r setup/requirements.txt
scripts/reproduce_figures.sh
```

This re-parses `evidence/runs/` and checks that the result equals `results/all_runs.csv`, regenerates the figures
and their data files, and recomputes 141 numbers stated in the findings (`results/report_numbers.md`). The output
ends with `141/141 claims PASS`.

### Level B: build and smoke test (about 10 minutes)

```bash
setup/setup_simai.sh       # clone SimAI a57d765 + submodules into third_party/, apply patches, build
scripts/smoke_test.sh      # 6 runs: NVLink 4 and ESUN, all-reduce 1 and 16 MiB, all-to-all 1 MiB
```

On a cluster with environment modules, prefix both with `MODULES="gcc/14.2.0 cmake/4.0.3"` (Slurm:
`tools/slurm/build_simai.sbatch`). The setup script can be run repeatedly: it checks the pinned commits, skips
patches already applied, and stops if the checkout has other local changes. The smoke test passes when each run is
byte-identical to the released output, or, for ESUN all-to-all, within 0.2% of the released median and inside the
released range (see "Verification").

### Level C: experiments

```bash
python3 tools/run_sweep.py run --exp E1 --jobs 8          # one experiment group (tags in docs/FINDINGS.md)
python3 tools/run_sweep.py run --only '^esun_N8__' --jobs 8  # or a regex on run ids; --dry-run prints commands
python3 tools/parse.py --runs-dir runs --out fresh.csv
python3 scripts/compare_runs.py --runs-dir runs
```

Runs are single-threaded and restartable (finished runs are skipped). The full plan is 359 runs and 44.8 CPU-hours.
Two groups dominate: E4 (packet size, 16.2 h, single runs up to 3.9 h) and E6 (training step, 14.0 h, up to 3.7 h).
Without them the plan needs about 15 CPU-hours. Slurm users can wrap the same command with
`tools/slurm/run_sweep.sbatch`. The H100 NVL compute profile behind the training step can be regenerated with
`tools/slurm/aiob_profile_h100nvl.sbatch` (see `workloads/aicb/README.md`); a new profile will not match the
released one exactly.

[docs/REPORT_MAP.md](docs/REPORT_MAP.md) maps every figure and result section to its runs, data file and command.

## Verification

Tested for this release (December 2026), each from a fresh clone:

- Level A in a clean Python environment: figure data and numbers byte-identical; PDFs differ only in embedded font
  bytes between fontTools versions and render pixel-identical.
- Level B: setup from GitHub, rerun of setup, patched files byte-identical to those that produced the results, build,
  smoke test (5 of 6 runs byte-identical, ESUN all-to-all 1 MiB 0.10% off and inside the released range).
- Level C, partial: 239 of the 359 runs re-simulated (2 CPU-hours). All ring collectives and all NVLink 4 runs are
  byte-identical (190 runs). ESUN all-to-all varies between runs by at most 0.11% of the median, also with the
  original binary; no conclusion changes (`docs/MODIFICATIONS.md`, I7).
- Not re-simulated: the other 120 runs (larger sizes, all training-step runs, diagnostics; about 43 CPU-hours). They
  are traced to their raw outputs only.

## Limitations and open issues

ESUN is approximated with a common RDMA transport; CBFC, LLR, SUE-T and load/store are not implemented; NVLink
framing is not modeled; latencies are assumptions; physical ports are aggregated into one link; the NVLS extension is
optimistic; the 25 ns equal-bandwidth training result is excluded; some simulator behavior is unresolved. Details and
future work: [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## License and attribution

Code: Apache-2.0 ([LICENSE](LICENSE)). Data, figures and documentation: CC-BY-4.0 (`LICENSES/`). The ns-3 patch is
GPL-2.0-only and the SimAI and AICB patches are Apache-2.0, like the files they modify. Upstream projects and
citations: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md); citing this work: [CITATION.cff](CITATION.cff).

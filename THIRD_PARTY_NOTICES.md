# Third-party software, data and attribution

This repository does **not** contain upstream source code. `setup/setup_simai.sh` downloads it from the upstream
repositories at the revisions in `setup/versions.lock`. The patches in `patches/` contain small excerpts of the
upstream files they modify (diff context) and are licensed like those files.

## Software used

| Component | Revision | License (as shipped upstream) | Role in this study |
|---|---|---|---|
| [SimAI](https://github.com/aliyun/SimAI) (Alibaba Cloud) | a57d765 | Apache-2.0 (`LICENSE`) | Simulator framework; ns-3 backend build; patched by `patches/simai/` |
| ASTRA-sim system layer, as `astra-sim-alibabacloud/` inside SimAI | (in SimAI) | MIT (`astra-sim-alibabacloud/LICENSE`, Georgia Institute of Technology and Facebook Inc., 2020); the patched file `entry.h` carries an Apache-2.0 header (Alibaba Group, 2024) | System layer, workload execution, ns-3 front end |
| [SimCCL](https://github.com/aliyun/SimCCL) | fd7cd57 | Apache-2.0 (`LICENSE` file; its README says MIT) | Collective-communication flow models (ring, NVLS, PAT) |
| [ns-3-alibabacloud](https://github.com/aliyun/ns-3-alibabacloud) | 3e0c7c1 | GPL-2.0 (`LICENSE`) | Packet-level RDMA network (ns-3 3.36.1 with datacenter extensions); patched by `patches/ns-3-alibabacloud/` |
| [AICB](https://github.com/aliyun/aicb) | 23eec3c | Apache-2.0 (`License`, Alibaba Group, 2021) | Training workload generator and AIOB compute profiler; patched by `patches/aicb/` |
| [SimAI-CLEM](https://github.com/aliyun/SimAI-CLEM) | 4a91f8b | Apache-2.0 | Submodule of SimAI; fetched, not used |
| [matplotlib](https://matplotlib.org) | ≥ 3.8 | Matplotlib license (PSF-based) | Figures (installed by the user, not redistributed) |
| NVIDIA NGC PyTorch container 25.05 | — | NVIDIA terms | Only for the optional compute profiling; not redistributed |

### Licensing of our files

- Code written for this study (`tools/`, `scripts/`, `setup/`, `figures/*.py`): Apache-2.0 (`LICENSE`).
- `patches/simai/*`, `patches/aicb/*`: Apache-2.0, like the files they modify.
- `patches/ns-3-alibabacloud/*`: GPL-2.0-only, like the files they modify (`LICENSES/GPL-2.0.txt`).
- Data, figures and documentation (`results/`, `evidence/`, `figures/*.pdf|png`, `figures/data/`, `docs/`,
  `workloads/`, `topo/`, `cfg/`, `runs/*.csv`): CC-BY-4.0 (`LICENSES/CC-BY-4.0.txt`).
- `workloads/aicb/*.txt` are outputs of AICB with compute times we measured; `topo/*` were produced with our
  `tools/make_configs.py` in SimAI's topology format; `cfg/*` are derived from SimAI's example configuration.

## Please cite

If you use SimAI or AICB through this repository, cite SimAI as its authors ask:

- X. Wang et al., "SimAI: Unifying Architecture Design and Performance Tuning for Large-Scale Large Language Model
  Training with Scalability and Precision," in *Proc. 22nd USENIX Symposium on Networked Systems Design and
  Implementation (NSDI '25)*, 2025. https://ennanzhai.github.io/pub/nsdi25spring-simai.pdf

Related upstream work this study builds on:

- S. Rashidi, S. Sridharan, S. Srinivasan, T. Krishna, "ASTRA-SIM: Enabling SW/HW Co-Design Exploration for
  Distributed DL Training Platforms," IEEE ISPASS 2020 (ASTRA-sim system layer).
- Y. Li et al., "HPCC: High Precision Congestion Control," ACM SIGCOMM 2019 (origin of the ns-3 RDMA datacenter
  model that ns-3-alibabacloud extends).
- The ns-3 network simulator, https://www.nsnam.org.

Specifications and public tools referenced in the findings (not redistributed): OCP Ethernet for Scale-Up
Networking (ESUN) 1.0; Broadcom Scale-Up Ethernet (SUE) framework; RoCEv2; NVIDIA H100 and NVLink documentation;
public simulators listed in `docs/FINDINGS.md` §7 (SUE-Sim, UE-Sim, ESSUN, esun-sue-simulator, ScaleWire). Packet
overhead values attributed to esun-sue-simulator were read from its source as data; its code was not run or
included.

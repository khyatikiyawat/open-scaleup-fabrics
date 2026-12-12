# Findings: NVLink 4 vs ESUN scale-up simulation study

Consolidated results of the study (December 2026). Every number is traceable to `results/all_runs.csv` (one row per
run, median of the repetitions inside the run) or to `evidence/`; `python tools/report_numbers.py` recomputes them.
`docs/REPORT_MAP.md` maps the figures to runs and commands.

## Labels used in this file

**Experiment groups** (the `experiment` column of `runs/plan.csv`). E1–E6 were planned at the start; the others were
added after the first results.

| Tag | What changes | Tag | What changes |
|---|---|---|---|
| E1 | Fabric only (baseline), 4 collectives × 10 sizes | S1 | SimAI default software delays on ESUN |
| E2 | ESUN ports: 2, 4, 8 × 800G | S1b | SimAI default software delays on NVLink 4 |
| E3 | ESUN link latency: 200, 300, 500 ns | S3 | Software delay 0, 1, 3 µs on both fabrics |
| E4 | ESUN payload (256, 1024, 4096 B) and overhead (54, 82 B) | F1 | NVLink 4 link latency 100, 200 ns |
| E5 | SimAI default NVLS (in-switch reduction) | F2 | ESUN at NVLink 4's bandwidth (3.6 Tb/s) |
| E5b | NVLS with 16 chunks | F3 | ESUN at NVLink 4's bandwidth and 25 ns latency |
| E5c | NVLS with a small per-chunk delay (our extension) | F4 | 32 MiB all-reduce alone (training-step check) |
| E5d | NVLS with the pipeline gate (our extension) | D | One-setting diagnostics (window, ACK priority, DCQCN, idle gaps) |
| E6 | Training step | | |

**Run ids** have the form `<family>__<collective>_<size>`, for example `esun_N8__alltoall_1M` (ESUN with 8 ports,
all-to-all, 1 MiB). Training-step runs are named `e6_<fabric>`.

**Research questions and hypotheses.** RQ1–RQ4 are the four research questions (Section 2). Hypotheses are numbered
`H<question>.<n>`; for example H2.3 is the third hypothesis under RQ2. *A priori* hypotheses were part of the original
plan; *post hoc* hypotheses were formulated after seeing results.

**Status of statements:**

- **Result**: a number produced by the simulator, traceable to a run.
- **Supported explanation**: an explanation confirmed by a controlled run, a trace or the source code.
- **Explanatory hypothesis**: an explanation formulated after seeing the results and not confirmed by a controlled
  test. They are labelled as hypotheses.
- **Unresolved**: a discrepancy we could not explain within the time box. Reported as an open simulator issue.
- **Future work**: not done.

A closed-form analytical model was explored during development. It is not included in this repository, is **not**
used anywhere in these findings, and no conclusion depends on it.

---

## 1. Executive summary

We used SimAI (ASTRA-sim system layer + SimCCL collective library + ns-3 packet-level RDMA network) to compare an
8-GPU NVLink 4 domain (H100, 3.6 Tb/s per GPU, 25 ns per link) with an 8-GPU Ethernet scale-up domain (ESUN, Ethernet
for Scale-Up Networking; 4 × 800G ports per GPU modeled as one 3.2 Tb/s link, 200 ns per GPU-switch link). Both fabrics
use the same RDMA transport model, the same ring collective algorithm and the same software delay per ring step
(11.8 µs). ESUN protocol overhead is represented by lowering the link rate; ESUN's own mechanisms (credit-based flow
control, link-level retry, SUE-T transport) are not modeled. **This is a controlled comparison of bandwidth, latency,
packet and algorithm parameters under one simplified transport model, not a faithful ESUN protocol simulation.**

Main results (all-reduce unless stated; ratio = ESUN time / NVLink 4 time):

1. **Baseline**: ESUN is 5.9–6.0% slower for small messages (4 KiB) and 14.2% slower at 1 GiB (all-to-all 12.5%).
2. **Bandwidth decides large messages.** With 2/4/8 ports the 1 GiB ratio is 2.207 / 1.142 / 0.595. At equal bandwidth
   (3.6 Tb/s) it drops to 1.018 (all-reduce) and 1.001 (all-to-all): about 88% and 99% of the 1 GiB gap disappears.
3. **Latency and software delay decide small messages.** The small-message gap is the link-latency difference only:
   with NVLink 4 set to the same 200 ns per link, the 4 KiB ratio is 1.001. The 11.8 µs software delay per ring step
   hides most of it: without software delay the same latency difference gives a 7.42× ratio at 4 KiB.
4. **Software-delay assumptions can reverse the ranking.** With SimAI's default delay tables for ESUN only, ESUN is 15%
   faster at 4 KiB; with defaults on both fabrics it is 38.5% slower.
5. **Headers matter little at 4 KiB packets** (54 B vs 82 B overhead: ≤ 0.6%), but **small packets are expensive**
   (256 B payload: +56% at 1 GiB), mostly because the model sends one 60 B acknowledgment per data packet.
6. **In-switch reduction (NVLS) could change the comparison**, but we can only bound it. SimAI's default NVLS gives
   no large-message gain (1.08× ring time at 1 GiB). Our pipelined approximation gives 0.563× ring time, an upper bound,
   which would make ESUN 4 × 800G 2.03× slower than NVLink 4.
7. **Training step (7B Llama-style, tensor parallelism 8, H100 NVL compute)**: compute is 853.7 ms of a 1037.4 ms
   NVLink 4 step. ESUN 1.6 / 3.2 / 3.6 / 6.4 Tb/s give +10.9% / +1.8% / +0.7% / −2.9% step time.
8. **Simulator issues found and documented**: (a) an ESUN ring uses one flow per neighbor while NVLink 4 uses eight;
   a single flow finishes about 3% above its ideal time in this RDMA model, which leaves a 1.8% residual at equal
   bandwidth (all-to-all has none). (b) With 25 ns ESUN links a per-flow window limit adds 3.1%. (c) The equal-bandwidth
   25 ns training step (+5.0%) is a simulator artifact and is excluded.

What the study does **not** establish: any native ESUN protocol advantage or disadvantage, hardware-accurate absolute
times, behavior beyond one 8-GPU domain, or results for inference, mixture-of-experts (MoE) or larger scale-up domains.

---

## 2. Research questions and hypotheses

Hypotheses marked **(a priori)** were part of the original study plan (experiments E1–E6; not included). Hypotheses marked **(post hoc)** were formulated after seeing the results; they are
explanatory hypotheses.

### RQ1. Under what conditions can an Ethernet scale-up fabric approach NVLink 4 performance?

- H1.1 (a priori): small collectives are latency-bound and large collectives bandwidth-bound, so the ESUN penalty
  grows with message size toward the bandwidth ratio (3.6 / 3.198 = 1.126).
- H1.2 (a priori): more ESUN ports help large messages and do nothing for small ones.
- H1.3 (post hoc, tested by F2/F3): at equal bandwidth, the large-message gap disappears; at equal bandwidth and
  latency, all differences disappear except those caused by the simulator.
- Evidence: E1, E2, F2, F3. Figures 2, S1, S2.

### RQ2. Which parameters and modeling assumptions determine the gap?

- H2.1 (a priori): higher ESUN link latency increases the small-message gap.
- H2.2 (post hoc, tested by S3 and F1): a large constant software delay per step masks the latency difference; the
  small-message gap reflects the latency definitions, not a fabric property.
- H2.3 (post hoc, tested by S1/S1b): unequal software-delay settings can produce misleading rankings.
- H2.4 (a priori): header overhead matters little at 4 KiB packets.
- H2.5 (post hoc, from E4 and the flow trace): small-packet performance is dominated by per-packet costs
  (acknowledgments and per-packet processing in the RDMA model).
- H2.6 (post hoc): remaining differences at equal bandwidth and latency come from simulator mechanisms (channel count,
  per-flow window). Partly supported by diagnostics D; one part unresolved.
- Evidence: E3, E4, F1, S1, S1b, S3, D. Figures 3, S3–S7.

### RQ3. How does collective acceleration affect Ethernet's competitiveness?

- H3.1 (a priori): an algorithm-controlled comparison (ring on both) underestimates NVLink's ecosystem advantage,
  because NVSwitch can reduce data in the switch (NVLS) and Ethernet scale-up switches currently do not in our model.
- Evidence: E5, E5b, E5c, E5d. Figure 4.

### RQ4. How do collective-level differences translate into training-step time?

- H4.1 (a priori): a compute-dominated step hides most of a moderate communication penalty.
- Evidence: E6, F2/F3 training steps, F4. Figure 5.

---

## 3. Methodology and parameter provenance

### 3.1 Simulator and workflow

- SimAI commit `a57d765` (submodules in `setup/versions.lock`), ns-3 backend, single ns-3 thread per run (`-t 1`;
  the multi-threaded mode crashed intermittently on ESUN after writing outputs).
- Workloads: microbenchmarks generated by `tools/make_micro.py` (`workloads/micro/`); the training step generated by
  AICB with compute times measured by AIOB on a cluster H100 NVL GPU (`workloads/aicb/README.md`).
- Run plan and execution: `tools/run_sweep.py` → `runs/plan.csv` (every run, its topology, config, workload and
  environment); optional Slurm wrappers in `tools/slurm/`.
- Parsing: `tools/parse.py` → `results/all_runs.csv`. Collective time = median of the repetitions in one run
  (repetitions inside a run share one simulation and are not independent trials: spread ≤ 0.5 µs in 322 of 353 collective runs; largest relative spread 16.8%, in
  `esun_P256_O54__allreduce_64M`). Rerunning a run gives byte-identical output for every ring collective and every
  NVLink 4 run tested; ESUN all-to-all varies from run to run by at most 0.11% of the median (`docs/MODIFICATIONS.md` I7),
  so ESUN all-to-all ratios are stable to about ±0.001 (the 4 KiB value 1.0585 can round to 1.058 or 1.059).
- Figures: `figures/make_figures.py` (Section 9).

### 3.2 Configuration and parameter provenance

| Parameter | NVLink 4 | ESUN | Source / reason |
|---|---|---|---|
| GPUs, topology | 8 GPUs, one switch node | 8 GPUs, one Ethernet switch | 8-GPU tensor-parallel domain; SimAI topology generator |
| Bandwidth per GPU | 3600 Gb/s (18 links × 25 GB/s × 8) | 4 × 800G = 3200 Gb/s raw; simulated 3198 Gb/s after overhead scaling | NVIDIA H100 SXM datasheet; 800GbE port speed |
| Port-count sweep | — | 2 / 4 / 8 × 800G (1599 / 3198 / 6397 Gb/s simulated) | E2 |
| Equal-bandwidth ESUN | — | 4.5 × 800G equivalent = 3598 Gb/s simulated | F2/F3 |
| Link latency (per hop) | 25 ns (no switch time); 100, 200 ns in F1 | 200 ns (switch time included); 300, 500 ns in E3; 25 ns in F3 | Study plan; see 3.3 |
| Payload per packet | 4096 B | 4096 B; 1024, 256 B in E4 | SimAI default packet payload 4096 B |
| Header per packet in simulator | 52 B (always) | 52 B (always); real overhead O by rate scaling | SimAI source (ns-3 `rdma-hw.cc`, `GetNxtPacket`) |
| ESUN overhead O | — | 54 B (baseline), 82 B (RoCEv2) | Section 3.4 |
| Acknowledgment | one 60 B ACK per data packet | same | SimAI config `L2_ACK_INTERVAL 1` |
| Flow control | PFC enabled, never triggered | PFC + ECN/DCQCN enabled, never triggered (Section 3.6) | SimAI `cfg/base.conf` |
| Software delay per ring step | 11.8 µs | 11.8 µs; 0, 1, 3 µs and SimAI defaults in S1/S3 | SimAI NVLink Ring/Simple table value applied to both |
| Collective algorithm | Ring (NVLS only in E5) | Ring | Controlled; NCCL-style ring via SimCCL |
| Ring channels | 8 (8 GPUs in one server) | 1 (8 one-GPU servers) | SimCCL `gen_local_ring`; Section 4.8 |
| Compute (training step) | AIOB on H100 NVL: 853.7 ms per step | same | Measured on the cluster's H100 NVL |

### 3.3 Latency terminology

| Term | Meaning in this study | NVLink 4 | ESUN |
|---|---|---|---|
| Switch-chip latency | Time inside the switch chip | Not modeled separately (0 in our model) | Not modeled separately; folded into the link value |
| Per-link latency | ns-3 propagation delay of one GPU–switch link | 25 ns | 200 ns (300, 500 swept) |
| GPU-to-GPU latency | One-way unloaded latency over two links, without serialization | 50 ns | 400 ns (600, 1000) |
| Collective latency | End-to-end time of one collective, including software delay per step and serialization | e.g. 166.8 µs (4 KiB all-reduce) | e.g. 176.8 µs (4 KiB all-reduce) |

The original assumptions were inconsistent: ESUN's 200 ns per link was chosen to include switch time, while NVLink's
25 ns excludes NVSwitch traversal time. The small-message gap therefore measures this asymmetry. The follow-up F1
gives NVLink 4 100 ns and 200 ns per link: the 4 KiB ratio falls from 1.060 to 1.034 and 1.001 (with software delay)
and from 7.42 to 2.01 and 1.02 (without). Published targets of 250 ns to 1 µs for scale-up Ethernet switches (Section
7) bracket our 400 ns GPU-to-GPU value. No public figure exists for NVSwitch traversal latency in our sources.

### 3.4 Packet overhead reconciliation (bytes per packet on the wire, beyond payload)

| Value | Layers counted | Source |
|---|---|---|
| 42 B | preamble + start delimiter 8, inter-frame gap 12, Ethernet header 14, ESUN header 4, FCS 4 | OCP ESUN 1.0 |
| 54 B (our baseline) | 42 B + SUE reliability header 8 + reliability CRC 4 | Broadcom SUE (RM104) Table 5 |
| 66–70 B | preamble/IPG 20, Ethernet 14, ESUN header 4, SUE-T header 12, SES header 12 (first request) or 8 (packed), UET CRC 4, FCS 4 | esun-sue-simulator `sim/wire.py` (unvalidated code, read as data) |
| 82 B (RoCEv2 comparison) | preamble/IPG 20, Ethernet 14, FCS 4, IPv4 20, UDP 8, InfiniBand BTH 12, ICRC 4 | RoCEv2 specification |

The full ESUN stack (66–70 B) lies between our 54 B and 82 B runs, which differ by at most 0.6% at 4096 B payload.

**Theoretical efficiency vs our rate scaling.** Protocol efficiency is P / (P + O): 98.7% (O = 54) and 98.0% (O = 82) at
4096 B; 82.6% and 75.7% at 256 B. SimAI always sends a 52 B header, so we scale the link rate to
R_sim = R × (P + 52) / (P + O). This gives the correct long-run goodput but not the exact per-packet time. It does not
model the reverse-direction traffic: each data packet triggers one 60 B ACK, which shares the sender-side uplink of the
receiving GPU. That costs 60 / (4096 + 52) = 1.4% of link capacity at 4096 B but 60 / (256 + 52) = 19.5% at 256 B. Real
NICs and SUE-T coalesce acknowledgments, so the small-packet results overstate ACK cost.

### 3.5 Hardware abstractions and the direction of their bias

| Abstraction | What the model does | Effect on interpretation (direction where known) |
|---|---|---|
| Four NVSwitch chips → one switch | One switch node, one 3.6 Tb/s link per GPU | Ideal aggregation of 18 NVLink links; slightly favors NVLink 4. Magnitude unknown. |
| Multiple 800G ports → one link | 2/4/8 ports become one link of the summed rate | Assumes perfect load balancing across ports; favors ESUN (real hashing or spraying loses some bandwidth). |
| Perfect aggregation and balancing on both | No per-port contention | Both fabrics optimistic; the comparison is symmetric only if real losses are similar. |
| No NVLink framing | NVLink uses SimAI's 52 B RDMA header per 4096 B | Direction unknown: NVLink 4's real flit overhead is not modeled. |
| No ESUN transport (SUE-T, CBFC, LLR, load/store) | ESUN = RoCEv2-style RDMA with PFC and DCQCN | Direction unknown for congestion and errors; our runs have neither (Section 3.6). |
| Common RDMA packetization and per-packet ACK | Same packets and ACKs on both | Symmetric at 4096 B (1.4% each). Penalizes ESUN in the small-packet runs, because only ESUN's payload changes. |
| Ring channel count | ESUN 1 channel, NVLink 8 (artifact of one GPU per ESUN "server") | Penalizes ESUN by about 1.8% at large ring messages, 4.3% with 25 ns links (Section 4.8). |
| Latency definitions | NVLink 25 ns excludes the switch; ESUN 200 ns includes it | Favors NVLink 4 at small messages; the 6% small-message gap is an upper estimate. |
| Same 11.8 µs software delay per step | Constant added to every ring step | Dilutes latency differences at small messages; the absolute small-message times depend on this choice. |
| H100 NVL compute instead of H100 SXM | Compute measured on the PCIe NVL part | NVL compute is slower, so communication is a smaller share of the step; training-step differences are understated. |
| Error-free links, no retransmission timeout | No loss on either fabric | Best case for both; hides the value of NVLink's and ESUN's link-level retry. |
| NVLS approximation | Pipelined in-switch reduction with unlimited reduction rate | Optimistic for NVLink 4 (upper bound). |
| No hardware validation | No configuration was compared to measurements | Absolute times are model outputs; only controlled differences are interpreted. |

### 3.6 Flow control: implemented vs active

| Mechanism | In SimAI? | Enabled? | Active in our runs? | Evidence |
|---|---|---|---|---|
| PFC (priority flow control) | Implemented (ns-3 qbb) | Yes | **No pause in any run**: 0 non-empty `pfc.txt` in 359 released run folders (and 30 development runs) | `evidence/pfc_pause_log_sizes.csv` |
| ECN marking + DCQCN rate control | Implemented | Yes (`ENABLE_QCN 1`, CC mode 1) | **No effect where tested**: disabling it leaves times and every flow completion identical (ESUN 3.6 Tb/s, 25 ns, 256 MiB all-reduce) | `evidence/runs/diag_noqcn_*`; sorted `fct.txt` identical |
| ACK priority | Implemented (`ACK_HIGH_PRIO`) | No (ACKs share the data queue) | Changing it has no effect (two configurations) | `evidence/runs/diag_ackprio_*` |
| CBFC (credit-based flow control) | **Not implemented** | — | — | SimAI source |
| LLR (link-level retry) | **Not implemented** (no retransmission timeout either) | — | — | ns-3 `rdma-hw.cc` (no retransmission timer) |

ECN/DCQCN was disabled in only one configuration. It is untested for 256 B payloads and for all-to-all, where seven
flows converge on one egress port and could exceed the 1.2 MB marking threshold. We do not claim that CBFC or
LLR would have no impact: they matter under congestion and bit errors, which our single-switch, error-free runs do not
create. What we can claim is that the flow-control mechanisms that are present never acted in our runs.

### 3.7 Native fabric features vs modeled features

| Feature | NVLink 4 (hardware) | Modeled? | ESUN (spec) | Modeled? |
|---|---|---|---|---|
| Link rate | 3.6 Tb/s per GPU | Yes | 800G ports | Yes, aggregated |
| Framing / headers | NVLink flits | No (52 B RDMA header) | 42–70 B per packet | By rate scaling |
| Link-level reliability | Hardware link-level retry | No | LLR | No |
| Flow control | Credit-based | No (PFC present, unused) | CBFC or PFC | PFC + DCQCN present, unused |
| Transport | NVLink memory semantics | RDMA flows | SUE-T / load-store | RDMA flows |
| In-switch reduction | NVLS (SHARP-style) | Approximated (upper bound) | Not in ESUN 1.0 | No |
| Switch latency | Not public | 0 (folded) | Spec targets 250 ns–1 µs | Folded into 200 ns links |
| Multi-chip switch | 4 NVSwitch chips | No (one switch) | One or more switch chips | One switch |

### 3.8 Simulator and profiling modifications

| # | Change | Type | Why | Effect / verification | File |
|---|---|---|---|---|---|
| 1 | Send latency read as float µs; table path no longer multiplied by 1000 | SimAI bug fix | Integer parsing made 11.8 µs impossible; unit bug in table path | Regression run gives identical smoke-test times | `patches/simai/0001-send-latency-float-microseconds.patch` |
| 2 | Exact serialization time with sub-ns carry | ns-3 bug fix | Whole-ns truncation made links 2.4–4.5% fast at 4096 B and 256 B links infinitely fast | Flow times match line rate; packet-size order becomes monotonic | `patches/ns-3-alibabacloud/0001-exact-serialization-time.patch` |
| 3 | Optional NVLS-only send latency and a pipeline gate (flow counts as sent after its last packet) | SimAI extension (opt-in) | Default NVLS never overlaps its two phases | Non-NVLS runs reproduced byte-identically | `patches/simai/0002-nvls-send-latency-and-pipeline.patch` |
| 4 | Optional `deep_gemm` import | AICB fix | Import failed on the cluster image | AIOB runs | `patches/aicb/0001-aiob-optional-import-and-warmup.patch` |
| 5 | Untimed warm-up pass before measuring | AICB fix | First-iteration embedding measured 1.44 s and dominated the average | Step compute 853.7 ms | `patches/aicb/0001-aiob-optional-import-and-warmup.patch` |
| 6 | Output paths and ECN entries for all simulated rates | Config | Upstream config writes to a nonexistent system path; ECN thresholds needed per rate | All runs complete | `cfg/base.conf`, `cfg/payload_*.conf` |
| 7 | AICB called directly with TP = 8 | Workload workaround | The `-m 7` script silently sets TP = 4 | Per-layer all-reduce 32 MiB as planned | `workloads/aicb/README.md` |
| 8 | Weight-gradient collectives set to NONE | Workload workaround | Dummy NVSwitch nodes in the ESUN topology created spurious data-parallel traffic (+7.4 ms) | NVLink unchanged; ESUN spurious traffic removed | `workloads/aicb/*_nodp.txt` |

Details: `docs/MODIFICATIONS.md`. Counts: 2 simulator bug fixes, 1 opt-in simulator extension, 2 profiling fixes, 3 configuration/workload workarounds.

---

## 4. Experiment-by-experiment evidence and analysis

Ratios are ESUN time / NVLink 4 time unless stated. All values from `results/all_runs.csv`.

### 4.1 Baseline across collectives and message sizes (E1) — RQ1

| Component | Content |
|---|---|
| Question | How large is the gap between ESUN 4 × 800G and NVLink 4 for the four main collectives? |
| Hypothesis | H1.1 (a priori): ratio rises from a latency-set value at small sizes toward the bandwidth ratio 1.126 at large sizes. |
| Design | 4 collectives (all-reduce, all-gather, reduce-scatter, all-to-all) × 10 sizes (4 KiB–1 GiB, ×4 steps). Only the fabric changes. |
| Expected | Small sizes: fixed software delay plus link latency, small relative gap. Large sizes: serialization dominates. |
| Results | 4 KiB: 1.058–1.060 for all four. 1 GiB: all-reduce, all-gather, reduce-scatter 1.142; all-to-all 1.125. Absolute 4 KiB all-reduce 166.8 vs 176.8 µs; 1 GiB 4455.5 vs 5087.6 µs. |
| Analysis | Small sizes: an all-reduce has 14 ring steps; each pays 11.8 µs software delay plus four link crossings (data out, acknowledgment back, over two links each). The 175 ns per-crossing difference gives 14 × 4 × 175 ns = 9.8 µs, matching the 10.0 µs gap. Large sizes: all-to-all matches the bandwidth ratio (1.125 vs 1.126); ring collectives are 1.5% worse (Section 4.8). |
| Confounders | Latency definitions (3.3); single ESUN ring channel (4.8); same 11.8 µs on both. |
| Takeaway | Under equal software assumptions the gap is about 6% for small and 12–14% for large collectives. |
| Implication | The baseline gap is set by two parameters, latency and bandwidth, examined below. |
| Limitations | One switch, 8 GPUs, ring only, no hardware validation. |
| Evidence | `nvlink_base__*`, `esun_base__*`; Figures 2 and S1; `figures/data/fig2_bandwidth.csv`, `figS1*.csv`. |

### 4.2 Bandwidth: 2, 4, 8 × 800G (E2) — RQ1

| Component | Content |
|---|---|
| Question | Does more Ethernet bandwidth close or reverse the gap? |
| Hypothesis | H1.2 (a priori): bandwidth helps only large messages. |
| Design | ESUN with 2, 4, 8 × 800G per GPU (1.6, 3.2, 6.4 Tb/s); all-reduce and all-to-all, 10 sizes. |
| Expected | Small sizes unchanged; large-size ratio near 3.6 / R. |
| Results | 4 KiB: 1.058–1.060 at all port counts. 1 GiB all-reduce: 2.207 / 1.142 / 0.595; all-to-all 2.245 / 1.125 / 0.566. 8 × 800G is faster than NVLink 4 from 16 MiB (all-reduce; still +1.9% at 4 MiB) and from 1 MiB (all-to-all). |
| Analysis | Supported explanation: bandwidth changes only serialization time. At 1 GiB the 8 × 800G all-reduce stays above the 0.5625 bandwidth ratio because the fixed 165 µs of software delay is 6% of its time. |
| Confounders | Perfect aggregation of ports into one link favors ESUN. |
| Takeaway | Large-message results follow provisioned bandwidth; a fabric with more bandwidth wins at large sizes. |
| Implication | ESUN's advantage at 8 × 800G is a bandwidth provisioning result, not a protocol advantage. |
| Limitations | No per-port load balancing, no multi-plane topology. |
| Evidence | `esun_N2__*`, `esun_N8__*`; Figure 2. |

### 4.3 Equal bandwidth, then equal bandwidth and latency (F2, F3) — RQ1, RQ2

| Component | Content |
|---|---|
| Question | How much of the gap remains when ESUN has NVLink 4's bandwidth, and then also its link latency? |
| Hypothesis | H1.3 (post hoc): equal bandwidth removes the large-message gap; equal latency removes the small-message gap. |
| Design | ESUN at 3598 Gb/s simulated (3.6 Tb/s after overhead) with 200 ns links (F2) and with 25 ns links (F3); all-reduce and all-to-all, 10 sizes. |
| Expected | Ratios near 1 at all sizes with equal bandwidth and latency. |
| Results | Equal bandwidth: 4 KiB 1.060; 1 GiB all-reduce 1.018, all-to-all 1.001. Equal bandwidth and latency: 4 KiB 1.001 / 1.000; 1 GiB all-to-all 1.0005; **ring all-reduce 1.043 at 1 GiB (1.047 at 256 MiB)**. |
| Analysis | Supported: bandwidth explains 88% (all-reduce) and 99% (all-to-all) of the 1 GiB gap; latency explains the small-message gap. The remaining ring-only difference is a simulator effect (Section 4.8). |
| Confounders | Ring channel count and the per-flow window (4.8). |
| Takeaway | Under the same transport model, equal bandwidth and latency give near-equal collective times, except for a ring residual caused by the simulator. |
| Implication | The modeled gap is a parameter gap, not a protocol gap. |
| Limitations | 4.5 × 800G is not a real port count; the equivalence holds only in this transport model. |
| Evidence | `esun_iso3600__*`, `esun_iso3600_lat25__*`; Figures 2 and S2. |

### 4.4 Link latency and software delay (E3, F1, S3) — RQ2

| Component | Content |
|---|---|
| Question | How do link latency and software delay together set small-message performance? |
| Hypotheses | H2.1 (a priori): more ESUN latency, larger gap. H2.2 (post hoc): software delay masks latency. |
| Design | ESUN 200 / 300 / 500 ns (E3); NVLink 4 25 / 100 / 200 ns (F1); software delay 0, 1, 3, 11.8 µs on both (S3, F1); small sizes (4–64 KiB) for S3/F1, 10 sizes for E3. |
| Expected | Time = steps × (software delay + per-step latency) + serialization; latency's relative weight falls as software delay rises. |
| Results | E3, 4 KiB: 1.060 / 1.094 / 1.161; 1 GiB: 1.142 / 1.144 / 1.146. S3, 4 KiB ratio at 200 / 300 / 500 ns ESUN: 7.42 / 11.01 / 18.18 (0 µs delay), 1.64 / 2.00 / 2.72 (1 µs), 1.23 / 1.36 / 1.62 (3 µs). F1: with NVLink 4 at 200 ns the 4 KiB ratio is 1.001 (11.8 µs) and 1.020 (0 µs). In Figure 5 both fabrics fall on one line of time vs link latency. |
| Analysis | Supported: in this model small-message time depends only on link latency and software delay, not on the fabric. |
| Confounders | NVSwitch traversal time not modeled; 11.8 µs is a SimAI table value, not a measurement. |
| Takeaway | The small-message gap is whatever the latency assumptions make it; with a large software delay it is small. |
| Implication | Hardware measurements of switch latency and per-step software overhead are the most important missing inputs. |
| Limitations | Ring algorithm only; no protocol-specific latency (e.g., LLR or credit return). |
| Evidence | `esun_lat300__*`, `esun_lat500__*`, `nvlink_lat100*`, `nvlink_lat200*`, `*_sl0/1/3__*`; Figures 3 and S3. |

### 4.5 Default vs equalized software delays (S1, S1b) — RQ2

| Component | Content |
|---|---|
| Question | Can the software-delay setting alone change which fabric looks faster? |
| Hypothesis | H2.3 (post hoc): unequal defaults mislead. |
| Design | SimAI's default per-protocol send-latency tables instead of 11.8 µs: for ESUN only (S1), and for both (S1 + S1b). |
| Results | ESUN defaults only, vs NVLink 4 at 11.8 µs: 0.850 at 4 KiB (ESUN 15% faster), 1.459 at 16 MiB, 1.175 at 1 GiB. Defaults on both: 1.385 at 4 KiB, 1.171 at 16 MiB, 1.175 at 1 GiB. |
| Analysis | Supported: SimAI's defaults assign different delays per fabric type and protocol; the ranking at small sizes flips with the setting. |
| Takeaway | Software-delay assumptions can reverse the ranking. Equal settings are required for a fair comparison. |
| Implication | Published simulator comparisons must report software-delay settings. |
| Limitations | Neither setting is a hardware measurement. |
| Evidence | `esun_sendlat_default__*`, `nvlink_sendlat_default__*`; Figure S4. |

### 4.6 Header overhead and packet size (E4) — RQ2

| Component | Content |
|---|---|
| Question | How much do per-packet overhead and payload size matter? |
| Hypotheses | H2.4 (a priori): small effect at 4096 B. H2.5 (post hoc): small packets are dominated by per-packet costs. |
| Design | ESUN payload 256 / 1024 / 4096 B × overhead 54 / 82 B (rate scaling); all-reduce, 10 sizes. NVLink 4 unchanged (4096 B). |
| Expected | From protocol efficiency alone: 256 B payload about 17% slower than 4096 B (O = 54). |
| Results | Relative to ESUN baseline at 1 GiB: 4096 B O82 1.006; 1024 B 1.114 (O54) / 1.117 (O82); 256 B 1.561 (O54) / 1.489 (O82). Small sizes unchanged. vs NVLink 4 at 1 GiB: +14% (4096 B) to +78% (256 B, O54). |
| Analysis | Supported: at 4096 B, overhead changes rate by < 1%. At 256 B the slowdown exceeds header efficiency: the flow trace shows each packet costs 0.16–0.34 ns beyond its ideal serialization time, and the 19.5% ACK load adds to it. Unresolved: 256 B with 82 B overhead is faster than with 54 B (7575.7 vs 7940.9 µs at 1 GiB), the opposite of the expected order. Repetition spread is also largest here (up to 16.8%). |
| Confounders | One ACK per packet (real NICs coalesce); DCQCN not tested at 256 B. |
| Takeaway | Header size is a second-order effect at 4 KiB packets; small packets are costly in this model mainly because of per-packet costs that real hardware may not have. |
| Implication | Packet-size results need a transport model with realistic ACK behavior before they can be applied to ESUN. |
| Limitations | Rate scaling is exact for goodput only; ESUN-specific per-packet behavior not modeled. |
| Evidence | `esun_P256_*`, `esun_P1024_*`, `esun_P4096_O82__*`; Figures S5, S7. |

### 4.7 In-switch reduction, NVLS (E5, E5b, E5c, E5d) — RQ3

| Component | Content |
|---|---|
| Question | How would NVSwitch in-switch reduction change the comparison? |
| Hypothesis | H3.1 (a priori): ring-vs-ring underestimates NVLink 4's ecosystem advantage. |
| Why ring first | To compare fabrics under one algorithm; NVLS is NVIDIA-specific and ESUN 1.0 has no in-switch reduction. |
| How NVLS changes traffic | Each GPU sends its buffer once to the switch, which reduces and multicasts the result: about 1 link-time per byte instead of ring's 2(n−1)/n = 1.75. |
| Design | SimAI default NVLS with 4 chunks (E5) and 16 chunks (E5b); our patch: small per-chunk delay only (E5c), delay plus pipeline gate with 64 or 256 chunks (E5d). NVLink 4 only; all-reduce ≥ 2 MiB (NVLS threshold). |
| Results | NVLS time / ring time at 1 GiB: default 1.079; 16 chunks 0.996; delay only (256 chunks) 1.012; pipelined 0.569 (64 chunks), 0.563 (256 chunks). With the pipelined NVLS, ESUN 4 × 800G ring is 2.03× and 8 × 800G 1.058× NVLink 4 at 1 GiB. |
| Analysis | Supported (source code): SimAI's NVSwitch does not reduce or multicast, and it reports a flow as sent after its first packet, so all chunks start together and the two phases never overlap (about 2.0 link-times per byte). The pipeline gate lets chunk k+1 go up while chunk k comes down (1.04 link-times per byte). The 4–16 MiB gains of the default and patched NVLS come mostly from fewer software-delay charges (1 instead of 14), not from bandwidth. |
| Confounders | The approximation has unlimited reduction rate and no protocol overhead. NVIDIA reports about 1.3× bus-bandwidth gain for real NVLS on 8 GPUs (nccl-tests issue #212); ours gives 1.73× in link-times per byte (1.80 vs 1.04) and 1.78× in time at 1 GiB (1 / 0.563). |
| Takeaway | In-switch reduction can change the comparison substantially, but our number is an upper bound. |
| Implication | Ethernet scale-up would need in-network reduction to compete with NVLS for large all-reduce. |
| Limitations | Not a validated NVSwitch model; 0.563× is not a prediction. |
| Evidence | `nvlink_nvls1__*`, `nvlink_nvls1_ck16__*`, `nvlink_nvls_stream*__*`, `nvlink_nvls_pipe*__*`; Figure 4. |

### 4.8 Simulator diagnostics: ring residual and window (D, flow trace) — RQ2

| Component | Content |
|---|---|
| Question | Why do ESUN ring collectives stay 1.5–2.2% slower than expected at equal bandwidth (4.3–4.7% with 25 ns links), while all-to-all matches? |
| Hypothesis | Post hoc: one ESUN ring flow per neighbor vs eight NVLink ring channels, combined with a per-flow limit. |
| Design | Source inspection; 11 config-only runs, each one line different from its source config (window off `HAS_WIN 0`; ACK priority on; DCQCN off; idle gaps); per-flow completion times from ns-3 `fct.txt` vs ns-3's ideal standalone time. |
| Results | (1) Source: SimCCL builds one ring channel per local GPU, so NVLink 4 has 8 channels and ESUN 1; every flow has one window equal to the largest path bandwidth-delay product (`common.h` sets `global_t = 1`). (2) Trace, 256 MiB all-reduce: NVLink 4 flows (8 per link) finish 0.3% above fair share; one ESUN flow finishes 2.9–3.1% above ideal at 200–500 ns, 6.7% at 25 ns. (3) Window off: NVLink 4 and ESUN 200 ns unchanged to 1 ns; ESUN 25 ns 1296.4 → 1256.4 µs (−3.1%; gap to NVLink 4 falls from 4.7% to 1.4%); ESUN 256 B payload unchanged (−0.1%, within spread). (4) ACK priority and DCQCN off: identical times and identical flow completions. |
| Analysis | Supported: the ring residual is a single-flow throughput loss in the RDMA model. Eight concurrent flows fill the link; one flow does not. With 25 ns links the window (53 KB) also limits the single flow. Unresolved: the per-packet mechanism of the single-flow loss. It costs 0.16–0.34 ns per packet, does not depend on link latency or window, and does not match one ACK serialization time across bandwidths. |
| Takeaway | Treat about 2% at large ring messages (about 4% with 25 ns links) as simulator uncertainty that penalizes ESUN. |
| Limitations | Time-boxed; no packet-level trace of the egress queue. |
| Evidence | `evidence/runs/diag_*`, `evidence/flow_traces/`, `evidence/window_bdp.csv`, `figures/data/figS6_diagnostics.csv`, `figS7_flow_trace.csv`; Figures S6, S7. |

### 4.9 Training step (E6, F2/F3 training, F4) — RQ4

| Component | Content |
|---|---|
| Question | How do collective differences change the time of one training step? |
| Hypothesis | H4.1 (a priori): a compute-dominated step hides most of a moderate communication penalty. |
| Workload | 7B Llama-style model generated by AICB (hidden size 4096, 36 layers as configured, 8 micro-batches), tensor parallelism 8, no data parallelism. Per layer one 32 MiB tensor-parallel all-reduce in attention and one in MLP (576 per step) plus embedding and optimizer collectives. Compute from AIOB on H100 NVL. Collectives are blocking in the forward column (no overlap with compute). |
| Terms | Compute time: GPU kernels (853.7 ms, identical in all runs). Communication time: duration of collectives. Exposed communication: communication not hidden behind compute; here nearly all communication is exposed. Step time = compute + exposed communication. |
| Results | Step time (exposed communication): NVLink 4 1037.4 ms (183.6); ESUN 1.6 Tb/s 1150.3 (296.5), +10.9%; 3.2 Tb/s 1056.0 (202.2), +1.8%; 3.6 Tb/s 200 ns 1045.0 (191.3), +0.7%; 6.4 Tb/s 1007.7 (154.0), −2.9%. |
| Analysis | Supported: communication is 17.7% of the NVLink 4 step, so a 10.1% slower 32 MiB all-reduce (330.3 vs 300.3 µs at 3.2 Tb/s) becomes a 1.8% slower step. |
| Excluded result | ESUN 3.6 Tb/s with 25 ns links: 1089.3 ms (+5.0%). Alone, its 32 MiB all-reduce takes 308.6 µs. In the step, the same all-reduce varies per layer from 263.9 to 689.3 µs (median over 591 layers 365.7 µs), while NVLink 4 and ESUN 200 ns are constant per layer (300.4 and 313.1 µs, equal to their stand-alone values). The 263.9 µs minimum is faster than NVLink 4 at equal bandwidth, which is not physical. Idle gaps of 1.48 ms between collectives do not reproduce it (308.565 µs with gaps). **Unresolved simulator artifact; exclude from conclusions.** Decisive test (not run): the same step with the window disabled (one run, about 1.5 h). |
| Kept result | The 200 ns equal-bandwidth step (+0.7%) is confirmed: its in-step all-reduce (313.1 µs) equals the stand-alone value (313.0 µs). |
| Takeaway | For this compute-heavy step, collective penalties shrink by about a factor of 5 at the step level. |
| Implication | Workloads with a larger communication share (faster compute, inference decode, MoE all-to-all, larger domains) would be more sensitive; we did not simulate them. |
| Limitations | One model, one step, H100 NVL compute (slower than SXM), no compute-communication overlap, no pipeline or data parallelism. |
| Evidence | `e6_*` runs, `diag_gap_*` runs; Figure 5. |

---

## 5. Key findings and implications

1. Large-message gaps follow provisioned bandwidth. Implication: in a like-for-like transport, ESUN's large-message
   competitiveness is a question of how many ports are provisioned per GPU.
2. Small-message gaps follow link latency and software delay, and our latency values are assumptions. Implication:
   hardware measurements of switch traversal and per-step software overhead are the most important missing data.
3. Simulator settings can reverse rankings (software delays) and create artifacts (single-flow ring loss, window,
   25 ns training anomaly). Implication: cross-fabric simulation studies must equalize and report these settings.
4. In-switch reduction is the largest potential advantage for NVLink 4 in our study, bounded between no gain (SimAI
   default) and 1.78× faster all-reduce (our optimistic approximation). Implication: Ethernet in-network reduction
   would matter more than header efficiency.
5. A compute-dominated training step absorbs most collective differences (factor of about 5 here).

---

## 6. Claims and limitations assessment

### A. Strongly supported (controlled experiments + known mechanism)

| Claim | Evidence | Qualification |
|---|---|---|
| Bandwidth provisioning explains most of the large-message gap. | E2; F2: 1 GiB ratio 1.142 → 1.018 (all-reduce), 1.125 → 1.001 (all-to-all) at equal bandwidth. | Under the same simplified transport; ports aggregated perfectly. |
| Small-message differences are highly sensitive to latency and software-delay assumptions. | E3, F1, S3: 4 KiB ratio 1.001–18.2 depending on the two settings. | Latency values are assumptions; software delay is a SimAI table value. |
| Software-delay assumptions can reverse the apparent ranking. | S1/S1b: 0.850 vs 1.385 at 4 KiB. | A methodological claim about simulation, not about hardware. |
| Native ESUN protocol advantages (or disadvantages) cannot be established with our approximation. | Section 3.6–3.7: CBFC, LLR, SUE-T not modeled; PFC/DCQCN never acted. | State as a limitation. |
| Header overhead has a small effect at 4096 B packets. | E4: 54 vs 82 B ≤ 0.6%. | Rate scaling; 4096 B payload. |

### B. Conditionally supported

| Claim | Evidence | Condition |
|---|---|---|
| Near-equal bandwidth gives comparable collective performance. | F2/F3: all-to-all within 0.1%; ring all-reduce within 1.8% (200 ns) and 4.3% (25 ns). | Same transport model; residual is a simulator effect that penalizes ESUN. |
| Compute-dominated workloads tolerate moderate communication penalties. | E6: +10% collective → +1.8% step. | One 7B step, H100 NVL compute, no overlap; faster compute raises sensitivity. |
| In-switch collective acceleration can substantially change the comparison. | E5d: ESUN 4 × 800G 2.03× slower than NVLS NVLink 4 at 1 GiB. | Upper bound; SimAI default NVLS shows no gain; real NVLS gain reported near 1.3×. |
| Small packets hurt performance substantially. | E4: +56% at 256 B. | Driven by per-packet ACKs and an unresolved per-packet cost in the RDMA model. |

### C. Not supported by this study

- ESUN is faster or slower than NVLink 4 in real hardware.
- ESUN with 8 × 800G outperforms NVLink 4 because of its protocol (it is a bandwidth result).
- CBFC or LLR would have no effect on performance.
- The 6% small-message gap is an intrinsic Ethernet latency penalty.
- The +5.0% equal-bandwidth, 25 ns training-step slowdown.
- NVLS speeds all-reduce by 1.78× (or any specific factor).
- Any result for inference, MoE, long-context, multi-node or larger scale-up domains.
- "No ESUN simulators exist."
- The ring residual is a property of Ethernet.

---

## 7. Public simulator survey

Dates checked 2026-12-05 in the repositories (GitHub API, history) and arXiv. Our runs were frozen at tag v1.0 on
2026-11-21; the study started 2026-11-19.

| Resource | Public since | Engine | CBFC / LLR | SUE-T and ESUN framing | Collectives, compute, NVLink | Validation | Available before our runs? |
|---|---|---|---|---|---|---|---|
| [SUE-Sim](https://github.com/kaima2022/SUE-Sim) | 2025-10-27 (README v1.0 2025-10-28, v3.0 2026-03-12; no tags) | ns-3.44, C++ | Yes, in code | 8 B reliability header; end-to-end ACK code commented out; no ESUN header, no PFC | Fixed-rate point-to-point flows only; no compute, no NVLink | None | Yes |
| [UE-Sim](https://github.com/kaima2022/UE-Sim) | 2025-12-07 (tags 2026-03-03) | ns-3 | No | Ultra Ethernet transport, not SUE | Toy all-reduce example | None | Yes (not ESUN) |
| [SONiC scale-up document](https://github.com/sonic-net/SONiC/blob/master/doc/scale_up/Ethernet_Scale_Up_AI_Cluster_Architecture.md) | 2026-07-18 | Architecture document | Described | Described | Not a simulator | — | Yes |
| [ESSUN](https://github.com/li-ch/essun) | 2026-10-29 (tags v0.1.0–v0.3.0) | Python, analytical | Credit law only | Does not mention ESUN or SUE | Analytical profiles incl. NVLink-class | Self-labelled unverified | Yes (analytical) |
| [esun-sue-simulator](https://github.com/ravindra123987/esun-sue-simulator) | 2026-11-14 | Python discrete-event | Yes, in code | SUE-T, ESUN 4 B header, load/store as 256 B transactions | Ring all-reduce (unpipelined), all-to-all; no compute, no NVLink | None against hardware | Created one week before freeze; found later |
| [ScaleWire](https://arxiv.org/abs/2611.26086) | 2026-11-19 (arXiv v1) | ns-3 (paper) | Yes (paper) | SUE-T with end-to-end ACK and retransmission (paper) | Dependency graphs with measured kernels; no NVLink (paper) | FPGA prototype, 4 hosts, 400G: 3.0% error | Two days before freeze; no code; found later |

Specifications: Broadcom Scale-Up Ethernet framework (September 2025), OCP ESUN 1.0 (March 2026).

- **SUE-Sim and ScaleWire**: they share a lead author and the same institutes and component names. The ScaleWire paper
  neither cites SUE-Sim nor links code. ScaleWire most likely extends a private successor of SUE-Sim; this is an
  inference, not established. Public SUE-Sim lacks ScaleWire's end-to-end retransmission, reorder buffers and
  compute-dependency workloads.
- **Validation with SUE-Sim**: not meaningful for our cross-fabric result. SUE-Sim has no NVLink model and cannot express
  a dependent ring collective. It could check one ESUN point-to-point link efficiency with CBFC (moderate effort:
  ns-3.44 build), which would test our rate-scaling assumption only.
- **esun-sue-simulator cross-check**: prepared but not run.
- **Bounded gap statement**: "Among the public tools we identified, none simultaneously provided all the
  capabilities required for our cross-fabric comparison: dependent collective steps, a training step with measured
  compute, an NVLink baseline and a packet-level Ethernet scale-up fabric in one model." We do not claim that ESUN
  simulators do not exist.

---

## 8. Inventory of technical work

### 8.1 Exact counts

| Item | Count | Notes |
|---|---|---|
| Unique simulation runs (planned and completed) | **359** (359 complete, 0 failed) | `runs/plan.csv`, `results/all_runs.csv` |
| — collective microbenchmark runs | 353 | |
| — training-step runs | 6 | NVLink 4; ESUN 1.6, 3.2, 3.6 (200 ns), 3.6 (25 ns), 6.4 Tb/s |
| Distinct collective configurations (fabric × parameter setting) | 48 | each run at one or more sizes |
| Repetitions inside collective runs | 2,697 | 10 / 5 / 3 per run by size; one simulation per run, not independent trials |
| Collectives evaluated | 4 | all-reduce 253 runs, all-to-all 60, all-gather 20, reduce-scatter 20 |
| Message sizes | 10 (4 KiB–1 GiB) + one 32 MiB diagnostic size | |
| Sensitivity parameters | 7 | ESUN port count, ESUN link latency, NVLink link latency, payload size, header overhead, software delay, NVLS configuration (+ equal-bandwidth setting) |
| Simulator mechanisms probed by diagnostics | 3 | window, ACK priority, DCQCN (+ idle gaps) |
| Simulator and profiling corrections | 4 fixes + 1 opt-in extension | Section 3.8; plus 3 config/workload workarounds |
| Development and check runs (not results) | 30 | `p2_*`, `p3_*`, `p3b_*`, `p6_*`, `smoke_*` (not released) |
| Experiment groups | 17 | E1–E6, E5b–E5d, S1, S1b, S3, F1–F4, D |

Per-group run counts (shared runs counted in every group that uses them): E1 80, E2 60, E3 30, E4 60, E5 20, E5b 10,
E5c 10, E5d 10, E6 4, S1 10, S1b 10, S3 36, F1 12, F2 21, F3 21, F4 4, D 11.

### 8.2 Activities

- Literature and specification study: Broadcom SUE, OCP ESUN 1.0, NVLink 4 / H100 datasheets, RoCEv2; overhead
  reconciliation (3.4).
- Public simulator survey with dated provenance (Section 7).
- SimAI source exploration: 11 code questions answered with file and line references,
  including header bytes, switch delay, send-latency semantics, channel counts, packet-loss recovery, serialization timing and the NVLS flow model; the window logic was checked later (Section 4.8).
- Setup: SimAI build on the cluster (GCC 14.2, CMake 4.0.3), config fixes, topology and rate generation
  (`tools/rates.py`, `tools/make_configs.py`; 12 ESUN topologies at first, more for follow-ups).
- Workload generation: 40 microbenchmark workloads (`tools/make_micro.py`), AICB training workload with two
  workarounds.
- Hardware compute profiling: AIOB on the cluster H100 NVL in an Apptainer image of the NVIDIA PyTorch container.
- Simulator fixes: send-latency units; exact serialization time. Profiling fixes: optional import; warm-up pass.
- NVLS investigation: chunk sensitivity, root cause of no overlap, opt-in approximation patch, upper-bound analysis.
- Experimental design: one parameter per experiment; shared runs reused across experiments.
- Sweeps and follow-ups: E1–E6, S1, S1b, S3, F1–F4, D.
- Failed experiment: S2 packet-loss sensitivity. SimAI has no retransmission timeout, so a dropped packet stalls a flow
  forever (development run `p3_check_er1e-04`); dropped by decision, recorded as a limitation.
- Verification: independent re-parse of every run (0 mismatches), an independent verifier pass on 224 runs with 3
  byte-identical re-runs; byte-identical reproduction of existing runs after each rebuild.
- Result processing and visualization: `tools/parse.py`, `figures/make_figures.py`, `tools/report_numbers.py`.

### 8.3 Mapping to the original plan

The mapping uses the original study plan (not included).

| Planned item | Status |
|---|---|
| E1 baseline gap (4 collectives × 10 sizes) | Done |
| E2 port count 2/4/8 | Done |
| E3 ESUN latency | Done; extended by F1 (NVLink latency) and S3 (software delay) |
| E4 header and payload | Done after the serialization fix |
| E5 NVLS | Done; SimAI model found insufficient; extended with E5b–E5d |
| E6 training step with AIOB compute | Done (H100 NVL instead of SXM) |
| S1 send-latency defaults | Done; extended by S1b |
| S2 packet loss | Not possible (no retransmission timeout); replaced by a documented limitation |
| Plots, summary, verification | Done |
| Equal-bandwidth / latency comparisons, diagnostics | Added (F2–F4, D) |
| Cross-check with esun-sue-simulator | Not run |

---

## 9. Figures and tables

All figures: `figures/*.pdf` (vector, fonts embedded), generated by `figures/make_figures.py` from
`results/all_runs.csv` (S7 also reads `evidence/flow_traces/*/fct.txt`); plotted values in `figures/data/*.csv`.
Figures 1–5 are the figures of `report/final_report.pdf`; S1–S7 show results stated in the report text. Colors:
NVLink 4 green #4a8500, ESUN purple #7c4ddb (darker = less bandwidth).

| # | File | Width | Content |
|---|---|---|---|
| 1 | `fig1_simai_workflow.pdf` | 7.0 in | SimAI workflow and the code we fixed |
| 2 | `fig2_bandwidth.pdf` | 7.0 in | Time / NVLink 4 time vs size: 2/4/8 × 800G and equal bandwidth |
| 3 | `fig3_small_message_sensitivity.pdf` | 7.0 in | 4 KiB ratio vs software delay and NVLink 4 link delay |
| 4 | `fig4_nvls.pdf` | 3.4 in | NVLS variants vs ring, 1 GiB |
| 5 | `fig5_training_step.pdf` | 3.4 in | Step = compute + exposed communication |
| S1 | `figS1_baseline_collectives.pdf` | 7.0 in | (a) time vs size, (b) % slower for 4 collectives |
| S2 | `figS2_equal_bandwidth_latency.pdf` | 7.0 in | Equal bandwidth, equal bandwidth and latency |
| S3 | `figS3_esun_link_latency.pdf` | 3.4 in | ESUN 200/300/500 ns vs size |
| S4 | `figS4_software_delay_defaults.pdf` | 3.4 in | Ranking reversal with SimAI defaults |
| S5 | `figS5_packet_header.pdf` | 3.4 in | Payload × overhead at 1 GiB |
| S6 | `figS6_diagnostics.pdf` | 3.4 in | One-setting diagnostic runs |
| S7 | `figS7_flow_trace.pdf` | 3.4 in | Flow completion above ideal (single vs eight flows) |

Equal-bandwidth training steps (F2, F3) are not in Figure 5; the 25 ns step is excluded (MODIFICATIONS I5).

Tables in this file: simulator survey (Section 7), parameter provenance (3.2), native vs modeled features (3.7),
modifications (3.8), inventory (8.1), abstractions and bias (3.5), latency terminology (3.3), packet overhead (3.4),
flow-control status (3.6).

---

## 10. Unresolved issues and future research

### 10.1 Unresolved (report as open simulator issues)

1. Single-flow throughput loss in SimAI's RDMA model: 0.16–0.34 ns per packet beyond ideal, independent of latency and
   window; mechanism unknown. Causes the 1.5–2.2% ring residual.
2. Equal-bandwidth 25 ns training step: per-layer all-reduce times vary from 263.9 to 689.3 µs; excluded.
3. 256 B payload: 82 B overhead runs faster than 54 B; large repetition spread; DCQCN untested there.
4. ECN/DCQCN activity in all-to-all and small-payload runs not tested.
5. esun-sue-simulator cross-check not run.
6. Run-to-run variation of ESUN all-to-all (at most 0.11% of the median; `docs/MODIFICATIONS.md` I7).

### 10.2 Roadmap, ranked by scientific importance

1. **Calibrate latencies on hardware**: NVSwitch traversal, ESUN switch traversal, and per-step software overhead
   (NCCL launch and synchronization). These decide every small-message conclusion.
2. **Model ESUN's own mechanisms in a collective-capable simulator**: CBFC, LLR, SUE-T acknowledgment coalescing, load/
   store transactions. SUE-Sim is ns-3 based and could be ported into SimAI's ns-3 backend, or ScaleWire extended if its
   code is released. Validate against measurements (as ScaleWire did on FPGA).
3. **Remove the channel-count artifact**: give ESUN rings 8 channels (several queue pairs per neighbor) and re-run the
   equal-bandwidth comparison; resolve the single-flow loss.
4. **In-network reduction for both fabrics**: a validated NVLS model (against nccl-tests) and Ethernet in-network
   reduction proposals.
5. **Workloads with a larger communication share**: larger scale-up domains (64–72 GPUs, ESUN's target), MoE
   all-to-all, inference decode (latency-bound), overlapped communication, H100 SXM or newer compute.
6. **Topology and reliability**: multi-switch and multi-plane fabrics, port load balancing, congestion, bit errors with
   LLR; requires a retransmission timeout in SimAI.
7. **Simulator fixes**: window that accounts for ACK and queueing delay; the 25 ns training anomaly (first test: one
   step with the window disabled, about 1.5 h).

### 10.3 Building on this work

- Topologies and configs: `topo/`, `cfg/`, generators `tools/rates.py`, `tools/make_configs.py`.
- Workloads: `workloads/micro/`, `workloads/aicb/` (with the AIOB compute profile).
- Patches: `patches/` (applied to SimAI `a57d765` by `setup/setup_simai.sh`).
- Runner: `python tools/run_sweep.py plan`, then `python tools/run_sweep.py run` (optional wrappers in `tools/slurm/`);
  parse with `python tools/parse.py`.
- Figures: `python figures/make_figures.py`.

---

## Appendix: corrections made during consolidation

- Earlier development notes stated that each queue pair has a window sized for its own path. This was wrong: SimAI
  reads `GLOBAL_T` and then forces `global_t = 1`, so every flow gets one window equal to the largest path
  bandwidth-delay product.
- An earlier explanation that the 25 ns training anomaly comes from idle gaps between collectives was tested and
  rejected (diagnostic gap runs).
- An earlier note attributed the 200 ns ring residual to the window; the diagnostics show the window has no effect at
  200 ns.
- Five values in the first version of these findings were rounded twice; corrected here by `tools/report_numbers.py`:
  all-to-all 4 KiB 1.058 (was 1.059), ESUN 8 × 800G all-reduce 1 GiB 0.595 (was 0.596), share of the all-reduce gap
  removed by equal bandwidth 88% (was 87%), S3 4 KiB ratio at 1 µs delay 1.64 and 2.00 (was 1.65 and 2.01).

# Modifications, workarounds and simulator investigations

This file lists every change we made to upstream code, every configuration or workload workaround, and the
simulator behaviors we investigated. Each explanation carries one label:

- **Supported**: confirmed by a controlled run, a trace or the source code.
- **Explanatory hypothesis**: formulated after seeing the results and not confirmed by a controlled test.
- **Unresolved**: we could not explain it within the time available.

Upstream revisions are in `setup/versions.lock`; `setup/setup_simai.sh` applies the patches. Source locations below
refer to the unpatched upstream files.

## Summary

| # | Change | Type | Patch / file | Affects released results |
|---|---|---|---|---|
| M1 | Send latency read as a float in µs; default tables no longer multiplied by 1000 | SimAI bug fix | `patches/simai/0001-send-latency-float-microseconds.patch` | All runs |
| M2 | Exact packet serialization time (sub-ns remainder carried) | ns-3 bug fix | `patches/ns-3-alibabacloud/0001-exact-serialization-time.patch` | All runs |
| M3 | Optional NVLS-only send latency and pipeline gate | SimAI extension, off by default | `patches/simai/0002-nvls-send-latency-and-pipeline.patch` | Only E5c, E5d (set by environment) |
| M4 | Optional `deep_gemm` import | AICB fix | `patches/aicb/0001-aiob-optional-import-and-warmup.patch` | Compute profile of the training step |
| M5 | Untimed warm-up pass before compute timing | AICB fix | same file | Compute profile of the training step |
| W1 | Output paths and ECN thresholds for every simulated rate | Configuration | `cfg/base.conf`, `cfg/payload_*.conf` | All runs |
| W2 | Ring forced: `SIMAI_PAT_ENABLE=0`, `AS_NVLS_ENABLE=0` (except E5) | Run setting | `runs/plan.csv` (`env` column) | All runs |
| W3 | Single ns-3 thread (`-t 1`) | Run setting | `tools/run_sweep.py` | All runs |
| W4 | AICB generator called directly with TP = 8 | Workload | `workloads/aicb/README.md` | Training step |
| W5 | Weight-gradient collectives set to `NONE` (`_nodp` workload) | Workload | `workloads/aicb/*_nodp.txt` | Training step |
| W6 | Per-packet overhead modeled by link-rate scaling | Method | `tools/rates.py`, `topo/esun_*` | ESUN runs |

Two simulator bug fixes, one opt-in extension, two profiling fixes, and configuration, run-setting and workload
workarounds. SimAI's own functionality (ASTRA-sim system layer, SimCCL collective flow models, the ns-3 RDMA
network with PFC and DCQCN, AICB/AIOB) is used unchanged apart from M1–M5.

---

## M1. Send latency: units and parsing (SimAI, `entry.h`)

- **How identified.** Reading `SendFlow` while planning the software-delay experiments (`astra-sim-alibabacloud/astra-sim/network_frontend/ns3/entry.h`). A run with
  `AS_SEND_LAT=3` was compared with the first flow start in its `fct.txt` (556,000 ns compute + 3,000 ns + ~10 ns).
- **Problem.** (a) `AS_SEND_LAT` is parsed with `std::stoi`, so 11.8 µs becomes 11 µs. (b) After the table lookup
  the value is multiplied by 1000 with the comment "ns → ps", but ns-3 runs at nanosecond resolution; the table
  values are already in ns, so with `AS_SEND_LAT` unset every flow waited 11.8 or 22.4 **ms** instead of µs.
- **Why it matters.** The study uses 11.8 µs on both fabrics (SimAI's NVLink Ring/Simple table value) and compares
  against SimAI's default tables (S1, S1b). Neither was possible without the fix.
- **Patch.** Parse as a double in µs and convert to ns; remove the extra ×1000; start the flow at the rounded ns.
- **Verification.** Supported. With an integer value the patched binary gives the same flow start times as before
  (regression check during development). Released runs with SimAI defaults (S1, S1b) show the expected µs-scale
  times (e.g. `esun_sendlat_default__allreduce_4K` = 141.8 µs).

## M2. Exact packet serialization time (ns-3-alibabacloud)

- **How identified.** In the first packet-size sweep, 256 B payloads were faster than 4096 B payloads. A hand
  calculation reproduced the simulated flow times exactly once truncation was assumed
  (`DataRate::CalculateBytesTxTime` in ns-3 `network/utils/data-rate.cc`).
- **Problem.** `DataRate::CalculateBytesTxTime` divides a `Time` with 1 ns resolution by an integer, which truncates
  each packet's serialization time to whole ns: 4148 B at 3198 Gb/s = 10.38 → 10 ns (links 2.4–4.5% too fast at
  4096 B payload); 308 B at 2916 Gb/s = 0.85 → 0 ns (infinitely fast links at 256 B).
- **Why it matters.** It biased every bandwidth result by a rate-dependent amount, differently for NVLink 4 (+2.4%)
  and ESUN (+3.7 to +4.5%), and inverted the packet-size results.
- **Patch.** Serialization (device) and pacing (queue pair) time computed in picoseconds; the sub-ns remainder is
  carried to the next packet of the same device or queue pair. Long-run rate is exact; per-packet error < 1 ns.
- **Verification.** Supported. Single-flow completion times match line rate (4096 B baseline: 1150–1154 ns vs
  1152 ns by hand, was 1130 ns); packet-size order becomes monotonic. All released runs use the fixed binary.

## M3. Optional NVLS send latency and pipeline gate (SimAI, `entry.h`; opt-in)

- **How identified.** SimAI's default NVLS all-reduce (E5) gave no large-message gain over ring (1.079× ring time at
  1 GiB). Source reading (SimCCL `MockNcclGroup.cc`, `genAllreduceNVLSFlowModels`;
  ns-3 `qbb-net-device.cc`): the modeled NVSwitch does not reduce or multicast, and a flow reports "sent"
  after its first packet, so all chunks start together and the up and down phases never overlap (about 2.0
  link-times per byte; ideal pipelined NVLS about 1.0).
- **Patch.** `AS_NVLS_SEND_LAT` (µs) sets a send latency for NVLS flows only (E5c). `AS_NVLS_PIPELINE=1` makes an
  NVLS flow report "sent" only after its last packet has left the NIC, so chunk k+1 goes up while chunk k comes down
  (E5d). Both are inactive unless the variables are set.
- **Verification.** Supported for the non-interference claim: after each rebuild, existing runs (ring on both
  fabrics, default NVLS, one E5c run) reproduced byte-identically before E5c/E5d were run. Pipelined NVLS reaches
  0.563× ring time at 1 GiB (1.04 link-times per byte).
- **Status.** An optimistic approximation, not a validated NVSwitch model: unlimited reduction rate, no protocol
  overhead. NVIDIA reports about 1.3× bus-bandwidth gain for NVLS on 8 GPUs (nccl-tests issue #212); ours gives
  1.78× in time. Use only as an upper bound.

## M4, M5. AIOB profiling fixes (AICB)

- **M4: optional `deep_gemm` import.** The first AIOB attempt failed because `AiobDeepSeek.py` imports `deep_gemm`
  (DeepSeek FP8 mixture-of-experts kernels) unconditionally, even for Megatron models. Patch: import inside
  `try/except`. Verification: the AIOB run then completed. Supported.
- **M5: warm-up pass.** Without it, a 1-iteration profile measured about 1.44 s for the embedding per micro-batch
  (CUDA warm-up), which dominated the step. Patch: one untimed pass in `utils.get_comp_out` before the measured
  iterations. Verification: per-layer times became stable (attention 506 µs, MLP 472 µs forward); step compute
  853.7 ms, about 193 TFLOP/s per GPU. Supported.

## Workarounds

- **W1. Configuration.** Upstream example configs write outputs to a fixed system path, and ns-3 asserts that every
  switch port rate has ECN thresholds (KMIN/KMAX/PMAX). `cfg/base.conf` writes outputs to the run folder;
  `cfg/payload_{256,1024,4096}.conf` carry thresholds for every simulated ESUN link rate (36 map entries;
  added rates use KMAX = 1.5 × Gb/s, KMIN = ⌊0.375 × Gb/s⌋, PMAX 0.2) and differ only in `PACKET_PAYLOAD_SIZE`. The `diag_*.conf` files differ from
  their source config in one line each. In the release, file paths inside configs use the token `@CFG_DIR@`, which
  `tools/run_sweep.py` resolves into `<run>/simai.conf`.
- **W2. Algorithm.** SimCCL would pick PAT for all-gather and reduce-scatter at 1 MiB on ESUN only (one GPU per
  "node"), and NVLS for large NVLink all-reduce when enabled (SimCCL `MockNcclGroup.cc`, `get_algo_proto_info`). `SIMAI_PAT_ENABLE=0` and
  `AS_NVLS_ENABLE=0` keep ring on both fabrics, except in E5 where NVLS is the variable.
- **W3. Single thread.** The multi-threaded ns-3 mode crashed intermittently on ESUN after writing outputs;
  every run uses `-t 1`.
- **W4. TP = 8.** AICB's `-m 7` wrapper overrides the requested TP with 4; the generator is called directly.
- **W5. Spurious data-parallel traffic.** SimAI counts NVSwitch nodes when it derives the data-parallel size, so the
  ESUN topology (8 placeholder NVSwitch nodes) got DP = 2 and a reduce-scatter that aliases the TP group (+7.35 ms
  per step on ESUN only; astra-sim `Sys.cc`, SimCCL `genringchannels`). The `_nodp` workload sets weight-gradient collectives to `NONE 0`. NVLink 4
  is unchanged by the edit.
- **W6. Overhead by rate scaling.** SimAI always sends a 52 B header (PPP 14 + IPv4 20 + UDP 8 + sequence
  header 10; ns-3 `rdma-hw.cc`, `GetNxtPacket`). ESUN overhead O is modeled by
  R_sim = N × 800 Gb/s × (P + 52) / (P + O) (`tools/rates.py`). This gives the correct long-run goodput, not the
  exact per-packet time, and does not model acknowledgment coalescing.

## Abandoned experiment

- **S2 packet-loss sensitivity.** SimAI's RDMA model has no retransmission timer: a dropped last packet or ACK stalls
  the queue pair forever and ns-3 exits 0 without finishing (ns-3 `rdma-hw.cc`: only DCQCN timers exist; a development run completed 88 of 1,120
  flows). Dropped by decision and recorded as a limitation.

---

## Investigations

### I1. Ring-channel discrepancy

- **Observation.** At equal bandwidth, ESUN ring all-reduce stays 1.8% slower than NVLink 4 at 1 GiB (200 ns links)
  and 4.3–4.7% slower with 25 ns links, while all-to-all matches within 0.1%. At the baseline, ring collectives are
  1.5% further from the bandwidth ratio than all-to-all.
- **Mechanism, supported (source + trace).** SimCCL builds one ring channel per GPU in a server, so NVLink 4 (8 GPUs
  in one server) has 8 channels and ESUN (eight one-GPU "servers") has 1. In flow traces of the 256 MiB all-reduce,
  NVLink 4 flows (8 per link) finish 0.3% above their fair share, while a single ESUN flow finishes 2.9–3.1% above
  its ideal time at 200–500 ns and 6.7% at 25 ns (`evidence/flow_traces/`, Figure S7).
- **Unresolved.** The per-packet mechanism of the single-flow loss: 0.16–0.34 ns per packet beyond ideal, not
  dependent on link latency or window, and not equal to one ACK serialization time across bandwidths.
- **Consequence.** About 2% at large ring messages (about 4% with 25 ns links) is simulator uncertainty that
  penalizes ESUN.

### I2. Window diagnostics

- **Source, supported.** SimAI reads `GLOBAL_T` but then forces `global_t = 1`, so every flow gets one window equal
  to the largest bandwidth-delay product of any path (`evidence/window_bdp.csv`: 53,100 B NVLink 4; 327,795 B ESUN
  200 ns; 53,070 B ESUN 3.6 Tb/s with 25 ns links).
- **Controlled runs, supported** (`diag_nowin_*`, `HAS_WIN 0`, one line changed): NVLink 4 and ESUN 200 ns unchanged;
  ESUN 3.6 Tb/s with 25 ns links 3.1% faster (gap to NVLink 4 4.7% → 1.4%); ESUN 256 B payload unchanged (−0.1%).
- **Conclusion.** The window limits the single ESUN flow only when links are short (25 ns). It does not explain the
  200 ns residual (I1). An earlier note attributed the 200 ns residual to per-path windows; that was wrong and is
  corrected here.

### I3. Software-delay ranking reversal

- **Observation, supported.** With SimAI's default send-latency tables for ESUN only, ESUN is 15% faster than NVLink 4
  at 4 KiB (ratio 0.850); with defaults on both fabrics it is 38.5% slower (1.385) (S1, S1b; Figure S4).
- **Mechanism, supported (source).** SimAI selects the NVLink table for GPUs in the same server and the network
  table otherwise, with different values per protocol (`entry.h`, `send_lat_table_*`). Our ESUN topology has one GPU per server, so it
  uses the network table; the protocol depends on message size.
- **Consequence.** Cross-fabric comparisons need equal and reported software-delay settings. The study uses 11.8 µs
  on both; it is a SimAI table value, not a hardware measurement.

### I4. Acknowledgment overhead and small packets

- **Calculation, supported.** Each data packet triggers one 60 B ACK that shares the receiving GPU's uplink:
  60 / (4096 + 52) = 1.4% of link capacity at 4096 B payload, 60 / (256 + 52) = 19.5% at 256 B.
- **Observation.** 256 B payload is 56% slower than 4096 B at 1 GiB (O = 54 B), while header efficiency alone
  predicts about 17%.
- **Explanatory hypothesis.** The ACK load plus a per-packet cost in the RDMA model (0.16–0.34 ns per packet beyond
  ideal serialization in the flow trace) explain most of the excess. No run with coalesced ACKs was made to test it.
  ACK priority (`diag_ackprio_*`) had no effect in the two configurations tested (both 4096 B payload).
- **Unresolved.** 256 B with 82 B overhead is faster than with 54 B (7575.7 vs 7940.9 µs at 1 GiB), the opposite of
  the expected order; repetition spread is largest in these runs (up to 16.8%). DCQCN was not tested at 256 B.

### I5. Training step with 25 ns ESUN links (excluded result)

- **Observation.** ESUN 3.6 Tb/s with 25 ns links gives a +5.0% step (1089.3 ms). Its 32 MiB all-reduce takes
  308.6 µs alone but 263.9–689.3 µs per layer inside the step (median 365.7 µs over 591 layers). The minimum is below
  NVLink 4 at equal bandwidth, which is not physical. NVLink 4 and ESUN 200 ns are constant per layer and equal to
  their stand-alone values.
- **Tested and rejected:** idle gaps of 1.48 ms between collectives (`diag_gap_*`) leave the stand-alone time
  unchanged (308.565 µs).
- **Unresolved; excluded from all conclusions.** Next test (not run): the same step with the window disabled (one
  run, about 1.5 hours).

### I6. Flow control activity

- **Supported.** PFC paused no port in any released run (`evidence/pfc_pause_log_sizes.csv`: all 359 run folders
  have an empty `pfc.txt`; the 30 development runs were also empty). Disabling ECN/DCQCN (`diag_noqcn_*`) left times and every flow completion identical in the one
  configuration tested. Not tested: ECN/DCQCN in all-to-all or 256 B payload runs.

### I7. Run-to-run variation of ESUN all-to-all

- **Observation, supported.** Re-simulating 239 runs with a fresh build (README, "Verification"): all 179 ring runs (both fabrics) and all 10
  NVLink 4 all-to-all runs are byte-identical to the released outputs; 49 of 50 ESUN all-to-all runs differ. Their
  medians move by at most 0.11% and always stay inside the released min–max range. The original development binary
  shows the same variation (three reruns of `esun_base__alltoall_1M` gave three different outputs), so it is not a
  build difference.
- **Explanatory hypothesis.** In ESUN all-to-all, seven flows converge on each switch egress port; the order in which
  simultaneous packets are served likely depends on state that differs between processes (for example container
  ordering by memory address). NVLink 4 all-to-all goes through the NVSwitch node, which has no shared egress queue in
  this model, and ring traffic has one flow per port. Not tested further.
- **Consequence.** Third decimals of ESUN all-to-all ratios are uncertain by about ±0.001. No conclusion changes:
  with the fresh values substituted, 140 of 141 checked numbers are unchanged at their stated precision and the 4 KiB
  all-to-all ratio moves from 1.05846 to 1.05854 (1.058 → 1.059).

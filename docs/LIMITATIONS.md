# Limitations

This study is a controlled comparison of bandwidth, latency, packet and algorithm parameters under one simplified
transport model. It is not a faithful simulation of the ESUN protocol, and it was not validated against hardware.

## 1. What "ESUN" means here (modeled vs native)

| Feature | NVLink 4 (hardware) | In our model | ESUN (specification) | In our model |
|---|---|---|---|---|
| Link rate | 3.6 Tb/s per GPU | Yes | 800G Ethernet ports | Yes, ports aggregated into one link |
| Framing, headers | NVLink flits | **No**: SimAI's 52 B RDMA header | 42–70 B per packet | By link-rate scaling only (54 or 82 B) |
| Link-level retry | Yes | **No** | LLR | **No** |
| Flow control | Credit-based | **No** (PFC present, never triggered) | CBFC or PFC | **No CBFC**; PFC and DCQCN present, never acted |
| Transport | Memory semantics | RDMA flows | SUE-T, load/store | **RDMA flows** (RoCEv2-like) |
| In-switch reduction | NVLS | Optimistic approximation (upper bound) | Not in ESUN 1.0 | No |
| Switch latency | Not public | 0 (not modeled) | Targets 250 ns–1 µs | Folded into 200 ns links |
| Switch chips | 4 NVSwitch chips | One switch node | One or more | One switch node |

Both fabrics use the same RDMA transport, the same ring algorithm and the same software delay per ring step. "ESUN"
in this repository therefore means *an Ethernet scale-up fabric with ESUN's port speeds, link latency and per-packet
overhead, carried by a common RDMA transport*. No result shows an advantage or disadvantage of native ESUN
mechanisms (CBFC, LLR, SUE-T, load/store), because none of them is implemented.

## 2. Abstractions and the direction of their bias

| Abstraction | Effect (direction where known) |
|---|---|
| Four NVSwitch chips → one switch, 18 NVLink links → one 3.6 Tb/s link | Ideal aggregation; slightly favors NVLink 4; size unknown. |
| 2/4/8 × 800G ports → one link of the summed rate | Perfect load balancing; favors ESUN. |
| No NVLink framing | NVLink uses the 52 B RDMA header per 4096 B; direction unknown. |
| ESUN overhead by rate scaling | Correct long-run goodput, not per-packet timing; no ACK coalescing. |
| One 60 B ACK per data packet on both fabrics | Symmetric at 4096 B (1.4% each); penalizes ESUN in the small-packet runs, where only ESUN's payload changes. |
| Ring channels: ESUN 1, NVLink 4 8 (artifact of one GPU per ESUN "server") | Penalizes ESUN by about 1.8% at large ring messages, about 4% with 25 ns links (MODIFICATIONS I1). |
| Latency definitions: NVLink 25 ns excludes the switch; ESUN 200 ns includes it | Favors NVLink 4 at small messages; the 6% small-message gap is an upper estimate. |
| Same 11.8 µs software delay per step on both | Dilutes latency differences; absolute small-message times depend on this SimAI table value. |
| H100 NVL compute instead of H100 SXM | Communication is a smaller share of the step; training-step differences are understated. |
| Error-free links, no retransmission timer | Best case for both; hides the value of link-level retry. |
| NVLS approximation (unlimited reduction rate, no protocol overhead) | Optimistic for NVLink 4 (upper bound). |
| No hardware validation | Only controlled differences are interpreted, not absolute times. |

## 3. Results that must not be over-read

- **Latencies are assumptions, not calibrated values.** Small-message conclusions depend on them (4 KiB ratio from
  1.001 to 18.2 across the latency and software-delay settings).
- **The pipelined NVLS result (0.563× ring time) is an upper bound**, not a prediction. SimAI's default NVLS shows
  no large-message gain; NVIDIA reports about 1.3× bus-bandwidth gain for real NVLS on 8 GPUs.
- **The equal-bandwidth training step with 25 ns ESUN links (+5.0%) is excluded** as an unresolved simulator
  artifact (MODIFICATIONS I5). It is absent from Figure 8.
- **ESUN 8 × 800G being faster than NVLink 4 is a bandwidth-provisioning result**, not a protocol advantage.
- **Repetitions inside a run are not independent trials.** The ten (or five or three) repetitions of a collective
  in one run share one simulation; their spread reflects simulated state (queues, timers), not measurement noise.
  Rerunning gives identical output except for ESUN all-to-all (MODIFICATIONS I7).
- **Scope.** One 8-GPU domain, one switch, ring algorithm (NVLS only in E5), one 7B training step with tensor
  parallelism 8 and no compute-communication overlap. No inference, mixture-of-experts, multi-node or larger
  scale-up domains.

## 4. Unresolved simulator behavior

1. Single-flow throughput loss in SimAI's RDMA model: 0.16–0.34 ns per packet beyond ideal; mechanism unknown;
   causes the 1.5–2.2% ring residual (MODIFICATIONS I1).
2. Equal-bandwidth 25 ns training step: per-layer all-reduce times from 263.9 to 689.3 µs; excluded (I5).
3. 256 B payload: 82 B overhead runs faster than 54 B; large repetition spread; DCQCN untested there (I4).
4. ECN/DCQCN activity in all-to-all and small-payload runs not tested (I6).
5. Run-to-run variation of ESUN all-to-all runs (at most 0.11% of the median; MODIFICATIONS I7).

## 5. Not part of this work

- A closed-form analytical model was explored during development. It is not part of the report, the released
  workflow or any conclusion, and is not included.
- A cross-check against the public esun-sue-simulator was prepared but not run.

## 6. Future work, ranked

1. Calibrate latencies on hardware: NVSwitch traversal, Ethernet scale-up switch traversal, per-step software
   overhead (NCCL launch and synchronization).
2. Model ESUN's own mechanisms (CBFC, LLR, SUE-T acknowledgment coalescing, load/store) in a collective-capable
   simulator and validate against measurements.
3. Remove the channel-count artifact (several queue pairs per ESUN ring neighbor) and resolve the single-flow loss.
4. Validated in-network reduction for both fabrics.
5. Workloads with a larger communication share: 64–72 GPU domains, mixture-of-experts all-to-all, inference decode,
   overlapped communication, newer compute.
6. Multi-switch and multi-plane topologies, port load balancing, congestion, bit errors with retry (needs a
   retransmission timer in SimAI).

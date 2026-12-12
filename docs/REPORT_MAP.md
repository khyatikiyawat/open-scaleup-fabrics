# Report-to-experiment map

The final report is not yet in this repository (`report/README.md`). This map follows the structure of the results
it is built from: figures, tables and the numbered result sections. Every number can be recomputed with
`python tools/report_numbers.py`, which checks 141 stated values against the data and writes
`results/report_numbers.md` (claim ids in the last column below).

Common facts for every row:

- **Data.** `results/all_runs.csv`: one row per run; `time_us` = median of the repetitions of the collective inside
  the run (column "fwd total comm" of `ncclFlowModel_EndToEnd.csv`). Raw outputs: `evidence/runs/<run_id>/`.
- **Rerun one run.** `python tools/run_sweep.py run --only '^<run_id>$'` (needs `setup/setup_simai.sh`), then
  `python tools/parse.py` and `python scripts/compare_runs.py --runs-dir runs`.
- **Regenerate figures.** `scripts/reproduce_figures.sh` (or `python figures/make_figures.py`); outputs
  `figures/<name>.pdf`, a PNG preview, and the plotted values in `figures/data/<name>.csv`.
- **Common assumptions (A0).** 8 GPUs, one switch; ring algorithm (`SIMAI_PAT_ENABLE=0`, `AS_NVLS_ENABLE=0`);
  software delay 11.8 µs per ring step on both fabrics (`AS_SEND_LAT=11.8`); 4096 B payload; ESUN overhead 54 B by
  rate scaling; NVLink 4 3600 Gb/s and 25 ns per link; ESUN 4 × 800G = 3198 Gb/s simulated and 200 ns per link;
  single ns-3 thread; patched SimAI (M1, M2). See `docs/LIMITATIONS.md`.
- **Ratio** = ESUN time / NVLink 4 time unless stated.

## Figures

| Figure | Content | Groups | Run families (`<family>__<collective>_<size>`) | Plotted data | Assumptions beyond A0 | Claim ids |
|---|---|---|---|---|---|---|
| 1a `fig1a_simai_pipeline` | SimAI pipeline and our changes | — | none (diagram) | — | — | — |
| 1b `fig1b_fabrics` | Modeled fabrics, modeled vs not modeled | — | none (diagram) | — | — | — |
| 2 `fig2_baseline_collectives` | Time vs size and % slower, 4 collectives | E1 | `nvlink_base`, `esun_base` × 4 collectives × 10 sizes (80 runs) | `fig2a_baseline_times.csv`, `fig2b_baseline_pct.csv` | — | E1-* |
| 3 `fig3_bandwidth` | 2 / 4 / 8 × 800G | E2 | `esun_N2`, `esun_base`, `esun_N8`, `nvlink_base`; all-reduce, all-to-all | `fig3_bandwidth.csv` | Ports aggregated into one link | E2-* |
| 4 `fig4_equal_bandwidth_latency` | Equal bandwidth; equal bandwidth and latency | F2, F3 | `esun_base`, `esun_iso3600`, `esun_iso3600_lat25`, `nvlink_base` | `fig4_equal_bandwidth.csv` | 4.5 × 800G is not a real port count | F23-*, F2-* |
| 5 `fig5_latency_software_delay` | 4 KiB time vs link latency, 0 and 11.8 µs delay | E3, F1, S3 | `nvlink_{base,lat100,lat200}`, `esun_{base,lat300,lat500}` and their `_sl0/_sl1/_sl3` variants | `fig5_latency_software_delay.csv` | Software delay varied (0, 1, 3 µs) | E3-*, S3-*, F1-* |
| 6 `fig6_packet_header` | Payload × overhead at 1 GiB | E4 | `esun_P{256,1024,4096}_O{54,82}`, `esun_base`, `nvlink_base`; all-reduce 1 GiB | `fig6_packet_header.csv` | Rate scaling; one ACK per packet | E4-* |
| 7 `fig7_nvls` | NVLS variants vs ring, 1 GiB | E5, E5b, E5d | `nvlink_base`, `nvlink_nvls1`, `nvlink_nvls1_ck16`, `nvlink_nvls_pipe256`, `esun_base`, `esun_N8` | `fig7_nvls.csv` | NVLS on (E5); M3 extension (E5d, upper bound) | E5-* |
| 8 `fig8_training_step` | Step = compute + exposed communication | E6, F2 | `e6_nvlink`, `e6_esun_N2`, `e6_esun_N4`, `e6_esun_iso3600`, `e6_esun_N8` | `fig8_training_step.csv` | AICB workload, H100 NVL compute (W4, W5); 25 ns step excluded | E6-* |
| S1 `figS1_software_delay_defaults` | Ranking reversal with SimAI defaults | S1, S1b | `esun_sendlat_default`, `nvlink_sendlat_default`, `esun_base`, `nvlink_base` | `figS1_software_delay_defaults.csv` | `AS_SEND_LAT` unset (SimAI tables) | S1-* |
| S2 `figS2_esun_latency` | ESUN 200 / 300 / 500 ns vs size | E3 | `esun_base`, `esun_lat300`, `esun_lat500`, `nvlink_base` | `figS2_esun_latency.csv` | — | E3-* |
| S3 `figS3_diagnostics` | One-setting diagnostic runs | D | `diag_nowin_*`, `diag_ackprio_*`, `diag_noqcn_*` and their sources, all-reduce 256 MiB | `figS3_diagnostics.csv` | One config line changed per run | D-* |
| S4 `figS4_flow_trace` | Flow completion above ideal | D (trace) | 17 families at all-reduce 256 MiB; `evidence/flow_traces/<run_id>/fct.txt` | `figS4_flow_trace.csv` | NVLink 4 ideal divided by 8 flows per link | T-* |

## Result sections

| Section (findings) | Question | Groups | Runs | Key numbers (claim ids) | Extra assumptions |
|---|---|---|---|---|---|
| 4.1 Baseline | Gap across collectives and sizes | E1 | 80 | 1.060 / 1.142 all-reduce; all-to-all 1.125; 166.8 vs 176.8 µs (E1-*) | — |
| 4.2 Bandwidth | 2 / 4 / 8 ports | E2 | 40 + E1 | 2.207 / 1.142 / 0.595 (E2-*) | Perfect port aggregation |
| 4.3 Equal bandwidth / latency | What remains at equal bandwidth and latency | F2, F3 | 42 | 1.018, 1.001, 1.043 (F23-*); 88% / 99% of gap removed (F2-*) | — |
| 4.4 Latency and software delay | Small-message sensitivity | E3, F1, S3 | 20 + 12 + 36 | 7.42 / 1.64 / 1.23 (S3-*); 1.001 (F1-*) | Delay 0, 1, 3 µs |
| 4.5 Default delays | Ranking reversal | S1, S1b | 20 | 0.850 vs 1.385 (S1-*) | SimAI tables |
| 4.6 Packet size and header | Overhead and payload | E4 | 50 | 1.561, 1.006 (E4-*) | Rate scaling |
| 4.7 NVLS | In-switch reduction | E5, E5b–E5d | 40 | 1.079, 0.563, 2.03× (E5-*) | M3; upper bound |
| 4.8 Diagnostics | Ring residual and window | D | 11 + traces | −3.1%, 4.7% → 1.4% (D-*); flow traces (T-*) | One setting per run |
| 4.9 Training step | Collective → step time | E6, F2, F3, F4 | 6 + 4 | 1037.4 ms; +1.8%; 853.7 ms compute (E6-*, F4-*) | AICB/AIOB; 25 ns step excluded |

## Inventory

| Item | Count | Check |
|---|---|---|
| Unique runs (planned = completed) | 359 | INV-runs |
| Collective runs | 353 (all-reduce 253, all-to-all 60, all-gather 20, reduce-scatter 20) | INV-coll, INV-<collective> |
| Training-step runs | 6 | INV-train |
| Collective configurations (families) | 48 | INV-configs |
| Repetitions inside collective runs | 2,697 (10 / 5 / 3 per run by size) | INV-reps |
| Experiment groups | 17 (E1–E6, E5b–E5d, S1, S1b, S3, F1–F4, D) | `runs/plan.csv` |
| Development and check runs (not results) | 30 (`p2_*`, `p3_*`, `p3b_*`, `p6_*`, `smoke_*`); not released | — |
| Single-thread CPU time of the 359 runs | 44.8 h | `evidence/runs/*/wall_s` |

**Repetitions are not independent trials.** The repetitions of a collective inside one run share one simulation.
Their spread is ≤ 0.5 µs in 322 of 353 collective runs (INV-spread); the largest relative spread is 16.8% in
`esun_P256_O54__allreduce_64M` (INV-maxspread). Runs are shared between groups (for example, `nvlink_base` runs
serve E1, E5 and F4); per-group counts therefore add up to more than 359.

## Run families

Every run's topology, config, workload and environment is in `runs/plan.csv`; a family is the part of the run id
before `__`. Common settings: `AS_NVLS_ENABLE=0 AS_SEND_LAT=11.8 SIMAI_PAT_ENABLE=0`, `-t 1`.

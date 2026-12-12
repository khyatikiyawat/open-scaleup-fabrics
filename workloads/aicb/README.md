# AICB training-step workloads

All files were produced by AICB (SimAI submodule `aicb` at 23eec3c) for a Llama-style 7B model: AICB's `gpt_7B`
preset (36 layers, hidden size 4096, 32 attention heads, FFN 10880 with SwiGLU, vocabulary 50257, sequence length
4096), tensor parallelism (TP) 8, no pipeline parallelism, micro-batch 1, global batch 8 (8 micro-batches per step).

| File | Used by | Compute times |
|---|---|---|
| `llama7b_tp8_aiob_h100nvl_nodp.txt` | **all six training-step runs** (`e6_*`) | measured with AIOB on one H100 NVL |
| `llama7b_tp8_aiob_h100nvl.txt` | intermediate (generator output before the workaround below) | measured |
| `aiob_profile_h100nvl.txt` | per-operator kernel times behind the file above (µs; 10 iterations; avg / min / max) | measured |

## Generation

Generator call (run in the `aicb` directory of the SimAI checkout):

```bash
python -m workload_generator.SimAI_training_workload_generator \
  --gpu_type=H100 --frame=Megatron --world_size=8 --tensor_model_parallel_size=8 \
  --pipeline_model_parallel=1 --global_batch=8 --micro_batch=1 --num_layers=36 --seq_length=4096 \
  --hidden_size=4096 --epoch_num=10 --num_attention_heads=32 --model_name=gpt_7B \
  --max_position_embeddings=4096 --vocab_size=50257 --use-distributed-optimizer \
  --use_flash_attn --swiglu --aiob_enable
```

- Without `--aiob_enable` AICB writes 1 ns placeholder compute times (no GPU needed); we used that only for
  development checks.
- **Workaround 1 (TP = 8).** AICB's wrapper `scripts/megatron_workload_with_aiob.sh -m 7` hard-codes
  `tensor_model_parallel_size=4` after parsing its arguments, which overrides a requested TP of 8. We therefore call
  the generator directly, as above. Check: the per-layer TP all-reduce is 33,554,432 B = micro-batch 1 × sequence
  4096 × hidden 4096 × 2 B.
- **AIOB compute profile.** Measured on one NVIDIA H100 NVL (PCIe card, 95.8 GB, 1785 MHz maximum SM clock) inside the
  NGC PyTorch container 25.05 (`nvcr.io/nvidia/pytorch:25.05-py3`, run with Apptainer; PyTorch 2.8.0a0, CUDA 12.9,
  Apex, Megatron fused softmax and FlashAttention present). Wrapper: `tools/slurm/aiob_profile_h100nvl.sbatch`.
  It needs `patches/aicb/0001-aiob-optional-import-and-warmup.patch` (applied by `setup/setup_simai.sh`):
  1. `AiobDeepSeek.py`: a missing `deep_gemm` package (DeepSeek FP8 mixture-of-experts kernels) no longer aborts
     Megatron models; the first attempt failed on this import.
  2. `utils.get_comp_out`: one untimed warm-up pass before the measured iterations. Without it the first iteration
     measured about 1.44 s of CUDA warm-up for the embedding per micro-batch, which dominated the average.
- Result: attention 506 µs and MLP 472 µs forward per layer and micro-batch (AICB sets input-gradient and
  weight-gradient compute equal to forward); 853.7 ms compute per step, about 193 TFLOP/s per GPU by the
  6 × parameters × tokens estimate.
- The AIOB output layout differs from the no-AIOB file: 596 layers, with weight-gradient collectives `grad_gather`
  (all-gather, 1.6 GB) and `grad_param_comm` (reduce-scatter, 3.3 GB).

## Workaround 2 (`_nodp` file): remove spurious data-parallel collectives

With data parallelism 1, SimAI computes its runtime data-parallel size as `total_nodes / TP`, and `total_nodes`
counts NVSwitch nodes: the NVLink topology has 9 (DP = 1), the ESUN topology with its 8 placeholder NVSwitch nodes
has 16 (DP = 2). On ESUN only, this created a "data-parallel" collective that aliases the 8-GPU TP group and added
about 7.35 ms per step (astra-sim `Sys.cc`; SimCCL `genringchannels`). The `_nodp` file replaces
the weight-gradient collectives (the all-gather and reduce-scatter above) with `NONE 0`. Development checks (not released) showed NVLink 4 unchanged by the edit and
the ESUN spurious traffic removed (7353 µs → 0) with the TP collectives unchanged.

## Limitation

H100 NVL compute, not H100 SXM. SXM compute is faster, so communication would be a larger share of the step and
the training-step differences in the study are understated.

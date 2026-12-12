#!/bin/bash
# Optional: regenerate the E6 compute profile with AICB's AIOB on one NVIDIA H100 NVL GPU.
# The released workloads/aicb/*h100nvl* files are the output of this step; rerunning it is not needed to
# reproduce the simulations, and measured kernel times will differ slightly between GPUs and software stacks.
# Used: NGC PyTorch container 25.05 (nvcr.io/nvidia/pytorch:25.05-py3) run with Apptainer; patches/aicb applied.
# Submit from the repository root:
#   sbatch -p <gpu-partition> --gres=gpu:<h100-nvl-type>:1 \
#          --export=ALL,SIF=/path/to/pytorch_25.05-py3.sif tools/slurm/aiob_profile_h100nvl.sbatch
# Optional MODULES (e.g. "apptainer") is loaded first. Output: $SIMAI_DIR/aicb/results/workload/ and aiob_outputs/.
#SBATCH -c 8
#SBATCH --mem=64G
#SBATCH -t 2:00:00
#SBATCH -J aiob_e6
#SBATCH -o aiob_e6_%j.log
set -euo pipefail
if [ -n "${MODULES:-}" ]; then
  [ -f /etc/profile.d/modules.sh ] && source /etc/profile.d/modules.sh
  # shellcheck disable=SC2086
  module load $MODULES
fi
: "${SIF:?set SIF to the PyTorch container image}"
ROOT="${SLURM_SUBMIT_DIR:-$(pwd)}"
SIMAI_DIR="${SIMAI_DIR:-$ROOT/third_party/SimAI}"
nvidia-smi --query-gpu=name,memory.total,clocks.max.sm,driver_version --format=csv
cd "$SIMAI_DIR/aicb"
apptainer exec --nv -B "$SIMAI_DIR" "$SIF" python -m workload_generator.SimAI_training_workload_generator \
  --gpu_type=H100 --frame=Megatron --world_size=8 --tensor_model_parallel_size=8 --pipeline_model_parallel=1 \
  --global_batch=8 --micro_batch=1 --num_layers=36 --seq_length=4096 --hidden_size=4096 --epoch_num=10 \
  --num_attention_heads=32 --model_name=gpt_7B --max_position_embeddings=4096 --vocab_size=50257 \
  --use-distributed-optimizer --use_flash_attn --swiglu --aiob_enable
echo "exit=$?"

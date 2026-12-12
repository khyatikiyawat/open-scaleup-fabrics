#!/bin/bash
# Optional Slurm wrapper for tools/run_sweep.py. All arguments are passed to "run_sweep.py run".
# Submit from the repository root, choosing your site's CPU partition, e.g.
#   sbatch -p <cpu-partition> -c 8 -t 4:00:00 tools/slurm/run_sweep.sbatch --exp E1
#   sbatch -p <cpu-partition> -c 16 -t 8:00:00 tools/slurm/run_sweep.sbatch --exp E4 --shard 0/2
# Runs are single-threaded; --jobs defaults to the CPUs Slurm allocates. See README.md (Level C) for the cost of
# each group (the slowest single runs take about 4 hours).
# Env: SIMAI_DIR (default third_party/SimAI), RUNS_DIR (default runs/), PYTHON (default python3),
#      MODULES (modules to load first; the simulator needs the libstdc++ of the compiler that built it, e.g. gcc/14.2.0).
#SBATCH -c 8
#SBATCH --mem=32G
#SBATCH -t 4:00:00
#SBATCH -J simai_sweep
#SBATCH -o simai_sweep_%x_%j.log
set -euo pipefail
if [ -n "${MODULES:-}" ]; then
  [ -f /etc/profile.d/modules.sh ] && source /etc/profile.d/modules.sh
  # shellcheck disable=SC2086
  module load $MODULES
fi
cd "${SLURM_SUBMIT_DIR:-.}"
echo "host $(hostname) start $(date -Is)"
"${PYTHON:-python3}" tools/run_sweep.py run --jobs "${SLURM_CPUS_PER_TASK:-1}" "$@"
echo "end $(date -Is)"

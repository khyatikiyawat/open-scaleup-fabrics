#!/bin/bash
# Optional Slurm wrapper for setup/setup_simai.sh (fetch pinned SimAI, apply patches, build ns-3 simulator).
# Submit from the repository root, choosing your site's CPU partition:
#   sbatch -p <cpu-partition> tools/slurm/build_simai.sbatch
# Compiler setup: set MODULES to the modules your site needs, e.g.
#   sbatch -p <cpu-partition> --export=ALL,MODULES="gcc/14.2.0 cmake/4.0.3" tools/slurm/build_simai.sbatch
#SBATCH -c 16
#SBATCH --mem=32G
#SBATCH -t 1:00:00
#SBATCH -J simai_build
#SBATCH -o simai_build_%j.log
set -euo pipefail
if [ -n "${MODULES:-}" ]; then
  [ -f /etc/profile.d/modules.sh ] && source /etc/profile.d/modules.sh
  # shellcheck disable=SC2086
  module load $MODULES
fi
cd "${SLURM_SUBMIT_DIR:-.}"
echo "start $(date -Is) on $(hostname)"
setup/setup_simai.sh "$@"
echo "end $(date -Is)"

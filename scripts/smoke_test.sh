#!/usr/bin/env bash
# Level B: minimal end-to-end check of the simulator build against the released results.
# Runs 6 small simulations (NVLink 4 and ESUN 4x800G: all-reduce 1 MiB and 16 MiB, all-to-all 1 MiB), parses
# them, and compares with results/all_runs.csv and evidence/runs. Needs a built simulator (setup/setup_simai.sh).
# About 50 s with 6 cores, about 100 s on one core; under 1 GB memory.
# Env: SIMAI_DIR (default third_party/SimAI), SMOKE_DIR (default: a new temporary folder), JOBS (default 6),
#      MODULES (environment modules to load first, e.g. "gcc/14.2.0": the simulator needs the libstdc++ of the
#      compiler that built it at run time).
set -euo pipefail
if [ -n "${MODULES:-}" ]; then
  [ -f /etc/profile.d/modules.sh ] && source /etc/profile.d/modules.sh
  # shellcheck disable=SC2086
  module load $MODULES
fi
cd "$(dirname "${BASH_SOURCE[0]}")/.."
PY="${PYTHON:-python3}"
export SIMAI_DIR="${SIMAI_DIR:-$(pwd)/third_party/SimAI}"
[ -x "$SIMAI_DIR/bin/SimAI_simulator" ] || { echo "no simulator at $SIMAI_DIR/bin/SimAI_simulator; run setup/setup_simai.sh"; exit 1; }
export RUNS_DIR="${SMOKE_DIR:-$(mktemp -d "${TMPDIR:-/tmp}/osf_smoke.XXXXXX")}"
ONLY='^(nvlink_base|esun_base)__(allreduce_(1M|16M)|alltoall_1M)$'
echo "simulator: $SIMAI_DIR/bin/SimAI_simulator"
echo "run folders: $RUNS_DIR"
"$PY" tools/run_sweep.py run --jobs "${JOBS:-6}" --only "$ONLY"
if grep -qs GLIBCXX "$RUNS_DIR"/*/stdout.log; then
  echo "The simulator could not load the C++ runtime it was built with (GLIBCXX ... not found)."
  echo "Load the same compiler before running, e.g. MODULES=gcc/14.2.0 scripts/smoke_test.sh, or add its lib64 to LD_LIBRARY_PATH."
  exit 1
fi
"$PY" scripts/compare_runs.py --runs-dir "$RUNS_DIR"

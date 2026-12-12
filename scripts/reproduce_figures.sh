#!/usr/bin/env bash
# Level A: regenerate every figure, figure data table and checked report number from the released CSV files.
# Needs Python 3 and matplotlib (setup/requirements.txt); no simulator, GPU or cluster. About 15 seconds.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
PY="${PYTHON:-python3}"
echo "== 1/3 re-parse the shipped raw outputs (evidence/runs) and compare with results/all_runs.csv"
tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
"$PY" tools/parse.py --runs-dir evidence/runs --out "$tmp"
if cmp -s "$tmp" results/all_runs.csv; then echo "   identical"; else echo "   DIFFERS from results/all_runs.csv"; exit 1; fi
echo "== 2/3 figures -> figures/*.pdf, figures/png/*.png, figures/data/*.csv"
"$PY" figures/make_figures.py | grep -c '\.pdf$' | sed 's/^/   PDF files written: /'
echo "== 3/3 report numbers -> results/report_numbers.{csv,md}"
"$PY" tools/report_numbers.py --quiet

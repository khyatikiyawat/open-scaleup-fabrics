#!/usr/bin/env bash
# Fetch SimAI at the pinned revisions, apply this repository's patches, and build the ns-3 simulator.
#
# Usage:  setup/setup_simai.sh [--no-build] [--force-build]
# Env:    SIMAI_DIR  checkout location (default: third_party/SimAI inside this repository)
#         JOBS       not used by SimAI's build script; it picks its own parallelism
#
# Safe to run again: an existing checkout is reused, revisions are verified, patches already applied are
# detected and skipped, and the build is skipped when bin/SimAI_simulator exists and is newer than every
# patched file (use --force-build to rebuild). The script refuses to continue if a checkout is at another
# revision or has local edits in the patched files that are not exactly these patches.
#
# Requirements: git, bash, a C++17 compiler (tested: GCC 14.2.0), CMake >= 3.10 (tested: 4.0.3), Python 3,
# make. The build took 4.5 minutes on 16 cores (GCC 14.2.0) and the checkout needs about 2 GB of disk.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
SIMAI_DIR="${SIMAI_DIR:-$ROOT/third_party/SimAI}"
LOCK="$HERE/versions.lock"
PATCHES="$ROOT/patches"
BUILD=1; FORCE=0
for a in "$@"; do
  case "$a" in
    --no-build) BUILD=0 ;;
    --force-build) FORCE=1 ;;
    -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done

say() { printf '[setup] %s\n' "$*"; }
die() { printf '[setup] ERROR: %s\n' "$*" >&2; exit 1; }
lock_sha() { awk -v p="$1" '!/^#/ && $1==p {print $2}' "$LOCK"; }
lock_url() { awk -v p="$1" '!/^#/ && $1==p {print $3}' "$LOCK"; }

# ---------------------------------------------------------------- 1. checkout at pinned revisions
SIMAI_SHA="$(lock_sha .)"
if [ ! -d "$SIMAI_DIR/.git" ] && [ ! -f "$SIMAI_DIR/.git" ]; then
  say "cloning $(lock_url .) into $SIMAI_DIR"
  mkdir -p "$(dirname "$SIMAI_DIR")"
  git clone --quiet "$(lock_url .)" "$SIMAI_DIR"
fi
cd "$SIMAI_DIR"
if [ "$(git rev-parse HEAD)" != "$SIMAI_SHA" ]; then
  git cat-file -e "$SIMAI_SHA^{commit}" 2>/dev/null || git fetch --quiet origin
  [ -z "$(git status --porcelain --untracked-files=no)" ] || die "$SIMAI_DIR has local changes and is not at $SIMAI_SHA"
  say "checking out SimAI $SIMAI_SHA"
  git -c advice.detachedHead=false checkout --quiet "$SIMAI_SHA"
fi
say "SimAI at $(git rev-parse HEAD)"

# Submodules: SimAI's commit records the pinned revisions; versions.lock repeats them so a mismatch is caught.
for sub in SimAI-CLEM SimCCL aicb ns-3-alibabacloud; do
  want="$(lock_sha "$sub")"
  if [ ! -e "$sub/.git" ]; then
    say "initialising submodule $sub"
    git submodule update --init --quiet -- "$sub"
  fi
  have="$(git -C "$sub" rev-parse HEAD)"
  if [ "$have" != "$want" ]; then
    [ -z "$(git -C "$sub" status --porcelain --untracked-files=no)" ] || die "submodule $sub has local changes and is at $have, expected $want"
    say "moving submodule $sub to $want"
    git submodule update --init --quiet -- "$sub"
    have="$(git -C "$sub" rev-parse HEAD)"
  fi
  [ "$have" = "$want" ] || die "submodule $sub is at $have, versions.lock expects $want"
  say "  $sub at $have"
done

# ---------------------------------------------------------------- 2. patches
# apply_stack <repo dir> <patch dir>: apply all *.patch in name order, or confirm they are already applied.
apply_stack() {
  local repo="$1" pdir="$2" p
  local patches=("$pdir"/*.patch)
  [ -e "${patches[0]}" ] || return 0
  local paths
  paths="$(for p in "${patches[@]}"; do git -C "$repo" apply --numstat "$p" | cut -f3; done | sort -u)"
  # shellcheck disable=SC2086
  if git -C "$repo" diff --quiet HEAD -- $paths; then
    for p in "${patches[@]}"; do
      git -C "$repo" apply --check "$p" || die "$(basename "$p") does not apply cleanly in $repo"
      git -C "$repo" apply "$p"
      say "  applied $(basename "$p")"
    done
    return 0
  fi
  # Patched files are modified: accept only if reversing the whole stack gives back HEAD exactly.
  local idx; idx="$(mktemp)"; rm -f "$idx"
  # shellcheck disable=SC2086
  (
    export GIT_INDEX_FILE="$idx"
    cd "$repo"
    git read-tree HEAD
    git add -- $paths
    for ((i=${#patches[@]}-1; i>=0; i--)); do
      git apply --cached --reverse "${patches[$i]}" 2>/dev/null || exit 1
    done
    git diff --cached --quiet HEAD -- $paths
  ) && ok=1 || ok=0
  rm -f "$idx"
  [ "$ok" = 1 ] || die "patched files in $repo carry changes other than $pdir/*.patch; inspect 'git -C $repo diff' and reset them"
  for p in "${patches[@]}"; do say "  already applied $(basename "$p")"; done
}

say "patches for SimAI (astra-sim-alibabacloud)"
apply_stack "$SIMAI_DIR" "$PATCHES/simai"
say "patches for ns-3-alibabacloud"
apply_stack "$SIMAI_DIR/ns-3-alibabacloud" "$PATCHES/ns-3-alibabacloud"
say "patches for aicb (only needed to regenerate the training workload)"
apply_stack "$SIMAI_DIR/aicb" "$PATCHES/aicb"

# ---------------------------------------------------------------- 3. build
BIN="$SIMAI_DIR/bin/SimAI_simulator"
if [ "$BUILD" = 0 ]; then
  say "skipping build (--no-build)"; exit 0
fi
newest_patched="$(cd "$SIMAI_DIR" && ls -t astra-sim-alibabacloud/astra-sim/network_frontend/ns3/entry.h \
  ns-3-alibabacloud/simulation/src/point-to-point/model/{qbb-net-device.cc,qbb-net-device.h,rdma-hw.cc,rdma-queue-pair.h} | head -1)"
if [ "$FORCE" = 0 ] && [ -x "$BIN" ] && [ "$BIN" -nt "$SIMAI_DIR/$newest_patched" ]; then
  say "build is up to date: $BIN (use --force-build to rebuild)"
  exit 0
fi
command -v cmake >/dev/null || die "cmake not found (module systems: e.g. 'module load cmake')"
say "building with $(c++ --version | head -1) and $(cmake --version | head -1); about 5 minutes on 16 cores"
( cd "$SIMAI_DIR" && ./scripts/build.sh -c ns3 )
[ -x "$BIN" ] || die "build finished but $BIN is missing"
say "built $BIN"

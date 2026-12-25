#!/usr/bin/env bash
# extra_prep.sh: called at the very end of upstream tools/prep_common.sh with ROOT and C exported.
# Applies kernel source edits for Baseband-guard, Droidspaces and /proc/config.gz IP6_NF_NAT display
# AFTER upstream prep_common.sh (and perf_tune.py) so their edits never collide.
set -euo pipefail

ROOT=${ROOT:?"extra_prep: ROOT not set"}
C=${C:-"$ROOT/src/common"}

export OP13_BBG=${OP13_BBG:-1}
export OP13_DROIDSPACES=${OP13_DROIDSPACES:-false}
export PYTHONDONTWRITEBYTECODE=1

python3 "$ROOT/tools/custom/patch_kernel.py" "$C"

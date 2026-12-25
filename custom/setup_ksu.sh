#!/usr/bin/env bash
# setup_ksu.sh: select the built-in KernelSU source tree in src/KernelSU-LKM after upstream
# scripts/fetch.sh has run. The upstream prep_common.sh symlinks src/KernelSU-LKM/kernel into
# drivers/kernelsu and config_gki.sh enables CONFIG_KSU, so swapping this directory switches
# the built-in KernelSU fork cleanly.
#
# Environment:
#   OP13_KSU_TYPE   ksu (default, tiann/KernelSU) | bakasu | ksunext | none
set -euo pipefail

UP_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
KSU_TYPE=${OP13_KSU_TYPE:-ksu}
DST="$UP_DIR/src/KernelSU-LKM"
LOCK="$UP_DIR/src/pins.lock"

KSU_URL=""
KSU_BRANCH=""
KSU_MANAGER_URL=""

case "$KSU_TYPE" in
  ksu)
    [ -f "$DST/kernel/Kbuild" ] || { echo "setup_ksu: src/KernelSU-LKM missing (run scripts/fetch.sh first)"; exit 1; }
    KSU_URL="https://github.com/tiann/KernelSU"
    KSU_BRANCH="main"
    KSU_MANAGER_URL="https://github.com/tiann/KernelSU/releases"
    ;;
  bakasu)
    KSU_URL="https://github.com/Baka-SU/BakaSU.git"
    KSU_BRANCH="main"
    KSU_MANAGER_URL="https://github.com/Baka-SU/BakaSU/releases"
    ;;
  ksunext)
    KSU_URL="https://github.com/KernelSU-Next/KernelSU-Next.git"
    KSU_BRANCH="dev"
    KSU_MANAGER_URL="https://github.com/KernelSU-Next/KernelSU-Next/releases"
    ;;
  none)
    KSU_MANAGER_URL=""
    ;;
  *)
    echo "setup_ksu: unknown OP13_KSU_TYPE=$KSU_TYPE"; exit 1
    ;;
esac

if [ "$KSU_TYPE" = "bakasu" ] || [ "$KSU_TYPE" = "ksunext" ]; then
  echo "setup_ksu: replacing src/KernelSU-LKM with $KSU_URL ($KSU_BRANCH) (full history + tags, blobless)..."
  rm -rf "$DST"
  git clone -q --filter=blob:none --no-checkout "$KSU_URL" "$DST"
  git -C "$DST" fetch -q --tags --filter=blob:none origin || true
  git -C "$DST" -c advice.detachedHead=false checkout -q -B "$KSU_BRANCH" "origin/$KSU_BRANCH"
  [ -f "$DST/kernel/Kbuild" ] || { echo "setup_ksu: $DST/kernel/Kbuild missing after checkout"; exit 1; }
  [ -f "$DST/kernel/Kconfig" ] || { echo "setup_ksu: $DST/kernel/Kconfig missing after checkout"; exit 1; }
fi

if [ "$KSU_TYPE" = "none" ]; then
  KSU_DESC="none (no built-in KernelSU)"
  KSU_COMMIT=""
  KSU_FULL_SHA=""
else
  KSU_DESC=$(git -C "$DST" describe --tags 2>/dev/null || git -C "$DST" rev-parse --short HEAD)
  KSU_COMMIT=$(git -C "$DST" rev-parse --short HEAD)
  KSU_FULL_SHA=$(git -C "$DST" rev-parse HEAD)
  # Keep pins.lock accurate with the KernelSU source actually used
  if [ -f "$LOCK" ]; then
    grep -v $'^src/KernelSU-LKM\t' "$LOCK" > "$LOCK.tmp" || true
    printf 'src/KernelSU-LKM\tbranch:%s\t%s\n' "$KSU_BRANCH" "$KSU_FULL_SHA" >> "$LOCK.tmp"
    mv "$LOCK.tmp" "$LOCK"
  fi
fi

mkdir -p "$UP_DIR/out"
cat > "$UP_DIR/out/ksu-info.txt" <<EOF
ksu_type=$KSU_TYPE
repo=$KSU_URL
branch=$KSU_BRANCH
commit=$KSU_COMMIT
describe=$KSU_DESC
manager_url=$KSU_MANAGER_URL
EOF

if [ -n "${GITHUB_ENV:-}" ]; then
  {
    echo "KSU_INFO_DESCRIBE=$KSU_DESC"
    echo "KSU_INFO_COMMIT=$KSU_COMMIT"
    echo "KSU_MANAGER_URL=$KSU_MANAGER_URL"
  } >> "$GITHUB_ENV"
fi

echo "setup_ksu: ready ($KSU_DESC, commit $KSU_COMMIT)"

#!/usr/bin/env bash
# Exercise the shipped installer in its BusyBox ash, with mock flash operations.
set -euo pipefail
zip=$(realpath "${1:?usage: test_installer.sh AnyKernel3-op13.zip}")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
unzip -q "$zip" anykernel.sh tools/busybox META-INF/com/google/android/update-binary
chmod +x tools/busybox
grep -qx 'do.devicecheck=1' anykernel.sh
grep -qx 'do_devicecheck;' META-INF/com/google/android/update-binary
sed -i 's|/sdcard/Download /data/media/0/Download|Download media|' anykernel.sh
grep -Fqx 'for dir in Download media; do' anykernel.sh
cat > tools/ak3-core.sh <<'EOF'
BIN=$PWD/tools
[ "$FAULT" != sync ] || BIN=$PWD/missing
BOOTIMG=$PWD/before.img
AKHOME=$PWD
BLOCK=$PWD/boot$SLOT
[ "$FAULT" != wrong-slot ] || BLOCK=$PWD/boot_b
blockdev() {
  case "$FAULT" in
    no-size) return 1 ;;
    short) echo 100663296 ;;
    *) stat -c %s "$BOOTIMG" ;;
  esac
}
getprop() {
  case "$1" in
    ro.soc.model) echo "$SOC" ;;
    ro.product.device) echo "$DEVICE" ;;
    ro.product.vendor.device) echo "$VENDOR" ;;
  esac
}
abort() { echo "$*" >&2; exit 1; }
ui_print() { :; }
split_boot() { touch split; [ "$FAULT" != split ]; }
sync() { :; }
flash_boot() {
  touch flashed
  [ "$FAULT" != write ] || return 1
  echo kernel > boot-new.img
  case "$FAULT" in
    readback) echo broken > "$BLOCK" ;;
    *) command cp boot-new.img "$BLOCK" ;;
  esac
}
date() { echo 20260101-000000; }
mv() { [ "$FAULT" != rename ] && command mv "$@"; }
cp() {
  case "$FAULT" in
    copy) return 1 ;;
    truncate) head -c 1 "$1" > "$2" ;;
    corrupt) tr 'L' 'X' < "$1" > "$2" ;;
    *) command cp "$@" ;;
  esac
}
EOF

export SOC=SM8750 DEVICE=OP5D0DL1 VENDOR='' SLOT=_a FAULT=''
check() {
  local name=$1 expected=$2 rc=0
  rm -f split flashed
  tools/busybox ash anykernel.sh >log 2>&1 || rc=$?
  case "$expected" in
    reject) [[ $rc = 1 && ! -e split && ! -e flashed ]] ;;
    abort)  [[ $rc = 1 && -e split && ! -e flashed ]] ;;
    failed) [[ $rc = 1 && -e split && -e flashed ]] && grep -q 'Do not reboot' log ;;
    flash)  [[ $rc = 0 && -e split && -e flashed ]] ;;
  esac || { echo "FAIL: $name (exit $rc)"; cat log; exit 1; }
  echo "ok: $name"
}

echo 'Linux version 6.6.118-modified' > before.img
check no-storage abort
mkdir Download
echo original > Download/boot-stock_a.img
DEVICE=other check same-soc reject
DEVICE=sun check generic-board reject
DEVICE='' SOC='' check no-properties reject
DEVICE='' check no-device reject
VENDOR=other check conflicting-device reject
SOC='' check no-soc reject
SOC=SM8650 check wrong-soc reject
SLOT='' check missing-slot reject
SLOT=_c check bad-slot reject
FAULT=wrong-slot check mismatched-partition reject
FAULT=no-size check unreadable-size reject
FAULT="split" check failed-dump abort
FAULT=short check incomplete-dump abort
FAULT=copy check failed-copy abort
FAULT=sync check failed-sync abort
FAULT=rename check failed-rename abort
FAULT=truncate check truncated-backup abort
FAULT=corrupt check same-size-corruption abort
[[ -z $(find Download -name boot.img -print -quit) ]]

check modified-boot flash
first=(Download/op13-boot_a-*/boot.img)
[[ ${#first[@]} = 1 ]]
cmp before.img "${first[0]}"
echo 'Linux version 6.18.70-custom' > before.img
DEVICE=PJZ110 check same-second-reflash flash
both=(Download/op13-boot_a-*/boot.img)
[[ ${#both[@]} = 2 ]]
grep -Fxq 'Linux version 6.6.118-modified' "${first[0]}"
grep -Fxq original Download/boot-stock_a.img
for image in "${both[@]}"; do
  if [[ "$image" != "${first[0]}" ]]; then cmp before.img "$image"; fi
done

mv Download media
DEVICE='' VENDOR=CPH2653 SLOT=_b check vendor-slot-b flash
cmp before.img media/op13-boot_b-*/boot.img
DEVICE=CPH2655 check CPH2655 flash
DEVICE=CPH2649 check CPH2649 flash
FAULT="write" check failed-write failed
FAULT=readback check corrupt-write failed

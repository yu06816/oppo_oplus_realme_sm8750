# shellcheck shell=sh
# AK3 reads the boot settings when sourced from the extracted ZIP.
# shellcheck disable=SC2034
### AnyKernel3 Ramdisk Mod Script
## osm0sis @ xda-developers
## Based on palazik/op13_kernel_6.18 scripts/build_ak3.sh, after Shaosu (JlANBA)
properties() { : '
kernel.string=OnePlus 13 - Linux @KERNEL_RELEASE@ (palazik/op13_kernel_6.18)
do.devicecheck=1
do.modules=0
do.systemless=1
do.cleanup=1
do.cleanuponabort=0
device.name1=OP5D0DL1
device.name2=CPH2653
device.name3=CPH2655
device.name4=CPH2649
device.name5=PJZ110
supported.versions=
supported.patchlevels=
supported.vendorpatchlevels=
'; } # end properties

BLOCK=boot;
IS_SLOT_DEVICE=1
RAMDISK_COMPRESSION=auto
PATCH_VBMETA_FLAG=auto
# shellcheck source=/dev/null
. tools/ak3-core.sh

# Some flashers invoke this script directly, skipping update-binary's device check.
[ "$(getprop ro.soc.model 2>/dev/null)" = SM8750 ] || abort "Missing or unsupported SoC. OnePlus 13 only."
identified=
for prop in ro.product.device ro.product.vendor.device ro.vendor.product.device; do
  case "$(getprop "$prop" 2>/dev/null)" in
    OP5D0DL1|CPH2653|CPH2655|CPH2649|PJZ110) identified=1 ;;
    '') ;;
    *) abort "Unsupported $prop. OnePlus 13 only." ;;
  esac
done
[ "$identified" = 1 ] || abort "Cannot identify a OnePlus 13. Check recovery properties."
case "$SLOT" in
  _a|_b) ;;
  *) abort "Unknown boot slot." ;;
esac
# AK3 may fall back to an unsuffixed partition. Require the selected slot.
[ "${BLOCK##*/}" = "boot$SLOT" ] || abort "Boot partition does not match the selected slot."
partition_size=$(blockdev --getsize64 "$BLOCK") || abort "Cannot read boot partition size."

split_boot || abort "Cannot read boot image."
if [ ! -s "$BOOTIMG" ] || [ "$(stat -c %s "$BOOTIMG")" != "$partition_size" ]; then
  abort "Incomplete boot image. No changes written."
fi

# A pre-flash image may already be modified. Always reserve a new directory,
# even for two installs in the same second. Never reuse a stock backup.
stamp=$(date +%Y%m%d-%H%M%S) || abort "Cannot timestamp boot backup."
backup_dir=
for dir in /sdcard/Download /data/media/0/Download; do
  [ -d "$dir" ] || continue
  backup_dir=$(mktemp -d "$dir/op13-boot$SLOT-$stamp-XXXXXX") && break
  backup_dir=
done
[ -n "$backup_dir" ] || abort "Cannot create boot backup. Unlock storage and check Download."
partial="$backup_dir/boot.img.partial"
cp "$BOOTIMG" "$partial" || abort "Cannot save boot backup. Check free space."
"$BIN/busybox" fsync "$partial" || abort "Cannot sync boot backup."
# cmp verifies the full contents and length, including a truncated copy.
cmp -s "$BOOTIMG" "$partial" || abort "Boot backup verification failed."
mv "$partial" "$backup_dir/boot.img" || abort "Cannot finalize boot backup."
ui_print "Pre-flash boot saved: $backup_dir/boot.img"
flash_boot || abort "Boot write failed. Do not reboot. Backup: $backup_dir/boot.img"

# A successful write command alone cannot detect a short or corrupted write.
new_image="$AKHOME/boot-new.img"
sync
new_size=$(stat -c %s "$new_image") || abort "Missing repacked image. Do not reboot."
if [ "$new_size" -le 0 ] || ! "$BIN/busybox" cmp -s -n "$new_size" "$new_image" "$BLOCK"; then
  abort "Boot readback failed. Do not reboot. Backup: $backup_dir/boot.img"
fi
ui_print "Verified boot$SLOT against the repacked image."

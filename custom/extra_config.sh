#!/usr/bin/env bash
# extra_config.sh: called from tools/config_gki.sh right BEFORE its olddefconfig run.
# Writes our extra Kconfig options into $O/.config via scripts/config (never edits gki_defconfig
# after config_gki.sh has already regenerated .config).
#
# Args: $1 = kernel src dir (C), $2 = kernel out dir (O)
set -euo pipefail

C=${1:?"extra_config: C (kernel src) not given"}
O=${2:?"extra_config: O (kernel out) not given"}
S=("$C/scripts/config" --file "$O/.config")

BBG=${OP13_BBG:-1}
DSS=${OP13_DROIDSPACES:-false}
KSU_TYPE=${OP13_KSU_TYPE:-ksu}

# ipset capacity (better_net already enabled by upstream NF_SW)
"${S[@]}" --set-val IP_SET_MAX 65534

# Baseband-guard LSM
if [ "$BBG" = 1 ]; then
  "${S[@]}" -e BBG
else
  "${S[@]}" -d BBG
fi

# Droidspaces container support (NTSync is enabled when requested even if perf=false)
if [ "$DSS" != "false" ]; then
  "${S[@]}" -e PID_NS -e IPC_NS -e USER_NS -e SYSVIPC -e SYSVIPC_SYSCTL \
    -e POSIX_MQUEUE -e NAMESPACES -e UTS_NS -e NET_NS -e NTSYNC
  if [ "$DSS" = "extend" ]; then
    "${S[@]}" -e DRM_LINDROID_EVDI -d DRM_LINDROID_EVDI_KUNIT_TEST -e BT_HCIVHCI
  fi
fi

echo "extra_config: applied (BBG=$BBG, Droidspaces=$DSS, KSU=$KSU_TYPE)"

# KernelSU-Next embeds a preinit runner compiled against exported uapi headers (usr/include);
# build headers_install now so they exist before build_gki.sh compiles KernelSU.
if [ "$KSU_TYPE" = "ksunext" ]; then
  echo "extra_config: running headers_install for KernelSU-Next preinit runner..."
  make -C "$C" O="$O" ARCH=arm64 LLVM=1 LLVM_IAS=1 headers_install
fi

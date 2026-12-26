#!/usr/bin/env bash
# verify_config.sh: called from tools/config_gki.sh right AFTER its olddefconfig run to make sure
# our extra options were not silently dropped by Kconfig dependencies.
#
# Args: $1 = kernel src dir (C), $2 = kernel out dir (O)
set -euo pipefail

: "${1:?verify_config: C not given}"
O=${2:?"verify_config: O not given"}
K="$O/.config"

BBG=${OP13_BBG:-1}
DSS=${OP13_DROIDSPACES:-false}

bad=0
need() { # need <egrep-pattern> <label>
  if ! grep -Eq "$1" "$K"; then
    echo "verify_config: FAILED: $2 (pattern: $1)"
    bad=1
  fi
}
reject() { # reject <egrep-pattern> <label>
  if grep -Eq "$1" "$K"; then
    echo "verify_config: FAILED: $2 unexpectedly set"
    bad=1
  fi
}

need '^CONFIG_IP_SET_MAX=65534$' "IP_SET_MAX=65534"

if [ "$BBG" = 1 ]; then
  need '^CONFIG_BBG=y$' "CONFIG_BBG=y"
  need '^CONFIG_LSM=".*baseband_guard.*"$' "baseband_guard in CONFIG_LSM"
else
  reject '^CONFIG_BBG=[ym]' "CONFIG_BBG disabled"
fi

if [ "$DSS" != "false" ]; then
  need '^CONFIG_PID_NS=y$' "CONFIG_PID_NS=y"
  need '^CONFIG_IPC_NS=y$' "CONFIG_IPC_NS=y"
  need '^CONFIG_USER_NS=y$' "CONFIG_USER_NS=y"
  need '^CONFIG_SYSVIPC=y$' "CONFIG_SYSVIPC=y"
  need '^CONFIG_POSIX_MQUEUE=y$' "CONFIG_POSIX_MQUEUE=y"
  need '^CONFIG_NTSYNC=[ym]' "CONFIG_NTSYNC enabled"
  if [ "$DSS" = "extend" ]; then
    need '^CONFIG_DRM_LINDROID_EVDI=y$' "CONFIG_DRM_LINDROID_EVDI built in"
    need '^CONFIG_BT_HCIVHCI=m$' "CONFIG_BT_HCIVHCI built as hci_vhci.ko"
  fi
fi

if [ "$bad" -ne 0 ]; then
  echo "verify_config: relevant lines in .config:"
  grep -E '^(CONFIG_(BBG|LSM|IP_SET_MAX|PID_NS|IPC_NS|USER_NS|SYSVIPC|POSIX_MQUEUE|NTSYNC|DRM_LINDROID_EVDI|BT_HCIVHCI|DRM|BT)=|# CONFIG_(BBG|NTSYNC|DRM_LINDROID_EVDI|BT_HCIVHCI))' "$K" || true
  exit 1
fi

echo "verify_config: all extra config checks passed:"
grep -E '^(CONFIG_(BBG|LSM|IP_SET_MAX|PID_NS|IPC_NS|USER_NS|SYSVIPC|POSIX_MQUEUE|NTSYNC|DRM_LINDROID_EVDI|BT_HCIVHCI|KSU|KSU_[A-Z_]+|LOCALVERSION)=)' "$K" || true

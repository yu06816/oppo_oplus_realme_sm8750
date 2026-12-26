#!/usr/bin/env python3
# customize.py: hook yu06816/oppo_oplus_realme_sm8750's optional features into a checkout of
# palazik/op13_kernel_6.18 (the thin-shell upstream build tree).
#
# Usage: python3 customize.py <upstream_repo_dir>
# Env:
#   OP13_KSU_TYPE  ksu (default) | bakasu | ksunext | none
#   CUSTOM_KNAME   kernel CONFIG_LOCALVERSION (default: -palaziks.ShiftPorts)
#
# Every edit uses a unique anchor and fails loudly (non-zero exit) when the upstream layout
# changed, before any source download or compilation starts. Idempotent: re-running on an
# already customized tree verifies hooks are present without duplicating them.
import os
import re
import sys


def read_lf(path):
    with open(path, "rb") as f:
        return f.read().decode("utf-8").replace("\r\n", "\n")


def write_lf(path, text):
    with open(path, "wb") as f:
        f.write(text.encode("utf-8"))


def replace_once(text, old, new, label):
    n = text.count(old)
    if n != 1:
        raise SystemExit(f"customize.py: [{label}] expected 1 match, got {n} for:\n{old[:200]}")
    return text.replace(old, new, 1)


def hook(text, old, new, label):
    if text.count(new) == 1 and old not in text.replace(new, "", 1):
        return text
    if new in text:
        raise SystemExit(f"customize.py: ambiguous {label} hook")
    return replace_once(text, old, new, label)


def customize_sources(root):
    # Use the upstream fetcher so it verifies the checkout and records both revisions.
    path = os.path.join(root, "scripts", "fetch.sh")
    fetch = read_lf(path)
    hmbird = '"src/hmbird|https://github.com/JlANBA/op13_hmbird_II_6.18.git|branch:main"'
    fetch = hook(fetch, hmbird, hmbird.replace("branch:main", "commit:32a0b0273db9384a32d97da8629c2b2e2e248566"), "HMBird")
    anchor = 'for item in "${INPUTS[@]}"; do'
    fetch = hook(fetch, anchor,
                 'if [ "${OP13_BBG:-1}" = 1 ]; then\n'
                 '\tINPUTS+=("src/Baseband-guard|https://github.com/cctv18/Baseband-guard.git|commit:a5b57f15d6b597a1bd157c42330fe80020b1d628")\n'
                 'fi\n' + anchor, "BBG")
    write_lf(path, fetch)


def customize_boot(root):
    path = os.path.join(root, "scripts", "build_bootimg.sh")
    boot = read_lf(path)
    vendor = 'vendor_n=$(ls "$K" | wc -l)'
    # depmod canonicalizes '-' to '_'. Keep the actual OP13 load-list entry,
    # otherwise the dependency index can describe a different driver.
    boot = hook(boot, vendor,
                'if [ -f "$K/qcom_pm8008-regulator.ko" ] && [ -f "$K/qcom-pm8008-regulator.ko" ]; then\n'
                '\tgrep -Fxq "qcom_pm8008-regulator.ko" "$ST/vendor_dlkm.load" || exit 1\n'
                '\trm "$K/qcom-pm8008-regulator.ko"\n'
                'fi\n' + vendor + '\nfind "$K" -maxdepth 1 -name "*.ko" -printf "%f\\n" > "$B/vendor-modules.list"', "vendor list")
    # Capture before the upstream script restores the base GKI configuration.
    relink = 'relink "$B/initramfs-full.cpio" "$B/boot-full.img"'
    boot = hook(boot, relink, relink + '\ncp "$O/.config" "$B/kernel.config"', "final config")
    write_lf(path, boot)

    # Add VHCI to the full image only, before mklists sorts the dependency graph.
    path = os.path.join(root, "scripts", "mklists.py")
    lists = read_lf(path)
    anchor = '    ordered, placed = [], set()'
    lists = hook(lists, anchor,
                 '    if not hold and os.environ.get("OP13_DROIDSPACES") == "extend":\n'
                 '        if "hci_vhci" in blocked or "hci_vhci" not in have:\n'
                 '            raise SystemExit("extend: hci_vhci missing or blocked")\n'
                 '        if have["hci_vhci"] not in in_init and have["hci_vhci"] not in wanted:\n'
                 '            wanted.append(have["hci_vhci"])\n'
                 '            extra.remove(have["hci_vhci"])\n' + anchor, "VHCI")
    write_lf(path, lists)


def customize_ak3(root):
    # Replace the entire installer heredoc so no upstream flash path survives.
    path = os.path.join(root, "scripts", "build_ak3.sh")
    build = read_lf(path)
    render = (
        r'[[ "$REL" =~ ^6\.18\.[0-9]+-[a-zA-Z0-9._-]+$ ]] || exit 1' "\n"
        'sed "s/@KERNEL_RELEASE@/$REL/g" "$ROOT/tools/custom/anykernel.sh" > "$Z/anykernel.sh"'
    )
    start = 'cat > "$Z/anykernel.sh" <<EOF\n'
    end = '\nEOF\n\nrm -f "$OUT"'
    if render not in build:
        if build.count(start) != 1 or build.count(end) != 1 or build.index(end) < build.index(start):
            raise SystemExit("customize.py: unexpected build_ak3.sh installer layout")
        build = build[:build.index(start)] + render + build[build.index(end) + len("\nEOF"):]
    if build.count(render) != 1 or start in build:
        raise SystemExit("customize.py: ambiguous AK3 installer")
    write_lf(path, build)

    # Redirect only the extracted test installer. Never ship a path override.
    path = os.path.join(root, "scripts", "test_ak3.sh")
    test = read_lf(path)
    edits = [
        ("ro.soc.model) echo SM8750;;", "ro.soc.model) echo SM8750;; ro.product.device) echo OP5D0DL1;;"),
        ('blockdev() { :; }',
         'blockdev() { case "$1" in --getsize64) stat -c %s "$2";; --setrw) :;; *) return 1;; esac; }'),
        ('command dd "$@" 2>/dev/null',
         'command dd "$@" 2>/dev/null || return 1\n'
         '\tif [[ "$of" -ef "$AKHOME/../dev/boot_a" && " $* " == *" if=boot-new.img "* ]]; then\n'
         '\t\ttouch "$AKHOME/write-complete"\n'
         '\tfi'),
        ('sed -i "s|^BLOCK=boot;|BLOCK=$T/dev/boot;|" "$A/anykernel.sh"',
         'mkdir "$A/Download"\n'
         '\tsed -i "s|^BLOCK=boot;|BLOCK=$T/dev/boot;|;s|/sdcard/Download /data/media/0/Download|$A/Download|" "$A/anykernel.sh"\n'
         '\tgrep -Fq "for dir in $A/Download;" "$A/anykernel.sh" || exit 1'),
        ('bash "$T/run.sh" 1) > "$T/log" 2>&1 || true',
         'bash "$T/run.sh" 1) > "$T/log" 2>&1 || { cat "$T/log"; exit 1; }\n'
         '\t[ -f "$A/write-complete" ] || { echo "test_ak3: no boot write"; exit 1; }\n'
         '\tcmp -s "$img" "$A"/Download/op13-boot_a-*/boot.img || { echo "test_ak3: bad backup"; exit 1; }'),
        ('> "$T/h0" 2>/dev/null || true',
         '> "$T/h0" 2>/dev/null || { echo "test_ak3: cannot unpack original image"; exit 1; }'),
        ('diff <(props "$img") <(props "$out") > /dev/null 2>&1 || '
         '''bad="the AVB footer's properties changed: $(props "$out" 2>&1 | tr '\\n' ' ')"''',
         'props "$img" > "$T/props0" && props "$out" > "$T/props1" && '
         'grep -Fq "com.android.build.boot.security_patch ->" "$T/props0" && '
         'cmp -s "$T/props0" "$T/props1" || bad="the AVB footer properties are missing or changed"'),
    ]
    for old, new in edits:
        test = hook(test, old, new, "AK3 self-test")
    write_lf(path, test)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 customize.py <upstream_repo_dir>")
    root = os.path.abspath(sys.argv[1])
    if not os.path.isfile(os.path.join(root, "scripts", "fetch.sh")):
        raise SystemExit(f"customize.py: {root} is not a palazik/op13_kernel_6.18 checkout")

    ksu_type = os.environ.get("OP13_KSU_TYPE", "ksu").strip()
    if ksu_type not in ("ksu", "bakasu", "ksunext", "none"):
        raise SystemExit(f"customize.py: invalid OP13_KSU_TYPE={ksu_type!r}")

    kname = os.environ.get("CUSTOM_KNAME", "-palaziks.ShiftPorts").strip()
    if not kname.startswith("-"):
        kname = "-" + kname
    if not re.fullmatch(r"-[a-zA-Z0-9._-]{1,64}", kname):
        raise SystemExit(f"customize.py: invalid CUSTOM_KNAME={kname!r} (only [a-zA-Z0-9._-], max 64 chars)")

    # 1. tools/prep_common.sh: allow ksu_type=none to skip KernelSU wiring, and append extra_prep.sh
    p_prep = os.path.join(root, "tools", "prep_common.sh")
    prep = read_lf(p_prep)
    wrap_mark = "# custom-6.18 ksu-wrap"
    if wrap_mark not in prep:
        start_mark = "KSU_SRC=$ROOT/src/KernelSU-LKM/kernel\n"
        end_mark = 'echo "KernelSU: $(git -C "$ROOT/src/KernelSU-LKM" describe --tags) ($(git -C "$ROOT/src/KernelSU-LKM" rev-parse --short HEAD)) built in as drivers/kernelsu"\n'
        i = prep.find(start_mark)
        j = prep.find(end_mark)
        if i < 0 or j <= i:
            raise SystemExit("customize.py: [prep_common ksu block] KernelSU block markers not found or out of order")
        j_end = j + len(end_mark)
        block = prep[i:j_end]
        replacement = (
            wrap_mark + '\nif [ "${OP13_KSU_TYPE:-ksu}" != "none" ]; then\n'
            + block
            + 'else\n\techo "KernelSU: skipped (OP13_KSU_TYPE=none)"\nfi\n'
        )
        prep = prep[:i] + replacement + prep[j_end:]
    hook_mark = "# custom-6.18 extra kernel source prep"
    if hook_mark not in prep:
        prep = prep.rstrip("\n") + "\n\n" + hook_mark + '\nROOT="$ROOT" C="$C" bash "$ROOT/tools/custom/extra_prep.sh"\n'
    write_lf(p_prep, prep)

    # 2. tools/config_gki.sh: KNAME, ksu_type=none flags, extra_config/verify_config around olddefconfig
    p_cfg = os.path.join(root, "tools", "config_gki.sh")
    cfg = read_lf(p_cfg)
    if "KNAME=-palaziks.ShiftPorts" in cfg:
        cfg = replace_once(cfg, "KNAME=-palaziks.ShiftPorts", f"KNAME={kname}", "KNAME")
    else:
        cfg, n = re.subn(r"(?m)^KNAME=-[a-zA-Z0-9._-]+$", f"KNAME={kname}", cfg)
        if n != 1:
            raise SystemExit(f"customize.py: [KNAME] could not find KNAME= line ({n} matches)")
    if ksu_type == "none":
        if "-e KSU -e NOMOUNT" in cfg:
            cfg = replace_once(cfg, "-e KSU -e NOMOUNT", "-d KSU -e NOMOUNT", "ksu config flag")
        elif "-d KSU -e NOMOUNT" not in cfg:
            raise SystemExit("customize.py: neither '-e KSU' nor '-d KSU' found in config_gki.sh")
        if "CMDLINE_EXTEND KSU NOMOUNT FGETPRIORITY" in cfg:
            cfg = replace_once(
                cfg,
                "CMDLINE_EXTEND KSU NOMOUNT FGETPRIORITY",
                "CMDLINE_EXTEND NOMOUNT FGETPRIORITY",
                "ksu CHECK list",
            )
        elif "CMDLINE_EXTEND NOMOUNT FGETPRIORITY" not in cfg:
            raise SystemExit("customize.py: KSU CHECK list anchor missing in config_gki.sh")
    od_anchor = '$M olddefconfig >> "$O/../gki-config.log" 2>&1'
    if "# custom-6.18 extra_config" not in cfg:
        new_od = (
            "# custom-6.18 extra_config\n"
            'ROOT=$(cd "$(dirname "$0")/.." && pwd)\n'
            'bash "$ROOT/tools/custom/extra_config.sh" "$C" "$O" || exit 1\n'
            + od_anchor
            + "\n# custom-6.18 verify_config\n"
            'bash "$ROOT/tools/custom/verify_config.sh" "$C" "$O" || exit 1'
        )
        cfg = replace_once(cfg, od_anchor, new_od, "olddefconfig hook")
    write_lf(p_cfg, cfg)

    # 3. scripts/build_gki.sh: relax hardcoded kernel.release check for custom suffixes
    p_gki = os.path.join(root, "scripts", "build_gki.sh")
    gki = read_lf(p_gki)
    old_rel = "'^6\\.18\\.[0-9]+-palaziks\\.ShiftPorts$'"
    new_rel = "'^6\\.18\\.[0-9]+-[a-zA-Z0-9._-]+$'"
    if old_rel in gki:
        gki = replace_once(gki, old_rel, new_rel, "kernel.release check")
    elif new_rel not in gki:
        raise SystemExit("customize.py: kernel.release grep anchor missing in build_gki.sh")
    write_lf(p_gki, gki)

    customize_sources(root)
    customize_boot(root)
    customize_ak3(root)

    print(
        f"customize.py: OK (ksu_type={ksu_type}, KNAME={kname}); hooks installed in "
        "fetch.sh, prep_common.sh, config_gki.sh, build_gki.sh, build_bootimg.sh, mklists.py, build_ak3.sh, test_ak3.sh"
    )


if __name__ == "__main__":
    main()

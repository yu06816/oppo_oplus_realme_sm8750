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

    # 4. scripts/build_bootimg.sh: KPM patch after relink and CRC verification, before mkbootimg
    p_bi = os.path.join(root, "scripts", "build_bootimg.sh")
    bi = read_lf(p_bi)
    bi_anchor = (
        '\tpython3 "$ROOT/src/mkbootimg/mkbootimg.py" --header_version 4 --kernel "$O/arch/arm64/boot/Image" \\\n'
        '\t\t--cmdline "$CMDLINE" -o "$2"'
    )
    if "# custom-6.18 kpm-patch" not in bi:
        kpm_block = (
            '\t# custom-6.18 kpm-patch: patch relinked Image (driver layer embedded) before packing boot-full.img\n'
            '\tif [ "${OP13_KPM_ENABLE:-0}" = 1 ]; then\n'
            '\t\tKPM_DIR="$ROOT/out/kpm"\n'
            '\t\tmkdir -p "$KPM_DIR"\n'
            '\t\tif [ ! -x "$KPM_DIR/kptools-linux" ]; then\n'
            '\t\t\tcurl -fSL --retry 3 https://github.com/KernelSU-Next/KPatch-Next/releases/latest/download/kptools-linux -o "$KPM_DIR/kptools-linux"\n'
            '\t\t\tchmod +x "$KPM_DIR/kptools-linux"\n'
            '\t\tfi\n'
            '\t\tif [ ! -f "$KPM_DIR/kpimg-linux" ]; then\n'
            '\t\t\tcurl -fSL --retry 3 https://github.com/KernelSU-Next/KPatch-Next/releases/latest/download/kpimg-linux -o "$KPM_DIR/kpimg-linux"\n'
            '\t\tfi\n'
            '\t\techo "KPM: patching relinked Image with kpimg..."\n'
            '\t\t"$KPM_DIR/kptools-linux" -p -i "$O/arch/arm64/boot/Image" -k "$KPM_DIR/kpimg-linux" -o "$KPM_DIR/Image.kpm" || { echo "KPM: kptools failed"; exit 1; }\n'
            '\t\t[ -s "$KPM_DIR/Image.kpm" ] || { echo "KPM: output Image.kpm is empty"; exit 1; }\n'
            '\t\tcp -f "$KPM_DIR/Image.kpm" "$O/arch/arm64/boot/Image"\n'
            '\t\techo "KPM: Image patched ($(stat -c %s "$O/arch/arm64/boot/Image") bytes)"\n'
            '\tfi\n'
        )
        bi = replace_once(bi, bi_anchor, kpm_block + bi_anchor, "bootimg kpm hook")
    write_lf(p_bi, bi)

    print(
        f"customize.py: OK (ksu_type={ksu_type}, KNAME={kname}); hooks installed in "
        "prep_common.sh, config_gki.sh, build_gki.sh, build_bootimg.sh"
    )


if __name__ == "__main__":
    main()

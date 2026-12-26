#!/usr/bin/env python3
# patch_kernel.py: source-level edits to the ACK 6.18 tree (src/common) for our optional features.
# Runs at the end of tools/prep_common.sh (i.e. AFTER upstream edits and tools/perf_tune.py,
# and BEFORE tools/config_gki.sh generates .config and before anything is compiled).
#
# Usage: python3 patch_kernel.py <kernel_src_dir>
# Env:
#   OP13_BBG          1 (default) | 0            -- Baseband-guard LSM
#   OP13_DROIDSPACES  false (default)|standard|extend -- container namespaces + midas guard (+ EVDI)
import os
import re
import subprocess


def read_lf(path):
    with open(path, "rb") as f:
        return f.read().decode("utf-8").replace("\r\n", "\n")


def write_lf(path, text):
    with open(path, "wb") as f:
        f.write(text.encode("utf-8"))


def replace_once(text, old, new, label):
    n = text.count(old)
    if n != 1:
        raise SystemExit(f"patch_kernel.py: [{label}] expected 1 match, got {n}")
    return text.replace(old, new, 1)


def patch_bbg(c):
    marker = "# custom-6.18 bbg-lsm"
    kpath = os.path.join(c, "security", "Kconfig")

    # The locked checkout is fetched alongside the other sources. Only integrate
    # the modern LSM path used by 6.18, without running a remote setup script.
    src = os.path.join(os.path.dirname(c), "Baseband-guard")
    link = os.path.join(c, "security", "baseband-guard")
    if not os.path.isfile(os.path.join(src, "Kconfig")):
        raise SystemExit("patch_kernel.py: missing pinned Baseband-guard checkout")
    if "#define DEFINE_LSM(lsm)" not in read_lf(os.path.join(c, "include", "linux", "lsm_hooks.h")):
        raise SystemExit("patch_kernel.py: expected modern LSM infrastructure")
    if not os.path.lexists(link):
        os.symlink(os.path.relpath(src, os.path.dirname(link)), link)
    if not os.path.islink(link) or not os.path.samefile(link, src):
        raise SystemExit("patch_kernel.py: unexpected security/baseband-guard source")
    mk = os.path.join(c, "security", "Makefile")
    make = read_lf(mk)
    entry = "obj-$(CONFIG_BBG) += baseband-guard/"
    if entry not in make.splitlines():
        write_lf(mk, make.rstrip("\n") + "\n" + entry + "\n")

    ktxt = read_lf(kpath)
    source = 'source "security/baseband-guard/Kconfig"'
    if source not in ktxt.splitlines():
        last = ktxt.rfind("\nendmenu")
        if last < 0:
            raise SystemExit("patch_kernel.py: security/Kconfig endmenu missing")
        ktxt = ktxt[:last] + "\n" + source + ktxt[last:]

    if "baseband_guard" not in ktxt[ktxt.find("config LSM"):]:
        m = re.search(r"(?m)^config LSM\n", ktxt)
        if not m:
            raise SystemExit("patch_kernel.py: 'config LSM' not found in security/Kconfig")
        m2 = re.search(r"(?m)^(?:config |choice\b|menu\b|endmenu\b|source )", ktxt[m.end():])
        end = m.end() + m2.start() if m2 else len(ktxt)
        seg = ktxt[m.start():end]
        changed = 0
        out_lines = []
        for line in seg.split("\n"):
            mm = re.match(r'^(\s*default\s+")([^"]+)(".*)$', line)
            if mm and "selinux" in mm.group(2) and "baseband_guard" not in mm.group(2):
                val = mm.group(2).replace("selinux", "selinux,baseband_guard")
                line = mm.group(1) + val + mm.group(3)
                changed += 1
            out_lines.append(line)
        if changed < 1:
            raise SystemExit("patch_kernel.py: no CONFIG_LSM default line contained selinux to append baseband_guard")
        seg_new = "\n".join(out_lines)
        ktxt = ktxt[:m.start()] + seg_new + ktxt[end:]

    if marker not in ktxt:
        ktxt = marker + "\n" + ktxt
    write_lf(kpath, ktxt)

    # 6.18 compat for Baseband-guard's kernel_compat.h:
    # - blkdev_get_no_open / blkdev_put_no_open lost public prototypes in blkdev.h on 6.18, but are still
    #   non-static global functions in block/bdev.c (BBG is built-in y, so linking into vmlinux resolves them).
    # - blkdev_get_no_open() returns NULL on failure, not ERR_PTR: guard !bdev too.
    hpath = os.path.join(src, "kernel_compat.h")
    ht = read_lf(hpath)
    if "k618-bbg: prototypes removed" not in ht:
        inc_anchor = "#include <linux/blkdev.h>\n"
        ht = replace_once(
            ht,
            inc_anchor,
            inc_anchor
            + "/* k618-bbg: prototypes removed from public blkdev.h on 6.18; global symbols in vmlinux */\n"
            + "#if LINUX_VERSION_CODE >= KERNEL_VERSION(6, 18, 0)\n"
            + "extern struct block_device *blkdev_get_no_open(dev_t dev, bool autoload);\n"
            + "extern void blkdev_put_no_open(struct block_device *bdev);\n"
            + "#endif\n",
            "BBG kernel_compat.h extern prototypes",
        )
    call_anchor = (
        "    bdev = blkdev_get_no_open(dev, true);\n"
        "#endif\n\n"
        "    if (IS_ERR(bdev))\n"
        "        return false;\n"
    )
    if call_anchor in ht:
        ht = replace_once(
            ht,
            call_anchor,
            "    bdev = blkdev_get_no_open(dev, true);\n"
            "#endif\n\n"
            "    if (!bdev || IS_ERR(bdev))\n"
            "        return false;\n",
            "BBG kernel_compat.h NULL guard",
        )
    write_lf(hpath, ht)

    # BBG's sources have non-static helpers without prototypes (warnings treated as errors by GKI's -Werror).
    # Scope -Wno-error strictly to BBG's own two kbuild Makefiles (kernel and vendor flags untouched).
    for mk_rel in ("Makefile", os.path.join("tracing", "Makefile")):
        mp = os.path.join(src, mk_rel)
        mt = read_lf(mp)
        # A pinned checkout already has the commit and remote used by this Makefile.
        mt = mt.replace("$(shell cd $(BBG_DIR) && test -f .git/shallow && $(GIT_BIN) fetch --unshallow)\n", "")
        if "# k618-bbg: local -Wno-error" not in mt:
            mt = mt.rstrip("\n") + "\n\n# k618-bbg: local -Wno-error\nccflags-y += -Wno-error\n"
        write_lf(mp, mt)
    print("patch_kernel.py: Baseband-guard installed, 6.18 compat applied, added to CONFIG_LSM defaults")


def patch_droidspaces_pid(c):
    # Midas already holds the task. A global numeric TGID may refer to an
    # unrelated process in current's PID namespace. Copy under the RCU lock.
    root = os.path.join(os.path.dirname(c), "mods8750", "vendor", "oplus", "kernel")
    matched = 0
    for group in ("cpu", "power"):
        for version in ("v1", "v1_gki", "v2"):
            v2 = version == "v2"
            path = os.path.join(root, group, "midas", version, "midas_cpu.c" if v2 else "midas_ioctl.c")
            if not os.path.isfile(path):
                continue
            text = read_lf(path)
            entry = ("buf->" if v2 else "midas_mmap_buf.") + "entrys[i]"
            dest = entry + (".name[ID_TGID]" if v2 else ".tgid_name")
            old = (
                "\t\trcu_read_lock();\n"
                f"\t\ttask = find_task_by_vpid({entry}.id[ID_TGID]);\n"
                "\t\trcu_read_unlock();\n"
                + ("\n\t\tif (task != NULL)\n\t\t    " if version == "v1" else "\t\t")
                + f"strncpy({dest}, task->comm, TASK_COMM_LEN);"
            )
            new = (
                "\t\trcu_read_lock();\n"
                "\t\ttask = READ_ONCE(p->group_leader);\n"
                f"\t\tget_task_comm({dest}, task ? task : p);\n"
                "\t\trcu_read_unlock();"
            )
            if new not in text:
                text = replace_once(text, old, new, f"Midas {group}/{version}")
                write_lf(path, text)
            matched += 1
    if not matched:
        raise SystemExit("patch_kernel.py: no Midas sources found")
    print(f"patch_kernel.py: Midas group leader lookup applied to {matched} source files")


def patch_evdi(c):
    custom_dir = os.path.dirname(os.path.abspath(__file__))
    patch_file = os.path.join(custom_dir, "patches", "evdi_drm.patch")
    if not os.path.isfile(patch_file):
        raise SystemExit(f"patch_kernel.py: EVDI patch not found: {patch_file}")

    evdi_dir = os.path.join(c, "drivers", "gpu", "drm", "evdi")
    if not os.path.isfile(os.path.join(evdi_dir, "evdi_lindroid_drv.c")):
        print("patch_kernel.py: applying drivers/gpu/drm/evdi new files from evdi_drm.patch ...", flush=True)
        subprocess.run(
            ["git", "-C", c, "apply", "--whitespace=nowarn",
             "--include=drivers/gpu/drm/evdi/*", patch_file],
            check=True,
        )

    dk = os.path.join(c, "drivers", "gpu", "drm", "Kconfig")
    dkt = read_lf(dk)
    if 'source "drivers/gpu/drm/evdi/Kconfig"' not in dkt:
        dkt = replace_once(
            dkt,
            'source "drivers/gpu/drm/amd/amdgpu/Kconfig"\n',
            'source "drivers/gpu/drm/amd/amdgpu/Kconfig"\n\nsource "drivers/gpu/drm/evdi/Kconfig"\n',
            "drm Kconfig source",
        )
        write_lf(dk, dkt)

    dm = os.path.join(c, "drivers", "gpu", "drm", "Makefile")
    dmt = read_lf(dm)
    if "CONFIG_DRM_LINDROID_EVDI" not in dmt:
        dmt, n = re.subn(
            r"(?m)^obj-y[ \t]*\+=\s*display/[ \t]*\n",
            lambda m: m.group(0) + "obj-$(CONFIG_DRM_LINDROID_EVDI) += evdi/\n",
            dmt,
        )
        if n != 1:
            raise SystemExit(f"patch_kernel.py: drm Makefile display/ anchor count {n} != 1")
        write_lf(dm, dmt)

    # 6.18 compatibility fixes for the Lindroid EVDI sources
    drv_p = os.path.join(evdi_dir, "evdi_lindroid_drv.c")
    drv = read_lf(drv_p)
    if "\t.date = DRIVER_DATE,\n" in drv:
        drv = replace_once(drv, "\t.date = DRIVER_DATE,\n", "", "drm_driver .date removal")
        write_lf(drv_p, drv)

    gem_p = os.path.join(evdi_dir, "evdi_gem.c")
    gem = read_lf(gem_p)
    if "drm_gem_object_unreference_unlocked" in gem:
        gem = gem.replace("drm_gem_object_unreference_unlocked", "drm_gem_object_put")
    if "vma->vm_flags &= ~VM_PFNMAP;" in gem:
        gem = gem.replace("vma->vm_flags &= ~VM_PFNMAP;", "vm_flags_clear(vma, VM_PFNMAP);")
    old_fl = "vma->vm_flags |= VM_MIXEDMAP | VM_DONTDUMP | VM_DONTEXPAND | VM_DONTCOPY;"
    if old_fl in gem:
        gem = gem.replace(old_fl, "vm_flags_set(vma, VM_MIXEDMAP | VM_DONTDUMP | VM_DONTEXPAND | VM_DONTCOPY);")
    if "drm_gem_object_put" not in gem or "vm_flags_clear(vma, VM_PFNMAP);" not in gem:
        raise SystemExit("patch_kernel.py: EVDI 6.18 vm_flags/refcount fix anchors missing")
    write_lf(gem_p, gem)

    # Linux 6.12+ removed DRM_UNLOCKED flag (DRM ioctls are unlocked by default; flags only carry DRM_AUTH/DRM_MASTER/etc.)
    old_iofl = "#define EVDI_IOCTL_FLAGS (DRM_UNLOCKED | DRM_RENDER_ALLOW)"
    if old_iofl in drv:
        drv = replace_once(drv, old_iofl, "#define EVDI_IOCTL_FLAGS (DRM_RENDER_ALLOW)", "EVDI_IOCTL_FLAGS no DRM_UNLOCKED")
        write_lf(drv_p, drv)
    elif "DRM_UNLOCKED" in drv:
        drv = drv.replace("DRM_UNLOCKED | ", "").replace(" | DRM_UNLOCKED", "").replace("DRM_UNLOCKED", "0")
        write_lf(drv_p, drv)

    # 6.18 DRM helper signature updates: mode_valid takes const mode; fb_create gained format_info *info
    conn_p = os.path.join(evdi_dir, "evdi_connector.c")
    conn = read_lf(conn_p)
    pat_mv = r"(evdi_connector_mode_valid\(\s*struct drm_connector \*connector,\s*)struct drm_display_mode \*mode\)"
    conn_new, n_mv = re.subn(pat_mv, r"\1const struct drm_display_mode *mode)", conn)
    if n_mv == 1:
        write_lf(conn_p, conn_new)
    elif "evdi_connector_mode_valid" in conn and "const struct drm_display_mode *mode" in conn:
        pass
    else:
        raise SystemExit("patch_kernel.py: EVDI mode_valid signature anchor not found")

    pat_fb = r"(evdi_fb_user_fb_create\(\s*struct drm_device \*dev,\s*struct drm_file \*file,\s*)(const struct drm_mode_fb_cmd2 \*mode_cmd)"
    for fb_rel in ("evdi_drv.h", "evdi_fb.c"):
        fp = os.path.join(evdi_dir, fb_rel)
        ft = read_lf(fp)
        ft_new, n_fb = re.subn(pat_fb, r"\1const struct drm_format_info *info, \2", ft)
        if n_fb == 1:
            write_lf(fp, ft_new)
        elif "const struct drm_format_info *info," in ft:
            pass
        else:
            raise SystemExit(f"patch_kernel.py: EVDI fb_create signature anchor not found in {fb_rel}")

    # Linux 6.11+ platform_driver.remove returns void instead of int
    rm_sig = "static int evdi_platform_remove(struct platform_device *pdev)"
    if rm_sig in drv:
        drv = replace_once(drv, rm_sig, "static void evdi_platform_remove(struct platform_device *pdev)", "platform_remove void sig")
        fi = drv.find("static void evdi_platform_remove(struct platform_device *pdev)")
        fb_open = drv.find("{", fi)
        depth = 0
        fj = fb_open
        while fj < len(drv):
            if drv[fj] == "{":
                depth += 1
            elif drv[fj] == "}":
                depth -= 1
                if depth == 0:
                    break
            fj += 1
        fbody = drv[fi:fj]
        if "\n\treturn 0;\n" not in fbody or fbody.count("return") != 1:
            raise SystemExit("patch_kernel.py: unexpected return statements in evdi_platform_remove")
        fbody_new = fbody.replace("\n\treturn 0;\n", "\n", 1)
        drv = drv[:fi] + fbody_new + drv[fj:]
        write_lf(drv_p, drv)
    elif "static void evdi_platform_remove(struct platform_device *pdev)" in drv:
        pass
    else:
        raise SystemExit("patch_kernel.py: evdi_platform_remove anchor not found")

    mk_p = os.path.join(evdi_dir, "Makefile")
    mk = read_lf(mk_p)
    if "-Wno-error" not in mk:
        mk = mk.rstrip("\n") + "\n\nccflags-y += -Wno-error\n"
        write_lf(mk_p, mk)
    print("patch_kernel.py: Lindroid EVDI integrated (with 6.18 API fixes)")


def patch_config_hide(c):
    p = os.path.join(c, "kernel", "Makefile")
    t = read_lf(p)
    needle = "s/^CONFIG_IP6_NF_NAT=y$$/CONFIG_IP6_NF_NAT=n/"
    if needle in t:
        return
    anchor = "$(obj)/config_data: $(KCONFIG_CONFIG) FORCE\n\t$(call filechk,cat)\n"
    repl = anchor + "\t$(Q)sed -i 's/^CONFIG_IP6_NF_NAT=y$$/CONFIG_IP6_NF_NAT=n/' $@ || true\n"
    t = replace_once(t, anchor, repl, "config_data IP6_NF_NAT hide")
    write_lf(p, t)
    print("patch_kernel.py: /proc/config.gz hides CONFIG_IP6_NF_NAT=y (avoids VINTF mismatch prompts)")


def main():
    import sys
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 patch_kernel.py <kernel_src_dir>")
    c = os.path.abspath(sys.argv[1])

    bbg = os.environ.get("OP13_BBG", "1")
    dss = os.environ.get("OP13_DROIDSPACES", "false")

    if bbg == "1":
        patch_bbg(c)
    if dss != "false":
        patch_droidspaces_pid(c)
        if dss == "extend":
            patch_evdi(c)
    patch_config_hide(c)
    print("patch_kernel.py: done")


if __name__ == "__main__":
    main()

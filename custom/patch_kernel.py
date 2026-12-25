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

    if not os.path.lexists(os.path.join(c, "security", "baseband-guard")):
        print("patch_kernel.py: fetching and running Baseband-guard setup.sh ...", flush=True)
        setup_path = os.path.join(c, ".bbg-setup.sh")
        subprocess.run(
            ["curl", "-fsSL", "--retry", "3",
             "https://raw.githubusercontent.com/cctv18/Baseband-guard/master/setup.sh",
             "-o", setup_path],
            check=True,
        )
        try:
            bash_bin = os.environ.get("BASH", "bash")
            subprocess.run([bash_bin, ".bbg-setup.sh"], cwd=c, check=True)
        finally:
            if os.path.exists(setup_path):
                os.remove(setup_path)

    ktxt = read_lf(kpath)
    if "security/baseband-guard/Kconfig" not in ktxt:
        raise SystemExit("patch_kernel.py: Baseband-guard Kconfig source line missing in security/Kconfig")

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
    hpath = os.path.join(c, "Baseband-guard", "kernel_compat.h")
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
        mp = os.path.join(c, "Baseband-guard", mk_rel)
        mt = read_lf(mp)
        if "# k618-bbg: local -Wno-error" not in mt:
            mt = mt.rstrip("\n") + "\n\n# k618-bbg: local -Wno-error\nccflags-y += -Wno-error\n"
            write_lf(mp, mt)
    print("patch_kernel.py: Baseband-guard installed, 6.18 compat applied, added to CONFIG_LSM defaults")


def patch_droidspaces_pid(c):
    p = os.path.join(c, "kernel", "pid.c")
    t = read_lf(p)
    if "custom-6.18 droidspaces ghost-task" in t:
        return

    fn_old = (
        "struct task_struct *find_task_by_vpid(pid_t vnr)\n"
        "{\n"
        "\treturn find_task_by_pid_ns(vnr, task_active_pid_ns(current));\n"
        "}\n"
    )
    fn_new = (
        "/* custom-6.18 droidspaces ghost-task: oplus_bsp_midas container PID lookup guard */\n"
        "#include <linux/module.h>\n"
        "#include <linux/string.h>\n"
        "#include <linux/sched.h>\n"
        "#include <linux/init_task.h>\n"
        "#include <linux/sched/task.h>\n"
        "#include <linux/refcount.h>\n"
        "\n"
        "static struct task_struct ghost_task;\n"
        "static bool ghost_task_ready;\n"
        "\n"
        "#define ghost_set_usage(target, value) _Generic((target), \\\n"
        "\trefcount_t: refcount_set, \\\n"
        "\tatomic_t:   atomic_set    \\\n"
        ")(&(target), (value))\n"
        "\n"
        "static void __init init_ghost_task(void)\n"
        "{\n"
        "\tmemcpy(&ghost_task, &init_task, sizeof(struct task_struct));\n"
        "\tstrscpy(ghost_task.comm, \"ghost-task-sentinel\", TASK_COMM_LEN);\n"
        "\tghost_task.pid = -1;\n"
        "\tghost_task.tgid = -1;\n"
        "\tghost_set_usage(ghost_task.usage, 1000);\n"
        "\tghost_task_ready = true;\n"
        "}\n"
        "\n"
        "struct task_struct *find_task_by_vpid(pid_t vnr)\n"
        "{\n"
        "\tstruct task_struct *task;\n"
        "\tstruct module *mod;\n"
        "\tunsigned long caller_ip = _RET_IP_;\n"
        "\n"
        "\ttask = find_task_by_pid_ns(vnr, task_active_pid_ns(current));\n"
        "\tif (unlikely(!task)) {\n"
        "\t\tpreempt_disable();\n"
        "\t\tmod = __module_address(caller_ip);\n"
        "\t\tif (mod && strcmp(mod->name, \"oplus_bsp_midas\") == 0) {\n"
        "\t\t\tpreempt_enable();\n"
        "\t\t\treturn ghost_task_ready ? &ghost_task : &init_task;\n"
        "\t\t}\n"
        "\t\tpreempt_enable();\n"
        "\t}\n"
        "\n"
        "\treturn task;\n"
        "}\n"
    )
    t = replace_once(t, fn_old, fn_new, "find_task_by_vpid")

    pid_init = t.find("void __init pid_idr_init(void)\n{\n")
    if pid_init < 0:
        raise SystemExit("patch_kernel.py: pid_idr_init not found")
    # Anchor on the BUILD_BUG_ON comment (preserved by upstream perf_tune.py's sheaves edit)
    c_anchor = "\t/* Verify no one has done anything silly: */\n\tBUILD_BUG_ON(PID_MAX_LIMIT >= PIDNS_ADDING);"
    c_pos = t.find(c_anchor, pid_init)
    if c_pos < 0 or c_pos - pid_init > 600:
        raise SystemExit("patch_kernel.py: pid_idr_init body anchor not found within expected range")
    t = t[:c_pos] + "\tinit_ghost_task();\n" + t[c_pos:]
    write_lf(p, t)
    print("patch_kernel.py: Droidspaces oplus_bsp_midas ghost-task guard applied")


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

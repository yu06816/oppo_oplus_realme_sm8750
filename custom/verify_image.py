#!/usr/bin/env python3
"""Check the exact kernel shipped in the AK3 ZIP, from the upstream checkout."""
import os
from pathlib import Path
import re
import zipfile
import zlib


def require(ok, message):
    if not ok:
        raise SystemExit(f"verify_image: {message}")


def check_kernel(image, config, layer):
    start = b"IKCFG_ST\x1f\x8b"
    require(image.count(start) == 1, "expected one embedded IKCONFIG")
    embedded = zlib.decompress(image[image.index(start) + 8:], wbits=31)
    # patch_kernel.py changes exactly this display value for ROM compatibility.
    displayed = config.replace(b"\nCONFIG_IP6_NF_NAT=y\n", b"\nCONFIG_IP6_NF_NAT=n\n")
    require(embedded == displayed, "embedded config differs from the final build")
    require(re.search(rb'^CONFIG_INITRAMFS_SOURCE="[^"]*/initramfs-full\.cpio"$', config, re.M)
            and b"\nCONFIG_INITRAMFS_COMPRESSION_ZSTD=y\n" in config,
            "missing full Zstd driver layer configuration")
    require(layer.startswith(b"\x28\xb5\x2f\xfd") and layer in image,
            "kernel does not contain the final compressed driver layer")


def check_modules(rd, extend):
    modules = {p.name for p in rd.glob("*.ko")}
    require(len({m.replace("-", "_") for m in modules}) == len(modules), "duplicate canonical module names")
    deps = {}
    for line in (rd / "modules.dep").read_text().splitlines():
        name, requires = line.split(":", 1)
        name = Path(name).name
        require(name not in deps, f"duplicate dependency entry: {name}")
        deps[name] = {Path(p).name for p in requires.split()}
    require(set(deps) == modules, "modules.dep differs from the shipped module set")
    require(all(d <= modules for d in deps.values()), "missing module dependency")
    first = (rd / "modules.load").read_text().splitlines()
    batch = (rd / "k618_batch.load").read_text().splitlines()
    require(set(first + batch) <= modules, "load list references a missing module")
    require("oplus_bsp_sched_ext.ko" in first + batch, "HMBird missing from boot lists")
    # First-stage modprobe resolves its own dependencies. The batch is sequential.
    scheduled, todo = set(), first.copy()
    while todo:
        name = todo.pop()
        if name not in scheduled:
            scheduled.add(name)
            todo.extend(deps[name])
    for name in batch:
        missing = deps[name] - scheduled
        require(not missing, f"{name} scheduled before {sorted(missing)}")
        scheduled.add(name)
    if extend:
        require("hci_vhci.ko" in scheduled, "no VHCI load path")
    return modules


def main():
    boot = Path("out/boot")
    with zipfile.ZipFile(boot / "AnyKernel3-op13.zip") as package:
        require(package.namelist().count("Image") == 1, "ambiguous kernel")
        image = package.read("Image")
    config = (boot / "kernel.config").read_bytes()
    check_kernel(image, config, Path("out/gki/usr/initramfs_inc_data").read_bytes())
    rd = boot / "stage/rd-full/lib/modules"
    modules = check_modules(rd, os.environ.get("OP13_DROIDSPACES") == "extend")
    vendor = modules.intersection((boot / "vendor-modules.list").read_text().splitlines())
    fallback = sorted(name for name in re.findall(
        r"^check_op15_fallback: ([\w-]+): .* \(accepted\)$",
        (boot / "fallback.txt").read_text(), re.M) if f"{name}.ko" in modules)
    report = (
        f"total={len(modules)}\nvendor={len(vendor)}\ngki={len(modules - vendor)}\n"
        f"op15_fallback={','.join(fallback) or 'none'}\n"
        "Counts describe packaged modules only. Runtime loading has not been tested.\n"
    )
    (boot / "module-report.txt").write_text(report)
    print(report, end="")


if __name__ == "__main__":
    main()

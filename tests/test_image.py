"""Regression tests for the release kernel and module checks."""
import gzip
from pathlib import Path
import tempfile
import unittest

from custom.verify_image import check_kernel, check_modules


class ImageTests(unittest.TestCase):
    def test_ikconfig(self):
        config = (b'CONFIG_INITRAMFS_SOURCE="/boot/initramfs-full.cpio"\n'
                  b'CONFIG_INITRAMFS_COMPRESSION_ZSTD=y\nCONFIG_IP6_NF_NAT=y\n'
                  b'CONFIG_CMDLINE="bootconfig"\n')
        layer = b"\x28\xb5\x2f\xfdtest"
        displayed = config.replace(b"IP6_NF_NAT=y", b"IP6_NF_NAT=n")
        image = b"IKCFG_ST" + gzip.compress(displayed) + b"IKCFG_ED" + layer
        check_kernel(image, config, layer)
        with self.assertRaisesRegex(SystemExit, "embedded config"):
            check_kernel(image, config.replace(b"bootconfig", b""), layer)
        with self.assertRaisesRegex(SystemExit, "compressed driver layer"):
            check_kernel(image, config, layer + b"other")
        with self.assertRaisesRegex(SystemExit, "one embedded"):
            check_kernel(image + image, config, layer)

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.rd = Path(directory.name)
        for module in ("oplus_bsp_sched_ext", "rfkill", "bluetooth", "hci_vhci"):
            (self.rd / f"{module}.ko").touch()
        (self.rd / "modules.dep").write_text(
            "/lib/modules/oplus_bsp_sched_ext.ko: /lib/modules/rfkill.ko\n"
            "/lib/modules/rfkill.ko:\n"
            "/lib/modules/bluetooth.ko: /lib/modules/rfkill.ko\n"
            "/lib/modules/hci_vhci.ko: /lib/modules/bluetooth.ko /lib/modules/rfkill.ko\n")
        (self.rd / "modules.load").write_text("oplus_bsp_sched_ext.ko\n")
        self.batch = self.rd / "k618_batch.load"
        self.batch.write_text("bluetooth.ko\nhci_vhci.ko\n")

    def test_boot_order(self):
        self.assertEqual(len(check_modules(self.rd, True)), 4)
        self.batch.write_text("hci_vhci.ko\nbluetooth.ko\n")
        with self.assertRaisesRegex(SystemExit, "scheduled before"):
            check_modules(self.rd, True)

    def test_vhci_on_demand(self):
        self.batch.write_text("bluetooth.ko\n")
        check_modules(self.rd, False)
        with self.assertRaisesRegex(SystemExit, "no VHCI"):
            check_modules(self.rd, True)

    def test_same_module_name(self):
        (self.rd / "hci-vhci.ko").touch()
        with self.assertRaisesRegex(SystemExit, "duplicate canonical"):
            check_modules(self.rd, False)

    def test_invalid_index(self):
        with (self.rd / "modules.dep").open("a") as out:
            out.write("rfkill.ko:\n")
        with self.assertRaisesRegex(SystemExit, "duplicate dependency"):
            check_modules(self.rd, False)

    def test_missing_driver(self):
        (self.rd / "bluetooth.ko").unlink()
        with self.assertRaisesRegex(SystemExit, "shipped module set"):
            check_modules(self.rd, True)

    def test_hmbird_off_list(self):
        (self.rd / "modules.load").write_text("rfkill.ko\n")
        with self.assertRaisesRegex(SystemExit, "HMBird"):
            check_modules(self.rd, True)

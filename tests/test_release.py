"""Offline tests for the release job. Run with Python 3, PyYAML and Bash."""
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml


WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/build.yml"
STEPS = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["release"]["steps"]
NOTES = next(step for step in STEPS if step.get("id") == "notes")


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.files = self.root / "release_files"
        self.files.mkdir()
        for name in ("AnyKernel3-op13.zip", "kernel.config", "pins.lock", "module-report.txt"):
            (self.files / name).write_text("fixture")
        self.info = self.files / "ksu-info.txt"
        self.info.write_text("describe=v3.3.2-10-ga142d896\nmanager_url=https://untrusted.invalid\n")
        self.env = dict(
            PATH="/usr/bin:/bin", GITHUB_OUTPUT="outputs", GITHUB_REPOSITORY="test/repo",
            UP_REF="test-99", UP_SHA="a" * 40, INPUT_SUFFIX="", REL_VER="6.18.70-palaziks.ShiftPorts",
            OP13_KSU_TYPE="ksu", OP13_DROIDSPACES="false", OP13_BBG="1", OP13_PERF="1",
            OP13_LOGGER="0", OP13_MEMCOMP="0", RELEASE_BOOT_IMG="0",
        )

    def prepare(self, success=False, **options):
        result = subprocess.run(["bash", "-ec", NOTES["run"]], cwd=self.root,
                                env={**self.env, **options}, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stderr + result.stdout)
        self.assertEqual((self.root / "outputs").exists(), success)

    def publish_args(self, **options):
        self.prepare(success=True, **options)
        outputs = dict(line.split("=", 1) for line in (self.root / "outputs").read_text().splitlines())
        # Keep this offline, including when gh is installed or authenticated.
        mock = 'gh() { printf "%s\\n" "$@"; }\n'
        result = subprocess.run(
            ["bash", "-ec", mock + STEPS[-1]["run"]], cwd=self.root, check=True, capture_output=True,
            env={**self.env, "INPUT_UP_REF": "", "GITHUB_SHA": "b" * 40, **options,
                 "TAG": outputs["tag"], "TITLE": outputs["title"], "AK3_NAME": outputs["zip"]}, text=True)
        args = result.stdout.splitlines()
        self.assertEqual(args[:3], ["release", "create", outputs["tag"]])
        self.assertEqual(args[args.index("--target") + 1], "b" * 40)
        self.assertIn("SHA256SUMS", args)
        self.assertCountEqual([p.removeprefix("release_files/") for p in args if p.startswith("release_files/")],
                              [p.name for p in self.files.iterdir()])
        subprocess.run(["sha256sum", "--check", "--quiet", "../SHA256SUMS"], cwd=self.files, check=True)
        return args

    def test_release(self):
        self.assertTrue(all("GH_TOKEN" not in step.get("env", {}) for step in STEPS[:-1]))
        self.assertNotIn("--prerelease", self.publish_args())
        notes = (self.root / "release_notes.md").read_text()
        self.assertNotIn("untrusted.invalid", notes)
        self.assertIn("https://github.com/tiann/KernelSU/releases", notes)
        outputs = dict(line.split("=", 1) for line in (self.root / "outputs").read_text().splitlines())
        self.assertEqual(outputs["zip"], "AnyKernel3_KSU-Official_6.18.70-palaziks.ShiftPorts-BBG.zip")
        self.assertTrue((self.files / outputs["zip"]).is_file())

    def test_optional_image_and_suffix(self):
        (self.files / "boot-full.img").write_text("fixture")
        args = self.publish_args(RELEASE_BOOT_IMG="1", OP13_KSU_TYPE="bakasu",
                                 OP13_DROIDSPACES="extend", INPUT_SUFFIX="-YuTest", REL_VER="6.18.70-YuTest")
        self.assertIn("--prerelease", args)
        self.assertIn("--latest=false", args)
        self.assertIn("release_files/boot-full.img", args)
        self.assertTrue((self.files / "AnyKernel3_BakaSU_6.18.70-YuTest-BBG-DSSext.zip").is_file())

    def test_override_is_not_latest(self):
        self.assertIn("--latest=false", self.publish_args(INPUT_UP_REF="test-99"))

    def test_no_ksu(self):
        self.info.write_text("describe=none (no built-in KernelSU)\n")
        self.assertIn("--prerelease", self.publish_args(OP13_KSU_TYPE="none"))

    def test_ksunext(self):
        self.assertIn("--prerelease", self.publish_args(OP13_KSU_TYPE="ksunext"))
        self.assertIn("KernelSU-Next/KernelSU-Next/releases", (self.root / "release_notes.md").read_text())

    def test_invalid_outputs(self):
        for changes in ({"UP_REF": "test\nother"}, {"UP_SHA": "bad"}, {"REL_VER": "../../bad"},
                        {"INPUT_SUFFIX": "different"}, {"OP13_KSU_TYPE": "unknown"},
                        {"OP13_DROIDSPACES": "other"}, {"RELEASE_BOOT_IMG": "1"}):
            with self.subTest(changes=changes):
                self.prepare(**changes)

    def test_unexpected_files(self):
        for name in ("meta.env", ".hidden", "boot-full.img"):
            extra = self.files / name
            extra.write_text("touch executed")
            self.prepare()
            self.assertFalse((self.root / "executed").exists())
            extra.unlink()

    def test_symlink(self):
        (self.files / "kernel.config").write_bytes(self.info.read_bytes())
        self.info.unlink()
        self.info.symlink_to("kernel.config")
        self.prepare()

    def test_invalid_description(self):
        self.info.write_text("describe=v1\ndescribe=v2\n")
        self.prepare()


if __name__ == "__main__":
    unittest.main()

"""Run the maintenance steps offline, with gh and git replaced by local functions."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


WORKFLOWS = Path(__file__).resolve().parents[1] / ".github/workflows"
MOCK = r"""
git() {
  echo "git $*" >> calls
  case "$1" in
    ls-remote) if [[ -n ${BRANCH_REF:-} ]]; then printf '%040d\tbranch\n' 2; fi ;;
    push) [[ "$*" == "push origin HEAD:refs/heads/sync/upstream-test-103" ]] ;;
    checkout|add|config|commit) : ;;
    *) return 99 ;;
  esac
}
gh() {
  echo "gh $*" >> calls
  case "$*" in
    *"DELETE "*) return "${DELETE_RC:-0}" ;;
    *--paginate*"/actions/"*) cat pages; return "${LIST_RC:-0}" ;;
    *--paginate*"/tags?"*) echo '[{"name":"test-99"},{"name":"invalid"}] [{"name":"test-103"}]' ;;
    *"/commits/test-103 "*) printf '%040d\n' 1 ;;
    *"/contents/UPSTREAM_REF?"*) echo "$BRANCH_REF" | base64 ;;
    "pr list "*) echo "${PR:-}" ;;
    "pr create "*) return "${PR_RC:-0}" ;;
    "issue list "*) echo "${ISSUE:-}"; return "${ISSUES_RC:-0}" ;;
    "issue create "*) return "${CREATE_RC:-0}" ;;
    *) return 98 ;;
  esac
}
"""


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / "UPSTREAM_REF").write_text("test-99\n")

    def invoke(self, workflow, success=True, **env):
        doc = yaml.safe_load((WORKFLOWS / f"{workflow}.yml").read_text(encoding="utf-8"))
        steps = next(iter(doc["jobs"].values()))["steps"]
        step = next(s for s in steps if s.get("id") == "params") if workflow == "build" else steps[-1]
        self.assertNotIn("${{", step["run"])
        settings = dict(PATH="/usr/bin:/bin", GITHUB_REPOSITORY="test/repo", GITHUB_RUN_ID="5",
                        GITHUB_STEP_SUMMARY="summary", GITHUB_OUTPUT="outputs", GITHUB_ENV="env",
                        CHECK_ONLY="false", CONFIRM="DELETE", INCLUDE_HT="false", TMPDIR=str(self.root),
                        MODE="amount", KEEP="1", CLEAN_CCACHE="false", INPUT_SUFFIX="", INPUT_UP_REF="")
        (self.root / "calls").write_text("")
        result = subprocess.run(["bash", "-ec", MOCK + step["run"]], env={**settings, **env},
                                cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return (self.root / "calls").read_text()

    def test_invalid_parameters(self):
        for field in ("INPUT_SUFFIX", "INPUT_UP_REF"):
            for value in ("bad\nvalue", "bad name", "$(echo invalid)"):
                self.assertEqual(self.invoke("build", success=False, **{field: value}), "")
        for keep in ("-1", "08", "1\n0", "x", "100000"):
            self.assertEqual(self.invoke("clean_workflow", success=False, KEEP=keep), "")
        for workflow in ("cleaner", "clean_workflow"):
            self.assertEqual(self.invoke(workflow, success=False, CONFIRM="DELETE\n"), "")

    def test_clean_runs(self):
        rows = [{"id": n, "status": "in_progress" if n == 4 else "completed",
                 "created_at": f"2023-01-0{n}T00:00:00Z"} for n in (5, 4, 3, 2, 1)]
        (self.root / "pages").write_text("\n".join(json.dumps({"workflow_runs": page})
                                                    for page in (rows[:4], rows[3:])))
        for mode, keep, expected in (("amount", "1", [2, 1]), ("amount", "0", [3, 2, 1]),
                                     ("date", "1", [3, 2, 1]), ("date", "99999", [])):
            calls = self.invoke("clean_workflow", MODE=mode, KEEP=keep)
            self.assertEqual([int(s.rsplit("/", 1)[1]) for s in calls.splitlines() if "DELETE" in s], expected)
        self.assertNotIn("DELETE", self.invoke("clean_workflow", success=False, LIST_RC="1"))

    def test_cache_filters(self):
        (self.root / "pages").write_text("7\tccache-1\t5\n8\thost-tools-x\t6\n9\tother\t7\n")
        calls = self.invoke("cleaner")
        self.assertIn("caches/7", calls)
        self.assertNotIn("caches/8", calls)
        calls = self.invoke("cleaner", INCLUDE_HT="true")
        self.assertIn("caches/8", calls)
        self.assertNotIn("caches/9", calls)
        self.assertNotIn("DELETE", self.invoke("cleaner", success=False, LIST_RC="1"))
        self.invoke("cleaner", success=False, DELETE_RC="1")

    def test_sync_check_only_or_open(self):
        self.assertNotIn("gh pr", self.invoke("sync-upstream", CHECK_ONLY="true"))
        calls = self.invoke("sync-upstream", PR="22")
        self.assertNotIn("git ", calls)
        self.assertNotIn("pr create", calls)

    def test_sync_existing_branch(self):
        calls = self.invoke("sync-upstream", BRANCH_REF="test-103")
        self.assertNotIn("git push", calls)
        self.assertIn("pr create", calls)
        calls = self.invoke("sync-upstream", BRANCH_REF="test-101", success=False)
        self.assertNotIn("git push", calls)
        self.assertNotIn("pr create", calls)

    def test_sync_new_branch(self):
        calls = self.invoke("sync-upstream")
        self.assertIn("git push origin HEAD:refs/heads/sync/upstream-test-103", calls)
        self.assertEqual((self.root / "UPSTREAM_REF").read_text(), "test-103\n")

    def test_sync_notifications(self):
        def fallback(**options):
            return self.invoke("sync-upstream", BRANCH_REF="test-103", PR_RC="1", **options)
        self.assertIn("issue create", fallback())
        self.assertNotIn("issue create", fallback(ISSUE="33"))
        self.assertNotIn("issue create", fallback(ISSUES_RC="1", success=False))
        self.assertIn("issue create", fallback(CREATE_RC="1", success=False))

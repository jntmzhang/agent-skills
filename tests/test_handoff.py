"""Exercise the public handoff CLI in disposable project directories."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "skills/handoff/scripts/handoff.py"


class HandoffTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "中文 项目"
        self.root.mkdir()
        self.task = self.root / ".handoff" / "report"

    def cli(self, *args, ok=True):
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", str(SCRIPT), *args], cwd=self.root,
            capture_output=True, encoding="utf-8", timeout=30,
        )
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(proc.returncode == 0, ok, (args, proc.stdout, proc.stderr))
        return proc.stdout

    def start(self, task="report", *args, ok=True):
        self.cli("save", task, "--base", "0", "--goal", "导出报告",
                 "--next", "生成初稿", *args, ok=ok)

    def test_resume_after_interruption(self):
        draft = self.root / "初 稿.md"
        draft.write_text("内容甲", encoding="utf-8")
        self.start("report", "--watch", draft.name, "--watch", "结果.pdf",
                   "--rules", "保留署名", "--pending", "确认页数")
        original = (self.task / "000001.md").read_bytes()
        self.assertNotIn("已变化", self.cli("show"))
        self.cli("save", "report", "--base", "1", "--next", "校对",
                 "--done", "初稿已写", "--checks", "标题检查通过")
        draft.write_text("内容乙", encoding="utf-8")
        (self.root / "结果.pdf").touch()
        (self.task / "000003.tmp").write_bytes(b"partial")
        text = self.cli("show")
        self.assertIn((self.task / "000002.md").read_text(encoding="utf-8"), text)
        for value in ("导出报告", "保留署名", "确认页数", "校对", "初稿已写", "标题检查通过"):
            self.assertIn(value, text)
        self.assertNotIn("生成初稿", text)
        for name in (draft.name, "结果.pdf"):
            self.assertTrue(any("已变化" in line and name in line for line in text.splitlines()))
        self.assertEqual((self.task / "000001.md").read_bytes(), original)

    def test_stale_writer_cannot_overwrite(self):
        self.start()
        self.cli("save", "report", "--base", "1", "--next", "新进度")
        self.cli("save", "report", "--base", "1", "--next", "旧进度", ok=False)
        self.assertIn("新进度", self.cli("show", "report"))
        self.assertFalse((self.task / "000003.md").exists())

    def test_select_only_unfinished_task(self):
        self.cli("show", ok=False)
        self.start("backup", "--state", "done")
        self.cli("show", ok=False)
        self.start("report", "--state", "paused")
        self.assertIn("report", self.cli("show"))
        self.start("review")
        self.cli("show", ok=False)
        self.assertIn("review", self.cli("show", "review"))
        listing = self.cli("list")
        for name in ("backup", "report", "review"):
            self.assertIn(name, listing)

    def test_reject_paths_outside_project(self):
        outside = self.root.parent / "outside.txt"
        outside.touch()
        self.start("../escaped", ok=False)
        for path in ("../outside.txt", str(outside)):
            self.start("report", "--watch", path, ok=False)
        self.assertFalse((self.root / "escaped").exists())
        self.assertFalse((self.task / "000001.md").exists())

    @unittest.skipUnless(shutil.which("git"), "Git unavailable")
    def test_git_ignores_handoffs(self):
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=self.root)

        git("init", "--quiet")
        self.start()
        self.assertEqual(git("status", "--porcelain", "--untracked-files=all"), b"")
        git("-c", "core.autocrlf=false", "add", "-f", ".handoff/report/000001.md")
        self.cli("save", "report", "--base", "1", "--next", "复查", ok=False)
        self.assertFalse((self.task / "000002.md").exists())


if __name__ == "__main__":
    unittest.main()

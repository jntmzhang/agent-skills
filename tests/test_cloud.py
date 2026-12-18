"""Simulate two computers using a disposable local Git remote only."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "skills/handoff/scripts"
OFFLINE = """
import sys
sys.path.insert(0, sys.argv.pop(1))
import cloud
cloud.REMOTE = sys.argv.pop(1)
cloud.verify_private = lambda: None
cloud.main()
"""


@unittest.skipUnless(shutil.which("git"), "Git unavailable")
class CloudTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.remote = root / "local.git"
        self.a, self.b = root / "电脑 A", root / "电脑 B"
        self.a.mkdir()
        self.b.mkdir()
        self.env = dict(os.environ, GIT_ALLOW_PROTOCOL="file", GIT_TERMINAL_PROMPT="0",
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        subprocess.run(["git", "init", "--quiet", "--bare", self.remote], env=self.env, check=True)
        self.save(self.a, "0", "校对")

    def save(self, cwd, base, step):
        subprocess.run([sys.executable, "-B", "-X", "utf8", SCRIPTS / "handoff.py",
                        "save", "report", "--base", base, "--goal", "交付", "--next", step],
                       cwd=cwd, env=self.env, check=True, stdout=subprocess.DEVNULL, timeout=30)

    def cloud(self, cwd, *args, ok=True):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "-c", OFFLINE, SCRIPTS, self.remote, *args],
            cwd=cwd, env=self.env, capture_output=True, encoding="utf-8", timeout=45,
        )
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode == 0, ok, (args, result.stdout, result.stderr))
        return result.stdout

    def refs(self):
        return subprocess.check_output(["git", "for-each-ref"], cwd=self.remote, env=self.env)

    def test_round_trip_and_conflict(self):
        image = "素材 目录/插图.png"
        (self.a / image).parent.mkdir()
        (self.a / image).write_bytes(bytes(range(256)))
        (self.a / "draft.md").write_bytes("原稿\r\n".encode())
        (self.a / "private.txt").touch()
        push = ("push", "report", "--file", image, "--file", "draft.md")
        self.cloud(self.a, *push)
        self.assertFalse(self.refs())
        self.cloud(self.a, *push, "--send")
        self.assertIn("report", self.cloud(self.b, "list"))
        self.cloud(self.b, "pull", "report", "--into", "../escape", ok=False)
        self.assertFalse((self.b.parent / "escape").exists())
        pull = ("pull", "report", "--into", "project")
        self.cloud(self.b, *pull)
        project = self.b / "project"
        for path in (image, "draft.md", ".handoff/report/000001.md"):
            self.assertEqual((project / path).read_bytes(), (self.a / path).read_bytes())
        self.assertFalse((project / "private.txt").exists())
        (project / "draft.md").write_bytes(b"edited")
        self.cloud(self.b, *pull, ok=False)
        self.assertEqual((project / "draft.md").read_bytes(), b"edited")
        self.save(project, "1", "新进度")
        self.cloud(project, *push, "--send")
        winner = self.refs()
        self.save(self.a, "1", "冲突进度")
        self.cloud(self.a, *push, "--send", ok=False)
        self.assertEqual(self.refs(), winner)
        self.cloud(self.a, *pull)
        self.assertEqual((self.a / "project/draft.md").read_bytes(), b"edited")
        self.assertIn("新进度", (self.a / "project/.handoff/report/000002.md").read_text("utf-8"))

    def test_explicit_selection_and_notes_only(self):
        (self.a / ".env").touch()
        (self.a / "omit.txt").touch()
        (self.a.parent / "outside.txt").touch()
        for args in ((), ("--file", ".env"), ("--file", "../outside.txt"),
                     ("--file", "omit.txt", "--notes-only")):
            self.cloud(self.a, "push", "report", *args, "--send", ok=False)
            self.assertFalse(self.refs())
        self.cloud(self.a, "push", "report", "--notes-only", "--send")
        self.cloud(self.b, "pull", "report", "--into", "notes")
        self.assertTrue((self.b / "notes/.handoff/report/000001.md").is_file())
        self.assertFalse((self.b / "notes/omit.txt").exists())

    def test_reject_sensitive_or_stale_inputs(self):
        doc = self.a / "草稿.md"
        doc.write_text("ghp_" + "x" * 36, encoding="utf-8")
        args = ("push", "report", "--file", doc.name, "--send")
        self.cloud(self.a, *args, ok=False)
        self.assertFalse(self.refs())
        doc.write_text("普通草稿", encoding="utf-8")
        subprocess.run([sys.executable, "-B", "-X", "utf8", SCRIPTS / "handoff.py",
                        "save", "report", "--base", "1", "--watch", doc.name, "--next", "校对"],
                       cwd=self.a, env=self.env, check=True, stdout=subprocess.DEVNULL, timeout=30)
        doc.write_text("存档后变化", encoding="utf-8")
        self.cloud(self.a, *args, ok=False)
        self.assertFalse(self.refs())
        self.assertFalse((self.b / "notes/.env").exists())

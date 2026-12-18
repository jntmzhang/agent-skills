"""Exercise the installer against an isolated home and a synthetic skill."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "install.py"


class InstallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=SCRIPT.parent)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.script = root / "install.py"
        shutil.copyfile(SCRIPT, self.script)
        self.source = root / "skills/handoff"
        self.source.mkdir(parents=True)
        (self.source / "SKILL.md").write_bytes(b"version 1")
        self.home = root / "模拟 用户"
        self.home.mkdir()
        self.codex = self.home / ".codex/skills/handoff"
        self.antigravity = self.home / ".gemini/config/skills/handoff"
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        self.env.pop("CODEX_HOME", None)

    def install(self, *args, ok=True):
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(self.script), *args],
            cwd=self.home, env=self.env, capture_output=True, encoding="utf-8", timeout=30,
        )
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(proc.returncode == 0, ok, (proc.stdout, proc.stderr))

    def test_install_and_upgrade_both(self):
        cache = self.source / "scripts/__pycache__"
        cache.mkdir(parents=True)
        (cache / "junk.pyc").touch()
        (self.source / "old.txt").touch()
        self.install()
        self.install()
        for dest in (self.codex, self.antigravity):
            self.assertFalse((dest / "scripts/__pycache__").exists())
            self.assertEqual((dest / "SKILL.md").read_bytes(), b"version 1")
        (self.source / "SKILL.md").write_bytes(b"version 2")
        (self.source / "old.txt").unlink()
        self.install()
        for dest in (self.codex, self.antigravity):
            self.assertFalse((dest / "old.txt").exists())
            self.assertEqual((dest / "SKILL.md").read_bytes(), b"version 2")

    def test_keep_manual_edits(self):
        self.install("--target", "antigravity")
        file = self.antigravity / "SKILL.md"
        file.write_bytes(b"user edits")
        self.install(ok=False)
        self.assertFalse(self.codex.exists())
        self.assertEqual(file.read_bytes(), b"user edits")

    def test_keep_unmanaged_shared_skill(self):
        shared = self.home / ".agents/skills/handoff"
        shared.mkdir(parents=True)
        file = shared / "SKILL.md"
        file.write_bytes(b"unrelated skill")
        self.install("--target", "codex", ok=False)
        self.assertFalse(self.codex.exists())
        self.assertEqual(file.read_bytes(), b"unrelated skill")

    def test_custom_codex_home(self):
        custom = self.home / "custom"
        self.env["CODEX_HOME"] = str(custom)
        self.install("--target", "codex")
        self.assertTrue((custom / "skills/handoff/SKILL.md").exists())
        self.assertFalse(self.codex.exists())
        self.assertFalse(self.antigravity.exists())


if __name__ == "__main__":
    unittest.main()

"""Install or upgrade the handoff skill for the current user. Python 3.9+."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import stat
import tempfile


SOURCE = Path(__file__).resolve().parent / "skills" / "handoff"
MARKER = ".agent-skills-handoff.sha256"


def destinations(target):
    home = Path.home()
    if target in ("all", "codex"):
        shared = home / ".agents/skills/handoff"
        codex = Path(os.environ.get("CODEX_HOME") or home / ".codex") / "skills/handoff"
        yield shared if os.path.lexists(shared) else codex
    if target in ("all", "antigravity"):
        yield home / ".gemini/config/skills/handoff"


def digest(folder):
    result = hashlib.sha256()

    def visit(file):
        attrs = getattr(file.lstat(), "st_file_attributes", 0)
        if file.is_symlink() or (attrs and attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError(f"检测到链接，请手动核对 {file}")
        if file == folder / MARKER:
            return
        result.update(file.relative_to(folder).as_posix().encode() + b"\0")
        if file.is_dir():
            result.update(b"d")
            for child in sorted(file.iterdir()):
                if child.name != "__pycache__" and child.suffix not in (".pyc", ".pyo"):
                    visit(child)
        elif file.is_file():
            result.update(b"f" + hashlib.sha256(file.read_bytes()).digest())
        else:
            raise ValueError(f"不支持此文件类型 {file}")

    visit(folder)
    return result.hexdigest()


def current(folder):
    if not os.path.lexists(folder):
        return None
    checksum = digest(folder)
    marker = folder / MARKER
    if not marker.is_file() or marker.read_text(encoding="ascii").strip() != checksum:
        raise ValueError(f"同名技能来源未知或有本地修改，已保留原文件 {folder}")
    return checksum


def install(folder, previous, checksum):
    if previous == checksum:
        print("已是当前版本", folder)
        return
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as temp:
        staged = Path(temp) / "new"
        shutil.copytree(SOURCE, staged, ignore=shutil.ignore_patterns("__pycache__", "*.py[co]"))
        if digest(staged) != checksum or current(folder) != previous:
            raise ValueError(f"安装期间文件发生变化，请核对 {folder}")
        (staged / MARKER).write_text(checksum, encoding="ascii")
        backup = Path(temp).with_suffix(".backup")
        if previous:
            folder.rename(backup)
        try:
            staged.rename(folder)
        except OSError:
            if previous:
                backup.rename(folder)
            raise
        if previous:
            shutil.rmtree(backup)
    print("已更新" if previous else "已安装", folder)


def main():
    parser = argparse.ArgumentParser(description="安装或更新 handoff 任务交接技能")
    parser.add_argument("--target", choices=["all", "codex", "antigravity"], default="all")
    args = parser.parse_args()
    try:
        if not (SOURCE / "SKILL.md").is_file() or (SOURCE / MARKER).exists():
            raise ValueError(f"请从完整的技能库运行安装程序 {SOURCE}")
        checksum = digest(SOURCE)
        targets = {path: current(path) for path in destinations(args.target)}
        for path, previous in targets.items():
            install(path, previous, checksum)
    except (OSError, ValueError) as error:
        parser.exit(1, f"安装未完成，{error}\n")


if __name__ == "__main__":
    main()

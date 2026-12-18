"""Local, versioned Markdown handoffs. Run from the project root."""
import argparse
import datetime as dt
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


ROOT = Path.cwd().resolve()
STORE = ROOT / ".handoff"
FIELDS = {"goal": "目标和验收条件", "rules": "约束与决定", "done": "已完成与关键文件",
          "checks": "验证与结果", "pending": "阻塞与待核实操作", "next": "下一步"}
TASK = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")
VERSION = re.compile(r"[0-9]{6}\.md")


def local(path):
    """Reject redirection through symlinks and Windows junctions."""
    if path.is_symlink() or path.resolve() != path:
        raise ValueError(f"路径包含链接或重定向，已停止 {path}")
    return path


def task_name(value):
    if not TASK.fullmatch(value) or re.fullmatch(r"con|prn|aux|nul|com\d|lpt\d", value):
        raise argparse.ArgumentTypeError("任务名请用小写字母、数字、连字符或下划线，最多 48 位")
    return value


def fingerprint(name):
    path = Path(name)
    if (not name.strip() or path.anchor or ":" in name or "\n" in name or "\r" in name
            or any(part.lower() in {".git", ".handoff", ".."} for part in path.parts)):
        raise ValueError(f"请使用项目内的相对文件路径 {name!r}")
    file = local(ROOT / path)
    if not file.exists():
        return "missing"
    if not file.is_file():
        raise ValueError(f"只能关注普通文件 {name}")
    digest = hashlib.sha256()
    with file.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git(*args):
    try:
        proc = subprocess.run(["git", "--no-optional-locks", *args], cwd=ROOT,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=5, encoding="utf-8", errors="replace")
        return proc.stdout.strip() if proc.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def head():
    branch = git("symbolic-ref", "--short", "-q", "HEAD")
    commit = git("rev-parse", "--verify", "HEAD")
    if not branch and not commit:
        return "不可用"
    return f"{branch or 'detached'} @ {commit or '尚无提交'}"


def latest(task):
    folder = local(STORE / task)
    if not folder.exists():
        return 0, "", {}, {}
    version = max((int(p.stem) for p in folder.iterdir() if VERSION.fullmatch(p.name)), default=0)
    if not version:
        return 0, "", {}, {}
    file = local(folder / f"{version:06d}.md")
    raw = file.read_text(encoding="utf-8-sig")
    pieces = re.split(r"^## (.+)$", raw, flags=re.M)
    sections = {k: v.strip() for k, v in zip(pieces[1::2], pieces[2::2])}
    state = re.search(r"^- 状态 (active|paused|done)$", pieces[0], re.M)
    if not state or not all(sections.get(label) for label in FIELDS.values()):
        raise ValueError(f"请直接检查 {file} 和前一版，记录不完整或格式不同")
    data = {key: sections[label] for key, label in FIELDS.items()}
    data["state"] = state[1]
    watches = {}
    for line in sections.get("文件指纹", "").splitlines():
        item = re.fullmatch(r"- (missing|[0-9a-f]{64})  (.+)", line)
        if not item:
            raise ValueError(f"请检查文件指纹 {file}")
        watches[item[2]] = item[1]
    return version, raw, data, watches


def tasks():
    if STORE.exists():
        for folder in sorted(STORE.iterdir()):
            if folder.is_dir() and TASK.fullmatch(folder.name):
                version, _, data, _ = latest(folder.name)
                if version:
                    yield folder.name, version, data


def show(task):
    if not task:
        choices = [name for name, _, data in tasks() if data["state"] != "done"]
        if len(choices) != 1:
            raise ValueError("没有未完成任务" if not choices else "请指定任务 " + ", ".join(choices))
        task = choices[0]
    version, raw, _, watches = latest(task)
    if not version:
        raise ValueError(f"没有找到任务 {task}")
    print(raw)
    print("## 当前工作区核对")
    print("- 当前 Git", head())
    for name, old in watches.items():
        now = fingerprint(name)
        if now != old:
            print("- 已变化", name, "（当前缺失）" if now == "missing" else "")
    if not watches:
        print("- 未记录文件指纹，请直接核对项目文件")


def publish(target, text):
    # A crash may leave a .tmp file. Readers only consider numbered .md files.
    with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".tmp", delete=False,
                                     mode="w", encoding="utf-8", newline="\n") as stream:
        temp = Path(stream.name)
        try:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temp.unlink()
            raise
    try:
        if os.name == "nt":
            os.rename(temp, target)  # On Windows, an existing target raises FileExistsError.
        else:
            os.link(temp, target)    # POSIX rename would overwrite a concurrent checkpoint.
    except FileExistsError:
        raise ValueError("已出现另一份进度，请重新运行 show 并核对") from None
    finally:
        temp.unlink(missing_ok=True)


def save(args):
    version, _, previous, watches = latest(args.task)
    if args.base != version or version >= 999999:
        raise ValueError(f"当前版本为 {version}，请重新运行 show 并核对")
    values = {}
    for key in FIELDS:
        value = getattr(args, key)
        if value is None:
            value = previous.get(key, "" if key == "goal" else "暂无")
        value = value.strip().replace("\r\n", "\n")
        if not value or re.search(r"^## |\r", value, re.M):
            raise ValueError(f"--{key} 不能为空或包含二级标题")
        values[key] = value
    names = [] if args.clear_watch else ([Path(n).as_posix() for n in args.watch] if args.watch else watches)
    hashes = {name: fingerprint(name) for name in names}
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    number = version + 1
    text = (f"# {args.task} · {number:06d}\n\n- 状态 {args.state}\n"
            f"- 保存时间 {now}\n- Git {head()}\n")
    for key, label in FIELDS.items():
        text += f"\n## {label}\n\n{values[key]}\n"
    if hashes:
        text += "\n## 文件指纹\n\n"
        text += "".join(f"- {digest}  {name}\n" for name, digest in hashes.items())
    STORE.mkdir(mode=0o700, exist_ok=True)
    ignore = local(STORE / ".gitignore")
    try:
        with ignore.open("x", encoding="utf-8") as stream:
            stream.write("*\n")
    except FileExistsError:
        if ignore.read_text(encoding="utf-8").strip() != "*":
            raise ValueError("已有 .handoff/.gitignore 规则不同，请先检查")
    if git("ls-files", "--", ".handoff"):
        raise ValueError("Git 已跟踪 .handoff 内的文件，请先核实隐私范围")
    folder = local(STORE / args.task)
    folder.mkdir(mode=0o700, exist_ok=True)
    target = folder / f"{number:06d}.md"
    publish(target, text)
    print(f"已保存 {target.relative_to(ROOT)}  接手时指定 {args.task}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list", help="列出当前目录的任务")
    commands.add_parser("show", help="查看记录并核对文件").add_argument("task", nargs="?", type=task_name)
    write = commands.add_parser("save", help="保存一个完整版本，首次使用 --base 0")
    write.add_argument("task", type=task_name)
    write.add_argument("--base", type=int, required=True, help="已读取的版本号")
    write.add_argument("--state", choices=["active", "paused", "done"], default="active")
    for key, label in FIELDS.items():
        write.add_argument("--" + key, required=key == "next", help=label)
    group = write.add_mutually_exclusive_group()
    group.add_argument("--watch", action="append", help="可多次指定，替换关注文件列表")
    group.add_argument("--clear-watch", action="store_true", help="清空关注文件列表")
    args = parser.parse_args()
    try:
        local(STORE)
        if args.action == "save":
            save(args)
        elif args.action == "show":
            show(args.task)
        else:
            for name, version, data in tasks():
                print(name, version, data["state"], data["goal"].splitlines()[0])
    except (ValueError, OSError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()

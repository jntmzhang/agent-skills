"""Send explicit task snapshots between computers through a private GitHub repository."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import urllib.request
import zipfile

import handoff as h


OWNER = "jntmzhang"
REPO = f"{OWNER}/agent-handoffs"
REMOTE = f"https://github.com/{REPO}.git"
LIMIT = 64 * 1024 * 1024
SECRET = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|github_pat_[\w]{20,}|"
                    rb"gh[pousr]_[\w]{30,}|sk-(?:proj-)?[\w-]{24,}|AKIA[A-Z0-9]{16}|"
                    rb"https?://[^\s/:]+:[^\s/]+@")


def git(folder, *args, data=b""):
    # Use a temporary bare repo. Never stage, commit, or push the user's project.
    env = {k: v for k, v in os.environ.items() if k not in {
        "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
        "GIT_COMMON_DIR", "GIT_ALTERNATE_OBJECT_DIRECTORIES"}}
    proc = subprocess.run(
        ["git", "-c", f"credential.username={OWNER}", "-c", "http.followRedirects=false",
         "-c", "core.hooksPath=disabled-hooks", "-c", "user.name=Handoff",
         "-c", f"user.email={OWNER}@users.noreply.github.com", *args],
        cwd=folder, input=data, capture_output=True, env=env, timeout=180)
    if proc.returncode:
        raise ValueError(f"Git {args[0]} 失败，请核对网络、登录和远端版本。未确认成功前请先查询远端")
    return proc.stdout


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def verify_private():
    with tempfile.TemporaryDirectory() as temp:
        cred = git(temp, "credential", "fill",
                   data=f"url={REMOTE}\nusername={OWNER}\n\n".encode())
        password = dict(line.split(b"=", 1) for line in cred.splitlines() if b"=" in line).get(b"password")
        if not password:
            raise ValueError("请先通过 Git 登录 GitHub")
        request = urllib.request.Request(f"https://api.github.com/repos/{REPO}", headers={
            "Authorization": "Bearer " + password.decode("ascii"), "User-Agent": "handoff"})
        with urllib.request.build_opener(NoRedirect).open(request, timeout=25) as response:
            info = json.load(response)
    if info.get("private") is not True or info.get("full_name") != REPO:
        raise ValueError("交接库并非预期的私有仓库，中止同步")


def safe_name(name):
    # Portable path subset. Reject even Windows-only aliases on Unix.
    parts = name.split("/")
    for part in parts:
        lower = part.casefold()
        if (not part or part.endswith((" ", "."))
                or part in {".", ".."} or re.search(r'[\\:*?"<>|\x00-\x1f]', part)
                or re.fullmatch(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", lower)
                or lower in {".git", ".handoff", ".ssh", ".aws", ".gnupg", ".npmrc",
                             ".netrc", ".pypirc", "id_rsa", "id_ed25519", "credentials.json"}
                or lower.startswith(".env") or lower.endswith((".key", ".pem", ".p12", ".pfx"))):
            raise ValueError(f"请排除敏感或不安全的路径 {name!r}")
    return name


def pack(args):
    h.local(h.STORE)
    version, raw, _, watches = h.latest(args.task)
    if not version:
        raise ValueError("请先在当前项目保存任务")
    if any(h.fingerprint(n) != old for n, old in watches.items()):
        raise ValueError("关注文件已变化，请核对后保存新进度再发送")
    payload = {"checkpoint.md": raw.encode("utf-8")}
    total = len(payload["checkpoint.md"])
    seen = set()
    for item in args.file or []:
        name = safe_name(Path(item).as_posix())
        path = h.local(h.ROOT / name)
        if name.casefold() in seen or not path.is_file() or h.ROOT not in path.parents:
            raise ValueError(f"请指定不重复的普通文件 {name}")
        seen.add(name.casefold())
        with path.open("rb") as source:
            content = source.read(max(1, LIMIT - total + 1))
        if name in watches and hashlib.sha256(content).hexdigest() != watches[name]:
            raise ValueError(f"打包时文件已变化 {name}，请重新核对")
        total += len(content)
        if total > LIMIT:
            raise ValueError("交接包超过 64 MiB，请减少文件")
        payload["files/" + name] = content
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as bundle:
        for name, content in payload.items():
            if SECRET.search(content):
                raise ValueError(f"{name} 可能含有密钥，停止上传")
            print(name, len(content), "bytes")
            bundle.writestr(zipfile.ZipInfo(name), content)
        bundle.writestr(zipfile.ZipInfo("manifest.json"), json.dumps({
            "task": args.task, "version": version,
            "sha256": {name: hashlib.sha256(data).hexdigest() for name, data in payload.items()}
        }, sort_keys=True))
    if buffer.tell() > LIMIT:
        raise ValueError("交接包超过 64 MiB，请减少文件")
    return buffer.getvalue()


def restore(data, task, tip, target):
    if target.exists() or target.is_symlink():
        raise ValueError("目标已存在，请使用全新目录")
    # Work in an isolated staging directory and publish only after all checks pass.
    with zipfile.ZipFile(io.BytesIO(data)) as bundle, tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        members = bundle.infolist()
        names = set(bundle.namelist())
        if (len(names) != len(members) or any(m.compress_type != zipfile.ZIP_STORED for m in members)
                or sum(m.file_size for m in members) > LIMIT or "manifest.json" not in names):
            raise ValueError("交接包异常")
        info = json.loads(bundle.read("manifest.json"))
        version = info["version"]
        hashes = info["sha256"]
        if (info["task"] != task or type(version) is not int or not 1 <= version <= 999999
                or set(hashes) != names - {"manifest.json"} or "checkpoint.md" not in hashes):
            raise ValueError("任务或清单异常")
        stage = Path(tmp) / "project"
        store = stage / ".handoff" / task
        store.mkdir(parents=True)
        (store.parent / ".gitignore").write_text("*\n", encoding="utf-8")
        (store / "cloud-head").write_text(tip, encoding="ascii")
        seen = set()
        for name, digest in hashes.items():
            if name == "checkpoint.md":
                path = store / f"{version:06d}.md"
            elif name.startswith("files/") and name.casefold() not in seen:
                path = stage / safe_name(name[6:])
                seen.add(name.casefold())
            else:
                raise ValueError("交接包存在异常路径")
            content = bundle.read(name)
            if hashlib.sha256(content).hexdigest() != digest:
                raise ValueError("交接包校验失败")
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(content)
            print(path.relative_to(stage))
        target.mkdir()
        try:
            for child in stage.iterdir():
                child.rename(target / child.name)
        except BaseException:
            # Keep any partial result visible. Never remove a destination on failure.
            print("目标目录写入未完成，请用另一新目录重新接收")
            raise


def rev(folder, *args, data=b""):
    return git(folder, *args, data=data).decode("ascii").strip()


def sync(args):
    if args.action == "push":
        data = pack(args)
        print("包 SHA-256", hashlib.sha256(data).hexdigest())
        if not args.send:
            print("仅预览，未上传")
            return
    if args.action == "pull":
        target = h.local(h.ROOT / safe_name(Path(args.into).as_posix()))
        if target.exists() or target.is_symlink():
            raise ValueError("目标已存在，请使用全新目录")
    verify_private()
    with tempfile.TemporaryDirectory() as tmp:
        git(tmp, "init", "--bare", "--quiet")
        if rev(tmp, "ls-remote", "--get-url", REMOTE) != REMOTE:
            raise ValueError("Git 地址被重写，已停止")
        heads = {}
        for line in git(tmp, "ls-remote", "--heads", REMOTE, "refs/heads/handoff/*").decode().splitlines():
            oid, ref = line.split()
            name = ref.removeprefix("refs/heads/handoff/")
            if h.TASK.fullmatch(name):
                heads[name] = oid
        if args.action == "list":
            for name, oid in sorted(heads.items()):
                print(name, oid[:12])
            return
        ref = "refs/heads/handoff/" + args.task
        tip = heads.get(args.task)
        if tip:
            git(tmp, "fetch", "--no-tags", "--depth=1", REMOTE, ref)
            if rev(tmp, "rev-parse", "FETCH_HEAD") != tip:
                raise ValueError("云端同时发生更新，请重新拉取")
        if args.action == "pull":
            if not tip or int(rev(tmp, "cat-file", "-s", tip + ":bundle.zip")) > LIMIT:
                raise ValueError("任务不存在或交接包过大")
            restore(git(tmp, "cat-file", "blob", tip + ":bundle.zip"), args.task, tip, target)
            print("已接收", target, tip)
            return
        receipt = h.local(h.STORE / args.task / "cloud-head")
        base = receipt.read_text(encoding="ascii").strip() if receipt.exists() else None
        blob = rev(tmp, "hash-object", "-w", "--stdin", data=data)
        if tip and rev(tmp, "rev-parse", tip + ":bundle.zip") == blob:
            commit = tip  # A retry after losing the push response.
        else:
            if tip != base:
                raise ValueError("云端已变化或任务重名，请先接收核对，禁止覆盖")
            tree = rev(tmp, "mktree", data=f"100644 blob {blob}\tbundle.zip\n".encode())
            parent = ["-p", tip] if tip else []
            commit = rev(tmp, "commit-tree", tree, *parent, "-m", f"Handoff {args.task}")
            git(tmp, "push", REMOTE, f"{commit}:{ref}")
        receipt.write_text(commit, encoding="ascii")
        print("已同步", args.task, commit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list", help="列出私有交接库中可接收的任务")
    pull = commands.add_parser("pull", help="接收到新建目录")
    pull.add_argument("task", type=h.task_name)
    pull.add_argument("--into", required=True)
    push = commands.add_parser("push", help="预览或发送最新进度和指定文件")
    push.add_argument("task", type=h.task_name)
    upload = push.add_mutually_exclusive_group(required=True)
    upload.add_argument("--file", action="append", help="项目内相对文件名，可重复")
    upload.add_argument("--notes-only", action="store_true", help="仅发送最新进度")
    push.add_argument("--send", action="store_true", help="执行上传")
    try:
        sync(parser.parse_args())
    except (ValueError, OSError, KeyError, TypeError, AttributeError, RuntimeError,
            subprocess.TimeoutExpired, zipfile.BadZipFile) as error:
        parser.exit(1, f"同步未完成 {error}\n")


if __name__ == "__main__":
    main()

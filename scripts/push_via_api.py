# -*- coding: utf-8 -*-
"""当 git 协议无法连接 github.com 时，用 GitHub REST API 一次性同步项目到 Pages。

用法：python3 scripts/push_via_api.py
凭据来自本机 Git 凭据管理器（git credential-manager get），不写入任何文件。
所有文件放进同一个 commit，避免每个文件触发一次 Pages 构建。
"""
import base64
import os
import subprocess
import urllib.request
import urllib.error
import json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OWNER = "lidooon"
REPO = "qingxiaozhu-competitor-platform"
BRANCH = "main"
API = f"https://api.github.com/repos/{OWNER}/{REPO}"

SKIP_DIRS = {".git", "__pycache__"}
SKIP_FILES = {"data/models.backup.json"}  # 本地回滚备份，不部署到 Pages
INCLUDE_DOTGITHUB = True  # 需要上传 workflow


def get_token():
    out = subprocess.run(
        ["git", "credential-manager", "get"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True, text=True
    ).stdout
    cred = dict(line.split("=", 1) for line in out.strip().splitlines() if "=" in line)
    return cred.get("password", "")


def api(method, path, data=None):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(
        API + path, data=body, method=method,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "User-Agent": "push-via-api",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def collect_files():
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS or (d == ".github" and INCLUDE_DOTGITHUB)]
        rel_dir = os.path.relpath(dirpath, ROOT)
        if rel_dir == ".":
            rel_dir = ""
        for fn in filenames:
            if fn.startswith(".") and fn not in {".gitignore", ".nojekyll"}:
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.join(rel_dir, fn).replace("\\", "/") if rel_dir else fn
            if rel in SKIP_FILES:
                continue
            files.append((rel, full))
    return sorted(files)


def get_branch_head():
    ref = api("GET", f"/git/ref/heads/{BRANCH}")
    commit_sha = ref["object"]["sha"]
    commit = api("GET", f"/git/commits/{commit_sha}")
    return commit_sha, commit["tree"]["sha"]


def ensure_branch():
    try:
        return get_branch_head()
    except urllib.error.HTTPError:
        print("仓库为空，创建初始提交…")
        api("PUT", "/contents/README.md", {
            "message": "init: 青贮装备竞品情报中心",
            "content": base64.b64encode(b"# qingxiaozhu-competitor-platform\n").decode(),
            "branch": BRANCH,
        })
        return get_branch_head()


def main():
    global TOKEN
    TOKEN = get_token()
    if not TOKEN:
        print("未找到 GitHub 凭据")
        return

    files = collect_files()
    print(f"待上传文件 {len(files)} 个（单个 commit）")
    parent_sha, base_tree_sha = ensure_branch()

    tree_entries = []
    for rel, full in files:
        with open(full, "rb") as f:
            content = base64.b64encode(f.read()).decode()
        blob = api("POST", "/git/blobs", {"content": content, "encoding": "base64"})
        tree_entries.append({"path": rel, "mode": "100644", "type": "blob", "sha": blob["sha"]})
    print(f"已创建 {len(tree_entries)} 个 blob")

    tree = api("POST", "/git/trees", {
        "base_tree": base_tree_sha,
        "tree": tree_entries,
    })
    commit = api("POST", "/git/commits", {
        "message": "sync: 更新青贮竞品平台前端与数据",
        "tree": tree["sha"],
        "parents": [parent_sha],
    })
    api("PATCH", f"/git/refs/heads/{BRANCH}", {"sha": commit["sha"], "force": False})
    print("已提交:", commit["sha"][:8])

    try:
        api("POST", "/pages", {"source": {"branch": BRANCH, "path": "/"}})
        print("Pages 已开启")
    except urllib.error.HTTPError as e:
        if e.code == 409:
            print("Pages 已存在或正在构建")
        else:
            print("Pages 开启失败:", e.code, e.read().decode()[:200])

    print("完成：https://github.com/" + OWNER + "/" + REPO)


if __name__ == "__main__":
    main()

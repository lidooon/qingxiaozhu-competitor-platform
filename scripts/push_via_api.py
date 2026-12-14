# -*- coding: utf-8 -*-
"""当 git 协议无法连接 github.com 时，改用 GitHub REST API 把项目文件上传到仓库。

用法：python3 scripts/push_via_api.py
凭据来自本机 Git 凭据管理器（git credential-manager get），不写入任何文件。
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
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def collect_files():
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS or (d == ".github" and INCLUDE_DOTGITHUB)]
        rel_dir = os.path.relpath(dirpath, ROOT)
        if rel_dir == ".":
            rel_dir = ""
        for fn in filenames:
            if fn.startswith(".") and fn != ".gitignore":
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.join(rel_dir, fn).replace("\\", "/") if rel_dir else fn
            if rel in SKIP_FILES:
                continue
            files.append((rel, full))
    return files


def main():
    global TOKEN
    TOKEN = get_token()
    if not TOKEN:
        print("未找到 GitHub 凭据")
        return

    files = collect_files()
    print(f"待上传文件 {len(files)} 个")

    # 确保 main 分支存在：若为空仓库，先创建一个初始提交
    try:
        api("GET", f"/git/ref/heads/{BRANCH}")
        print("main 分支已存在")
    except urllib.error.HTTPError:
        print("创建初始提交…")
        api("PUT", "/contents/README.md", {
            "message": "init: 竞品信息平台",
            "content": base64.b64encode(b"# qingxiaozhu-competitor-platform\n").decode(),
            "branch": BRANCH,
        })

    for rel, full in files:
        with open(full, "rb") as f:
            content = base64.b64encode(f.read()).decode()
        # 检查是否已存在（更新需要提供 sha）
        sha = None
        try:
            info = api("GET", f"/contents/{rel}?ref={BRANCH}")
            sha = info.get("sha")
        except urllib.error.HTTPError:
            pass
        payload = {
            "message": f"upload: {rel}",
            "content": content,
            "branch": BRANCH,
        }
        if sha:
            payload["sha"] = sha
        api("PUT", f"/contents/{rel}", payload)
        print("  uploaded:", rel)

    # 开启 Pages
    try:
        api("POST", "/pages", {
            "source": {"branch": BRANCH, "path": "/"}
        })
        print("Pages 已开启")
    except urllib.error.HTTPError as e:
        if e.code == 409:
            print("Pages 已存在或正在构建")
        else:
            print("Pages 开启失败:", e.code, e.read().decode()[:200])

    print("完成：https://github.com/" + OWNER + "/" + REPO)


if __name__ == "__main__":
    main()

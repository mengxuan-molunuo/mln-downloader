#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""为 MLN Downloader 生成「随包便携 Python 运行时」。

背景
----
旧版本把开发机上的 venv313 整个塞进 resources\backend 再打包。venv 的
pyvenv.cfg 里记着创建它的解释器绝对路径（本项目的开发机是 D:\PY），
一旦目标机器没有这个目录，python.exe 一启动就报
`did not find executable at 'D:\PY\python.exe'` 并退出，界面能开、解析全废。

本脚本改为生成一个**完全自包含**的运行时：python.org 的 embeddable 包
解压到 backend/runtime，依赖用 pip 直接装进 runtime\Lib\site-packages，
并用 python3XX._pth 打开 import site。生成结果不含任何绝对路径，
整包拷到任何 Windows 机器（任意盘符、任意用户目录）都能直接运行。

用法（在仓库根目录执行）::

    python tools/make_portable_runtime.py
    python tools/make_portable_runtime.py --version 3.13.14 --keep-pip
    python tools/make_portable_runtime.py --zip D:\downloads\python-3.13.14-embed-amd64.zip

生成后 frontend/package.json 的 extraResources 会把 backend/runtime 一起打进安装包；
前端 main.js 会把 backend\runtime\python.exe 作为首选解释器。
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

DEFAULT_VERSION = "3.13.14"
EMBED_URL = "https://www.python.org/ftp/python/{v}/python-{v}-embed-amd64.zip"
GETPIP_URL = "https://bootstrap.pypa.io/get-pip.py"


def log(msg):
    print(f"[runtime] {msg}", flush=True)


def download(url, dest, timeout=180):
    log(f"download {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "mln-build/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(dest, "wb") as fh:
        shutil.copyfileobj(resp, fh)
    return dest


def find_pth(root: Path):
    for p in sorted(root.glob("python*._pth")):
        return p
    return None


def patch_pth(pth: Path):
    """_pth 一旦存在就代表隔离模式：不加 Lib\\site-packages 和 import site，
    pip 装的 yt-dlp 根本 import 不到；而脚本所在目录也不会被塞进 sys.path，
    所以运行 backend\\server.py 时 `import core` 会失败。_pth 里的相对条目是
    相对 runtime 目录解析的，`..` 正好指向 backend，补上即可。"""
    lines = []
    for raw in pth.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = raw.strip()
        if s and not s.startswith("#"):
            lines.append(s)
    wanted = []
    if not any(l.lower().endswith(".zip") for l in lines):
        wanted.append("python313.zip")
    wanted.append(".")
    wanted.append("..")
    site_dir = "Lib\\site-packages"
    if site_dir not in lines:
        wanted.append(site_dir)
    if "import site" not in lines:
        wanted.append("import site")
    for w in wanted:
        if w not in lines:
            lines.append(w)
    pth.write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"patched {pth.name}: {' | '.join(lines)}")


def run(cmd, cwd=None):
    log("run " + " ".join(str(c) for c in cmd))
    proc = subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None)
    if proc.returncode != 0:
        sys.exit(f"命令失败，退出码 {proc.returncode}")


def dir_size(p: Path):
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def main():
    if os.name != "nt":
        sys.exit("本脚本只用于构建 Windows 便携运行时（需要 python.exe）。")

    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default=None, help="backend 目录，默认 <repo>/backend")
    ap.add_argument("--version", default=DEFAULT_VERSION, help="Python 版本，默认 3.13.14")
    ap.add_argument("--zip", default=None, help="离线包：本地 python-*-embed-amd64.zip")
    ap.add_argument("--keep-pip", action="store_true", help="保留 pip，便于后续增装依赖")
    args = ap.parse_args()

    repo = Path(__file__).resolve().parents[1]
    backend = Path(args.backend).resolve() if args.backend else repo / "backend"
    out = backend / "runtime"
    req_file = backend / "requirements.txt"
    if not req_file.exists():
        sys.exit(f"找不到 {req_file}")

    log(f"backend = {backend}")
    log(f"out     = {out}")

    # 1. 清空重建，避免残留旧文件导致体积虚胖或路径污染
    if out.exists():
        shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)

    # 2. 取 embeddable 包
    tmp = Path(tempfile.gettempdir())
    if args.zip:
        zpath = Path(args.zip).resolve()
        if not zpath.exists():
            sys.exit(f"离线包不存在：{zpath}")
        log(f"use local zip {zpath}")
    else:
        zpath = tmp / f"python-{args.version}-embed-amd64.zip"
        if not zpath.exists():
            download(EMBED_URL.format(v=args.version), zpath)
        else:
            log(f"use cached {zpath}")

    with zipfile.ZipFile(zpath) as zf:
        zf.extractall(out)
    log(f"extracted -> {out}")

    pth = find_pth(out)
    if not pth:
        sys.exit("解压后没找到 python*._pth，包不完整")
    patch_pth(pth)

    py = out / "python.exe"
    run([py, "-c", "import sys; print('runtime python', sys.version)"])

    # 3. 装依赖（直接装进 runtime，可随包搬迁）
    getpip = tmp / "get-pip.py"
    if not getpip.exists():
        download(GETPIP_URL, getpip)
    run([py, str(getpip), "--no-warn-script-location", "--disable-pip-version-check"])
    run([py, "-m", "pip", "install", "--no-warn-script-location",
         "--disable-pip-version-check", "-r", str(req_file)])

    # 4. 自检：依赖与后端 core 都必须能 import
    check = (
        "import yt_dlp, sys;"
        "print('yt-dlp', yt_dlp.version.__version__);"
        "print('python', sys.version.split()[0])"
    )
    run([py, "-c", check])
    run([py, "-c", "import requests; print('requests', requests.__version__)"],
        cwd=backend)
    run([py, "-c", "import core; print('backend core import ok')"], cwd=backend)

    # 5. 瘦身：pip 只在构建期需要
    if not args.keep_pip:
        for item in ("Lib/site-packages/pip", "Lib/site-packages/pip-", "Lib/site-packages/setuptools"):
            for p in list(out.glob(item)) + list(out.glob(item + "*")):
                if p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
                elif p.is_file():
                    p.unlink(missing_ok=True)
        try:
            getpip.unlink(missing_ok=True)
        except Exception:
            pass

    for cache in list(out.rglob("__pycache__")):
        shutil.rmtree(cache, ignore_errors=True)
    for pyc in list(out.rglob("*.pyc")):
        pyc.unlink(missing_ok=True)

    log(f"done: {out}  ({dir_size(out)/1024/1024:.1f} MB)")
    log("下一步：cd frontend && npm run dist")


if __name__ == "__main__":
    main()

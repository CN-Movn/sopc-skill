#!/usr/bin/env python3
"""受控发布构建：从 spec 生成 EXE，并校验产物存在。

- 不读取任何本机绝对路径作为默认值；
- 先确认旧版本已关闭，避免 PermissionError 中途失败；
- --mirror 只在显式提供或设置 HOSTTOOL_MIRROR_DIR 时复制，不做隐式同步。
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_version() -> dict:
    path = ROOT / "hosttool" / "version.py"
    spec = importlib.util.spec_from_file_location("hosttool_version", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"无法读取版本文件：{path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return {"APP_VERSION": module.APP_VERSION, "EXE_NAME": module.EXE_NAME}


def _assert_writable(target: Path) -> None:
    if not target.exists():
        return
    try:
        with target.open("r+b"):
            pass
    except PermissionError:
        raise SystemExit(f"请先关闭正在运行的 {target.name}，再重新打包。")


def main() -> int:
    version = _load_version()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--onefile", action="store_true", help="生成单文件 EXE")
    parser.add_argument("--mirror", type=Path, help="可选的额外复制目录")
    parser.add_argument("--skip-tests", action="store_true", help="跳过 pytest")
    args = parser.parse_args()

    spec_name = "HostToolOnefile.spec" if args.onefile else "HostTool.spec"
    release_dir = ROOT / "release"
    if args.onefile:
        target = release_dir / f"{version['EXE_NAME']}.exe"
    else:
        target = release_dir / version["EXE_NAME"] / f"{version['EXE_NAME']}.exe"
    _assert_writable(target)

    if not args.skip_tests:
        subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
            cwd=ROOT,
            check=True,
        )

    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--distpath",
            str(release_dir),
            "--workpath",
            str(ROOT / "build"),
            str(ROOT / spec_name),
        ],
        cwd=ROOT,
        check=True,
    )
    if not target.is_file():
        raise SystemExit(f"构建结束但未找到产物：{target}")
    print(f"构建完成：{target}（{version['APP_VERSION']}）")

    mirror = args.mirror
    if mirror is None and os.environ.get("HOSTTOOL_MIRROR_DIR"):
        mirror = Path(os.environ["HOSTTOOL_MIRROR_DIR"])
    if mirror is not None:
        mirror.mkdir(parents=True, exist_ok=True)
        if args.onefile:
            destination = mirror / target.name
            shutil.copy2(target, destination)
        else:
            destination = mirror / version["EXE_NAME"]
            if destination.is_dir():
                shutil.rmtree(destination)
            shutil.copytree(target.parent, destination)
        print(f"已复制到：{destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

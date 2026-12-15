#!/usr/bin/env python3
"""在独立空目录运行成品 EXE，验证冻结后仍能构造窗口并正常退出。

必须在空目录复制后再运行：

- 源码目录里的 hosttool/ 会让缺失的数据文件或隐藏导入“看起来正常”；
- 只有单独放置 EXE，才能证明 onefile 解包、资源打包和无设备启动都成立；
- 同时检查 --demo 不打开任何设备、退出码为 0、单文件解包目录已清理。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_version() -> dict:
    spec = importlib.util.spec_from_file_location(
        "hosttool_version", ROOT / "hosttool" / "version.py"
    )
    if spec is None or spec.loader is None:
        raise SystemExit("无法读取 hosttool/version.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return {"APP_VERSION": module.APP_VERSION, "EXE_NAME": module.EXE_NAME}


def _locate(version: dict) -> tuple[Path, bool]:
    """返回 (可执行文件, 是否 onedir)。"""
    onefile = ROOT / "release" / f"{version['EXE_NAME']}.exe"
    onedir = ROOT / "release" / version["EXE_NAME"] / f"{version['EXE_NAME']}.exe"
    if onefile.is_file():
        return onefile, False
    if onedir.is_file():
        return onedir, True
    raise SystemExit("未找到 release 产物，请先运行 build.bat 或 build_onefile.cmd")


def main() -> int:
    version = _load_version()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, help="显式指定 EXE 路径")
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--visible", action="store_true", help="不强制 offscreen（人工观察用）")
    args = parser.parse_args()

    if args.exe is not None:
        exe = args.exe
        is_onedir = exe.parent.name == version["EXE_NAME"]
    else:
        exe, is_onedir = _locate(version)

    env = dict(os.environ)
    if not args.visible:
        env["QT_QPA_PLATFORM"] = "offscreen"

    with tempfile.TemporaryDirectory(prefix="hosttool-smoke-") as temp:
        folder = Path(temp)
        if is_onedir:
            shutil.copytree(exe.parent, folder / "app")
            target = folder / "app" / exe.name
        else:
            target = folder / "app.exe"
            shutil.copy2(exe, target)
        report_path = folder / "report.json"
        result = subprocess.run(
            [
                str(target),
                "--demo",
                "--smoke-test",
                "--exit-after",
                "2500",
                "--validation-report",
                str(report_path),
            ],
            cwd=folder,
            env=env,
            capture_output=True,
            text=True,
            timeout=args.timeout,
            check=False,
        )
        if not report_path.is_file():
            raise SystemExit(
                "EXE 未写出验证报告：\n"
                f"exit={result.returncode}\nstdout={result.stdout[-2000:]}\nstderr={result.stderr[-2000:]}"
            )
        report = json.loads(report_path.read_text(encoding="utf-8"))
        assert report.get("frozen") is True, report
        assert report.get("exit_code") == 0, report
        assert report.get("app_version") == version["APP_VERSION"], report
        assert report.get("layout") in ("workbench", "toolbox"), report
        assert report.get("workers_stopped") is True, report
        leftovers = [path.name for path in folder.glob("_MEI*")]
        assert not leftovers, f"单文件解包目录未清理：{leftovers}"

    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

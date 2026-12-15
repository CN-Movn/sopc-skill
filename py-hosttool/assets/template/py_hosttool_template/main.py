"""{{APP_NAME}} entry point.

除正常启动外的三个自动化入口：

- `--smoke-test`：构造真实主窗口后走正常关闭路径，用于打包后自检；
- `--demo`：不打开任何物理设备，用内置模拟数据驱动界面；
- `--validation-report PATH`：退出时写出机器可读的验证结果，
  供 `verification/smoke_release.py` 在独立空目录中判定 EXE 是否可用。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
from PySide6.QtWidgets import QApplication

from hosttool.config import APP_NAME, APP_VERSION
from hosttool.main_window import MainWindow


def _load_windows_fonts() -> None:
    """显式载入系统字体；受限环境可能无法枚举字体，缺失时保持 Qt 默认。"""
    windows_dir = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if not windows_dir:
        return
    font_dir = Path(windows_dir) / "Fonts"
    for name in ("msyh.ttc", "msyhbd.ttc", "consola.ttf"):
        candidate = font_dir / name
        if candidate.exists():
            QFontDatabase.addApplicationFont(str(candidate))


def _write_report(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--smoke-test", action="store_true", help="构造主窗口并自动退出")
    parser.add_argument("--demo", action="store_true", help="无硬件演示模式")
    parser.add_argument("--exit-after", type=int, default=0, help="自动退出毫秒数")
    parser.add_argument("--validation-report", type=Path, help="写出机器可读验证结果")
    args, qt_args = parser.parse_known_args(argv)

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(APP_NAME)
    app.setStyle("Fusion")
    _load_windows_fonts()
    app.setFont(QFont("Microsoft YaHei UI", 9))

    window = MainWindow()
    window.show()
    if args.demo:
        QTimer.singleShot(0, window.enable_demo)
    if args.smoke_test or args.exit_after:
        QTimer.singleShot(args.exit_after or 350, window.close)

    code = app.exec()

    if args.validation_report:
        report = {
            "frozen": bool(getattr(sys, "frozen", False)),
            "app_name": APP_NAME,
            "app_version": APP_VERSION,
            "exit_code": int(code),
            **_safe_validation_state(window),
        }
        _write_report(args.validation_report, report)
    return int(code)


def _safe_validation_state(window) -> dict:
    try:
        return dict(window.validation_state())
    except Exception as exc:  # noqa: BLE001 - 验证报告不能反过来影响退出
        return {"validation_state_error": str(exc)}


if __name__ == "__main__":
    raise SystemExit(main())

"""模式 B：单窗体智能工具台骨架（自动识别 + 摘要卡 + 渐进式披露 + 后台任务）。

交互主线（详见 references/layout_patterns.md）：

    选择输入 → 自动识别并给出结论/证据 → 默认只暴露核心操作
             → 高级参数折叠可展开 → 后台执行 + 进度 + 实时日志

模板中的“处理任务”是**演示流水线**：它只演示线程、进度、取消与日志的正确接线，
不会调用任何外部工具链，也不会写出真实产物。接入项目时替换 `_start_job()` 中的
worker 实现，并保留取消、失败收敛与关闭路径。
"""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .config import APP_ID, APP_NAME, APP_VERSION, SOURCE_SUFFIXES
from .discovery import discover, summarize
from .settings_store import SettingsStore, app_config_path, relativize
from .widgets import CollapsibleSection, SummaryCard, button, combo, group, subtitle
from .window_chrome import FramelessWindow
from .worker import JobCancelled, JobWorker

FORCE_MODES = (
    ("自动识别（推荐）", "auto"),
    ("纯硬件工程", "hardware"),
    ("含软件工程", "software"),
    ("通用镜像文件", "image"),
)

DEFAULT_SETTINGS = {
    "schema_version": 1,
    "advanced_expanded": False,
    "source_path": "",
    "output_dir": "",
    "base_name": "download",
    "force_mode": "auto",
    "toolchain": "",
    "byte_order": "standard",
    "bit_swap": False,
    "overwrite": True,
}


class DemoPipelineWorker(JobWorker):
    """演示用流水线：只验证线程/进度/取消/日志契约，不产生真实产物。"""

    STEPS = (
        (12, "校验输入路径与参数", 0.18),
        (38, "扫描工程结构并定位候选文件", 0.22),
        (64, "按目标容量与位序规则重排数据", 0.24),
        (86, "生成预览产物并核对长度", 0.2),
        (100, "整理结果", 0.1),
    )

    def __init__(self, config: dict, parent=None) -> None:
        super().__init__(parent)
        self._config = config

    def execute(self, progress, log, is_cancelled) -> dict:
        started = time.time()
        log("演示流水线启动：未调用任何外部工具链，也不写出真实产物。")
        log(f"输入：{self._config.get('source') or '（未提供）'}")
        total = len(self.STEPS)
        for index, (pct, message, seconds) in enumerate(self.STEPS, start=1):
            deadline = time.time() + seconds
            while time.time() < deadline:
                if is_cancelled():
                    raise JobCancelled("用户已取消")
                time.sleep(0.05)
            progress(pct, message)
            log(f"[{index}/{total}] {message}")
        return {
            "elapsed": round(time.time() - started, 2),
            "outputs": 0,
            "note": "演示流水线未写出文件",
        }


class ToolboxWindow(FramelessWindow):
    """模式 B 主窗口：默认极简，专家参数折叠，后台任务不阻塞 GUI。"""

    def __init__(self, *, settings_path: Path | None = None) -> None:
        super().__init__(f"{APP_NAME} {APP_VERSION}")
        self.resize(1000, 820)
        self.setMinimumSize(900, 660)
        self._settings_path = settings_path or app_config_path(APP_ID)
        self._store = SettingsStore(self._settings_path, DEFAULT_SETTINGS)
        self._settings = self._store.load()
        self._worker: DemoPipelineWorker | None = None
        self._candidates = []
        self._shutdown_ok = False
        self._detect_timer = QTimer(self)
        self._detect_timer.setSingleShot(True)
        self._detect_timer.setInterval(250)
        self._detect_timer.timeout.connect(self._detect)

        self._build_ui()
        self._wire()
        self._restore_state()
        self._log("INFO", "模板启动：选择输入后会自动识别；高级参数默认折叠。")

    # -------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        # 高级面板展开后总高度会超过窗口；用滚动区承载，避免 QVBoxLayout 把
        # 分组压到最小高度以下导致控件重叠。
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        container = QWidget()
        container.setObjectName("toolboxContent")
        container.setStyleSheet("QWidget#toolboxContent { background: transparent; }")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self._build_input_group())
        layout.addWidget(self._build_output_group())
        layout.addWidget(self._build_action_group())
        layout.addWidget(self._build_log_group(), 1)
        self.scroll.setWidget(container)
        self.content_layout.addWidget(self.scroll, 1)

    @staticmethod
    def _browse_row(main_widget: QWidget, *buttons: QWidget) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(main_widget, 1)
        for widget in buttons:
            layout.addWidget(widget)
        return row

    def _build_input_group(self) -> QWidget:
        box, layout = group("1. 输入与自动识别")
        source_row = QHBoxLayout()
        source_row.setSpacing(6)
        self.source_edit = QLineEdit()
        self.source_edit.setPlaceholderText("选择工程目录或产物文件（支持自动识别）")
        self.source_edit.textChanged.connect(self._on_source_changed)
        source_row.addWidget(QLabel("输入"))
        self.source_file_btn = button("选文件", self._choose_source_file, width=76)
        self.source_dir_btn = button("选工程", self._choose_source_dir, width=76)
        source_row.addWidget(
            self._browse_row(
                self.source_edit,
                self.source_file_btn,
                self.source_dir_btn,
            ),
            1,
        )
        layout.addLayout(source_row)

        summary_row = QHBoxLayout()
        summary_row.setSpacing(8)
        self.summary_card = SummaryCard(
            "等待选择输入",
            "支持工程目录自动扫描与单文件识别；识别结果会给出候选数量与依据。",
        )
        self.advanced = CollapsibleSection("高级微调", expanded=False)
        self.advanced.toggled.connect(self._on_advanced_toggled)
        summary_row.addWidget(self.summary_card, 1)
        summary_row.addWidget(self.advanced.toggle_button, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(summary_row)

        advanced_grid = QGridLayout()
        advanced_grid.setHorizontalSpacing(10)
        advanced_grid.setVerticalSpacing(6)
        self.mode_combo = combo(FORCE_MODES)
        self.mode_combo.currentIndexChanged.connect(lambda *_: self._detect())
        self.toolchain_edit = QLineEdit()
        self.toolchain_edit.setPlaceholderText("可选：外部 CLI 工具路径，留空则使用项目默认发现规则")
        self.byte_order_combo = combo(
            [("标准正序", "standard"), ("32 位字反转", "word"), ("整字节位反转", "bitswap")]
        )
        self.bit_swap_check = QCheckBox("逐字节位反转")
        self.overwrite_check = QCheckBox("覆盖同名已有文件")
        self.overwrite_check.setChecked(True)
        self.toolchain_browse_btn = button("浏览", self._choose_toolchain, width=76)
        for row, (label, widget) in enumerate(
            (
                ("工作模式", self.mode_combo),
                (
                    "工具链",
                    self._browse_row(
                        self.toolchain_edit, self.toolchain_browse_btn
                    ),
                ),
                ("位序变换", self.byte_order_combo),
            )
        ):
            caption = QLabel(label)
            caption.setMinimumWidth(72)
            advanced_grid.addWidget(caption, row, 0)
            advanced_grid.addWidget(widget, row, 1)
        check_row = QHBoxLayout()
        check_row.addWidget(self.bit_swap_check)
        check_row.addWidget(self.overwrite_check)
        check_row.addStretch(1)
        advanced_grid.addWidget(QLabel("写入选项"), 3, 0)
        advanced_grid.addLayout(check_row, 3, 1)
        advanced_grid.setColumnStretch(1, 1)
        self.advanced.body_layout.addLayout(advanced_grid)
        layout.addWidget(self.advanced)
        return box

    def _build_output_group(self) -> QWidget:
        box, layout = group("2. 输出设置与预览")
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("选择输出目录")
        self.output_edit.textChanged.connect(lambda *_: self._refresh_preview())
        self.base_name_edit = QLineEdit("download")
        self.base_name_edit.setPlaceholderText("不含扩展名的文件前缀")
        self.base_name_edit.textChanged.connect(lambda *_: self._refresh_preview())
        self.capacity_combo = combo(
            [("1 MiB（1,048,576 B）", 1 << 20), ("4 MiB（4,194,304 B）", 4 << 20), ("不限制", 0)]
        )
        self.capacity_combo.currentIndexChanged.connect(lambda *_: self._refresh_preview())
        self.output_browse_btn = button("选择目录", self._choose_output_dir, width=88)
        for row, (label, widget, extra) in enumerate(
            (
                ("输出目录", self.output_edit, self.output_browse_btn),
                ("文件前缀", self.base_name_edit, None),
                ("目标容量", self.capacity_combo, None),
            )
        ):
            caption = QLabel(label)
            caption.setMinimumWidth(72)
            grid.addWidget(caption, row, 0)
            if extra is None:
                grid.addWidget(widget, row, 1)
            else:
                grid.addWidget(self._browse_row(widget, extra), row, 1)
        grid.setColumnStretch(1, 1)

        preview = QWidget()
        preview.setObjectName("previewCard")
        preview_layout = QGridLayout(preview)
        preview_layout.setContentsMargins(10, 7, 10, 7)
        preview_layout.setHorizontalSpacing(10)
        preview_layout.setVerticalSpacing(4)
        self.preview_checks: list[QCheckBox] = []
        self.preview_labels: list[QLabel] = []
        for row, (text, checked) in enumerate(
            (("在线下载镜像", True), ("固化原始镜像", True), ("更新镜像", True), ("校验报告", False))
        ):
            check = QCheckBox(text)
            check.setChecked(checked)
            check.setMinimumWidth(116)
            check.toggled.connect(lambda *_: self._refresh_preview())
            label = QLabel("-")
            label.setProperty("mono", True)
            self.preview_checks.append(check)
            self.preview_labels.append(label)
            preview_layout.addWidget(check, row, 0)
            preview_layout.addWidget(label, row, 1)
        preview_layout.setColumnStretch(1, 1)
        layout.addLayout(grid)
        layout.addWidget(preview)
        return box

    def _build_action_group(self) -> QWidget:
        box, layout = group("3. 执行")
        row = QHBoxLayout()
        row.setSpacing(8)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.start_button = button("开始处理", self._start_job, primary=True, width=120)
        self.cancel_button = button("取消", self._cancel_job, width=76)
        self.cancel_button.setEnabled(False)
        row.addWidget(self.progress_bar, 1)
        row.addWidget(self.start_button)
        row.addWidget(self.cancel_button)
        layout.addLayout(row)
        layout.addWidget(subtitle("处理在后台线程执行；进度与日志通过信号回传，GUI 线程不做重活。"))
        return box

    def _build_log_group(self) -> QWidget:
        box, layout = group("4. 运行日志")
        bar = QHBoxLayout()
        bar.addWidget(subtitle("所有步骤与错误都会写入这里，便于复盘。"), 1)
        bar.addWidget(button("复制日志", self._copy_log, width=84))
        bar.addWidget(button("清空日志", lambda: self.log_view.clear(), width=84))
        layout.addLayout(bar)
        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(2000)
        self.log_view.setMinimumHeight(96)
        layout.addWidget(self.log_view, 1)
        return box

    # -------------------------------------------------------------- 装配
    def _wire(self) -> None:
        self.byte_order_combo.currentIndexChanged.connect(lambda *_: self._refresh_preview())
        self.bit_swap_check.toggled.connect(lambda *_: self._refresh_preview())

    def _restore_state(self) -> None:
        self.advanced.set_expanded(bool(self._settings.get("advanced_expanded", False)))
        self.source_edit.setText(self._settings.get("source_path", ""))
        self.output_edit.setText(self._settings.get("output_dir", ""))
        self.base_name_edit.setText(self._settings.get("base_name", "download") or "download")
        self.toolchain_edit.setText(self._settings.get("toolchain", ""))
        self.overwrite_check.setChecked(bool(self._settings.get("overwrite", True)))
        self.bit_swap_check.setChecked(bool(self._settings.get("bit_swap", False)))
        self._select_data(self.mode_combo, self._settings.get("force_mode", "auto"))
        self._select_data(self.byte_order_combo, self._settings.get("byte_order", "standard"))
        self._refresh_preview()

    @staticmethod
    def _select_data(widget, value) -> None:
        index = widget.findData(value)
        if index >= 0:
            widget.setCurrentIndex(index)

    # -------------------------------------------------------------- 识别
    def _on_source_changed(self, text: str) -> None:
        self._settings["source_path"] = text
        self._detect_timer.start()

    def _on_advanced_toggled(self, expanded: bool) -> None:
        self._settings["advanced_expanded"] = bool(expanded)

    def _choose_source_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择输入文件", self.source_edit.text() or str(Path.home()))
        if path:
            self.source_edit.setText(path)

    def _choose_source_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择工程目录", self.source_edit.text() or str(Path.home()))
        if path:
            self.source_edit.setText(path)

    def _choose_toolchain(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择外部工具", str(Path.home()))
        if path:
            self.toolchain_edit.setText(path)

    def _choose_output_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择输出目录", self.output_edit.text() or str(Path.home()))
        if path:
            self.output_edit.setText(path)

    def _detect(self) -> None:
        source = self.source_edit.text().strip()
        if not source:
            self._candidates = []
            self.summary_card.set_summary(
                "等待选择输入", "选择工程目录或产物文件后自动识别，不需要手工填一串参数。"
            )
            return
        self._candidates = discover(
            source,
            SOURCE_SUFFIXES,
            max_depth=4,
            skip_names=("__pycache__", ".git", "build", "release", "dist", "xsim.dir"),
            skip_contains=("_bsp", "standalone_domain"),
            boosters=(("/impl_", 10), ("/boot/", 6), ("_incr_cfg", 8), ("download", -8)),
        )
        mode = self.mode_combo.currentData()
        mode_label = dict((key, label) for label, key in FORCE_MODES).get(mode, "自动识别")
        if self._candidates:
            best = self._candidates[0]
            title = f"已识别 {len(self._candidates)} 个候选 · {mode_label}"
            detail = f"首选：{best.label}（权重 {best.score}） | {summarize(self._candidates, limit=2)}"
        else:
            title = f"未识别到候选 · {mode_label}"
            detail = "请检查目录层级/后缀，或在高级微调中手动指定文件。"
        self.summary_card.set_summary(title, detail)
        self._log("INFO", detail)

    # -------------------------------------------------------------- 预览
    def _refresh_preview(self) -> None:
        output_dir = self.output_edit.text().strip()
        base = self.base_name_edit.text().strip() or "download"
        capacity = int(self.capacity_combo.currentData() or 0)
        capacity_text = f"{capacity:,} B" if capacity else "不限制"
        suffixes = (".bit", ".bin", ".update.bin", ".rpt")
        for index, label in enumerate(self.preview_labels):
            enabled = self.preview_checks[index].isChecked()
            if not enabled:
                label.setText("-")
                continue
            name = f"{base}{suffixes[index]}"
            location = str(Path(output_dir) / name) if output_dir else name
            label.setText(f"{location}   [{capacity_text}]")

    # -------------------------------------------------------------- 任务
    def _start_job(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        config = {
            "source": self.source_edit.text().strip(),
            "output_dir": self.output_edit.text().strip(),
            "base_name": self.base_name_edit.text().strip(),
            "mode": self.mode_combo.currentData(),
            "byte_order": self.byte_order_combo.currentData(),
            "bit_swap": self.bit_swap_check.isChecked(),
            "capacity": int(self.capacity_combo.currentData() or 0),
            "candidates": len(self._candidates),
        }
        self.progress_bar.setValue(0)
        self._set_running(True)
        self._worker = DemoPipelineWorker(config, self)
        self._worker.progress.connect(self._on_progress)
        self._worker.log_line.connect(lambda line: self._log("STEP", line))
        self._worker.finished_ok.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.cancelled.connect(self._on_cancelled)
        self._worker.start()

    def _cancel_job(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.request_cancel()
            self._log("WARN", "已请求取消，等待当前步骤退出。")
            self.cancel_button.setEnabled(False)

    def _on_progress(self, percent: int, message: str) -> None:
        self.progress_bar.setValue(int(percent))
        self.progress_bar.setFormat(f"{percent}% · {message}")

    def _on_finished(self, summary: dict) -> None:
        self._set_running(False)
        self._log("OK", f"演示流水线完成：耗时 {summary.get('elapsed')} s；{summary.get('note')}")
        self.progress_bar.setFormat("完成")

    def _on_failed(self, message: str) -> None:
        self._set_running(False)
        self._log("ERROR", f"任务失败：{message}")
        self.progress_bar.setFormat("失败")

    def _on_cancelled(self) -> None:
        self._set_running(False)
        self._log("WARN", "任务已取消；已产生的临时文件应由项目清理。")
        self.progress_bar.setFormat("已取消")

    def _set_running(self, running: bool) -> None:
        self.start_button.setEnabled(not running)
        self.cancel_button.setEnabled(running)
        for widget in (
            self.source_edit,
            self.source_file_btn,
            self.source_dir_btn,
            self.output_edit,
            self.output_browse_btn,
            self.base_name_edit,
            self.capacity_combo,
            self.mode_combo,
            self.byte_order_combo,
            self.toolchain_edit,
            self.toolchain_browse_btn,
            self.bit_swap_check,
            self.overwrite_check,
            *self.preview_checks,
        ):
            widget.setEnabled(not running)
        if running:
            self.progress_bar.setFormat("0%")

    def enable_demo(self) -> None:
        """无硬件/无输入演示：识别空输入并运行一次短流水线。"""
        self._detect()
        self._start_job()

    # -------------------------------------------------------------- 日志与生命周期
    def _log(self, level: str, message: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"{stamp} [{level}] {message}")

    def _copy_log(self) -> None:
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(self.log_view.toPlainText())
        self._log("INFO", "日志已复制到剪贴板。")

    def _persist(self) -> None:
        import sys

        root = (
            Path(sys.executable).resolve().parent
            if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parents[1]
        )
        data = dict(self._settings)
        data["advanced_expanded"] = self.advanced.is_expanded()
        data["source_path"] = self.source_edit.text().strip()
        data["output_dir"] = relativize(self.output_edit.text().strip(), root)
        data["base_name"] = self.base_name_edit.text().strip()
        data["force_mode"] = self.mode_combo.currentData()
        data["toolchain"] = relativize(self.toolchain_edit.text().strip(), root)
        data["byte_order"] = self.byte_order_combo.currentData()
        data["bit_swap"] = self.bit_swap_check.isChecked()
        data["overwrite"] = self.overwrite_check.isChecked()
        try:
            self._settings_path.parent.mkdir(parents=True, exist_ok=True)
            self._store.save(data)
        except OSError as exc:
            self._log("ERROR", f"配置保存失败：{exc}")

    def _stop_worker(self, timeout_ms: int = 3000) -> bool:
        worker = self._worker
        if worker is None:
            return True
        if worker.isRunning():
            worker.request_cancel()
        if not worker.wait(timeout_ms):
            self._log("ERROR", "后台线程未在限定时间内停止，已取消关闭。")
            return False
        self._worker = None
        return True

    def validation_state(self) -> dict:
        return {
            "layout": "toolbox",
            "candidates": len(self._candidates),
            "job_running": bool(self._worker is not None and self._worker.isRunning()),
            "workers_stopped": bool(self._shutdown_ok),
        }

    def shutdown(self) -> bool:
        self._detect_timer.stop()
        self._shutdown_ok = self._stop_worker()
        return self._shutdown_ok

    def closeEvent(self, event) -> None:
        self._persist()
        if not self.shutdown():
            event.ignore()
            return
        super().closeEvent(event)

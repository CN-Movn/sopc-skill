"""模式 A 黄金骨架：多页签测控工作台（锁定布局，只改协议槽位）。

布局锁定（详见 references/layout_patterns.md）：

    左主工作区 68%                          |  右侧全高收发记录 32%
    ┌ 设备连接（双行紧凑）                  |  ┌ 收发记录
    │ 状态摘要条 SummaryStrip（6~8 项）     |  │ 自动滚动 / 暂停 / 清空
    │ 附着式页签                            |  │ 导出 / 打开目录 / 过滤
    │  遥测监视 | 遥控指令 | 原始报文 | 日志 |
    └───────────────────────────────────────┴─────────────────────────────
    底部状态栏：版本 | 状态 | RX | TX | 帧数 | generation

新项目只替换 `protocol.py`、`telemetry.py`、`commands.py`、`transport.py`、
`simulator.py` 五个槽位，并绑定摘要条/默认分组；不要重排上面的结构。
"""
from __future__ import annotations

import time
from collections import deque
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import protocol, simulator, telemetry
from .command_page import CommandPage
from .commands import COMMANDS
from .config import APP_ID, APP_NAME, APP_VERSION, DEFAULT_BAUDRATE, DEFAULT_LAYOUT, PLOT_CYCLES
from .raw_page import RawPage
from .recording import CaptureEntry, CaptureRecorder
from .serial_worker import available_ports
from .settings_store import SettingsStore, app_config_path
from .telemetry_groups import ALL_GROUP, TelemetryGroups, default_groups
from .telemetry_history import SeriesHistory, SeriesMeta
from .telemetry_page import TelemetryPage, criteria_from_settings
from .telemetry_plot_window import TelemetryPlotWindow
from .traffic_panel import TrafficEntry, TrafficPanel
from .transport import SerialTransportWorker, TransportWorker, create_transport
from .widgets import (
    ChannelIndicator,
    SummaryMetric,
    SummaryStrip,
    button,
    combo,
    group,
    subtitle,
)
from .window_chrome import FramelessWindow

DEFAULT_SETTINGS: dict = {
    "schema_version": 1,
    "plot_fields": [],
    "plot_channel": 0,
    "telemetry_groups": {},
    "criteria": {},
    "log_directory": "",
}

_PLOT_COLORS = ("#0b57d0", "#0d7a6f", "#7b61ff", "#e37400", "#188038", "#b3261e")

PLOT_METAS = tuple(
    SeriesMeta(
        key=field.key,
        group=field.group,
        code=field.code,
        name=field.name,
        unit=field.unit,
        is_enum=field.enums is not None,
        color=_PLOT_COLORS[index % len(_PLOT_COLORS)],
    )
    for index, field in enumerate(telemetry.FIELDS)
)


class WorkbenchWindow(FramelessWindow):
    """模式 A 主窗口；只做装配、状态机与线程边界，不做协议解析。"""

    def __init__(
        self,
        *,
        settings_path: Path | None = None,
        transport_factory: Callable[[str, QWidget | None], TransportWorker] = create_transport,
    ) -> None:
        super().__init__(f"{APP_NAME} {APP_VERSION}")
        self.resize(1500, 920)
        self.setMinimumSize(1260, 780)

        self._settings_path = settings_path or app_config_path(APP_ID)
        self._store = SettingsStore(self._settings_path, DEFAULT_SETTINGS)
        self._settings = self._store.load()
        self._factory = transport_factory
        self._transport: TransportWorker | SerialTransportWorker | None = None
        self._recorder: CaptureRecorder | None = None
        self._recorder_overflow_reported = False
        self._parser = protocol.FrameParser()
        self._generation = 0
        self._connected = False
        self._connecting = False
        self._active_mode = "demo"
        self._last_error = ""
        self._shutdown_ok = False
        self._rx = 0
        self._tx = 0
        self._frame_times: deque[float] = deque(maxlen=64)
        self._last_rx = 0.0
        self._last_readings = []
        self._plot_fields: list[str] = []
        self._plot_window: TelemetryPlotWindow | None = None
        self._demo_cycle = 0
        self._stale = False
        self._log_dir = self._resolve_log_dir()

        self._freshness_timer = QTimer(self)
        self._freshness_timer.setInterval(500)
        self._freshness_timer.timeout.connect(self._on_freshness_tick)

        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._on_poll_once)

        self._build_ui()
        self._restore_state()
        self._update_enabled()
        self._update_summary([], stale=True)
        self._log("INFO", "模式 A 黄金骨架启动：默认演示设备，不打开任何硬件。")

    # -------------------------------------------------------------- 构建
    def _resolve_log_dir(self) -> Path:
        configured = str(self._settings.get("log_directory", "") or "").strip()
        if configured:
            return Path(configured)
        return self._settings_path.parent / "logs"

    def _build_ui(self) -> None:
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)

        work = QWidget()
        work.setMinimumWidth(820)
        work_layout = QVBoxLayout(work)
        work_layout.setContentsMargins(0, 0, 0, 0)
        work_layout.setSpacing(8)
        work_layout.addWidget(self._build_connection())
        self.summary_strip = SummaryStrip(max_items=len(telemetry.SUMMARY_METRICS))
        work_layout.addWidget(self.summary_strip)
        work_layout.addWidget(self._build_workspace(), 1)
        self.splitter.addWidget(work)

        self.traffic_panel = TrafficPanel(log_directory=self._log_dir)
        self.traffic_panel.setMinimumWidth(460)
        self.splitter.addWidget(self.traffic_panel)
        self.splitter.setStretchFactor(0, 17)
        self.splitter.setStretchFactor(1, 8)
        self.splitter.setSizes([1020, 480])
        self.content_layout.addWidget(self.splitter, 1)
        self.content_layout.addWidget(self._build_status_bar())

    def _build_connection(self) -> QWidget:
        # 双行紧凑连接框：严禁改成贯穿整窗的单行长条。
        box, layout = group("设备连接")
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        self.device_combo = combo(
            [("演示设备（无硬件）", "demo"), ("项目设备（待接入）", "project")]
        )
        self.mode_combo = combo([("主通道", "main"), ("备用通道", "aux")])
        bauds = sorted({9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600, 1000000, 2000000, DEFAULT_BAUDRATE})
        self.baud_combo = combo([(str(value), value) for value in bauds])
        index = self.baud_combo.findData(DEFAULT_BAUDRATE)
        if index >= 0:
            self.baud_combo.setCurrentIndex(index)
        self.refresh_button = button("刷新", self._refresh_devices, width=76)
        self.connect_button = button("连接", self._connect, primary=True, width=88)
        self.disconnect_button = button("断开", self._disconnect, width=76)
        self.channel_lamp = ChannelIndicator()

        grid.addWidget(QLabel("设备"), 0, 0)
        grid.addWidget(self.device_combo, 0, 1)
        grid.addWidget(QLabel("通道"), 0, 2)
        grid.addWidget(self.mode_combo, 0, 3)
        grid.addWidget(self.refresh_button, 0, 4)
        grid.setColumnStretch(5, 1)

        grid.addWidget(QLabel("参数"), 1, 0)
        grid.addWidget(self.baud_combo, 1, 1)
        grid.addWidget(self.connect_button, 1, 2)
        grid.addWidget(self.disconnect_button, 1, 3)
        status_row = QHBoxLayout()
        status_row.setContentsMargins(0, 0, 0, 0)
        status_row.setSpacing(6)
        self.connection_label = QLabel("未连接")
        self.connection_label.setProperty("muted", True)
        status_row.addWidget(self.channel_lamp)
        status_row.addWidget(self.connection_label)
        status_row.addStretch(1)
        grid.addLayout(status_row, 1, 4, 1, 2)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        layout.addLayout(grid)
        return box

    def _build_workspace(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("workspacePanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 6, 10, 10)
        layout.setSpacing(0)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("workspaceTabs")
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.tabBar().setExpanding(False)
        self.tabs.tabBar().setCursor(Qt.CursorShape.PointingHandCursor)

        self.telemetry_page = TelemetryPage(
            fields=telemetry.FIELDS,
            groups=default_groups(telemetry.DEFAULT_GROUPS, [f.key for f in telemetry.FIELDS]),
            criteria={},
        )
        self.command_page = CommandPage(COMMANDS)
        self.raw_page = RawPage()
        self.tabs.addTab(self.telemetry_page, "遥测监视")
        self.tabs.addTab(self.command_page, "遥控指令")
        self.tabs.addTab(self.raw_page, "原始报文调试")
        self.tabs.addTab(self._build_log_page(), "任务日志")
        layout.addWidget(self.tabs)
        return panel

    def _build_log_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(6)
        toolbar = QHBoxLayout()
        toolbar.addWidget(subtitle("人工操作、连接状态与错误原因都会写入这里。"), 1)
        toolbar.addWidget(button("清空", lambda: self.log_view.clear()))
        layout.addLayout(toolbar)
        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(2000)
        layout.addWidget(self.log_view, 1)
        return page

    def _build_status_bar(self) -> QWidget:
        bar = QWidget()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(2, 4, 2, 0)
        layout.setSpacing(16)
        self.version_label = QLabel(f"{APP_NAME} {APP_VERSION}")
        self.status_label = QLabel("状态：就绪")
        self.rx_label = QLabel("RX 0")
        self.tx_label = QLabel("TX 0")
        self.frames_label = QLabel("帧数 0")
        self.generation_label = QLabel("generation 0")
        for widget in (
            self.version_label,
            self.status_label,
            self.rx_label,
            self.tx_label,
            self.frames_label,
            self.generation_label,
        ):
            layout.addWidget(widget)
        layout.addStretch(1)
        return bar

    # -------------------------------------------------------------- 装配
    def _wire(self) -> None:
        self.telemetry_page.message.connect(lambda text: self._log("INFO", text))
        self.telemetry_page.groups_changed.connect(self._persist)
        self.telemetry_page.criteria_changed.connect(self._persist)
        self.telemetry_page.plot_requested.connect(self._open_plot_window)
        self.telemetry_page.open_logs_requested.connect(self._open_logs)
        self.telemetry_page.poll_once_requested.connect(self._on_poll_once)
        self.telemetry_page.poll_toggled.connect(self._on_poll_toggled)
        self.command_page.frame_ready.connect(self._send_frame)
        self.command_page.message.connect(lambda text: self._log("INFO", text))
        self.raw_page.frame_ready.connect(self._send_frame)
        self.raw_page.message.connect(lambda text: self._log("INFO", text))
        self.traffic_panel.message.connect(lambda text: self._log("WARN", text))

    def _restore_state(self) -> None:
        known = [field.key for field in telemetry.FIELDS]
        groups = TelemetryGroups.from_settings(
            self._settings.get("telemetry_groups"),
            known_fields=known,
            defaults=telemetry.DEFAULT_GROUPS,
        )
        self.telemetry_page.groups = groups
        self.telemetry_page.refresh_group_options()
        self.telemetry_page._apply_group_filter()
        criteria = criteria_from_settings(self._settings.get("criteria"))
        self.telemetry_page.set_criteria(criteria)
        self._plot_fields = [
            key for key in self._settings.get("plot_fields", []) if key in {m.key for m in PLOT_METAS}
        ]
        self._history = SeriesHistory(PLOT_CYCLES, PLOT_METAS)
        self._wire()

    # -------------------------------------------------------------- 连接
    def enable_demo(self, stream: bool = True) -> None:
        self.device_combo.setCurrentIndex(0)
        self._connect(stream=stream)

    def _refresh_devices(self) -> None:
        current = self.device_combo.currentData()
        ports = available_ports()
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        self.device_combo.addItem("演示设备（无硬件）", "demo")
        for port in ports:
            self.device_combo.addItem(f"串口 {port}", f"serial:{port}")
        self.device_combo.addItem("项目设备（自定义总线）", "project")
        index = self.device_combo.findData(current)
        self.device_combo.setCurrentIndex(index if index >= 0 else 0)
        self.device_combo.blockSignals(False)
        if ports:
            self._log("INFO", f"刷新设备：发现串口 {', '.join(ports)}")
        else:
            self._log("INFO", "刷新设备：未发现串口，可使用演示设备或接入自定义 transport 槽位。")

    def _connect(self, stream: bool = True) -> None:
        if self._connected or self._connecting or self._transport is not None:
            if self._transport is not None and not self._connected and not self._connecting:
                self._log("ERROR", "上一条传输线程尚未退出，无法重新连接。")
            return
        mode = str(self.device_combo.currentData() or "demo")
        if mode == "project":
            self._log("WARN", "未接入真实设备：请实现 transport 槽位后在此建立连接。")
            self._set_status("未接入真实设备")
            return
        is_serial = mode.startswith("serial:")
        transport_mode = "serial" if is_serial else ("demo" if stream else "manual")
        settings: dict = {
            "mode": transport_mode,
            "baud": int(self.baud_combo.currentData() or DEFAULT_BAUDRATE),
        }
        if is_serial:
            settings["port"] = mode.split(":", 1)[1]
        self._active_mode = transport_mode
        self._last_error = ""
        self._generation += 1
        self._connecting = True
        self._parser = protocol.FrameParser()
        self._transport = self._factory(transport_mode, self)
        self._transport.opened.connect(self._on_opened)
        self._transport.closed.connect(self._on_closed)
        self._transport.received.connect(self._on_received)
        self._transport.sent.connect(self._on_sent)
        self._transport.error.connect(self._on_error)
        self._transport.start()
        if not self._transport.request_open(settings, generation=self._generation):
            self._log("ERROR", "连接命令入队失败（队列已满）")
            self._connecting = False
            self._transport.shutdown()
            self._transport = None
            return
        self._start_recorder()
        self._set_status("连接中…")
        self.connection_label.setText("连接中…")
        self._update_enabled()

    def _on_opened(self, generation: int) -> None:
        if generation != self._generation:
            return
        self._connected = True
        self._connecting = False
        self._rx = self._tx = 0
        self._frame_times.clear()
        self._last_rx = 0.0
        self._stale = True
        label = "串口通道已连接" if self._active_mode == "serial" else "演示通道已连接"
        self.channel_lamp.set_online(True, label)
        self.connection_label.setText(label)
        self._set_status(label)
        self.generation_label.setText(f"generation {self._generation}")
        self._freshness_timer.start()
        self._log("OK", f"已连接（{label}）；generation={self._generation}")
        self._update_enabled()

    def _on_closed(self, generation: int) -> None:
        if generation != self._generation:
            return
        self._log("INFO", "传输通道已关闭")
        if self._connected or self._connecting:
            reason = self._last_error or "连接已断开（通道关闭）"
            self._handle_unexpected_close(reason)

    def _handle_unexpected_close(self, reason: str) -> None:
        self._freshness_timer.stop()
        self._poll_timer.stop()
        self.telemetry_page.set_polling_active(False)
        self.command_page.reset_pending(reason)
        self.command_page.set_work_mode(None)
        self.raw_page.stop_periodic()
        self._connected = False
        self._connecting = False
        self._generation += 1
        if self._transport is not None:
            if self._transport.shutdown(1000):
                self._transport = None
        self._close_recorder()
        self._last_rx = 0.0
        self._stale = True
        self._parser.reset()
        self.channel_lamp.set_online(False, reason)
        self.connection_label.setText("未连接")
        self._set_status(reason)
        self.generation_label.setText(f"generation {self._generation}")
        self._update_summary([], stale=True)
        self._update_enabled()

    def _disconnect(self) -> bool:
        if not self._connected and not self._connecting and self._transport is None:
            return True
        self._freshness_timer.stop()
        self._poll_timer.stop()
        self.telemetry_page.set_polling_active(False)
        self.command_page.reset_pending("已断开连接")
        self.command_page.set_work_mode(None)
        self.raw_page.stop_periodic()
        self._connected = False
        self._connecting = False
        self._generation += 1
        stopped = True
        if self._transport is not None:
            self._transport.request_close()
            stopped = self._transport.shutdown(3000)
            if stopped:
                self._transport = None
            else:
                self._log("ERROR", "传输线程未在 3 秒内停止")
        recorder_ok = self._close_recorder()
        self._last_rx = 0.0
        self._stale = True
        self._parser.reset()
        self.channel_lamp.set_online(False, "未连接")
        self.connection_label.setText("未连接")
        self._set_status("已断开；定时器与在途请求已清理")
        self.generation_label.setText(f"generation {self._generation}")
        self._update_summary([], stale=True)
        self._log("INFO", "已断开；旧 generation 的迟到回调将被丢弃。")
        self._update_enabled()
        return stopped and recorder_ok

    def _on_error(self, generation: int, message: str) -> None:
        if generation != self._generation:
            return
        self._last_error = message
        self._log("ERROR", f"传输错误：{message}")
        self._set_status(f"传输错误：{message}")

    # -------------------------------------------------------------- 收发
    def _on_received(self, generation: int, data: bytes) -> None:
        if generation != self._generation or not self._connected:
            return
        for frame in self._parser.feed(data):
            self._dispatch_frame(frame)

    def _on_sent(self, generation: int, frame: bytes) -> None:
        if generation != self._generation:
            return
        self._tx += 1
        self._record_traffic("TX", frame, self._describe_frame(frame, outgoing=True))
        self._update_counters()

    def _dispatch_frame(self, frame: protocol.Frame) -> None:
        now = time.time()
        if frame.kind == protocol.KIND_TELEMETRY:
            words = [
                int.from_bytes(frame.payload[index:index + 2], "little")
                for index in range(0, len(frame.payload) - 1, 2)
            ]
            readings = telemetry.decode(words, self.telemetry_page.criteria)
            self._rx += 1
            self._last_rx = time.monotonic()
            self._frame_times.append(self._last_rx)
            self._last_readings = readings
            self._stale = False
            self._history_record(readings, now)
            self.telemetry_page.update_readings(readings, stale=False)
            self._update_summary(readings, stale=False)
            mode_reading = next((r for r in readings if r.key == "work_mode"), None)
            if mode_reading is not None:
                self.command_page.set_work_mode(int(mode_reading.raw), mode_reading.display)
            self._record_traffic(
                "RX", frame.encode(), f"遥测 · {len(readings)} 字段", severity="info"
            )
            self._update_counters()
            return
        if frame.kind == protocol.KIND_ACK and len(frame.payload) >= 2:
            self._rx += 1
            code, result = frame.payload[0], frame.payload[1]
            self.command_page.on_ack(code, result)
            state = "成功" if result == 0 else f"错误码 {result}"
            command_name = next(
                (command.name for command in COMMANDS if command.code == code),
                f"0x{code:02X}",
            )
            if result == 0:
                self._set_status(f"{command_name} 已确认（设备执行成功）")
            else:
                self._set_status(f"{command_name} 被拒绝（错误码 {result}）")
            self._record_traffic("RX", frame.encode(), f"应答 cmd=0x{code:02X} {state}")
            self._log("INFO" if result == 0 else "WARN", f"设备应答：指令 0x{code:02X} {state}")
            self._update_counters()
            return
        self._record_traffic(
            "RX", frame.encode(), f"未识别帧 kind=0x{frame.kind:02X}", severity="warning"
        )

    def _history_record(self, readings, timestamp: float) -> None:
        channel = 1 if self.mode_combo.currentData() == "aux" else 0
        grouped: dict[str, list[tuple[str, float, str, str]]] = {}
        for reading in readings:
            grouped.setdefault(reading.field.group, []).append(
                (reading.key, reading.value, reading.display, reading.severity)
            )
        for group_name, items in grouped.items():
            self._history.record(channel, group_name, items, timestamp)
        if self._plot_window is not None and self._plot_window.isVisible():
            self._plot_window.mark_dirty()

    def _send_frame(self, frame: bytes, label: str) -> None:
        if not self._connected or self._transport is None:
            self._set_status("未连接：无法发送")
            self._log("WARN", f"{label} 未发送：未连接")
            self.raw_page.stop_periodic()
            if label.startswith("指令 "):
                self.command_page.on_send_rejected("当前未连接，指令未发送。")
            return
        if self._transport.send(frame):
            self._set_status(f"{label} 已发出；等待应答")
            self._log("INFO", f"{label} 已提交发送（{len(frame)} 字节）")
        else:
            self._set_status(f"{label} 发送失败：命令队列已满")
            self._log("ERROR", f"{label} 发送失败：命令队列已满")
            self.raw_page.stop_periodic()
            if label.startswith("指令 "):
                self.command_page.on_send_rejected("发送命令队列已满，指令未发出。")

    def _record_traffic(
        self,
        direction: str,
        payload: bytes,
        summary: str,
        *,
        severity: str = "info",
    ) -> None:
        channel = str(self.mode_combo.currentData() or "main")
        entry = TrafficEntry(
            timestamp=time.time(),
            direction=direction,
            channel=channel,
            payload=payload,
            summary=summary,
            severity=severity,
        )
        self.traffic_panel.append(entry)
        if self._recorder is not None and self.traffic_panel.current_filter().accepts(entry):
            accepted = self._recorder.put(
                CaptureEntry(
                    timestamp=entry.timestamp,
                    direction="RX" if direction == "RX" else "TX",
                    channel=channel,
                    payload=payload,
                    decoded={"summary": summary},
                )
            )
            if not accepted and not self._recorder_overflow_reported:
                self._recorder_overflow_reported = True
                self._log("ERROR", f"后台记录失败：{self._recorder.error or '写入队列已满'}")

    def _describe_frame(self, frame: bytes, *, outgoing: bool = False) -> str:
        try:
            parsed = protocol.FrameParser().feed(frame)
        except Exception:  # noqa: BLE001 - 仅用于摘要
            return "原始报文"
        if not parsed:
            return "原始报文"
        item = parsed[0]
        if item.kind == protocol.KIND_COMMAND:
            return f"指令 cmd=0x{item.payload[0]:02X}" if item.payload else "指令"
        return f"{'发送' if outgoing else '接收'} kind=0x{item.kind:02X}"

    # -------------------------------------------------------------- 摘要与状态
    def _on_freshness_tick(self) -> None:
        if not self._connected:
            return
        age = time.monotonic() - self._last_rx if self._last_rx else 999.0
        stale = age > 1.5
        if stale and not self._stale:
            self._stale = True
            self.telemetry_page.update_readings(self._last_readings, stale=True)
            self._set_status("数据陈旧：超过 1.5 s 未收到遥测帧")
        elif not stale and self._stale:
            self._stale = False
        self._update_summary(self._last_readings, stale=stale)

    def _update_summary(self, readings, *, stale: bool) -> None:
        by_key = {reading.key: reading for reading in readings}
        rate = self._frame_rate()
        age_ms = int((time.monotonic() - self._last_rx) * 1000) if self._last_rx else 0
        metrics: list[SummaryMetric] = []
        for spec in telemetry.SUMMARY_METRICS:
            severity = "ok"
            unit = spec.unit
            if spec.source == "@link":
                if not self._connected:
                    value, severity = "离线", "stale"
                elif stale:
                    value, severity = "陈旧", "stale"
                else:
                    value, severity = "在线", "success"
            elif spec.source == "@rate":
                value = f"{rate:.1f}"
            elif spec.source == "@stale":
                value = str(age_ms)
                severity = "stale" if stale else "ok"
            else:
                reading = by_key.get(spec.source)
                if reading is None:
                    value, severity, unit = "-", "stale", ""
                else:
                    value, unit = self._summary_value(reading)
                    severity = reading.severity if not stale else "stale"
            metrics.append(SummaryMetric(spec.label, value, unit, severity))
        self.summary_strip.set_metrics(metrics)

    @staticmethod
    def _summary_value(reading) -> tuple[str, str]:
        field = reading.field
        if field.enums is not None:
            return reading.display, ""
        text = f"{reading.value:.{field.decimals}f}" if field.decimals else f"{reading.value:.0f}"
        return text, field.unit

    def _frame_rate(self) -> float:
        now = time.monotonic()
        while self._frame_times and now - self._frame_times[0] > 2.0:
            self._frame_times.popleft()
        if len(self._frame_times) < 2:
            return 0.0
        span = max(0.001, self._frame_times[-1] - self._frame_times[0])
        return (len(self._frame_times) - 1) / span

    def _update_counters(self) -> None:
        self.rx_label.setText(f"RX {self._rx}")
        self.tx_label.setText(f"TX {self._tx}")
        self.frames_label.setText(f"帧数 {self._rx}")

    # -------------------------------------------------------------- 记录
    def _start_recorder(self) -> None:
        self._close_recorder()
        self._recorder_overflow_reported = False
        try:
            self._recorder = CaptureRecorder(self._log_dir, prefix="traffic")
        except OSError as exc:
            self._recorder = None
            self._log("ERROR", f"无法创建记录文件：{exc}")

    def _close_recorder(self) -> bool:
        ok = True
        if self._recorder is not None:
            ok = self._recorder.close()
            if not ok:
                self._log("ERROR", "记录线程未正常关闭")
            self._recorder = None
        return ok

    def _open_logs(self) -> None:
        self.traffic_panel.open_log_directory()

    # -------------------------------------------------------------- 波形
    def _open_plot_window(self) -> None:
        first_open = self._plot_window is None
        if self._plot_window is None:
            self._plot_window = TelemetryPlotWindow(
                self._history,
                initial_fields=self._plot_fields,
                initial_channel=1 if self.mode_combo.currentData() == "aux" else 0,
                group=self.window_group,
                app_version=APP_VERSION,
                on_fields_changed=self._save_plot_fields,
            )
        if first_open:
            self._plot_window.move(self.x() + 40, self.y() + 40)
        self._plot_window.set_channel(1 if self.mode_combo.currentData() == "aux" else 0)
        self._plot_window.show()
        self._plot_window.raise_()
        self._plot_window.activateWindow()

    def _save_plot_fields(self, fields: list[str]) -> None:
        self._plot_fields = list(fields)
        self._persist()

    # -------------------------------------------------------------- 配置与生命周期
    def _persist(self) -> None:
        data = dict(self._settings)
        data["plot_fields"] = list(self._plot_fields)
        data["plot_channel"] = 1 if self.mode_combo.currentData() == "aux" else 0
        data["log_directory"] = str(self._log_dir)
        data.update(self.telemetry_page.settings())
        try:
            self._settings_path.parent.mkdir(parents=True, exist_ok=True)
            self._store.save(data)
        except OSError as exc:
            self._log("ERROR", f"配置保存失败：{exc}")

    def _log(self, level: str, message: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"{stamp} [{level}] {message}")

    def _set_status(self, text: str) -> None:
        self.status_label.setText(f"状态：{text}")

    def _update_enabled(self) -> None:
        idle = not self._connected and not self._connecting
        self.connect_button.setEnabled(idle)
        self.disconnect_button.setEnabled(self._connected)
        for widget in (self.device_combo, self.mode_combo, self.baud_combo, self.refresh_button):
            widget.setEnabled(idle)
        self.telemetry_page.set_polling_enabled(self._connected)

    def _on_poll_once(self) -> None:
        if not self._connected:
            return
        if self._active_mode in ("demo", "manual"):
            self.demo_step()
            return
        # 请求-应答型真实设备协议：按项目协议发送查询帧，默认复用查询状态帧。
        frame = protocol.encode_frame(protocol.KIND_COMMAND, 0, bytes([0x06]))
        self._send_frame(frame, "遥测查询")

    def _on_poll_toggled(self, active: bool, interval_ms: int) -> None:
        if active and self._connected:
            self._poll_timer.start(max(100, int(interval_ms)))
            self._on_poll_once()
        else:
            self._poll_timer.stop()

    # -------------------------------------------------------------- 演示/测试入口
    def demo_step(self) -> None:
        """注入一帧确定性遥测，供 offscreen 测试与人工演示使用。"""
        if not self._connected:
            return
        self._demo_cycle += 1
        frame = simulator.telemetry_frame(self._demo_cycle, self._demo_cycle & 0xFF)
        self._on_received(self._generation, frame)

    def demo_ack(self, command_code: int, result: int = 0) -> None:
        if not self._connected:
            return
        self._on_received(self._generation, simulator.ack_frame(command_code, result))

    def validation_state(self) -> dict:
        return {
            "layout": "workbench",
            "connected": self._connected,
            "readings": len(self._last_readings),
            "frames": self._rx,
            "workers_stopped": bool(self._shutdown_ok),
        }

    def shutdown(self) -> bool:
        self._freshness_timer.stop()
        if self._plot_window is not None:
            self._plot_window.close()
            self._plot_window = None
        stopped = self._disconnect()
        self._shutdown_ok = stopped and self._transport is None and self._close_recorder()
        return self._shutdown_ok

    def closeEvent(self, event) -> None:
        self._persist()
        if not self.shutdown():
            self._set_status("传输线程未在限定时间内停止，已取消关闭")
            event.ignore()
            return
        super().closeEvent(event)


MainWindow = WorkbenchWindow


if DEFAULT_LAYOUT == "toolbox":
    # 模式 B：单窗体工具台。bootstrap --layout toolbox 生成的项目走这里。
    from .toolbox_window import ToolboxWindow as MainWindow  # noqa: E402
else:
    MainWindow = WorkbenchWindow

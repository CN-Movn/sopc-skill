"""模式 A 的遥控指令页：左指令列表 + 右参数表格 + 报文预览 + 发送结果。

固定交互：

- 参数必须用表格承载（`PixelGrid` 内嵌 QSpinBox/QComboBox），不得散铺成空白表单；
- 参数模板保存/加载为 JSON，换项目只改 commands 槽位；
- 报文预览实时反映参数，复制按钮复制完整帧 HEX；
- 发送结果区分"已下发（等待应答）"与"设备确认/拒绝"，并提示非幂等指令不自动重发。
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from . import protocol
from .commands import CommandSpec, build_payload, default_values, parse_param_value, validate
from .table_view import GridTableWidget, TablePane, style_table
from .widgets import DropdownComboBox, StableSpinBox, button, group, mono_label, set_cell_editor, subtitle


class CommandPage(QWidget):
    frame_ready = Signal(bytes, str)
    message = Signal(str)

    def __init__(self, commands: Sequence[CommandSpec], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.commands = list(commands)
        self._editors: dict[str, QWidget] = {}
        self._last_values: dict[str, dict[str, Any]] = {}
        self._current_key: str | None = None
        self._seq = 0
        self._work_mode: int | None = None
        self._work_mode_label = ""
        self._pending_code: int | None = None
        self._pending_name = ""
        self._pending_timeout_ms = 3000
        self._ack_timer = QTimer(self)
        self._ack_timer.setSingleShot(True)
        self._ack_timer.timeout.connect(self._on_ack_timeout)
        self._build_ui()
        if self.commands:
            self.select_command(self.commands[0].key)

    # -------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self._build_sidebar())
        layout.addWidget(self._build_detail(), 1)

    def _build_sidebar(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("commandSidebar")
        panel.setFixedWidth(230)
        box = QVBoxLayout(panel)
        box.setContentsMargins(8, 8, 8, 8)
        box.setSpacing(6)
        caption = QLabel("指令列表")
        caption.setProperty("sectionTitle", True)
        box.addWidget(caption)
        self.command_list = QListWidget()
        self.command_list.setObjectName("commandList")
        self.command_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        for command in self.commands:
            item = QListWidgetItem(command.name)
            item.setData(Qt.ItemDataRole.UserRole, command.key)
            item.setToolTip(command.description)
            self.command_list.addItem(item)
        self.command_list.currentRowChanged.connect(self._on_command_changed)
        box.addWidget(self.command_list, 1)
        self.command_hint = subtitle("选择指令后填写参数；模板可保存为 JSON。")
        box.addWidget(self.command_hint)
        return panel

    def _build_detail(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        params_box, params_layout = group("参数")
        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)
        self.description_label = subtitle("")
        toolbar.addWidget(self.description_label, 1)
        self.save_template_button = button("保存模板", self.save_template, width=84)
        self.load_template_button = button("加载模板", self.load_template, width=84)
        self.copy_button = button("复制报文", self.copy_frame, width=84)
        for widget in (self.save_template_button, self.load_template_button, self.copy_button):
            toolbar.addWidget(widget)
        params_layout.addLayout(toolbar)

        self.mode_hint = QLabel("")
        self.mode_hint.setObjectName("modeHint")
        self.mode_hint.setProperty("compatible", "true")
        self.mode_hint.setWordWrap(True)
        self.mode_hint.hide()
        params_layout.addWidget(self.mode_hint)

        self.param_table = style_table(
            GridTableWidget(), row_height=30, font=QFont("Microsoft YaHei UI", 9), stretch_last=True
        )
        self.param_table.setObjectName("paramTable")
        self.param_table.setColumnCount(4)
        self.param_table.setHorizontalHeaderLabels(("参数", "值", "单位 / 范围", "说明"))
        self.param_table.verticalHeader().hide()
        header = self.param_table.horizontalHeader()
        for index, width in enumerate((110, 150, 120)):
            header.resizeSection(index, width)
        self.param_pane = TablePane(self.param_table)
        params_layout.addWidget(self.param_pane, 1)
        layout.addWidget(params_box, 0)

        preview_box, preview_layout = group("报文预览")
        preview_row = QHBoxLayout()
        preview_row.setSpacing(6)
        self.length_label = mono_label("0 字节")
        preview_row.addWidget(self.length_label)
        preview_row.addStretch(1)
        preview_layout.addLayout(preview_row)
        self.preview = QPlainTextEdit()
        self.preview.setObjectName("hexView")
        self.preview.setReadOnly(True)
        self.preview.setFixedHeight(72)
        preview_layout.addWidget(self.preview)
        layout.addWidget(preview_box, 0)
        layout.addStretch(1)

        result_row = QHBoxLayout()
        result_row.setSpacing(8)
        self.result_card = QWidget()
        self.result_card.setObjectName("resultCard")
        self.result_card.setProperty("resultState", "waiting")
        card_layout = QHBoxLayout(self.result_card)
        card_layout.setContentsMargins(10, 7, 10, 7)
        self.result_badge = QLabel("待发送")
        self.result_badge.setObjectName("resultBadge")
        self.result_badge.setProperty("resultState", "waiting")
        self.result_detail = QLabel("参数校验通过后即可下发。")
        self.result_detail.setObjectName("resultDetail")
        self.result_detail.setWordWrap(True)
        card_layout.addWidget(self.result_badge)
        card_layout.addWidget(self.result_detail, 1)
        result_row.addWidget(self.result_card, 1)
        self.send_button = button("发送指令", self.send, primary=True, width=120)
        result_row.addWidget(self.send_button)
        layout.addLayout(result_row)

        safety = subtitle("发送成功只代表链路已发出；设备确认以应答帧为准，非幂等指令不会自动重发。")
        layout.addWidget(safety)
        return panel

    # -------------------------------------------------------------- 指令与参数
    def current_command(self) -> CommandSpec | None:
        item = self.command_list.currentItem()
        if item is None:
            return None
        key = item.data(Qt.ItemDataRole.UserRole)
        for command in self.commands:
            if command.key == key:
                return command
        return None

    def select_command(self, key: str) -> None:
        for row in range(self.command_list.count()):
            item = self.command_list.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == key:
                self.command_list.setCurrentRow(row)
                return

    def _on_command_changed(self, row: int) -> None:
        if self._current_key and self._editors:
            self._last_values[self._current_key] = dict(self.values())
        command = self.current_command()
        if command is None:
            self._current_key = None
            return
        self._current_key = command.key
        self.description_label.setText(command.description)
        self._last_values[command.key] = self._last_values.get(command.key) or default_values(command)
        self._rebuild_param_table(command, self._last_values[command.key])
        self._update_mode_hint()
        self._refresh_preview()

    def set_work_mode(self, mode: int | None, label: str = "") -> None:
        self._work_mode = mode
        self._work_mode_label = label
        self._update_mode_hint()

    def _update_mode_hint(self) -> None:
        command = self.current_command()
        if command is None or not command.allowed_modes:
            self.mode_hint.hide()
            return
        allowed = ", ".join(str(mode) for mode in command.allowed_modes)
        if self._work_mode is None:
            compatible = True
            text = f"模式约束：允许模式 [{allowed}]（当前工作模式尚未上报）"
        elif self._work_mode in command.allowed_modes:
            compatible = True
            current_text = self._work_mode_label or str(self._work_mode)
            text = f"模式检查通过：当前「{current_text}」允许发送该指令。"
        else:
            compatible = False
            current_text = self._work_mode_label or str(self._work_mode)
            text = f"模式不匹配：当前「{current_text}」，该指令仅允许在模式 [{allowed}] 下发送。"
        self.mode_hint.setText(text)
        state = "true" if compatible else "false"
        if self.mode_hint.property("compatible") != state:
            self.mode_hint.setProperty("compatible", state)
            self.mode_hint.style().unpolish(self.mode_hint)
            self.mode_hint.style().polish(self.mode_hint)
        self.mode_hint.show()

    def _rebuild_param_table(self, command: CommandSpec, values: Mapping[str, Any]) -> None:
        self._editors = {}
        self.param_table.clearSpans()
        self.param_table.clearContents()
        self.param_table.setRowCount(0)
        self.param_table.setRowCount(max(1, len(command.params)))
        if not command.params:
            self.param_table.setSpan(0, 0, 1, 4)
            from PySide6.QtWidgets import QTableWidgetItem

            self.param_table.setItem(0, 0, QTableWidgetItem("该指令无参数"))
            self.param_table.setRowHeight(0, 30)
            self._resize_param_table()
            return
        for row, param in enumerate(command.params):
            self._set_text(row, 0, param.name)
            raw_val = values.get(param.key, param.default)
            if param.kind == "hex16":
                try:
                    value = parse_param_value(param, raw_val)
                    initial_text = f"0x{value & 0xFFFF:04X}"
                except (TypeError, ValueError):
                    initial_text = str(raw_val) if raw_val is not None else ""
                editor: QWidget = QLineEdit(initial_text)
                editor.setPlaceholderText("0x0000")
                editor.textChanged.connect(self._refresh_preview)
            else:
                try:
                    value = parse_param_value(param, raw_val)
                except (TypeError, ValueError):
                    value = int(param.default)
                if param.kind == "enum":
                    editor = DropdownComboBox()
                    for label, option in param.options:
                        editor.addItem(label, option)
                    index = editor.findData(value)
                    editor.setCurrentIndex(index if index >= 0 else 0)
                    editor.currentIndexChanged.connect(self._refresh_preview)
                else:
                    editor = StableSpinBox()
                    editor.setRange(param.minimum, param.maximum)
                    editor.setSingleStep(param.step)
                    editor.setValue(max(param.minimum, min(param.maximum, value)))
                    editor.valueChanged.connect(self._refresh_preview)
            self._editors[param.key] = editor
            set_cell_editor(self.param_table, row, 1, editor)
            if param.kind == "enum":
                range_text = " / ".join(label for label, _ in param.options)
                note_default = "枚举选择"
            elif param.kind == "hex16":
                range_text = f"0x{param.minimum:04X}~0x{param.maximum:04X}"
                note_default = "16 位 HEX"
            else:
                range_text = f"{param.unit} {param.minimum}~{param.maximum}".strip()
                note_default = f"步进 {param.step}"
            note_text = param.note or note_default
            if param.position:
                note_text = f"[{param.position}] {note_text}"
            self._set_text(row, 2, range_text)
            self._set_text(row, 3, note_text)
        self._resize_param_table()

    def _resize_param_table(self) -> None:
        header_height = self.param_table.horizontalHeader().sizeHint().height()
        rows = max(1, self.param_table.rowCount())
        rows_height = sum(max(30, self.param_table.rowHeight(r)) for r in range(rows))
        self.param_pane.setFixedHeight(min(380, header_height + rows_height + 16))

    def _set_text(self, row: int, column: int, text: str) -> None:
        from PySide6.QtWidgets import QTableWidgetItem

        item = QTableWidgetItem(text)
        item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        self.param_table.setItem(row, column, item)

    def values(self) -> dict[str, Any]:
        command = self.current_command()
        if command is None:
            return {}
        result: dict[str, Any] = {}
        for param in command.params:
            editor = self._editors.get(param.key)
            if isinstance(editor, QComboBox):
                result[param.key] = int(editor.currentData())
            elif isinstance(editor, QSpinBox):
                result[param.key] = int(editor.value())
            elif isinstance(editor, QLineEdit):
                try:
                    result[param.key] = parse_param_value(param, editor.text())
                except ValueError:
                    result[param.key] = editor.text()
        return result

    def apply_values(self, key: str, values: Mapping[str, Any]) -> None:
        self.select_command(key)
        command = self.current_command()
        if command is None:
            return
        param_map = {param.key: param for param in command.params}
        merged = default_values(command)
        ignored: list[str] = []
        for item_key, item_value in values.items():
            param = param_map.get(item_key)
            if param is None:
                ignored.append(item_key)
                continue
            try:
                parsed = parse_param_value(param, item_value)
            except (TypeError, ValueError):
                ignored.append(item_key)
                continue
            merged[item_key] = parsed
        self._last_values[command.key] = merged
        self._rebuild_param_table(command, merged)
        self._refresh_preview()
        if ignored:
            self.message.emit(f"模板中有无效或未定义字段已忽略：{', '.join(ignored)}")

    # -------------------------------------------------------------- 帧
    def build_frame(self) -> bytes | None:
        command = self.current_command()
        if command is None:
            return None
        try:
            payload = build_payload(command, self.values())
        except ValueError:
            return None
        return protocol.encode_frame(protocol.KIND_COMMAND, self._seq & 0xFF, payload)

    def _refresh_preview(self, *args) -> None:
        command = self.current_command()
        frame = self.build_frame()
        if frame is None:
            problems = validate(command, self.values()) if command is not None else ["未选择指令"]
            self.preview.setPlainText("参数不合法：" + "；".join(problems))
            self.length_label.setText("0 字节")
            return
        self.preview.setPlainText(" ".join(f"{byte:02X}" for byte in frame))
        self.length_label.setText(f"{len(frame)} 字节")

    def copy_frame(self) -> None:
        frame = self.build_frame()
        if frame is None:
            self.message.emit("参数不合法，无法复制报文")
            return
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(" ".join(f"{byte:02X}" for byte in frame))
        self.message.emit("报文已复制到剪贴板")

    # -------------------------------------------------------------- 结果
    def set_result(self, state: str, badge: str, detail: str) -> None:
        for widget in (self.result_card, self.result_badge):
            widget.setProperty("resultState", state)
            widget.style().unpolish(widget)
            widget.style().polish(widget)
        self.result_badge.setText(badge)
        self.result_detail.setText(detail)

    def send(self) -> None:
        command = self.current_command()
        if command is None:
            self.message.emit("未选择指令")
            return
        problems = validate(command, self.values())
        if problems:
            self.set_result("error", "参数不合法", "；".join(problems))
            self.message.emit("参数校验失败：" + "；".join(problems))
            return
        frame = self.build_frame()
        if frame is None:
            self.set_result("error", "编码失败", "请检查协议槽位的 build_payload 实现。")
            return
        self._last_values[command.key] = dict(self.values())
        self._seq = (self._seq + 1) & 0xFF
        self._refresh_preview()
        self._pending_code = command.code
        self._pending_name = command.name
        self._pending_timeout_ms = max(200, int(command.ack_timeout_ms))
        self._ack_timer.start(self._pending_timeout_ms)
        self.set_result("waiting", "已下发", f"指令 {command.name} 已发出，等待设备应答…")
        self.frame_ready.emit(frame, f"指令 {command.name}")

    def on_ack(self, command_code: int, result: int) -> None:
        command = self.current_command()
        if self._pending_code is not None:
            if command_code != self._pending_code:
                return
            name = self._pending_name or (command.name if command and command.code == command_code else f"0x{command_code:02X}")
            self._ack_timer.stop()
            self._pending_code = None
        else:
            if command is None or command.code != command_code:
                return
            if self.result_badge.property("resultState") == "warning":
                return
            name = command.name
        if result == 0:
            self.set_result("success", "设备确认", f"指令 {name} 执行成功。")
        else:
            self.set_result("error", "设备拒绝", f"指令 {name} 返回错误码 {result}。")

    def on_send_rejected(self, reason: str) -> None:
        self._ack_timer.stop()
        self._pending_code = None
        self._pending_name = ""
        self.set_result("error", "未发送", reason)

    def _on_ack_timeout(self) -> None:
        if self._pending_code is None:
            return
        name = self._pending_name or f"0x{self._pending_code:02X}"
        timeout = self._pending_timeout_ms
        self._pending_code = None
        self.set_result(
            "warning",
            "应答超时",
            f"指令 {name} 在 {timeout} ms 内未收到设备应答；若非幂等指令，请先通过遥测核对执行状态再手动决定是否重发。",
        )
        self.message.emit(f"指令 {name} 应答超时（{timeout} ms）")

    def reset_pending(self, reason: str = "") -> None:
        was_waiting = self._pending_code is not None or self.result_badge.property("resultState") == "waiting"
        self._ack_timer.stop()
        self._pending_code = None
        self._pending_name = ""
        if was_waiting:
            self.set_result(
                "waiting",
                "待发送",
                reason or "参数校验通过后即可下发。",
            )

    # -------------------------------------------------------------- 模板
    def save_template(self) -> None:
        command = self.current_command()
        if command is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "保存参数模板",
            str(Path.home() / f"command_{command.key}.json"),
            "JSON (*.json)",
        )
        if not path:
            return
        payload = {"command": command.key, "values": self.values(), "saved_at": time.time()}
        try:
            Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as exc:
            self.message.emit(f"模板保存失败：{exc}")
            return
        self.message.emit(f"参数模板已保存：{path}")

    def load_template(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "加载参数模板", str(Path.home()), "JSON (*.json)"
        )
        if not path:
            return
        try:
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self.message.emit(f"模板读取失败：{exc}")
            return
        key = payload.get("command")
        values = payload.get("values")
        if not isinstance(key, str) or not isinstance(values, dict):
            self.message.emit("模板格式不正确")
            return
        if not any(command.key == key for command in self.commands):
            self.message.emit(f"模板对应的指令不存在：{key}")
            return
        self.apply_values(key, values)
        self.message.emit(f"参数模板已加载：{path}")

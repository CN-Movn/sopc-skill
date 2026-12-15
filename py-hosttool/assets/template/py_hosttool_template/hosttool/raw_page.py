"""模式 A 的原始报文调试页：HEX 输入、手动发送、拆包解析预览。"""

from __future__ import annotations

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from . import protocol
from .widgets import button, group, spin_box, subtitle


def parse_hex_text(text: str) -> bytes:
    compact = "".join(text.split())
    if not compact:
        raise ValueError("输入为空")
    if len(compact) % 2:
        raise ValueError("HEX 字符数必须为偶数")
    try:
        return bytes.fromhex(compact)
    except ValueError as exc:
        raise ValueError("包含非十六进制字符") from exc


class RawPage(QWidget):
    frame_ready = Signal(bytes, str)
    message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._wrap_seq = 0
        self._periodic_timer = QTimer(self)
        self._periodic_timer.timeout.connect(self._on_periodic_tick)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        send_box, send_layout = group("手动发送")
        self.input_edit = QPlainTextEdit()
        self.input_edit.setObjectName("hexView")
        self.input_edit.setPlaceholderText("输入 HEX，例如：AA 55 20 00 02 00 03 00 00 xx xx")
        self.input_edit.setFixedHeight(96)
        send_layout.addWidget(self.input_edit)
        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.send_button = button("发送原始帧", self.send_raw, primary=True, width=110)
        self.wrap_button = button("按协议封帧", self.wrap_protocol_frame, width=104)
        self.clear_button = button("清空", self.input_edit.clear, width=72)
        actions.addWidget(self.send_button)
        actions.addWidget(self.wrap_button)
        actions.addWidget(self.clear_button)
        actions.addSpacing(8)
        actions.addWidget(QLabel("定时"))
        self.period_spin = spin_box(100, 60000, 1000, suffix=" ms", width=98)
        self.periodic_button = button("定时发送", self._toggle_periodic, width=92)
        self.periodic_button.setCheckable(True)
        actions.addWidget(self.period_spin)
        actions.addWidget(self.periodic_button)
        actions.addStretch(1)
        send_layout.addLayout(actions)
        send_layout.addWidget(
            subtitle("原始发送绕过参数校验；仅用于调试，危险指令请使用遥控指令页。")
        )
        layout.addWidget(send_box)

        parse_box, parse_layout = group("拆包与解析预览")
        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)
        toolbar.addWidget(QLabel("校验通过后按帧显示 kind / seq / payload。"))
        toolbar.addStretch(1)
        self.parse_button = button("解析当前输入", self.parse_input, width=120)
        toolbar.addWidget(self.parse_button)
        parse_layout.addLayout(toolbar)
        self.result_view = QPlainTextEdit()
        self.result_view.setObjectName("hexView")
        self.result_view.setReadOnly(True)
        self.result_view.setPlaceholderText("解析结果")
        parse_layout.addWidget(self.result_view, 1)
        layout.addWidget(parse_box, 1)

    def payload(self) -> bytes:
        return parse_hex_text(self.input_edit.toPlainText())

    def wrap_protocol_frame(self) -> bytes | None:
        """把当前输入的载荷字节按协议封帧并自动补算 CRC。"""
        try:
            raw_payload = self.payload()
        except ValueError as exc:
            self.message.emit(f"封帧失败：{exc}")
            return None
        try:
            frame = protocol.encode_frame(protocol.KIND_COMMAND, self._wrap_seq, raw_payload)
        except ValueError as exc:
            self.message.emit(f"封帧失败：{exc}")
            return None
        self._wrap_seq = (self._wrap_seq + 1) & 0xFF
        self.input_edit.setPlainText(" ".join(f"{byte:02X}" for byte in frame))
        self.parse_input()
        self.message.emit(f"已按协议封帧并补算 CRC（{len(frame)} 字节）")
        return frame

    def send_raw(self) -> None:
        try:
            data = self.payload()
        except ValueError as exc:
            self.message.emit(f"发送失败：{exc}")
            return
        self.frame_ready.emit(data, "原始报文")
        self.message.emit(f"原始帧已提交：{len(data)} 字节")

    def _toggle_periodic(self, checked: bool) -> None:
        if checked:
            try:
                self.payload()
            except ValueError as exc:
                self.stop_periodic()
                self.message.emit(f"定时发送未启动：{exc}")
                return
            self._periodic_timer.start(int(self.period_spin.value()))
            self.period_spin.setEnabled(False)
            self.periodic_button.setText("停止定时")
            self._on_periodic_tick()
        else:
            self.stop_periodic()

    def _on_periodic_tick(self) -> None:
        try:
            data = self.payload()
        except ValueError as exc:
            self.stop_periodic()
            self.message.emit(f"定时发送已停止：{exc}")
            return
        self.frame_ready.emit(data, "原始定时报文")

    def stop_periodic(self) -> None:
        self._periodic_timer.stop()
        self.period_spin.setEnabled(True)
        self.periodic_button.blockSignals(True)
        self.periodic_button.setChecked(False)
        self.periodic_button.setText("定时发送")
        self.periodic_button.blockSignals(False)

    def parse_input(self) -> list[protocol.Frame]:
        try:
            data = self.payload()
        except ValueError as exc:
            self.result_view.setPlainText(f"解析失败：{exc}")
            return []
        parser = protocol.FrameParser()
        frames = parser.feed(data)
        lines = []
        for index, frame in enumerate(frames, start=1):
            payload = " ".join(f"{byte:02X}" for byte in frame.payload)
            lines.append(
                f"#{index} kind=0x{frame.kind:02X} seq={frame.seq} "
                f"len={len(frame.payload)} payload={payload or '(空)'}"
            )
        if not lines:
            lines.append("未解析到完整帧（可能是半帧、噪声或 CRC 错误）")
        lines.append(
            f"缓存丢弃 {parser.dropped_bytes} 字节，CRC/长度错误 {parser.crc_errors} 次"
        )
        self.result_view.setPlainText("\n".join(lines))
        return frames

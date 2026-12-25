"""传输槽位：硬件通道线程适配器（当前为演示实现）。

**这是新项目需要按协议/接口重写的 5 个槽位之一**。串口、CAN、网口实现都应遵循
同一契约：

- `request_open(settings, generation=...)` / `request_close()` / `send(frame_bytes)` 只入队，不阻塞 GUI；
- 结果通过 signals 返回，并携带 `generation`，GUI 丢弃旧连接的迟到回调；
- 由 GUI 传入当前 `generation` 时以传入值为准，避免新建 worker 内部自增与 GUI 错位；
- `shutdown()` 有界等待线程退出，失败返回 False；
- 线程内不得触碰 QWidget；句柄只在 `run()` 中创建、读写、关闭。
"""
from __future__ import annotations

import queue
import threading
import time

import serial
from PySide6.QtCore import QThread, Signal

from . import protocol, simulator

_COMMAND_QUEUE_SIZE = 128


class TransportWorker(QThread):
    opened = Signal(int)
    closed = Signal(int)
    received = Signal(int, bytes)
    sent = Signal(int, bytes)
    error = Signal(int, str)

    FRAME_INTERVAL_S = 0.2
    TICK_S = 0.02

    def __init__(self, mode: str = "demo", parent=None) -> None:
        super().__init__(parent)
        self.mode = mode
        self._controls: queue.SimpleQueue[tuple[str, int, object]] = queue.SimpleQueue()
        self._sends: queue.Queue[tuple[int, bytes]] = queue.Queue(
            maxsize=_COMMAND_QUEUE_SIZE
        )
        self._stop = threading.Event()
        self._generation = 0

    # ------------------------------------------------------------ 公共接口
    def request_open(
        self, settings: dict | None = None, *, generation: int | None = None
    ) -> bool:
        # GUI 驱动连接时使用显式传入的 generation；独立调用方未传入时才自增。
        self._generation = int(generation) if generation is not None else self._generation + 1
        self._controls.put(("open", self._generation, settings or {}))
        return True

    def request_close(self) -> bool:
        self._controls.put(("close", self._generation, None))
        return True

    def send(self, frame: bytes) -> bool:
        try:
            self._sends.put_nowait((self._generation, bytes(frame)))
            return True
        except queue.Full:
            return False

    def shutdown(self, timeout_ms: int = 3000) -> bool:
        self._stop.set()
        self._controls.put(("quit", self._generation, None))
        if self.isRunning() and not self.wait(timeout_ms):
            return False
        return True

    def _drain_sends(self) -> None:
        while True:
            try:
                self._sends.get_nowait()
            except queue.Empty:
                return

    # ------------------------------------------------------------ 线程主体
    def run(self) -> None:
        is_open = False
        generation = self._generation
        cycle = 0
        seq = 0
        next_frame = time.monotonic()
        while not self._stop.is_set():
            while not self._stop.is_set():
                try:
                    kind, req_gen, payload = self._controls.get_nowait()
                except queue.Empty:
                    break
                if kind == "open":
                    self._drain_sends()
                    generation = req_gen
                    is_open = True
                    cycle = 0
                    next_frame = time.monotonic()
                    self.opened.emit(generation)
                elif kind == "close":
                    self._drain_sends()
                    if is_open:
                        is_open = False
                        self.closed.emit(generation)
                    generation = req_gen
                elif kind == "quit":
                    self._drain_sends()
                    if is_open:
                        self.closed.emit(generation)
                    return

            if is_open:
                try:
                    send_gen, frame_bytes = self._sends.get(timeout=self.TICK_S)
                    if send_gen == generation:
                        self._handle_send(generation, frame_bytes)
                except queue.Empty:
                    pass
            else:
                time.sleep(self.TICK_S)

            if is_open and self.mode != "manual" and time.monotonic() >= next_frame:
                frame = simulator.telemetry_frame(cycle, seq)
                self.received.emit(generation, frame)
                cycle += 1
                seq = (seq + 1) & 0xFF
                next_frame = time.monotonic() + self.FRAME_INTERVAL_S
        if is_open:
            self.closed.emit(generation)

    def _handle_send(self, generation: int, frame: bytes) -> None:
        self.sent.emit(generation, frame)
        try:
            frames = protocol.FrameParser().feed(frame)
        except Exception as exc:  # noqa: BLE001 - 统一走 error 信号
            self.error.emit(generation, f"发送帧解析失败：{exc}")
            return
        for parsed in frames:
            if parsed.kind == protocol.KIND_COMMAND and parsed.payload:
                self.received.emit(generation, simulator.ack_frame(parsed.payload[0], 0))


class SerialTransportWorker(QThread):
    """模式 A 开箱可用的串口传输适配器，保持与 TransportWorker 完全一致的信号与 generation 契约。"""

    opened = Signal(int)
    closed = Signal(int)
    received = Signal(int, bytes)
    sent = Signal(int, bytes)
    error = Signal(int, str)

    TICK_S = 0.02

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._controls: queue.SimpleQueue[tuple[str, int, object]] = queue.SimpleQueue()
        self._sends: queue.Queue[tuple[int, bytes]] = queue.Queue(maxsize=_COMMAND_QUEUE_SIZE)
        self._stop = threading.Event()
        self._generation = 0

    def request_open(
        self, settings: dict | None = None, *, generation: int | None = None
    ) -> bool:
        # 与 TransportWorker 保持同一契约：显式 generation 优先，未传入时才自增。
        self._generation = int(generation) if generation is not None else self._generation + 1
        self._controls.put(("open", self._generation, dict(settings or {})))
        return True

    def request_close(self) -> bool:
        self._controls.put(("close", self._generation, None))
        return True

    def send(self, frame: bytes) -> bool:
        try:
            self._sends.put_nowait((self._generation, bytes(frame)))
            return True
        except queue.Full:
            return False

    def shutdown(self, timeout_ms: int = 3000) -> bool:
        self._stop.set()
        self._controls.put(("quit", self._generation, None))
        if self.isRunning() and not self.wait(timeout_ms):
            return False
        return True

    def run(self) -> None:
        port_handle: serial.Serial | None = None
        generation = self._generation

        def close_port(emit_closed: bool) -> None:
            nonlocal port_handle
            if port_handle is None:
                return
            handle = port_handle
            port_handle = None
            try:
                handle.close()
            except Exception as exc:  # noqa: BLE001
                self.error.emit(generation, f"关闭串口失败：{exc}")
            if emit_closed:
                self.closed.emit(generation)

        def drain_sends() -> None:
            while True:
                try:
                    self._sends.get_nowait()
                except queue.Empty:
                    return

        while not self._stop.is_set():
            while not self._stop.is_set():
                try:
                    kind, req_gen, payload = self._controls.get_nowait()
                except queue.Empty:
                    break
                if kind == "quit":
                    drain_sends()
                    close_port(emit_closed=port_handle is not None)
                    return
                if kind == "close":
                    drain_sends()
                    close_port(emit_closed=True)
                    generation = req_gen
                elif kind == "open":
                    drain_sends()
                    close_port(emit_closed=False)
                    generation = req_gen
                    cfg = payload if isinstance(payload, dict) else {}
                    port_name = str(cfg.get("port", "") or "")
                    if not port_name:
                        self.error.emit(generation, "未指定串口端口名")
                        self.closed.emit(generation)
                        continue
                    try:
                        port_handle = serial.Serial(
                            port=port_name,
                            baudrate=int(cfg.get("baudrate", cfg.get("baud", 115200))),
                            bytesize=int(cfg.get("bytesize", 8)),
                            stopbits=float(cfg.get("stopbits", 1.0)),
                            parity=str(cfg.get("parity", "N")),
                            rtscts=bool(cfg.get("rtscts", False)),
                            timeout=self.TICK_S,
                            write_timeout=0.5,
                        )
                        port_handle.reset_input_buffer()
                        self.opened.emit(generation)
                    except Exception as exc:  # noqa: BLE001
                        self.error.emit(generation, f"打开串口失败：{exc}")
                        self.closed.emit(generation)

            while not self._stop.is_set():
                try:
                    send_gen, frame = self._sends.get_nowait()
                except queue.Empty:
                    break
                if send_gen != generation:
                    continue
                if port_handle is None or not port_handle.is_open:
                    self.error.emit(generation, "串口未打开，无法发送")
                    continue
                try:
                    written = port_handle.write(frame)
                    if written != len(frame):
                        raise serial.SerialException(f"部分写入 {written}/{len(frame)} 字节")
                    self.sent.emit(generation, frame)
                except Exception as exc:  # noqa: BLE001
                    self.error.emit(generation, f"串口发送失败：{exc}")
                    drain_sends()
                    close_port(emit_closed=True)
                    break

            if port_handle is not None and port_handle.is_open:
                try:
                    waiting = port_handle.in_waiting
                    chunk = port_handle.read(max(1, waiting))
                    if chunk:
                        self.received.emit(generation, bytes(chunk))
                except Exception as exc:  # noqa: BLE001
                    self.error.emit(generation, f"串口读取失败：{exc}")
                    drain_sends()
                    close_port(emit_closed=True)
            else:
                time.sleep(self.TICK_S)

        drain_sends()
        close_port(emit_closed=port_handle is not None)


def create_transport(mode: str = "demo", parent=None) -> TransportWorker | SerialTransportWorker:
    """工厂入口；支持 demo/manual 模拟通道与标准 serial 串口，自定义总线可在此替换。"""
    if mode == "serial":
        return SerialTransportWorker(parent=parent)
    return TransportWorker(mode=mode, parent=parent)

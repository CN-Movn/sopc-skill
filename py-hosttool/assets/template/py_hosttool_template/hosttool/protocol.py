"""协议槽位：帧编解码、流式拆包与 CRC。

**这是新项目需要按协议重写的 5 个槽位之一**，当前实现是一套通用演示帧：

    AA 55 | kind(1) | seq(1) | length(2, LE) | payload(length) | crc16(2, LE)

CRC 为 CRC-16/CCITT-FALSE（poly 0x1021, init 0xFFFF, 不反射, xorout 0），
覆盖 kind/seq/length/payload。替换时保持 `Frame`、`encode_frame`、`FrameParser.feed`
三个公开接口不变，GUI 与测试即可继续工作。
"""
from __future__ import annotations

from dataclasses import dataclass

SOF = b"\xAA\x55"
KIND_TELEMETRY = 0x10
KIND_COMMAND = 0x20
KIND_ACK = 0x30

HEADER_SIZE = 6
CRC_SIZE = 2
MAX_PAYLOAD = 512
MAX_BUFFER = 8192


def crc16_ccitt(data: bytes, init: int = 0xFFFF) -> int:
    """CRC-16/CCITT-FALSE；与常见 MCU 实现一致，便于 golden vector 对齐。"""
    crc = init
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


@dataclass(frozen=True)
class Frame:
    kind: int
    seq: int
    payload: bytes

    def encode(self) -> bytes:
        return encode_frame(self.kind, self.seq, self.payload)


def encode_frame(kind: int, seq: int, payload: bytes) -> bytes:
    if not 0 <= kind <= 0xFF:
        raise ValueError("kind must be one byte")
    if not 0 <= seq <= 0xFF:
        raise ValueError("seq must be one byte")
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("payload too long")
    body = bytes([kind & 0xFF, seq & 0xFF]) + len(payload).to_bytes(2, "little") + bytes(payload)
    crc = crc16_ccitt(body)
    return SOF + body + crc.to_bytes(2, "little")


class FrameParser:
    """流式拆包：处理噪声前缀、半帧、粘包、坏 CRC 与缓存上限。"""

    def __init__(self, max_payload: int = MAX_PAYLOAD, max_buffer: int = MAX_BUFFER) -> None:
        if max_payload <= 0 or max_buffer < max_payload:
            raise ValueError("invalid parser limits")
        self.max_payload = int(max_payload)
        self.max_buffer = int(max_buffer)
        self.crc_errors = 0
        self.dropped_bytes = 0
        self._buffer = bytearray()

    def reset(self) -> None:
        self._buffer.clear()

    def feed(self, data: bytes) -> list[Frame]:
        if data:
            self._buffer.extend(data)
        frames: list[Frame] = []
        while True:
            start = self._buffer.find(SOF)
            if start < 0:
                # 保留最后一个字节，避免把 SOF 的前半截丢掉。
                if len(self._buffer) > 1:
                    self.dropped_bytes += len(self._buffer) - 1
                    del self._buffer[:-1]
                break
            if start > 0:
                self.dropped_bytes += start
                del self._buffer[:start]
            if len(self._buffer) < HEADER_SIZE:
                break
            length = int.from_bytes(self._buffer[4:6], "little")
            if length > self.max_payload:
                self.crc_errors += 1
                del self._buffer[:2]
                continue
            total = HEADER_SIZE + length + CRC_SIZE
            if len(self._buffer) < total:
                break
            body = bytes(self._buffer[2:HEADER_SIZE + length])
            crc_received = int.from_bytes(self._buffer[HEADER_SIZE + length:total], "little")
            if crc16_ccitt(body) != crc_received:
                self.crc_errors += 1
                del self._buffer[:2]
                continue
            frames.append(
                Frame(
                    kind=self._buffer[2],
                    seq=self._buffer[3],
                    payload=bytes(self._buffer[HEADER_SIZE:HEADER_SIZE + length]),
                )
            )
            del self._buffer[:total]
        if len(self._buffer) > self.max_buffer:
            overflow = len(self._buffer) - self.max_buffer
            self.dropped_bytes += overflow
            del self._buffer[:overflow]
        return frames

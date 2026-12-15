"""仿真槽位：无硬件时生成确定性的遥测与应答帧。

**这是新项目需要按协议重写的 5 个槽位之一**，也是 `--demo` 与 offscreen 测试的
数据源。要求：不访问硬件、不依赖随机种子、同一 cycle 输出稳定。
"""
from __future__ import annotations

import math

from . import protocol, telemetry

U16 = 0xFFFF


def _raw(value: float, field: telemetry.TelemetryField) -> int:
    raw = round((value - field.offset) / field.scale)
    return max(0, min(U16, raw))


def telemetry_words(cycle: int) -> list[int]:
    phase = cycle / 10.0
    values = {
        "bus_voltage": 27.6 + 0.45 * math.sin(phase),
        "bus_current": 3.2 + 0.65 * math.sin(phase * 1.7),
        "board_temp": 41.0 + 1.6 * math.sin(phase * 0.31),
        "link_state": 1,
        "work_mode": 1,
        "rx_frames": cycle,
        "crc_errors": 1 if cycle % 97 == 0 else 0,
        "uptime_s": cycle * 2,
    }
    return [_raw(values[field.key], field) for field in telemetry.FIELDS]


def telemetry_payload(cycle: int) -> bytes:
    payload = bytearray()
    for value in telemetry_words(cycle):
        payload.extend(int(value).to_bytes(2, "little"))
    return bytes(payload)


def telemetry_frame(cycle: int, seq: int) -> bytes:
    return protocol.encode_frame(protocol.KIND_TELEMETRY, seq & 0xFF, telemetry_payload(cycle))


def ack_frame(command_code: int, result: int = 0) -> bytes:
    return protocol.encode_frame(
        protocol.KIND_ACK, 0, bytes([command_code & 0xFF, result & 0xFF])
    )

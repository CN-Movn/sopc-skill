"""遥测槽位：字段表、解码、异常判据与摘要条映射。

**这是新项目需要按协议重写的 5 个槽位之一**。当前字段是演示用的通用量
（电压/电流/温度/链路/模式/计数），不含任何板卡型号或厂家协议字段。

替换约定：

- 保持 `TelemetryField` / `Reading` / `decode()` / `DEFAULT_GROUPS` /
  `SUMMARY_METRICS` 的公开形状；
- GUI 只消费 `decode()` 的结果与摘要映射，不直接解析字节；
- 字段 `key` 是配置持久化的稳定标识，改名需要迁移。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping


@dataclass(frozen=True)
class TelemetryField:
    key: str
    code: str
    name: str
    index: int
    unit: str = ""
    scale: float = 1.0
    offset: float = 0.0
    decimals: int = 2
    group: str = "快采"
    enums: Mapping[int, str] | None = None
    warn_low: float | None = None
    warn_high: float | None = None
    error_low: float | None = None
    error_high: float | None = None
    signed: bool = False


@dataclass(frozen=True)
class Criteria:
    warn_low: float | None = None
    warn_high: float | None = None
    error_low: float | None = None
    error_high: float | None = None


@dataclass(frozen=True)
class Reading:
    key: str
    field: TelemetryField
    raw: int
    value: float
    display: str
    severity: str = "ok"
    reason: str = ""
    unsampled: bool = False


FIELDS: tuple[TelemetryField, ...] = (
    TelemetryField("bus_voltage", "W1", "母线电压", 0, "V", 0.01, 0.0, 2, "快采",
                   warn_low=26.0, warn_high=29.0, error_low=24.0, error_high=31.0),
    TelemetryField("bus_current", "W2", "母线电流", 1, "A", 0.001, 0.0, 3, "快采",
                   warn_low=0.0, warn_high=6.0, error_low=-1.0, error_high=8.0),
    TelemetryField("board_temp", "W3", "板卡温度", 2, "℃", 0.1, -40.0, 1, "慢采",
                   warn_high=60.0, error_high=75.0),
    TelemetryField("link_state", "W4", "链路状态", 3, "", 1.0, 0.0, 0, "慢采",
                   enums={0: "离线", 1: "在线", 2: "降级"}),
    TelemetryField("work_mode", "W5", "工作模式", 4, "", 1.0, 0.0, 0, "状态",
                   enums={0: "待机", 1: "采集", 2: "自检", 3: "故障"}),
    TelemetryField("rx_frames", "W6", "接收帧数", 5, "", 1.0, 0.0, 0, "计数"),
    TelemetryField("crc_errors", "W7", "校验错误", 6, "", 1.0, 0.0, 0, "计数"),
    TelemetryField("uptime_s", "W8", "运行时间", 7, "s", 1.0, 0.0, 0, "计数"),
)

FIELD_MAP = {field.key: field for field in FIELDS}

DEFAULT_GROUPS: dict[str, tuple[str, ...]] = {
    "快采": ("bus_voltage", "bus_current"),
    "慢采": ("board_temp", "link_state"),
    "状态": ("work_mode",),
    "计数": ("rx_frames", "crc_errors", "uptime_s"),
}


@dataclass(frozen=True)
class SummaryMetricSpec:
    key: str
    label: str
    source: str
    unit: str = ""


# source 以 @ 开头表示由 GUI 计算的派生指标，其余为字段 key。
SUMMARY_METRICS: tuple[SummaryMetricSpec, ...] = (
    SummaryMetricSpec("link", "链路", "@link"),
    SummaryMetricSpec("mode", "工作模式", "work_mode"),
    SummaryMetricSpec("voltage", "母线电压", "bus_voltage"),
    SummaryMetricSpec("current", "母线电流", "bus_current"),
    SummaryMetricSpec("temp", "板卡温度", "board_temp"),
    SummaryMetricSpec("rate", "帧率", "@rate", "fps"),
    SummaryMetricSpec("errors", "校验错误", "crc_errors"),
    SummaryMetricSpec("stale", "数据年龄", "@stale", "ms"),
)


def default_criteria() -> dict[str, Criteria]:
    return {
        field.key: Criteria(field.warn_low, field.warn_high, field.error_low, field.error_high)
        for field in FIELDS
        if any(value is not None for value in (field.warn_low, field.warn_high,
                                               field.error_low, field.error_high))
    }


def format_value(field: TelemetryField, value: float) -> str:
    if field.enums is not None:
        label = field.enums.get(int(round(value)))
        if label is not None:
            return label
    text = f"{value:.{field.decimals}f}" if field.decimals else f"{value:.0f}"
    return f"{text} {field.unit}".strip()


def _classify(field: TelemetryField, value: float, criteria: Criteria | None) -> tuple[str, str]:
    rule = criteria or Criteria(field.warn_low, field.warn_high, field.error_low, field.error_high)
    if rule.error_low is not None and value < rule.error_low:
        return "error", "低于故障下限"
    if rule.error_high is not None and value > rule.error_high:
        return "error", "高于故障上限"
    if field.enums is not None and int(round(value)) not in field.enums:
        return "warning", "枚举未定义"
    if rule.warn_low is not None and value < rule.warn_low:
        return "warning", "低于预警下限"
    if rule.warn_high is not None and value > rule.warn_high:
        return "warning", "高于预警上限"
    return "ok", ""


def decode(
    words: Iterable[int],
    criteria: Mapping[str, Criteria] | None = None,
) -> list[Reading]:
    """把 16 位字数组解码为读数；字段索引越界时跳过而不是伪造 0。"""
    data = list(words)
    rules = dict(default_criteria())
    if criteria:
        rules.update(criteria)
    readings: list[Reading] = []
    for field in FIELDS:
        if field.index >= len(data):
            continue
        raw = int(data[field.index]) & 0xFFFF
        numeric_raw = raw - 0x10000 if (field.signed and raw >= 0x8000) else raw
        value = numeric_raw * field.scale + field.offset
        severity, reason = _classify(field, value, rules.get(field.key))
        readings.append(
            Reading(
                key=field.key,
                field=field,
                raw=raw,
                value=round(value, 6),
                display=format_value(field, value),
                severity=severity,
                reason=reason,
            )
        )
    return readings


def unsampled_readings() -> list[Reading]:
    """未收到遥测帧前返回全量字段定义占位行，便于离线核对协议位置与代号。"""
    return [
        Reading(
            key=field.key,
            field=field,
            raw=0,
            value=0.0,
            display="未采样",
            severity="stale",
            reason="等待采集",
            unsampled=True,
        )
        for field in FIELDS
    ]

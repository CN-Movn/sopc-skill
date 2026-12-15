"""有界遥测历史缓存：默认保留最近 120 个上报周期。

设计要点：

- 按 `(通道, 字段)` 保存 deque(maxlen=周期数)，内存上限可预测，不随时间增长；
- 周期号按 `(通道, 分组)` 独立累计，避免快采/慢采互相拉高；
- 只接受注册过的数值字段，枚举、文本、NaN/Inf 一律不进入绘图缓存；
- 记录时同时保存显示文本与严重度，供波形悬停读数和异常点高亮使用。
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
from typing import Iterable, Mapping, Sequence

DEFAULT_HISTORY_CYCLES = 120


@dataclass(frozen=True)
class SeriesMeta:
    """一个可绘图字段的静态描述；由项目按协议/寄存器事实构造。"""

    key: str
    group: str
    code: str
    name: str
    unit: str = ""
    is_enum: bool = False
    color: str = "#0b57d0"


@dataclass(frozen=True)
class SeriesPoint:
    cycle: int
    timestamp: float
    value: float
    display: str
    severity: str = "ok"


class SeriesHistory:
    """按通道保存最近 N 个周期的数值序列。"""

    def __init__(
        self,
        max_cycles: int = DEFAULT_HISTORY_CYCLES,
        fields: Iterable[SeriesMeta] = (),
    ) -> None:
        if max_cycles <= 0:
            raise ValueError("历史周期数必须大于 0")
        self.max_cycles = int(max_cycles)
        self._metas: dict[str, SeriesMeta] = {}
        self._cycles: dict[tuple[int, str], int] = {}
        self._series: dict[tuple[int, str], deque[SeriesPoint]] = {}
        for meta in fields:
            self.register(meta)

    # -------------------------------------------------------------- 字段
    def register(self, meta: SeriesMeta) -> None:
        if not meta.key:
            raise ValueError("字段 key 不能为空")
        self._metas[meta.key] = meta

    def metas(self, group: str | None = None, *, include_enums: bool = False) -> list[SeriesMeta]:
        result = []
        for meta in self._metas.values():
            if group is not None and meta.group != group:
                continue
            if not include_enums and meta.is_enum:
                continue
            result.append(meta)
        return result

    def meta(self, key: str) -> SeriesMeta | None:
        return self._metas.get(key)

    def groups(self) -> list[str]:
        seen: list[str] = []
        for meta in self._metas.values():
            if meta.group not in seen:
                seen.append(meta.group)
        return seen

    # -------------------------------------------------------------- 记录
    def record(
        self,
        channel: int,
        group: str,
        readings: Iterable[tuple[str, float | None, str, str]] | Mapping[str, tuple],
        timestamp: float,
    ) -> int:
        """记录一个上报周期，返回该通道该组的累计周期号。

        `readings` 既可以是 `(key, value, display, severity)` 序列，也可以是
        `{key: (value, display, severity)}` 映射。未知字段、布尔值、None 和非有限
        数值会被跳过，避免把"未采集"画成 0。
        """
        cycle_key = (int(channel), str(group))
        cycle = self._cycles.get(cycle_key, 0) + 1
        self._cycles[cycle_key] = cycle
        items = readings.items() if isinstance(readings, Mapping) else readings
        for item in items:
            key, value, display, severity = self._unpack(item)
            meta = self._metas.get(key)
            if meta is None or value is None or isinstance(value, bool):
                continue
            try:
                numeric = float(value)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(numeric):
                continue
            series_key = (int(channel), key)
            buffer = self._series.get(series_key)
            if buffer is None:
                buffer = deque(maxlen=self.max_cycles)
                self._series[series_key] = buffer
            buffer.append(
                SeriesPoint(
                    cycle=cycle,
                    timestamp=timestamp,
                    value=numeric,
                    display=display or f"{numeric:g}",
                    severity=severity or "ok",
                )
            )
        return cycle

    @staticmethod
    def _unpack(item) -> tuple[str, float | None, str, str]:
        values = tuple(item)
        if len(values) == 2:
            key, value = values
            return str(key), value, "", "ok"
        if len(values) == 3:
            key, value, display = values
            return str(key), value, str(display), "ok"
        key, value, display, severity = values[:4]
        return str(key), value, str(display), str(severity)

    # -------------------------------------------------------------- 查询
    def series(self, channel: int, key: str) -> list[SeriesPoint]:
        buffer = self._series.get((int(channel), key))
        return list(buffer) if buffer else []

    def cycle_count(self, channel: int, group: str) -> int:
        return self._cycles.get((int(channel), str(group)), 0)

    def sample_count(self, channel: int) -> int:
        return sum(
            len(buffer)
            for (current, _key), buffer in self._series.items()
            if current == int(channel)
        )

    def clear(self, channel: int | None = None) -> None:
        if channel is None:
            self._cycles.clear()
            self._series.clear()
            return
        for key in [key for key in self._cycles if key[0] == int(channel)]:
            del self._cycles[key]
        for key in [key for key in self._series if key[0] == int(channel)]:
            del self._series[key]


def plottable_metas(
    metas: Sequence[SeriesMeta],
    *,
    include_enums: bool = False,
    group: str | None = None,
) -> list[SeriesMeta]:
    """过滤出可绘图字段：默认排除枚举量，可选按分组过滤。"""
    return [
        meta
        for meta in metas
        if (include_enums or not meta.is_enum)
        and (group is None or meta.group == group)
    ]

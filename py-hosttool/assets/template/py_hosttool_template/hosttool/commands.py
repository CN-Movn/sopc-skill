"""指令槽位：指令表、参数约束、载荷编码与模板校验收敛。

**这是新项目需要按协议重写的 5 个槽位之一**。当前是演示指令（设置输出、启停、
清计数、自检、查询），参数范围与枚举都是通用示例。

替换约定：保持 `CommandSpec`/`ParamSpec`/`COMMANDS` 与
`validate()`/`build_payload()` 的公开形状，指令页与测试即可继续工作。
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Mapping


@dataclass(frozen=True)
class ParamSpec:
    key: str
    name: str
    kind: str  # "int" | "enum" | "hex16"
    minimum: int
    maximum: int
    step: int
    default: int
    unit: str = ""
    options: tuple[tuple[str, int], ...] = ()
    position: str = ""
    note: str = ""


@dataclass(frozen=True)
class CommandSpec:
    code: int
    key: str
    name: str
    description: str
    params: tuple[ParamSpec, ...] = ()
    allowed_modes: tuple[int, ...] | None = None
    ack_timeout_ms: int = 3000
    idempotent: bool = False


COMMANDS: tuple[CommandSpec, ...] = (
    CommandSpec(
        code=0x01,
        key="set_output",
        name="设置输出",
        description="配置输出使能、目标值与斜率；不可幂等，超时后需回读确认。",
        params=(
            ParamSpec("enable", "使能", "enum", 0, 1, 1, 1, "", (("关闭", 0), ("开启", 1))),
            ParamSpec("target", "目标值", "int", 0, 1000, 10, 500, "mV"),
            ParamSpec("slew", "斜率", "int", 1, 100, 1, 10, "mV/s"),
        ),
    ),
    CommandSpec(
        code=0x02,
        key="start_acq",
        name="启动采集",
        description="按周期启动数据采集。",
        params=(ParamSpec("period", "周期", "int", 10, 5000, 10, 200, "ms"),),
    ),
    CommandSpec(code=0x03, key="stop_acq", name="停止采集", description="停止周期采集。"),
    CommandSpec(code=0x04, key="clear_stats", name="清除计数", description="清零统计计数。"),
    CommandSpec(
        code=0x05,
        key="self_test",
        name="自检",
        description="触发一次自检并返回结果。",
        params=(
            ParamSpec("scope", "范围", "enum", 0, 2, 1, 0, "",
                      (("全部", 0), ("电源", 1), ("链路", 2))),
        ),
    ),
    CommandSpec(code=0x06, key="query_status", name="查询状态", description="读取当前状态。"),
)

COMMAND_MAP = {command.key: command for command in COMMANDS}
COMMAND_BY_CODE = {command.code: command for command in COMMANDS}


def default_values(command: CommandSpec) -> dict[str, Any]:
    return {param.key: param.default for param in command.params}


_HEX_PATTERN = re.compile(r"^(?:0[xX])?[0-9a-fA-F]+$")


def parse_param_value(param: ParamSpec, raw: Any) -> int:
    """统一解析 int / enum / hex16 参数值。"""
    if isinstance(raw, bool):
        raise ValueError("参数不能为布尔值")
    if param.kind == "hex16" and isinstance(raw, str):
        text = raw.strip()
        if not _HEX_PATTERN.fullmatch(text):
            raise ValueError("HEX 格式非法")
        return int(text, 16)
    if isinstance(raw, float):
        if not raw.is_integer():
            raise ValueError("参数必须为整数")
        return int(raw)
    if isinstance(raw, str):
        return int(raw.strip(), 10)
    if isinstance(raw, int):
        return raw
    raise ValueError("参数类型非法")


def validate(command: CommandSpec, values: Mapping[str, Any]) -> list[str]:
    problems: list[str] = []
    for param in command.params:
        raw = values.get(param.key, param.default)
        try:
            value = parse_param_value(param, raw)
        except (TypeError, ValueError):
            problems.append(f"{param.name} 格式非法")
            continue
        if param.kind == "enum":
            allowed = {option_value for _, option_value in param.options}
            if value not in allowed:
                problems.append(f"{param.name} 不在可选范围内")
            continue
        if value < param.minimum or value > param.maximum:
            if param.kind == "hex16":
                problems.append(
                    f"{param.name} 需在 0x{param.minimum:04X}~0x{param.maximum:04X}"
                )
            else:
                problems.append(
                    f"{param.name} 需在 {param.minimum}~{param.maximum}{param.unit}"
                )
    return problems


def build_payload(command: CommandSpec, values: Mapping[str, Any]) -> bytes:
    """演示编码：code(1) + 每个参数 2 字节小端；替换协议时改写本函数。"""
    problems = validate(command, values)
    if problems:
        raise ValueError("；".join(problems))
    payload = bytearray([command.code & 0xFF])
    for param in command.params:
        value = parse_param_value(param, values.get(param.key, param.default))
        payload.extend((value & 0xFFFF).to_bytes(2, "little"))
    return bytes(payload)


def decode_payload(payload: bytes) -> tuple[CommandSpec | None, dict[str, int]]:
    if not payload:
        return None, {}
    command = COMMAND_BY_CODE.get(payload[0])
    if command is None:
        return None, {}
    values: dict[str, int] = {}
    offset = 1
    for param in command.params:
        if offset + 2 > len(payload):
            break
        values[param.key] = int.from_bytes(payload[offset:offset + 2], "little")
        offset += 2
    return command, values

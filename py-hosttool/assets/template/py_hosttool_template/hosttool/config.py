"""应用身份与项目级默认值。

业务字段、协议常量、寄存器表、设备默认端口都不属于模板；生成工程后应在项目层
按用户确认的 source of truth 建立，而不是修改本文件的默认值来"猜"。
"""
from __future__ import annotations

from .version import APP_NAME, APP_VERSION, EXE_NAME

# 平台启动器/快捷键等需要稳定标识时使用；也用于配置目录名。
APP_ID = EXE_NAME

# 仅作为串口控制台的初始选择；必须与目标硬件文档一致，不能沿用来源工程。
DEFAULT_BAUDRATE = {{DEFAULT_BAUDRATE}}

# bootstrap 写入的默认入口：workbench（模式 A）或 toolbox（模式 B）。
DEFAULT_LAYOUT = "{{LAYOUT}}"

# 波形窗口默认保留的遥测周期数；改变它会同时改变内存上限与横轴含义。
PLOT_CYCLES = 120

# 模式 B 的工程扫描后缀；按目标工具链替换，不要保留与项目无关的格式。
SOURCE_SUFFIXES = (".bit", ".bin", ".rbf", ".mcs", ".hex", ".elf")

__all__ = [
    "APP_ID",
    "APP_NAME",
    "APP_VERSION",
    "DEFAULT_BAUDRATE",
    "DEFAULT_LAYOUT",
    "EXE_NAME",
    "PLOT_CYCLES",
    "SOURCE_SUFFIXES",
]

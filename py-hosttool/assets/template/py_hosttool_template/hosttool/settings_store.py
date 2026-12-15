"""配置持久化：QSaveFile 原子写入、白名单类型校验、相对路径归一。

约定：

- 配置只保存 `defaults` 中已声明的键，旧版本遗留键会被丢弃，避免业务字段长期残留；
- 默认值里禁止出现本机绝对路径；用户选择的路径在工程根目录内时保存为相对路径；
- 写入失败必须抛 OSError，由 GUI 显示错误，不能静默丢失配置。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from PySide6.QtCore import QIODevice, QSaveFile, QStandardPaths

SCHEMA_KEY = "schema_version"


def app_config_path(app_name: str, file_name: str = "user_settings.json") -> Path:
    """返回每个用户独立的配置路径；测试应显式传入临时目录。"""
    location = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppConfigLocation
    )
    base = Path(location) if location else Path.home() / "AppData" / "Local"
    return base / app_name / file_name


def relativize(path: str | Path, root: Path) -> str:
    """工程根目录内的路径保存为相对路径，其余保持原样（仅作为用户选择记录）。"""
    if not str(path).strip():
        return ""
    candidate = Path(path)
    try:
        return candidate.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return str(candidate)


def resolve_stored_path(value: str, root: Path) -> Path:
    if not value:
        return root
    candidate = Path(value)
    return candidate if candidate.is_absolute() else (root / candidate)


def _coerce(value: Any, default: Any) -> tuple[bool, Any]:
    """仅接受与默认值同类型的值，避免字符串化数字污染业务判断。"""
    if isinstance(default, bool):
        return (isinstance(value, bool), value)
    if isinstance(default, int):
        return (isinstance(value, int) and not isinstance(value, bool), value)
    if isinstance(default, float):
        return (isinstance(value, (int, float)) and not isinstance(value, bool), float(value))
    if isinstance(default, str):
        return (isinstance(value, str), value)
    if isinstance(default, list):
        return (isinstance(value, list), list(value))
    if isinstance(default, dict):
        return (isinstance(value, dict), dict(value))
    return (False, default)


class SettingsStore:
    """配置读写器；缺失或损坏的文件回退到默认值且不抛异常。"""

    def __init__(self, path: Path, defaults: Mapping[str, Any]) -> None:
        self.path = Path(path)
        self.defaults: dict[str, Any] = dict(defaults)

    def load(self) -> dict[str, Any]:
        result = dict(self.defaults)
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeError):
            return result
        if not isinstance(raw, dict):
            return result
        raw = self._migrate(raw)
        for key, default in self.defaults.items():
            if key not in raw:
                continue
            accepted, value = _coerce(raw[key], default)
            if accepted:
                result[key] = value
        return result

    def save(self, data: Mapping[str, Any]) -> None:
        """原子写入：QSaveFile 提交成功后才替换目标文件。"""
        payload = {key: data.get(key, default) for key, default in self.defaults.items()}
        payload[SCHEMA_KEY] = int(self.defaults.get(SCHEMA_KEY, 1))
        text = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        target = QSaveFile(str(self.path))
        if not target.open(QIODevice.OpenModeFlag.WriteOnly):
            raise OSError(target.errorString())
        if target.write(text) != len(text):
            target.cancelWriting()
            raise OSError(target.errorString())
        if not target.commit():
            raise OSError(target.errorString())

    def _migrate(self, raw: dict[str, Any]) -> dict[str, Any]:
        """版本迁移入口；子类可在此改写旧键，默认原样返回。"""
        return raw

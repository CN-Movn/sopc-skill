"""通用遥测显示分组：数据模型与 JSON 持久化（纯 Python，可单测）。

分组是"用户视角的显示集合"，不是协议字段定义：同一字段可以被多个分组包含，
分组名称、成员和当前选择都写入 `user_settings.json`。默认分组由 telemetry 槽位
提供，新项目按自己的采样类别（快采/慢采/状态/计数…）调整即可。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

ALL_GROUP = "全部"


@dataclass
class TelemetryGroup:
    name: str
    fields: list[str] = field(default_factory=list)


class TelemetryGroups:
    """分组集合；保证成员只包含已知字段，未知 key 自动忽略。"""

    def __init__(
        self,
        groups: Iterable[TelemetryGroup] = (),
        *,
        known_fields: Sequence[str] = (),
        active: str = ALL_GROUP,
    ) -> None:
        self.known_fields = list(known_fields)
        self._groups: list[TelemetryGroup] = []
        for group in groups:
            self.add(group.name, group.fields)
        self.active = active if active in self.names() else ALL_GROUP

    # ------------------------------------------------------------ 查询
    def names(self, *, include_all: bool = True) -> list[str]:
        names = [group.name for group in self._groups]
        return ([ALL_GROUP] + names) if include_all else names

    def groups(self) -> list[TelemetryGroup]:
        return [TelemetryGroup(group.name, list(group.fields)) for group in self._groups]

    def field_keys(self, name: str | None = None) -> list[str]:
        target = name or self.active
        if target == ALL_GROUP:
            return list(self.known_fields)
        for group in self._groups:
            if group.name == target:
                return list(group.fields)
        return list(self.known_fields)

    def group_of(self, key: str) -> str:
        for group in self._groups:
            if key in group.fields:
                return group.name
        return ALL_GROUP

    # ------------------------------------------------------------ 修改
    def add(self, name: str, fields: Iterable[str] = ()) -> bool:
        name = str(name).strip()
        if not name or name == ALL_GROUP or name in self.names(include_all=False):
            return False
        allowed = [key for key in fields if key in self.known_fields]
        self._groups.append(TelemetryGroup(name, list(dict.fromkeys(allowed))))
        return True

    def rename(self, old: str, new: str) -> bool:
        new = str(new).strip()
        if not new or new == ALL_GROUP or new in self.names(include_all=False):
            return False
        for group in self._groups:
            if group.name == old:
                group.name = new
                if self.active == old:
                    self.active = new
                return True
        return False

    def remove(self, name: str) -> bool:
        for index, group in enumerate(self._groups):
            if group.name == name:
                self._groups.pop(index)
                if self.active == name:
                    self.active = ALL_GROUP
                return True
        return False

    def set_fields(self, name: str, keys: Iterable[str]) -> bool:
        allowed = list(dict.fromkeys(key for key in keys if key in self.known_fields))
        for group in self._groups:
            if group.name == name:
                group.fields = allowed
                return True
        return False

    def copy(self) -> "TelemetryGroups":
        clone = TelemetryGroups(
            self.groups(), known_fields=self.known_fields, active=self.active
        )
        return clone

    # ------------------------------------------------------------ 持久化
    def to_settings(self) -> dict:
        return {
            "active": self.active,
            "groups": [{"name": group.name, "fields": list(group.fields)} for group in self._groups],
        }

    @classmethod
    def from_settings(
        cls,
        raw: Mapping | None,
        *,
        known_fields: Sequence[str],
        defaults: Mapping[str, Sequence[str]] | None = None,
    ) -> "TelemetryGroups":
        """从配置恢复；损坏/缺失时回退到 defaults，未知字段被丢弃。"""
        raw = raw if isinstance(raw, Mapping) else {}
        entries = raw.get("groups")
        groups: list[TelemetryGroup] = []
        if isinstance(entries, list):
            for item in entries:
                if not isinstance(item, Mapping):
                    continue
                name = item.get("name")
                fields = item.get("fields")
                if isinstance(name, str) and isinstance(fields, list):
                    groups.append(
                        TelemetryGroup(name, [key for key in fields if isinstance(key, str)])
                    )
        if not groups and defaults:
            groups = [
                TelemetryGroup(name, [key for key in keys if key in known_fields])
                for name, keys in defaults.items()
            ]
        active = raw.get("active")
        return cls(
            groups,
            known_fields=known_fields,
            active=active if isinstance(active, str) else ALL_GROUP,
        )


def default_groups(
    mapping: Mapping[str, Sequence[str]], known_fields: Sequence[str]
) -> TelemetryGroups:
    groups = [
        TelemetryGroup(name, [key for key in keys if key in known_fields])
        for name, keys in mapping.items()
    ]
    return TelemetryGroups(groups, known_fields=known_fields)

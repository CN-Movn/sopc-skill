"""模式 A 的两个通用配置弹窗：显示分组管理与异常判据设置。"""

from __future__ import annotations

from typing import Mapping, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .telemetry import Criteria, TelemetryField
from .telemetry_groups import ALL_GROUP, TelemetryGroups
from .widgets import button


class GroupDialog(QDialog):
    """自定义遥测显示分组：新建/重命名/删除分组，并勾选成员字段。"""

    def __init__(
        self,
        groups: TelemetryGroups,
        fields: Sequence[TelemetryField],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("显示分组管理")
        self.resize(640, 440)
        self._groups = groups.copy()
        self._fields = list(fields)
        self._labels = {field.key: f"{field.code} · {field.name}" for field in self._fields}

        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        body = QHBoxLayout()
        body.setSpacing(10)

        left = QVBoxLayout()
        left.setSpacing(6)
        left.addWidget(QLabel("分组"))
        self.group_list = QListWidget()
        self.group_list.setMinimumWidth(190)
        self.group_list.currentRowChanged.connect(self._load_group)
        left.addWidget(self.group_list, 1)
        actions = QGridLayout()
        actions.setSpacing(4)
        self.add_button = button("新建", self._add_group)
        self.rename_button = button("重命名", self._rename_group)
        self.remove_button = button("删除", self._remove_group)
        actions.addWidget(self.add_button, 0, 0)
        actions.addWidget(self.rename_button, 0, 1)
        actions.addWidget(self.remove_button, 1, 0, 1, 2)
        left.addLayout(actions)
        body.addLayout(left)

        right = QVBoxLayout()
        right.setSpacing(6)
        self.group_title = QLabel("字段（勾选后归入该分组）")
        self.group_title.setProperty("muted", True)
        right.addWidget(self.group_title)
        self.field_list = QListWidget()
        self.field_list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        right.addWidget(self.field_list, 1)
        body.addLayout(right, 1)
        layout.addLayout(body, 1)

        hint = QLabel("同一字段可归入多个分组；“全部”始终显示所有字段。")
        hint.setProperty("muted", True)
        layout.addWidget(hint)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._reload_groups()

    # -------------------------------------------------------------- 分组
    def _reload_groups(self, select: str | None = None) -> None:
        self.group_list.blockSignals(True)
        self.group_list.clear()
        for name in self._groups.names(include_all=False):
            self.group_list.addItem(name)
        self.group_list.blockSignals(False)
        names = self._groups.names(include_all=False)
        if not names:
            self.field_list.clear()
            return
        index = names.index(select) if select in names else 0
        self.group_list.setCurrentRow(index)
        self._load_group(index)

    def _current_group(self) -> str | None:
        item = self.group_list.currentItem()
        return item.text() if item is not None else None

    def _load_group(self, row: int) -> None:
        name = self._current_group()
        self.field_list.clear()
        if name is None:
            return
        members = set(self._groups.field_keys(name))
        self.group_title.setText(f"字段（勾选后归入“{name}”）")
        for field in self._fields:
            item = QListWidgetItem(self._labels[field.key])
            item.setData(Qt.ItemDataRole.UserRole, field.key)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if field.key in members else Qt.CheckState.Unchecked
            )
            self.field_list.addItem(item)

    def _add_group(self) -> None:
        name, ok = QInputDialog.getText(self, "新建分组", "分组名称")
        if ok and name.strip() and self._groups.add(name.strip()):
            self._reload_groups(name.strip())

    def _rename_group(self) -> None:
        current = self._current_group()
        if current is None:
            return
        name, ok = QInputDialog.getText(self, "重命名分组", "新的名称", text=current)
        if ok and name.strip() and self._groups.rename(current, name.strip()):
            self._load_group(self.group_list.currentRow())

    def _remove_group(self) -> None:
        current = self._current_group()
        if current is None:
            return
        answer = QMessageBox.question(
            self, "删除分组", f"确定删除分组“{current}”？字段本身不会被删除。"
        )
        if answer == QMessageBox.StandardButton.Yes and self._groups.remove(current):
            self._reload_groups()

    # -------------------------------------------------------------- 提交
    def _collect(self) -> None:
        name = self._current_group()
        if name is None:
            return
        keys = []
        for row in range(self.field_list.count()):
            item = self.field_list.item(row)
            if item.checkState() == Qt.CheckState.Checked:
                keys.append(item.data(Qt.ItemDataRole.UserRole))
        self._groups.set_fields(name, keys)

    def accept(self) -> None:
        self._collect()
        super().accept()

    def result_groups(self) -> TelemetryGroups:
        self._collect()
        return self._groups


class CriteriaDialog(QDialog):
    """按字段编辑预警/故障上下限；留空表示不限。"""

    HEADERS = ("字段", "预警下限", "预警上限", "故障下限", "故障上限")

    def __init__(
        self,
        fields: Sequence[TelemetryField],
        criteria: Mapping[str, Criteria],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("异常判据设置")
        self.resize(720, 460)
        self._fields = list(fields)
        self._editors: dict[str, tuple[QLineEdit, QLineEdit, QLineEdit, QLineEdit]] = {}

        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        hint = QLabel("留空表示不限；判据只影响显示与导出，不改变原始数据。")
        hint.setProperty("muted", True)
        layout.addWidget(hint)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(4)
        for column, text in enumerate(self.HEADERS):
            label = QLabel(text)
            label.setProperty("sectionTitle", True)
            grid.addWidget(label, 0, column)
        for row, field in enumerate(self._fields, start=1):
            label = QLabel(f"{field.code} · {field.name}")
            grid.addWidget(label, row, 0)
            rule = criteria.get(field.key) or Criteria()
            editors = []
            for column, value in enumerate(
                (rule.warn_low, rule.warn_high, rule.error_low, rule.error_high), start=1
            ):
                edit = QLineEdit()
                edit.setPlaceholderText("不限")
                if value is not None:
                    edit.setText(f"{value:g}")
                grid.addWidget(edit, row, column)
                editors.append(edit)
            self._editors[field.key] = tuple(editors)  # type: ignore[assignment]
        grid.setColumnStretch(0, 2)
        layout.addLayout(grid, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.reset_button = QPushButton("全部清空")
        self.reset_button.clicked.connect(self._clear_all)
        footer.addWidget(self.reset_button)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        footer.addWidget(buttons)
        layout.addLayout(footer)

    def _clear_all(self) -> None:
        for editors in self._editors.values():
            for edit in editors:
                edit.clear()

    @staticmethod
    def _parse(text: str) -> float | None:
        text = text.strip()
        if not text:
            return None
        try:
            return float(text)
        except ValueError:
            return None

    def result_criteria(self) -> dict[str, Criteria]:
        result: dict[str, Criteria] = {}
        for key, editors in self._editors.items():
            values = [self._parse(editor.text()) for editor in editors]
            if all(value is None for value in values):
                continue
            result[key] = Criteria(*values)
        return result

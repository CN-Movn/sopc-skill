"""模式 A 的遥测监视页：左操作栏（240~260px）+ 右遥测表。

固定结构（不得改成“所有按钮堆在表格上方”）：

    左栏：快照保存 / 异常判据 / 自定义显示分组 / 打开波形窗
    右栏：分组筛选、搜索、仅看异常、冻结、导出 CSV、打开记录目录 + 数据表
"""
from __future__ import annotations

import csv
import json
import time
from pathlib import Path
from collections.abc import Mapping
from typing import Sequence

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from . import telemetry
from .dialogs import CriteriaDialog, GroupDialog
from .table_view import GridTableView, TablePane, style_table
from .telemetry import Criteria, Reading, TelemetryField
from .telemetry_groups import ALL_GROUP, TelemetryGroups
from .theme import COLORS
from .widgets import button, combo, group, spin_box, subtitle


SEVERITY_TEXT = {"ok": "正常", "warning": "预警", "error": "故障", "stale": "陈旧"}
SEVERITY_COLOR = {
    "ok": COLORS["text"],
    "warning": COLORS["warning"],
    "error": COLORS["error"],
    "stale": COLORS["stale"],
}


class TelemetryTableModel(QAbstractTableModel):
    HEADERS = ("位置", "分组", "代号", "名称", "原始值", "显示值", "判据")

    def __init__(self) -> None:
        super().__init__()
        self._rows: list[Reading] = []
        self._stale = False

    def set_readings(self, readings: Sequence[Reading], stale: bool = False) -> None:
        self.beginResetModel()
        self._rows = list(readings)
        self._stale = bool(stale)
        self.endResetModel()

    def readings(self) -> list[Reading]:
        return list(self._rows)

    def is_stale(self) -> bool:
        return self._stale

    def row_of(self, key: str) -> int:
        for index, reading in enumerate(self._rows):
            if reading.key == key:
                return index
        return -1

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self.HEADERS)

    def headerData(self, section: int, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.HEADERS[section]
        return None

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        reading = self._rows[index.row()]
        column = index.column()
        severity = "stale" if self._stale else reading.severity
        if role == Qt.ItemDataRole.DisplayRole:
            return (
                reading.field.code,
                reading.field.group,
                reading.field.code,
                reading.field.name,
                "-" if reading.unsampled else f"0x{reading.raw:04X}",
                reading.display,
                SEVERITY_TEXT.get(severity, severity) + (f"：{reading.reason}" if reading.reason else ""),
            )[column]
        if role == Qt.ItemDataRole.ForegroundRole and column >= 4:
            return QColor(SEVERITY_COLOR.get(severity, COLORS["text"]))
        if role == Qt.ItemDataRole.TextAlignmentRole and column in (0, 1, 2, 4):
            return Qt.AlignmentFlag.AlignCenter
        if role == Qt.ItemDataRole.ToolTipRole:
            raw_text = "未采样" if reading.unsampled else str(reading.raw)
            return f"{reading.field.code} {reading.field.name}\n原始 {raw_text}\n判据 {reading.reason or '正常'}"
        return None


class TelemetryFilterProxy(QSortFilterProxyModel):
    def __init__(self) -> None:
        super().__init__()
        self._keys: set[str] | None = None
        self._keyword = ""
        self._abnormal_only = False

    def set_group_keys(self, keys: Sequence[str] | None) -> None:
        self._keys = None if keys is None else set(keys)
        self.invalidate()

    def set_keyword(self, text: str) -> None:
        self._keyword = text.strip().lower()
        self.invalidate()

    def set_abnormal_only(self, enabled: bool) -> None:
        self._abnormal_only = bool(enabled)
        self.invalidate()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        source = self.sourceModel()
        if source is None:
            return True
        reading = source.readings()[source_row]  # type: ignore[attr-defined]
        if self._keys is not None and reading.key not in self._keys:
            return False
        if self._abnormal_only and reading.severity not in ("warning", "error"):
            return False
        if self._keyword:
            haystack = f"{reading.field.code} {reading.field.name} {reading.display}".lower()
            if self._keyword not in haystack:
                return False
        return True


class TelemetryPage(QWidget):
    """遥测监视页；只消费 `Reading`，不解析原始字节。"""

    plot_requested = Signal()
    open_logs_requested = Signal()
    poll_once_requested = Signal()
    poll_toggled = Signal(bool, int)
    groups_changed = Signal()
    criteria_changed = Signal()
    message = Signal(str)

    def __init__(
        self,
        *,
        fields: Sequence[TelemetryField],
        groups: TelemetryGroups,
        criteria: Mapping[str, Criteria],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.fields = list(fields)
        self.groups = groups
        self.criteria: dict[str, Criteria] = dict(criteria)
        self._latest: list[Reading] = []
        self._latest_stale = True
        self.model = TelemetryTableModel()
        self.model.set_readings(telemetry.unsampled_readings(), stale=True)
        self.proxy = TelemetryFilterProxy()
        self.proxy.setSourceModel(self.model)
        self._build_ui()
        self.refresh_group_options()
        self._apply_group_filter()

    # -------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self._build_sidebar())
        layout.addWidget(self._build_table_area(), 1)

    def _build_sidebar(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("telemetrySidebar")
        panel.setFixedWidth(250)
        shell_layout = QVBoxLayout(panel)
        shell_layout.setContentsMargins(4, 4, 4, 4)
        shell_layout.setSpacing(0)

        scroll = QScrollArea(panel)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        outer = QVBoxLayout(content)
        outer.setContentsMargins(6, 4, 6, 6)
        outer.setSpacing(8)
        outer.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        poll_box, poll_layout = group("采集控制")
        self.poll_once_button = button("单次查询", self.poll_once_requested.emit)
        poll_layout.addWidget(self.poll_once_button)
        poll_row = QHBoxLayout()
        poll_row.setSpacing(6)
        self.poll_interval_spin = spin_box(100, 60000, 500, suffix=" ms", width=96)
        self.poll_button = button("周期轮询", self._on_poll_clicked)
        self.poll_button.setCheckable(True)
        poll_row.addWidget(self.poll_interval_spin)
        poll_row.addWidget(self.poll_button, 1)
        poll_layout.addLayout(poll_row)
        outer.addWidget(poll_box)

        snapshot_box, snapshot_layout = group("快照与导出")
        self.snapshot_button = button("保存当前快照", self.save_snapshot)
        snapshot_layout.addWidget(self.snapshot_button)
        snapshot_layout.addWidget(
            subtitle("快照包含原始字与解码结果，便于现场留档与复盘。")
        )
        outer.addWidget(snapshot_box)

        criteria_box, criteria_layout = group("异常判据")
        self.criteria_summary = subtitle("使用字段默认判据")
        criteria_layout.addWidget(self.criteria_summary)
        self.criteria_button = button("判据设置", self.edit_criteria)
        criteria_layout.addWidget(self.criteria_button)
        outer.addWidget(criteria_box)

        groups_box, groups_layout = group("显示分组")
        self.groups_summary = subtitle("管理自定义分组与字段归属。")
        groups_layout.addWidget(self.groups_summary)
        self.manage_groups_button = button("管理分组", self.manage_groups)
        groups_layout.addWidget(self.manage_groups_button)
        outer.addWidget(groups_box)

        plot_box, plot_layout = group("波形")
        self.plot_button = button("打开波形窗口", self.plot_requested.emit)
        plot_layout.addWidget(self.plot_button)
        plot_layout.addWidget(subtitle("独立非模态窗口，保留最近 120 个周期。"))
        outer.addWidget(plot_box)

        outer.addStretch(1)
        scroll.setWidget(content)
        shell_layout.addWidget(scroll)
        return panel

    def _on_poll_clicked(self, checked: bool) -> None:
        self.set_polling_active(checked)
        self.poll_toggled.emit(bool(checked), int(self.poll_interval_spin.value()))

    def set_polling_active(self, active: bool) -> None:
        self.poll_button.blockSignals(True)
        self.poll_button.setChecked(bool(active))
        self.poll_button.setText("停止轮询" if active else "周期轮询")
        self.poll_button.blockSignals(False)
        self.poll_interval_spin.setEnabled(not active)

    def set_polling_enabled(self, enabled: bool) -> None:
        self.poll_once_button.setEnabled(enabled)
        self.poll_button.setEnabled(enabled)
        if not enabled:
            self.set_polling_active(False)

    def _build_table_area(self) -> QWidget:
        area = QWidget()
        layout = QVBoxLayout(area)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)
        toolbar.addWidget(QLabel("分组"))
        self.group_combo = combo([(ALL_GROUP, ALL_GROUP)])
        self.group_combo.setMinimumWidth(116)
        toolbar.addWidget(self.group_combo)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索名称/代号/显示值")
        self.search_edit.setClearButtonEnabled(True)
        toolbar.addWidget(self.search_edit, 1)
        self.abnormal_check = QCheckBox("仅看异常")
        self.freeze_check = QCheckBox("冻结")
        toolbar.addWidget(self.abnormal_check)
        toolbar.addWidget(self.freeze_check)
        self.export_button = button("导出 CSV", self.export_csv)
        self.open_logs_button = button("打开目录", self.open_logs_requested.emit)
        toolbar.addWidget(self.export_button)
        toolbar.addWidget(self.open_logs_button)
        layout.addLayout(toolbar)

        self.table_view = style_table(
            GridTableView(), row_height=26, font=QFont("Microsoft YaHei UI", 9), stretch_last=True
        )
        self.table_view.setModel(self.proxy)
        header = self.table_view.horizontalHeader()
        for index, width in enumerate((54, 62, 64, 126, 88, 120)):
            header.resizeSection(index, width)
        layout.addWidget(TablePane(self.table_view), 1)

        self.group_combo.currentIndexChanged.connect(self._apply_group_filter)
        self.search_edit.textChanged.connect(self.proxy.set_keyword)
        self.abnormal_check.toggled.connect(self.proxy.set_abnormal_only)
        self.freeze_check.toggled.connect(self._on_freeze)
        return area

    # -------------------------------------------------------------- 数据
    def update_readings(self, readings: Sequence[Reading], *, stale: bool = False) -> None:
        self._latest = list(readings)
        self._latest_stale = bool(stale)
        if self.freeze_check.isChecked():
            return
        self.model.set_readings(self._latest, self._latest_stale)

    def visible_readings(self) -> list[Reading]:
        rows = []
        for row in range(self.proxy.rowCount()):
            index = self.proxy.mapToSource(self.proxy.index(row, 0))
            rows.append(self.model.readings()[index.row()])
        return rows

    def _on_freeze(self, frozen: bool) -> None:
        if not frozen and self._latest:
            self.model.set_readings(self._latest, self._latest_stale)

    # -------------------------------------------------------------- 分组
    def refresh_group_options(self) -> None:
        current = self.groups.active
        self.group_combo.blockSignals(True)
        self.group_combo.clear()
        for name in self.groups.names():
            self.group_combo.addItem(name, name)
        index = self.group_combo.findData(current)
        self.group_combo.setCurrentIndex(index if index >= 0 else 0)
        self.group_combo.blockSignals(False)
        self.groups_summary.setText(
            f"当前 {len(self.groups.names(include_all=False))} 个自定义分组。"
        )

    def _apply_group_filter(self, *args) -> None:
        name = self.group_combo.currentData() or ALL_GROUP
        self.groups.active = name
        keys = self.groups.field_keys(name)
        self.proxy.set_group_keys(keys if name != ALL_GROUP else None)

    def manage_groups(self) -> None:
        dialog = GroupDialog(self.groups, self.fields, self)
        if dialog.exec() == GroupDialog.DialogCode.Accepted:
            self.groups = dialog.result_groups()
            self.refresh_group_options()
            self._apply_group_filter()
            self.groups_changed.emit()
            self.message.emit("遥测显示分组已更新")

    # -------------------------------------------------------------- 判据
    def edit_criteria(self) -> None:
        dialog = CriteriaDialog(self.fields, self.criteria, self)
        if dialog.exec() == CriteriaDialog.DialogCode.Accepted:
            self.criteria = dialog.result_criteria()
            count = len(self.criteria)
            self.criteria_summary.setText(
                f"已自定义 {count} 个字段判据" if count else "使用字段默认判据"
            )
            self.criteria_changed.emit()
            self.message.emit("异常判据已更新")

    def set_criteria(self, criteria: Mapping[str, Criteria]) -> None:
        self.criteria = dict(criteria)
        count = len(self.criteria)
        self.criteria_summary.setText(
            f"已自定义 {count} 个字段判据" if count else "使用字段默认判据"
        )

    # -------------------------------------------------------------- 导出
    def save_snapshot(self) -> None:
        if not self._latest:
            self.message.emit("尚未收到遥测数据，无法保存快照")
            return
        stamp = time.strftime("%Y%m%d_%H%M%S")
        path, _ = QFileDialog.getSaveFileName(
            self, "保存遥测快照", str(Path.home() / f"telemetry_{stamp}.json"), "JSON (*.json)"
        )
        if not path:
            return
        payload = {
            "timestamp": time.time(),
            "stale": self.model.is_stale(),
            "readings": [
                {
                    "key": reading.key,
                    "code": reading.field.code,
                    "name": reading.field.name,
                    "raw": reading.raw,
                    "value": reading.value,
                    "display": reading.display,
                    "severity": reading.severity,
                    "reason": reading.reason,
                }
                for reading in self._latest
            ],
        }
        try:
            Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as exc:
            self.message.emit(f"快照保存失败：{exc}")
            return
        self.message.emit(f"快照已保存：{path}")

    def export_csv(self) -> None:
        rows = self.visible_readings()
        if not rows:
            self.message.emit("当前筛选结果为空，未导出")
            return
        stamp = time.strftime("%Y%m%d_%H%M%S")
        path, _ = QFileDialog.getSaveFileName(
            self, "导出遥测表", str(Path.home() / f"telemetry_{stamp}.csv"), "CSV (*.csv)"
        )
        if not path:
            return
        try:
            self.export_csv_to(path)
        except OSError as exc:
            self.message.emit(f"遥测表导出失败：{exc}")
            return
        self.message.emit(f"遥测表已导出：{path}")

    def export_csv_to(self, path: str | Path) -> Path:
        target = Path(path)
        stale = self.model.is_stale()
        with target.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(TelemetryTableModel.HEADERS)
            for reading in self.visible_readings():
                severity = "stale" if stale else reading.severity
                status = SEVERITY_TEXT.get(severity, severity) + (
                    f"：{reading.reason}" if reading.reason else ""
                )
                writer.writerow(
                    [
                        reading.field.code,
                        reading.field.group,
                        reading.field.code,
                        reading.field.name,
                        "-" if reading.unsampled else f"0x{reading.raw:04X}",
                        reading.display,
                        status,
                    ]
                )
        return target

    # -------------------------------------------------------------- 配置
    def settings(self) -> dict:
        return {
            "telemetry_groups": self.groups.to_settings(),
            "criteria": {
                key: {
                    "warn_low": rule.warn_low,
                    "warn_high": rule.warn_high,
                    "error_low": rule.error_low,
                    "error_high": rule.error_high,
                }
                for key, rule in self.criteria.items()
            },
        }


def criteria_from_settings(raw) -> dict[str, Criteria]:
    """把配置里的判据字典恢复为 `Criteria`；非法值忽略。"""
    result: dict[str, Criteria] = {}
    if not isinstance(raw, Mapping):
        return result
    for key, value in raw.items():
        if not isinstance(key, str) or not isinstance(value, Mapping):
            continue
        parsed: dict[str, float | None] = {}
        for field_name in ("warn_low", "warn_high", "error_low", "error_high"):
            item = value.get(field_name)
            if isinstance(item, (int, float)) and not isinstance(item, bool):
                parsed[field_name] = float(item)
            else:
                parsed[field_name] = None
        if any(item is not None for item in parsed.values()):
            result[key] = Criteria(**parsed)
    return result

"""右侧常驻收发记录面板：有界表格、共享过滤规则与导出。

设计约束（见 references/layout_patterns.md 的模式 A）：

- 面板占主窗右侧 32%~34%，全高常驻；不允许压到 HEX/解析列只剩省略号；
- 表格显示与文件日志共用同一个 `TrafficFilter`，避免"看到的"和"录下的"不一致；
- 暂停只冻结显示，采集与文件记录继续；恢复后补显示缓冲条目；
- 时间/方向/长度列固定宽度，HEX 与解析列共享剩余宽度。
"""
from __future__ import annotations

import csv
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontMetrics
from PySide6.QtWidgets import (
    QHeaderView,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from .table_view import GridTableView, TablePane, style_table
from .theme import COLORS
from .widgets import button

DIRECTIONS = ("RX", "TX", "INFO", "WARN", "ERROR")
_DIRECTION_COLORS = {
    "RX": "#237a32",
    "TX": "#1565c0",
    "INFO": "#5f6368",
    "WARN": COLORS["warning"],
    "ERROR": "#b71c1c",
}


@dataclass(frozen=True)
class TrafficFilter:
    """表格显示、CSV 导出与文件记录共用的过滤规则。"""

    directions: tuple[str, ...] = DIRECTIONS
    keyword: str = ""
    errors_only: bool = False
    channel: str = ""

    def accepts(self, entry: "TrafficEntry") -> bool:
        if entry.direction not in self.directions:
            return False
        if self.errors_only and entry.severity not in ("warning", "error"):
            return False
        if self.channel and entry.channel != self.channel:
            return False
        keyword = self.keyword.strip().lower()
        if keyword:
            haystack = f"{entry.hex_text} {entry.summary} {entry.channel}".lower()
            if keyword not in haystack:
                return False
        return True

    def describe(self) -> str:
        parts = []
        if set(self.directions) != set(DIRECTIONS):
            parts.append("/".join(self.directions) or "无方向")
        if self.errors_only:
            parts.append("仅异常")
        if self.keyword.strip():
            parts.append(f"关键字 {self.keyword.strip()}")
        if self.channel:
            parts.append(f"通道 {self.channel}")
        return "；".join(parts) if parts else "全部记录"


@dataclass(frozen=True)
class TrafficEntry:
    timestamp: float
    direction: str
    channel: str
    payload: bytes
    summary: str = ""
    severity: str = "info"

    @property
    def hex_text(self) -> str:
        return " ".join(f"{byte:02X}" for byte in self.payload)

    @property
    def length(self) -> int:
        return len(self.payload)

    @property
    def clock(self) -> str:
        stamp = time.localtime(self.timestamp)
        millis = int((self.timestamp % 1) * 1000)
        return f"{time.strftime('%H:%M:%S', stamp)}.{millis:03d}"


class TrafficLogModel(QAbstractTableModel):
    """有界收发记录模型；超过上限时按最旧优先淘汰。"""

    HEADERS = ("时间", "方向", "长度", "原始数据", "解析")

    def __init__(self, limit: int = 2000) -> None:
        super().__init__()
        self.limit = max(50, int(limit))
        self._rows: deque[TrafficEntry] = deque(maxlen=self.limit)

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self.HEADERS)

    def headerData(self, section: int, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.HEADERS[section]
        return None

    def entry(self, row: int) -> TrafficEntry:
        return self._rows[row]

    def rows(self) -> list[TrafficEntry]:
        return list(self._rows)

    def append(self, entry: TrafficEntry) -> None:
        overflow = len(self._rows) - (self.limit - 1)
        if overflow > 0:
            self.beginRemoveRows(QModelIndex(), 0, overflow - 1)
            for _ in range(overflow):
                self._rows.popleft()
            self.endRemoveRows()
        row = len(self._rows)
        self.beginInsertRows(QModelIndex(), row, row)
        self._rows.append(entry)
        self.endInsertRows()

    def clear(self) -> None:
        if not self._rows:
            return
        self.beginResetModel()
        self._rows.clear()
        self.endResetModel()

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        entry = self._rows[index.row()]
        column = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return (
                entry.clock,
                entry.direction,
                str(entry.length),
                entry.hex_text,
                entry.summary,
            )[column]
        if role == Qt.ItemDataRole.ForegroundRole:
            color = _DIRECTION_COLORS.get(
                "ERROR" if entry.severity == "error" else entry.direction,
                COLORS["text"],
            )
            if column <= 1:
                return QColor(color)
            if entry.severity in ("warning", "error"):
                return QColor(_DIRECTION_COLORS[entry.severity.upper()])
        if role == Qt.ItemDataRole.TextAlignmentRole and column == 2:
            return Qt.AlignmentFlag.AlignCenter
        if role == Qt.ItemDataRole.ToolTipRole:
            return f"{entry.clock} {entry.direction} {entry.channel}\n{entry.summary}\n{entry.hex_text}"
        return None


class TrafficFilterProxy(QSortFilterProxyModel):
    def __init__(self) -> None:
        super().__init__()
        self._filter = TrafficFilter()

    def set_traffic_filter(self, traffic_filter: TrafficFilter) -> None:
        self._filter = traffic_filter
        self.invalidate()

    def traffic_filter(self) -> TrafficFilter:
        return self._filter

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self.sourceModel()
        if model is None:
            return True
        return self._filter.accepts(model.entry(source_row))  # type: ignore[attr-defined]


class RecordFilterDialog(QDialog):
    """记录过滤弹窗：方向、关键字、仅异常、通道。"""

    def __init__(self, current: TrafficFilter, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("记录过滤设置")
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        self._checks: dict[str, QCheckBox] = {}
        for row, direction in enumerate(DIRECTIONS):
            check = QCheckBox(direction)
            check.setChecked(direction in current.directions)
            self._checks[direction] = check
            grid.addWidget(check, row // 3, row % 3)
        layout.addLayout(grid)
        self.keyword_edit = QLineEdit(current.keyword)
        self.keyword_edit.setPlaceholderText("可选：在 HEX/解析/通道中搜索")
        self.channel_edit = QLineEdit(current.channel)
        self.channel_edit.setPlaceholderText("可选：精确通道名")
        self.errors_only = QCheckBox("仅显示异常记录（WARN/ERROR）")
        self.errors_only.setChecked(current.errors_only)
        layout.addWidget(self.keyword_edit)
        layout.addWidget(self.channel_edit)
        layout.addWidget(self.errors_only)
        hint = QLabel("表格显示、CSV 导出与文件记录共用这套规则。")
        hint.setProperty("muted", True)
        layout.addWidget(hint)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def traffic_filter(self) -> TrafficFilter:
        directions = tuple(name for name, check in self._checks.items() if check.isChecked())
        return TrafficFilter(
            directions=directions or DIRECTIONS,
            keyword=self.keyword_edit.text().strip(),
            errors_only=self.errors_only.isChecked(),
            channel=self.channel_edit.text().strip(),
        )


class TrafficPanel(QWidget):
    """收发记录面板：工具栏 + 有界表格 + 过滤/导出/目录。"""

    message = Signal(str)

    def __init__(self, *, log_directory: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.log_directory = Path(log_directory)
        self.model = TrafficLogModel()
        self.proxy = TrafficFilterProxy()
        self.proxy.setSourceModel(self.model)
        self._paused = False
        self._pending: deque[TrafficEntry] = deque(maxlen=500)
        self._build_ui()

    # -------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel("收发记录")
        title.setProperty("sectionTitle", True)
        self.summary_label = QLabel("全部记录")
        self.summary_label.setProperty("muted", True)
        header.addWidget(title)
        header.addWidget(self.summary_label)
        header.addStretch(1)
        layout.addLayout(header)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(4)
        self.autoscroll = QCheckBox("自动滚动")
        self.autoscroll.setChecked(True)
        self.pause = QCheckBox("暂停")
        self.pause.toggled.connect(self._on_pause_toggled)
        for widget in (self.autoscroll, self.pause):
            toolbar.addWidget(widget)
        toolbar.addStretch(1)
        self.clear_button = button("清空", self.clear)
        self.export_button = button("导出当前表格", self.export_csv)
        self.open_button = button("打开记录目录", self.open_log_directory)
        self.filter_button = button("过滤设置", self.edit_filter)
        for widget in (
            self.clear_button,
            self.export_button,
            self.open_button,
            self.filter_button,
        ):
            toolbar.addWidget(widget)
        layout.addLayout(toolbar)

        self.view = style_table(
            GridTableView(), row_height=26, font=QFont("Consolas", 8), stretch_last=True
        )
        self.view.setObjectName("trafficLog")
        self.view.setModel(self.proxy)
        self.view.setWordWrap(False)
        layout.addWidget(TablePane(self.view), 1)
        self._configure_columns()

    def _configure_columns(self) -> None:
        header = self.view.horizontalHeader()
        header.setMinimumSectionSize(44)
        metrics = QFontMetrics(QFont("Consolas", 8))
        time_width = metrics.horizontalAdvance("88:88:88.888") + 18
        header.resizeSection(0, max(92, time_width))
        header.resizeSection(1, 52)
        header.resizeSection(2, 48)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)

    # -------------------------------------------------------------- 数据
    def append(self, entry: TrafficEntry) -> None:
        if self._paused:
            self._pending.append(entry)
            self.pause.setText(f"继续显示（{len(self._pending)}）")
            return
        self.model.append(entry)
        if self.autoscroll.isChecked():
            self.view.scrollToBottom()

    def append_many(self, entries: Iterable[TrafficEntry]) -> None:
        for entry in entries:
            self.append(entry)

    def rows(self) -> list[TrafficEntry]:
        return self.model.rows()

    def clear(self) -> None:
        self.model.clear()
        self._pending.clear()

    def set_filter(self, traffic_filter: TrafficFilter) -> None:
        self.proxy.set_traffic_filter(traffic_filter)
        self.summary_label.setText(traffic_filter.describe())

    def current_filter(self) -> TrafficFilter:
        return self.proxy.traffic_filter()

    def edit_filter(self) -> None:
        dialog = RecordFilterDialog(self.current_filter(), self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.set_filter(dialog.traffic_filter())

    def _on_pause_toggled(self, paused: bool) -> None:
        self._paused = bool(paused)
        if self._paused:
            self.pause.setText("继续显示")
            return
        self.pause.setText("暂停")
        buffered = list(self._pending)
        self._pending.clear()
        for entry in buffered:
            self.append(entry)

    # -------------------------------------------------------------- 导出与目录
    def export_csv(self, path: str | Path | None = None) -> Path | None:
        if path is None:
            chosen, _ = QFileDialog.getSaveFileName(
                self, "导出当前收发记录", str(Path.home() / "traffic.csv"), "CSV (*.csv)"
            )
            if not chosen:
                return None
            path = chosen
        target = Path(path)
        try:
            with target.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(TrafficLogModel.HEADERS)
                for row in range(self.proxy.rowCount()):
                    source = self.proxy.mapToSource(self.proxy.index(row, 0))
                    entry = self.model.entry(source.row())
                    writer.writerow(
                        [entry.clock, entry.direction, entry.length, entry.hex_text, entry.summary]
                    )
        except OSError as exc:
            self.message.emit(f"收发记录导出失败：{exc}")
            if self.isVisible() and self.window().isVisible():
                QMessageBox.warning(self, "导出失败", f"无法写入 CSV 文件：\n{exc}")
            return None
        return target

    def set_log_directory(self, directory: Path) -> None:
        self.log_directory = Path(directory)

    def open_log_directory(self) -> None:
        self.log_directory.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.log_directory)))

    def refresh_summary(self) -> None:
        traffic_filter = self.current_filter()
        self.summary_label.setText(traffic_filter.describe())

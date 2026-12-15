"""通用控件与布局辅助：所有页面共享同一套尺寸与状态语义。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListView,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from .theme import COLORS, icons_dir


class DropdownComboBox(QComboBox):
    """防滚轮误触的统一列表下拉框：下方优先，空间不足时向上翻转。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        view = QListView()
        view.setUniformItemSizes(True)
        view.setMouseTracking(True)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.setView(view)
        self.setMaxVisibleItems(8)
        self._popup_animation: QPropertyAnimation | None = None
        self._popup_window = view.window()
        self._popup_window.setWindowFlags(
            self._popup_window.windowFlags()
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self._popup_window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._popup_window.setAutoFillBackground(False)
        self._popup_window.setFrameShape(QFrame.Shape.NoFrame)
        self._popup_window.setContentsMargins(1, 1, 1, 1)
        self._popup_window.installEventFilter(self)
        view.viewport().setAutoFillBackground(False)

    def wheelEvent(self, event) -> None:
        # 防止页面滚动时鼠标经过下拉框意外修改波特率、通道或指令参数。
        event.ignore()

    def eventFilter(self, watched, event):
        if watched is getattr(self, "_popup_window", None) and event.type() == QEvent.Type.Paint:
            painter = QPainter(watched)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            painter.fillRect(watched.rect(), Qt.GlobalColor.transparent)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(QPen(QColor("#6e8eb8"), 1))
            painter.setBrush(QColor("#ffffff"))
            painter.drawRoundedRect(QRectF(watched.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
            painter.end()
            return True
        return super().eventFilter(watched, event)

    def showPopup(self) -> None:
        if not self.count():
            return
        super().showPopup()
        popup = self.view().window()
        below = self.mapToGlobal(QPoint(0, self.height() + 4))
        above = self.mapToGlobal(QPoint(0, -4))
        screen = QApplication.screenAt(self.mapToGlobal(self.rect().center())) or self.screen()
        if screen is None:
            return
        bounds = screen.availableGeometry().adjusted(4, 4, -4, -4)
        width = min(max(self.width(), self.view().sizeHintForColumn(0) + 30), bounds.width())
        height = min(popup.height(), bounds.height())
        down = max(0, bounds.bottom() - below.y() + 1)
        up = max(0, above.y() - bounds.top())
        if height <= down or down >= up:
            height = min(height, down)
            y = below.y()
        else:
            height = min(height, up)
            y = above.y() - height
        y = max(bounds.top(), min(y, bounds.bottom() - max(1, height) + 1))
        x = max(bounds.left(), min(below.x(), bounds.right() - width + 1))
        popup.setGeometry(QRect(x, y, width, max(1, height)))
        if QApplication.platformName() != "offscreen":
            if self._popup_animation is None:
                self._popup_animation = QPropertyAnimation(popup, b"windowOpacity", self)
            else:
                self._popup_animation.stop()
            popup.setWindowOpacity(0.0)
            self._popup_animation.setDuration(140)
            self._popup_animation.setStartValue(0.0)
            self._popup_animation.setEndValue(1.0)
            self._popup_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._popup_animation.start()

    def hidePopup(self) -> None:
        if self._popup_animation is not None:
            self._popup_animation.stop()
            self.view().window().setWindowOpacity(1.0)
        super().hidePopup()


class PortComboBox(DropdownComboBox):
    """展开下拉时自动刷新可用端口/设备列表。"""

    def __init__(
        self, refresh_callback: Callable[[], None], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._refresh_callback = refresh_callback

    def showPopup(self) -> None:
        self._refresh_callback()
        super().showPopup()


class StableSpinBox(QSpinBox):
    """屏蔽滚轮的整数输入器：仅支持键入与上下按钮步进，防滚动误改。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        if self.lineEdit() is not None:
            self.lineEdit().setTextMargins(8, 0, 4, 0)

    def wheelEvent(self, event) -> None:
        event.ignore()


class StableDoubleSpinBox(QDoubleSpinBox):
    """屏蔽滚轮的浮点输入器：仅支持键入与上下按钮步进，防滚动误改。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        if self.lineEdit() is not None:
            self.lineEdit().setTextMargins(8, 0, 4, 0)

    def wheelEvent(self, event) -> None:
        event.ignore()


def set_cell_editor(
    table: QTableWidget, row: int, column: int, editor: QWidget
) -> None:
    """在表格单元格内居中嵌套编辑器，并按实际高度撑开行高防高 DPI 裁切。"""
    container = QWidget(table)
    layout = QHBoxLayout(container)
    layout.setContentsMargins(6, 4, 6, 4)
    layout.setSpacing(0)
    layout.addWidget(editor)
    editor.setProperty("cellEditor", True)
    editor.ensurePolished()
    default_height = table.verticalHeader().defaultSectionSize()
    table.setRowHeight(row, max(default_height, editor.sizeHint().height() + 14))
    table.setCellWidget(row, column, container)


def button(
    text: str,
    callback: Callable[[], None] | None = None,
    *,
    primary: bool = False,
    width: int = 0,
) -> QPushButton:
    """统一按钮构造：主按钮用 accent 底色，其余保持白底细边框。"""
    widget = QPushButton(text)
    if callback is not None:
        widget.clicked.connect(callback)
    if primary:
        widget.setProperty("primary", True)
    if width > 0:
        widget.setFixedWidth(width)
    return widget


def combo(
    items: Iterable[tuple[str, object]], *, width: int = 0
) -> DropdownComboBox:
    """`items` 为 (显示文本, data) 序列；data 不参与显示。"""
    widget = DropdownComboBox()
    for label, data in items:
        widget.addItem(label, data)
    if width > 0:
        widget.setFixedWidth(width)
    widget.setSizeAdjustPolicy(
        QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
    )
    return widget


def spin_box(
    minimum: int, maximum: int, value: int, *, suffix: str = "", width: int = 0
) -> StableSpinBox:
    widget = StableSpinBox()
    widget.setRange(minimum, maximum)
    widget.setValue(value)
    if suffix:
        widget.setSuffix(suffix)
    if width > 0:
        widget.setFixedWidth(width)
    return widget


def group(title: str) -> tuple[QGroupBox, QVBoxLayout]:
    """返回 (分组框, 纵向布局)，统一内边距与标题样式。"""
    box = QGroupBox(title)
    layout = QVBoxLayout(box)
    layout.setContentsMargins(10, 8, 10, 8)
    layout.setSpacing(7)
    return box, layout


def subtitle(text: str, *, wrap: bool = True) -> QLabel:
    label = QLabel(text)
    label.setProperty("muted", True)
    label.setWordWrap(wrap)
    return label


def section_title(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("sectionTitle", True)
    return label


def mono_label(text: str = "-") -> QLabel:
    label = QLabel(text)
    label.setProperty("mono", True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


class ChannelIndicator(QWidget):
    """连接/在线指示灯：颜色只表达链路状态，错误详情写在状态栏与日志。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._online = False
        self.setFixedSize(12, 12)
        self.setToolTip("未连接")

    def set_online(self, online: bool, description: str = "") -> None:
        self._online = bool(online)
        self.setToolTip(description or ("已连接" if online else "未连接"))
        self.update()

    def is_online(self) -> bool:
        return self._online

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = QColor(COLORS["success"] if self._online else COLORS["stale"])
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(6.0, 6.0), 4.6, 4.6)
        painter.end()


class StatTile(QFrame):
    """摘要条中的单个统计单元：一个数值 + 一行说明。"""

    def __init__(self, caption: str, value: str = "-", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("statTile")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 6, 9, 6)
        layout.setSpacing(1)
        self.value_label = QLabel(value)
        self.value_label.setObjectName("statValue")
        self.caption_label = QLabel(caption)
        self.caption_label.setObjectName("statCaption")
        layout.addWidget(self.value_label)
        layout.addWidget(self.caption_label)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def set_value(self, text: str) -> None:
        self.value_label.setText(text)


class SummaryCard(QWidget):
    """模式 B 的智能识别摘要卡：一行结论 + 一行证据，替代长串参数说明。"""

    def __init__(self, title: str = "等待输入", detail: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("summaryCard")
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 7, 10, 7)
        layout.setSpacing(4)
        self.title_label = QLabel(title)
        self.title_label.setProperty("badge", True)
        self.title_label.setWordWrap(True)
        self.detail_label = subtitle(detail)
        layout.addWidget(self.title_label)
        layout.addWidget(self.detail_label)

    def set_summary(self, title: str, detail: str = "") -> None:
        self.title_label.setText(title)
        self.detail_label.setText(detail)
        self.detail_label.setVisible(bool(detail))


class CollapsibleSection(QWidget):
    """渐进式披露容器：默认折叠高级参数，展开后仍属于同一页。"""

    toggled = Signal(bool)

    def __init__(
        self,
        title: str = "高级微调",
        *,
        expanded: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self._expanded = expanded
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.toggle_button = QPushButton()
        self.toggle_button.setCheckable(True)
        self.toggle_button.setProperty("linkBtn", True)
        self.toggle_button.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed
        )
        # 展开箭头使用随包 SVG，避免依赖系统字体中的三角/方框字形。
        self.toggle_button.setIconSize(QSize(10, 8))
        self.toggle_button.toggled.connect(self._on_toggled)
        layout.addWidget(self.toggle_button)
        self.body = QWidget(self)
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(2, 2, 2, 0)
        self.body_layout.setSpacing(6)
        layout.addWidget(self.body)
        self.set_expanded(expanded, emit=False)

    def is_expanded(self) -> bool:
        return self._expanded

    def set_expanded(self, expanded: bool, *, emit: bool = True) -> None:
        self._expanded = bool(expanded)
        self.toggle_button.blockSignals(True)
        self.toggle_button.setChecked(self._expanded)
        self.toggle_button.blockSignals(False)
        self.toggle_button.setText(self._title)
        arrow = "up.svg" if self._expanded else "down.svg"
        self.toggle_button.setIcon(QIcon(str(icons_dir() / arrow)))
        self.body.setVisible(self._expanded)
        if emit:
            self.toggled.emit(self._expanded)

    def _on_toggled(self, expanded: bool) -> None:
        self.set_expanded(expanded, emit=False)
        self.toggled.emit(expanded)


@dataclass(frozen=True)
class SummaryMetric:
    """摘要条上的一个指标：标签 + 值 + 单位 + 状态，不绑定业务字段。"""

    label: str
    value: str
    unit: str = ""
    severity: str = "ok"


class SummaryStrip(QWidget):
    """单行卡片式状态摘要条（6~8 项），位于设备连接与页签之间。

    只负责渲染，不读取协议；调用方按字段映射计算 `SummaryMetric` 后整体下发。
    指标数量变化时重建卡片，数量固定时只更新文本，避免每帧重建布局。
    """

    def __init__(self, *, max_items: int = 8, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("summaryStrip")
        self.setFixedHeight(64)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._max_items = max(1, int(max_items))
        self._metrics: list[SummaryMetric] = []
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(6)

    def metrics(self) -> list[SummaryMetric]:
        return list(self._metrics)

    def set_metrics(self, metrics: Iterable[SummaryMetric]) -> None:
        items = list(metrics)[: self._max_items]
        if items == self._metrics:
            return
        same_shape = len(items) == len(self._metrics) and all(
            new.label == old.label for new, old in zip(items, self._metrics)
        )
        self._metrics = items
        if same_shape:
            self._update_values()
        else:
            self._rebuild()

    def _rebuild(self) -> None:
        layout = self.layout()
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for metric in self._metrics:
            layout.addWidget(self._make_tile(metric), 1)

    def _update_values(self) -> None:
        layout = self.layout()
        for index, metric in enumerate(self._metrics):
            item = layout.itemAt(index)
            tile = item.widget() if item is not None else None
            if tile is None:
                continue
            tile.setProperty("severity", metric.severity)
            tile.style().unpolish(tile)
            tile.style().polish(tile)
            value = tile.findChild(QLabel, "summaryValue")
            unit = tile.findChild(QLabel, "summaryUnit")
            if value is not None:
                value.setText(metric.value)
            if unit is not None:
                unit.setText(metric.unit)
                unit.setVisible(bool(metric.unit))
            tile.setToolTip(f"{metric.label}: {metric.value} {metric.unit}".strip())

    def _make_tile(self, metric: SummaryMetric) -> QFrame:
        tile = QFrame()
        tile.setObjectName("summaryTile")
        tile.setProperty("severity", metric.severity)
        box = QVBoxLayout(tile)
        box.setContentsMargins(9, 5, 9, 5)
        box.setSpacing(1)
        caption = QLabel(metric.label)
        caption.setObjectName("summaryLabel")
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(3)
        value = QLabel(metric.value)
        value.setObjectName("summaryValue")
        unit = QLabel(metric.unit)
        unit.setObjectName("summaryUnit")
        unit.setVisible(bool(metric.unit))
        row.addWidget(value)
        row.addWidget(unit)
        row.addStretch(1)
        box.addWidget(caption)
        box.addLayout(row)
        tile.setToolTip(f"{metric.label}: {metric.value} {metric.unit}".strip())
        return tile

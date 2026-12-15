"""120 周期原生 QPainter 实时波形窗口（零重型依赖）。

沿用已验证的交互范式：

- 独立非模态窗口，与主窗共享 `WindowGroup` 置顶状态；
- 每个参数一张卡片，量程自适应，枚举量画阶梯线；
- 悬停显示周期号/时间/显示值与准星，异常点用 warning/error 颜色高亮；
- 卡片可按住标题拖动重排，左侧已选列表也支持内部拖拽，顺序持久化；
- 只读历史缓存，不反向触发协议请求，切页签或关窗都不影响主窗采集。
"""
from __future__ import annotations

from datetime import datetime
from typing import Callable, Sequence

from PySide6.QtCore import QMimeData, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QDrag,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .telemetry_history import (
    DEFAULT_HISTORY_CYCLES,
    SeriesHistory,
    SeriesMeta,
    SeriesPoint,
)
from .theme import COLORS
from .widgets import button, combo, group
from .window_chrome import FramelessWindow, WindowGroup

CARD_MIME_TYPE = "application/x-hosttool-plot-key"


def format_axis_value(value: float) -> str:
    """轴刻度格式：避免 1e-07 与 100000.0 混排，并消灭 "-0" 刻度。"""
    if abs(value) < 1e-9:
        return "0"
    magnitude = abs(value)
    if magnitude >= 10000 or (0 < magnitude < 0.01):
        text = f"{value:.2e}"
    elif abs(value - round(value)) < 1e-6:
        text = str(int(round(value)))
    else:
        text = f"{value:.3g}"
    return "0" if text in ("-0", "-0.0", "-0.00") else text


def axis_tick_labels(low: float, high: float, steps: int = 5) -> list[str]:
    """生成 5 档刻度文本；范围极窄导致重复时提高有效数字，避免重复零刻度。"""
    if steps < 2:
        raise ValueError("steps must be >= 2")
    values = [low + index / (steps - 1) * (high - low) for index in range(steps)]
    labels = [format_axis_value(value) for value in values]
    if len(set(labels)) < len(labels):
        labels = [
            "0" if abs(value) < 1e-9 else f"{value:.6g}" for value in values
        ]
    return ["0" if label in ("-0", "-0.0", "-0.00") else label for label in labels]


class WaveformCanvas(QWidget):
    """单个参数的 120 周期折线画布，支持悬停读数。"""

    def __init__(self, meta: SeriesMeta, max_cycles: int = DEFAULT_HISTORY_CYCLES) -> None:
        super().__init__()
        self.meta = meta
        self.max_cycles = max_cycles
        self._points: list[SeriesPoint] = []
        self._channel = 0
        self._hover_index: int | None = None
        self.setMinimumHeight(156)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)

    def set_series(self, channel: int, points: Sequence[SeriesPoint]) -> None:
        self._channel = int(channel)
        self._points = list(points)
        if self._hover_index is not None and self._hover_index >= len(self._points):
            self._hover_index = None
        self.update()

    def points(self) -> list[SeriesPoint]:
        return list(self._points)

    def _plot_rect(self) -> QRectF:
        return QRectF(
            58.0, 12.0, max(10.0, self.width() - 72.0), max(10.0, self.height() - 34.0)
        )

    def _y_bounds(self) -> tuple[float, float]:
        if not self._points:
            return 0.0, 1.0
        values = [point.value for point in self._points]
        low, high = min(values), max(values)
        if abs(high - low) < 1e-9:
            pad = max(1.0, abs(low) * 0.1)
            return low - pad, high + pad
        margin = (high - low) * 0.12
        return low - margin, high + margin

    @staticmethod
    def _x_for_index(rect: QRectF, index: int, count: int) -> float:
        if count <= 1:
            return rect.left() + rect.width() * 0.5
        return rect.left() + rect.width() * (index / max(1, count - 1))

    @staticmethod
    def _y_for_value(rect: QRectF, value: float, low: float, high: float) -> float:
        ratio = (value - low) / max(1e-12, high - low)
        return rect.bottom() - ratio * rect.height()

    def mouseMoveEvent(self, event) -> None:
        if not self._points:
            if self._hover_index is not None:
                self._hover_index = None
                self.update()
            return
        rect = self._plot_rect()
        pos = event.position()
        if not rect.contains(pos):
            if self._hover_index is not None:
                self._hover_index = None
                self.update()
            return
        count = len(self._points)
        if count == 1:
            index = 0
        else:
            ratio = (pos.x() - rect.left()) / max(1.0, rect.width())
            index = max(0, min(count - 1, round(ratio * (count - 1))))
        if index != self._hover_index:
            self._hover_index = index
            self.update()

    def leaveEvent(self, event) -> None:
        if self._hover_index is not None:
            self._hover_index = None
            self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self._plot_rect()
        painter.fillRect(self.rect(), QColor("#ffffff"))
        painter.fillRect(rect, QColor("#fbfcfe"))
        painter.setPen(QPen(QColor("#9eb0c4"), 1))
        painter.drawRect(rect)

        if not self._points:
            painter.setPen(QColor(COLORS["muted"]))
            painter.setFont(QFont("Microsoft YaHei UI", 9))
            painter.drawText(
                rect,
                Qt.AlignmentFlag.AlignCenter,
                f"等待通道 {self._channel} 的 {self.meta.name} 上报（最多显示 {self.max_cycles} 周期）",
            )
            painter.end()
            return

        low, high = self._y_bounds()
        painter.setFont(QFont("Consolas", 8))
        grid_pen = QPen(QColor("#d2dde8"), 1, Qt.PenStyle.DashLine)
        text_pen = QPen(QColor(COLORS["muted"]))
        labels = axis_tick_labels(low, high)
        previous_label: str | None = None
        for step in range(5):
            ratio = step / 4.0
            y = rect.bottom() - ratio * rect.height()
            if 0 < step < 4:
                painter.setPen(grid_pen)
                painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            label = labels[step]
            if label != previous_label:
                painter.setPen(text_pen)
                painter.drawText(
                    QRectF(2.0, y - 8.0, rect.left() - 6.0, 16.0),
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    label,
                )
                previous_label = label

        count = len(self._points)
        coords = [
            QPointF(
                self._x_for_index(rect, index, count),
                self._y_for_value(rect, point.value, low, high),
            )
            for index, point in enumerate(self._points)
        ]

        line_path = QPainterPath()
        line_path.moveTo(coords[0])
        for index in range(1, count):
            if self.meta.is_enum:
                # 枚举量按阶梯线绘制，避免把离散状态画成连续过渡。
                line_path.lineTo(QPointF(coords[index].x(), coords[index - 1].y()))
            line_path.lineTo(coords[index])

        if count > 1:
            fill_path = QPainterPath(line_path)
            fill_path.lineTo(QPointF(coords[-1].x(), rect.bottom()))
            fill_path.lineTo(QPointF(coords[0].x(), rect.bottom()))
            fill_path.closeSubpath()
            gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            base = QColor(self.meta.color)
            gradient.setColorAt(0.0, QColor(base.red(), base.green(), base.blue(), 34))
            gradient.setColorAt(1.0, QColor(base.red(), base.green(), base.blue(), 4))
            painter.fillPath(fill_path, gradient)

        curve_color = QColor(self.meta.color)
        painter.setPen(QPen(curve_color, 1.8))
        painter.drawPath(line_path)

        for index, point in enumerate(self._points):
            if point.severity in ("warning", "error") or count <= 24:
                dot_color = (
                    QColor(COLORS["error"])
                    if point.severity == "error"
                    else QColor(COLORS["warning"])
                    if point.severity == "warning"
                    else curve_color
                )
                radius = 3.2 if point.severity in ("warning", "error") else 2.2
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(dot_color)
                painter.drawEllipse(coords[index], radius, radius)

        painter.setPen(text_pen)
        painter.drawText(
            QRectF(rect.left(), rect.bottom() + 3.0, 120.0, 16.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"周期 #{self._points[0].cycle}",
        )
        painter.drawText(
            QRectF(rect.right() - 200.0, rect.bottom() + 3.0, 200.0, 16.0),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"周期 #{self._points[-1].cycle}（共 {count}/{self.max_cycles}）",
        )

        if self._hover_index is not None and 0 <= self._hover_index < count:
            point = self._points[self._hover_index]
            coord = coords[self._hover_index]
            painter.setPen(QPen(QColor("#8299b6"), 1, Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(coord.x(), rect.top()), QPointF(coord.x(), rect.bottom()))
            painter.setPen(QPen(QColor("#ffffff"), 1.5))
            painter.setBrush(curve_color)
            painter.drawEllipse(coord, 4.2, 4.2)

            try:
                stamp = datetime.fromtimestamp(point.timestamp).strftime("%H:%M:%S")
            except (OSError, OverflowError, ValueError):
                stamp = f"{point.timestamp:.3f}s"
            tip = f"#{point.cycle} · {stamp} · {point.display}"
            painter.setFont(QFont("Microsoft YaHei UI", 8))
            metrics = painter.fontMetrics()
            width = metrics.horizontalAdvance(tip) + 14
            height = metrics.height() + 8
            x = coord.x() + 10.0
            if x + width > rect.right() - 2.0:
                x = coord.x() - width - 10.0
            x = max(rect.left() + 2.0, x)
            y = max(rect.top() + 4.0, min(coord.y() - height - 6.0, rect.bottom() - height - 4.0))
            badge = QRectF(x, y, width, height)
            painter.setPen(QPen(QColor("#9fb6d6"), 1))
            painter.setBrush(QColor(255, 255, 255, 240))
            painter.drawRoundedRect(badge, 4, 4)
            painter.setPen(QColor(COLORS["text"]))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, tip)
        painter.end()


class _DragHandle(QWidget):
    """矢量绘制的 6 点拖拽手柄，不依赖系统字体字形。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(12, 18)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#5e6c7d"))
        for row in range(3):
            for column in range(2):
                painter.drawEllipse(
                    QPointF(3.5 + column * 5.0, 4.0 + row * 5.0), 1.3, 1.3
                )
        painter.end()


class WaveformCard(QFrame):
    """单个参数的波形卡片，支持按住标题区拖动排序。"""

    remove_requested = Signal(str)

    def __init__(self, meta: SeriesMeta, max_cycles: int = DEFAULT_HISTORY_CYCLES) -> None:
        super().__init__()
        self.meta = meta
        self.field_key = meta.key
        self._drag_start: QPoint | None = None
        self.setObjectName("waveformCard")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        self.header = QWidget(self)
        self.header.setCursor(Qt.CursorShape.OpenHandCursor)
        self.header.setToolTip("按住此处上下拖动可调整波形图顺序")
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(6)
        header_layout.addWidget(_DragHandle(self.header))

        badge = QLabel(meta.group)
        badge.setObjectName("plotBadge")
        header_layout.addWidget(badge)

        title = QLabel(meta.name)
        title.setProperty("sectionTitle", True)
        header_layout.addWidget(title)

        sub = QLabel(f"{meta.code}" + (f" · {meta.unit}" if meta.unit else ""))
        sub.setProperty("muted", True)
        header_layout.addWidget(sub)
        header_layout.addStretch(1)

        self.stats_label = QLabel("暂无数据")
        self.stats_label.setFont(QFont("Consolas", 8))
        self.stats_label.setProperty("muted", True)
        header_layout.addWidget(self.stats_label)

        self.remove_button = button("移除", lambda: self.remove_requested.emit(self.field_key))
        self.remove_button.setObjectName("plotRemoveButton")
        self.remove_button.setToolTip("从波形页移除该参数")
        header_layout.addWidget(self.remove_button)
        layout.addWidget(self.header)

        self.canvas = WaveformCanvas(meta, max_cycles=max_cycles)
        layout.addWidget(self.canvas)

    def update_series(self, channel: int, points: Sequence[SeriesPoint]) -> None:
        self.canvas.set_series(channel, points)
        if not points:
            self.stats_label.setText("暂无数据")
            return
        values = [point.value for point in points]
        latest = points[-1].display
        unit = f" {self.meta.unit}" if self.meta.unit else ""
        self.stats_label.setText(
            f"最新 {latest}  |  最小 {format_axis_value(min(values))}{unit}"
            f"  最大 {format_axis_value(max(values))}{unit}"
        )

    def mousePressEvent(self, event) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.header.geometry().contains(event.position().toPoint())
            and not self.remove_button.geometry().contains(
                self.header.mapFromParent(event.position().toPoint())
            )
        ):
            self._drag_start = event.position().toPoint()
            self.header.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if (
            self._drag_start is not None
            and event.buttons() & Qt.MouseButton.LeftButton
            and (event.position().toPoint() - self._drag_start).manhattanLength()
            >= QApplication.startDragDistance()
        ):
            self._drag_start = None
            self.header.setCursor(Qt.CursorShape.OpenHandCursor)
            drag = QDrag(self)
            mime = QMimeData()
            mime.setData(CARD_MIME_TYPE, self.field_key.encode("utf-8"))
            drag.setMimeData(mime)
            pixmap = self.grab()
            if pixmap.width() > 360:
                pixmap = pixmap.scaledToWidth(
                    360, Qt.TransformationMode.SmoothTransformation
                )
            drag.setPixmap(pixmap)
            drag.setHotSpot(QPoint(24, 16))
            drag.exec(Qt.DropAction.MoveAction)
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_start = None
        self.header.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(event)


class WaveformListContainer(QWidget):
    """支持拖拽重排波形卡片的垂直容器，落点位置用主题蓝横线提示。"""

    order_changed = Signal(list)

    def __init__(self) -> None:
        super().__init__()
        self.setAcceptDrops(True)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(4, 4, 4, 4)
        self._layout.setSpacing(10)
        self._cards: list[WaveformCard] = []
        self._drop_indicator_y: int | None = None

        self.empty_label = QLabel(
            "尚未选择观察参数。\n请在左侧勾选变量，支持同时观察多组数据并拖动排序。"
        )
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setProperty("muted", True)
        self.empty_label.setMinimumHeight(180)
        self._layout.addWidget(self.empty_label)
        self._layout.addStretch(1)

    @property
    def cards(self) -> list[WaveformCard]:
        return list(self._cards)

    def set_cards(self, cards: Sequence[WaveformCard]) -> None:
        for old in self._cards:
            self._layout.removeWidget(old)
            old.setParent(None)
        self._cards = list(cards)
        for index, card in enumerate(self._cards):
            self._layout.insertWidget(index, card)
        self.empty_label.setVisible(not self._cards)

    def _target_index(self, pos_y: int) -> tuple[int, int]:
        if not self._cards:
            return 0, 4
        for index, card in enumerate(self._cards):
            geometry = card.geometry()
            if pos_y < geometry.center().y():
                return index, max(2, geometry.top() - 5)
        last = self._cards[-1].geometry()
        return len(self._cards), last.bottom() + 5

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasFormat(CARD_MIME_TYPE):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if not event.mimeData().hasFormat(CARD_MIME_TYPE):
            event.ignore()
            return
        _, line_y = self._target_index(int(event.position().y()))
        self._drop_indicator_y = line_y
        self.update()
        event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:
        self._drop_indicator_y = None
        self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:
        self._drop_indicator_y = None
        self.update()
        if not event.mimeData().hasFormat(CARD_MIME_TYPE):
            event.ignore()
            return
        key = bytes(event.mimeData().data(CARD_MIME_TYPE)).decode("utf-8", "ignore")
        order = [card.field_key for card in self._cards]
        if key not in order:
            event.ignore()
            return
        target, _ = self._target_index(int(event.position().y()))
        old_index = order.index(key)
        order.pop(old_index)
        if target > old_index:
            target -= 1
        order.insert(max(0, min(len(order), target)), key)
        event.acceptProposedAction()
        self.order_changed.emit(order)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._drop_indicator_y is not None:
            painter = QPainter(self)
            painter.setPen(QPen(QColor(COLORS["accent"]), 2.5))
            painter.drawLine(8, self._drop_indicator_y, self.width() - 8, self._drop_indicator_y)
            painter.end()


class CheckableCatalogList(QListWidget):
    """点击整行（含文字）即可切换勾选，避免必须精确点中小方框。"""

    def __init__(self) -> None:
        super().__init__()
        self._pressed_item: QListWidgetItem | None = None
        self._pressed_state: Qt.CheckState | None = None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            item = self.itemAt(event.position().toPoint())
            self._pressed_item = item
            self._pressed_state = item.checkState() if item is not None else None
        else:
            self._pressed_item = None
            self._pressed_state = None
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        item = self._pressed_item
        previous = self._pressed_state
        self._pressed_item = None
        self._pressed_state = None
        super().mouseReleaseEvent(event)
        if (
            event.button() == Qt.MouseButton.LeftButton
            and item is not None
            and item is self.itemAt(event.position().toPoint())
            and item.checkState() == previous
        ):
            item.setCheckState(
                Qt.CheckState.Unchecked
                if previous == Qt.CheckState.Checked
                else Qt.CheckState.Checked
            )


class ReorderableSelectedList(QListWidget):
    """已选参数列表：内部拖拽排序，顺序由 `order_changed` 回传。"""

    order_changed = Signal(list)

    def __init__(self) -> None:
        super().__init__()
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)

    def dropEvent(self, event) -> None:
        super().dropEvent(event)
        order = [
            self.item(index).data(Qt.ItemDataRole.UserRole)
            for index in range(self.count())
        ]
        self.order_changed.emit(order)


class TelemetryPlotWindow(FramelessWindow):
    """独立非模态波形监视窗口。"""

    fields_changed = Signal(list)

    def __init__(
        self,
        history: SeriesHistory,
        *,
        initial_fields: Sequence[str] | None = None,
        initial_channel: int = 0,
        group: WindowGroup | None = None,
        on_fields_changed: Callable[[list[str]], None] | None = None,
        app_version: str = "",
    ) -> None:
        title = "波形监视" + (f" · v{app_version}" if app_version else "")
        super().__init__(title, group=group)
        self.resize(1280, 800)
        self.setMinimumSize(960, 560)
        self.history = history
        self._on_fields_changed = on_fields_changed
        self._channel = int(initial_channel)
        self._selected_order: list[str] = []
        self._cards_by_key: dict[str, WaveformCard] = {}
        self._paused = False
        self._dirty = False
        self._syncing_catalog = False

        self._build_ui()
        self.set_selected_fields(list(initial_fields or []), emit=False)

        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(self._on_refresh_tick)
        self._refresh_timer.start(100)

    # -------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.pause_button = button("暂停刷新", self._toggle_pause)
        self.pause_button.setCheckable(True)
        toolbar.addWidget(self.pause_button)
        toolbar.addWidget(button("清空当前通道波形", self._clear_current_channel))
        self.sidebar_button = button("隐藏参数栏", self._toggle_sidebar)
        self.sidebar_button.setCheckable(True)
        toolbar.addWidget(self.sidebar_button)
        toolbar.addStretch(1)
        self.summary_label = QLabel()
        self.summary_label.setProperty("muted", True)
        toolbar.addWidget(self.summary_label)
        self.content_layout.addLayout(toolbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        self.sidebar = QWidget()
        self.sidebar.setMinimumWidth(320)
        self.sidebar.setMaximumWidth(520)
        side_layout = QVBoxLayout(self.sidebar)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.setSpacing(8)

        selected_box, selected_layout = group("已选波形（拖动调整前后顺序）")
        self.selected_list = ReorderableSelectedList()
        self.selected_list.setMinimumHeight(120)
        self.selected_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.selected_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.selected_list.order_changed.connect(self.reorder_fields)
        selected_layout.addWidget(self.selected_list, 1)
        selected_actions = QHBoxLayout()
        selected_actions.addStretch(1)
        selected_actions.addWidget(
            button("清空选择", lambda: self.set_selected_fields([], emit=True))
        )
        selected_layout.addLayout(selected_actions)
        side_layout.addWidget(selected_box, 2)

        catalog_box, catalog_layout = group("选择观察参数")
        filter_row = QHBoxLayout()
        filter_row.setSpacing(6)
        self.group_filter = combo([("全部分组", None)])
        for name in self.history.groups():
            self.group_filter.addItem(name, name)
        self.group_filter.setFixedWidth(110)
        self.group_filter.currentIndexChanged.connect(self._populate_catalog)
        self.include_enums = QCheckBox("包含枚举量")
        self.include_enums.toggled.connect(self._populate_catalog)
        self.load_group_button = button("加载分组", self._load_current_group)
        self.load_group_button.setToolTip("一键加载当前筛选分组下的全部可绘图字段")
        filter_row.addWidget(self.group_filter)
        filter_row.addWidget(self.include_enums)
        filter_row.addStretch(1)
        filter_row.addWidget(self.load_group_button)
        catalog_layout.addLayout(filter_row)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索名称或代号")
        self.search_edit.textChanged.connect(self._populate_catalog)
        catalog_layout.addWidget(self.search_edit)

        self.catalog_list = CheckableCatalogList()
        self.catalog_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.catalog_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.catalog_list.itemChanged.connect(self._on_catalog_item_changed)
        catalog_layout.addWidget(self.catalog_list, 1)
        side_layout.addWidget(catalog_box, 3)
        splitter.addWidget(self.sidebar)

        self.waveform_frame = QFrame()
        self.waveform_frame.setObjectName("waveformFrame")
        frame_layout = QVBoxLayout(self.waveform_frame)
        frame_layout.setContentsMargins(8, 8, 8, 8)
        frame_layout.setSpacing(0)
        self.scroll_area = QScrollArea()
        self.scroll_area.setObjectName("waveformScrollArea")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.card_container = WaveformListContainer()
        self.card_container.setObjectName("waveformContainer")
        self.card_container.order_changed.connect(self.reorder_fields)
        self.scroll_area.setWidget(self.card_container)
        frame_layout.addWidget(self.scroll_area, 1)
        splitter.addWidget(self.waveform_frame)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([380, 880])
        self.content_layout.addWidget(splitter, 1)
        self._populate_catalog()

    # -------------------------------------------------------------- 字段
    def current_channel(self) -> int:
        return self._channel

    def set_channel(self, channel: int) -> None:
        if int(channel) != self._channel:
            self._channel = int(channel)
            self.refresh_now()

    def selected_fields(self) -> list[str]:
        return list(self._selected_order)

    def set_selected_fields(self, keys: Sequence[str], *, emit: bool = True) -> None:
        cleaned: list[str] = []
        seen: set[str] = set()
        for key in keys:
            if self.history.meta(key) is not None and key not in seen:
                cleaned.append(key)
                seen.add(key)
        self._selected_order = cleaned
        self._rebuild_cards()
        self._sync_selected_list()
        self._sync_catalog_checks()
        self.refresh_now()
        if emit:
            self._notify_fields_changed()

    def reorder_fields(self, new_order: Sequence[str]) -> None:
        valid = [key for key in new_order if self.history.meta(key) is not None]
        if valid != self._selected_order:
            self.set_selected_fields(valid)

    def _remove_field(self, key: str) -> None:
        if key in self._selected_order:
            self.set_selected_fields(
                [item for item in self._selected_order if item != key]
            )

    def _rebuild_cards(self) -> None:
        cards: list[WaveformCard] = []
        for key in self._selected_order:
            card = self._cards_by_key.get(key)
            if card is None:
                meta = self.history.meta(key)
                if meta is None:
                    continue
                card = WaveformCard(meta, max_cycles=self.history.max_cycles)
                card.remove_requested.connect(self._remove_field)
                self._cards_by_key[key] = card
            cards.append(card)
        for key in list(self._cards_by_key):
            if key not in self._selected_order:
                self._cards_by_key.pop(key, None)
        self.card_container.set_cards(cards)
        self.refresh_now()

    def _sync_selected_list(self) -> None:
        self.selected_list.blockSignals(True)
        self.selected_list.clear()
        for key in self._selected_order:
            meta = self.history.meta(key)
            if meta is None:
                continue
            item = QListWidgetItem(f"{meta.group} · {meta.name}（{meta.code}）")
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.selected_list.addItem(item)
        self.selected_list.blockSignals(False)

    def _populate_catalog(self, *args) -> None:
        if self._syncing_catalog:
            return
        self._syncing_catalog = True
        try:
            chosen_group = self.group_filter.currentData()
            keyword = self.search_edit.text().strip().lower()
            self.catalog_list.clear()
            for meta in self.history.metas(
                chosen_group, include_enums=self.include_enums.isChecked()
            ):
                text = f"{meta.name}（{meta.code}）"
                if keyword and keyword not in text.lower():
                    continue
                item = QListWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, meta.key)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(
                    Qt.CheckState.Checked
                    if meta.key in self._selected_order
                    else Qt.CheckState.Unchecked
                )
                self.catalog_list.addItem(item)
        finally:
            self._syncing_catalog = False

    def _sync_catalog_checks(self) -> None:
        self._syncing_catalog = True
        try:
            for index in range(self.catalog_list.count()):
                item = self.catalog_list.item(index)
                key = item.data(Qt.ItemDataRole.UserRole)
                item.setCheckState(
                    Qt.CheckState.Checked
                    if key in self._selected_order
                    else Qt.CheckState.Unchecked
                )
        finally:
            self._syncing_catalog = False

    def _on_catalog_item_changed(self, item: QListWidgetItem) -> None:
        if self._syncing_catalog:
            return
        key = item.data(Qt.ItemDataRole.UserRole)
        if not key:
            return
        order = list(self._selected_order)
        if item.checkState() == Qt.CheckState.Checked:
            if key not in order:
                order.append(key)
        elif key in order:
            order.remove(key)
        self.set_selected_fields(order)

    def _load_current_group(self) -> None:
        chosen_group = self.group_filter.currentData()
        metas = self.history.metas(
            chosen_group, include_enums=self.include_enums.isChecked()
        )
        self.set_selected_fields([meta.key for meta in metas])

    # -------------------------------------------------------------- 刷新
    def _toggle_pause(self, checked: bool) -> None:
        self._paused = bool(checked)
        self.pause_button.setText("继续刷新" if self._paused else "暂停刷新")
        if not self._paused:
            self.refresh_now()

    def _toggle_sidebar(self, checked: bool) -> None:
        self.sidebar.setVisible(not checked)
        self.sidebar_button.setText("显示参数栏" if checked else "隐藏参数栏")

    def _clear_current_channel(self) -> None:
        self.history.clear(self._channel)
        self.refresh_now()

    def mark_dirty(self) -> None:
        self._dirty = True

    def _on_refresh_tick(self) -> None:
        if self._dirty and not self._paused:
            self._dirty = False
            self.refresh_now()

    def refresh_now(self) -> None:
        if self._paused:
            return
        for key, card in self._cards_by_key.items():
            card.update_series(self._channel, self.history.series(self._channel, key))
        self.summary_label.setText(
            f"通道 {self._channel} · 已选 {len(self._selected_order)} 项 · "
            f"缓存 {self.history.max_cycles} 周期"
        )

    def _notify_fields_changed(self) -> None:
        fields = self.selected_fields()
        self.fields_changed.emit(fields)
        if self._on_fields_changed is not None:
            self._on_fields_changed(fields)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._refresh_timer.isActive():
            self._refresh_timer.start(100)
        self.refresh_now()

    def closeEvent(self, event) -> None:
        self._refresh_timer.stop()
        super().closeEvent(event)

"""高分屏 1 物理像素网格表格：PixelGrid / GridTableView / TablePane。

为什么不用 Qt 原生网格线：

- 在 Windows 125%/150% 缩放下，1 逻辑像素网格线会落到 1.25/1.5 物理像素边界，
  被抗锯齿摊薄成忽粗忽细甚至整行缺失；
- 原生 `setShowGrid(True)` 还会在末列/末行产生半截线。

因此这里关闭原生网格，由 `paint_pixel_lines()` 在 device 像素坐标系里直接
填充 1 像素矩形，并把表头拆到独立 `GridHeader`，避免表头与内容滚动不同步。

使用约定：

- 表格模型只负责数据；表格对象负责列宽/排序；
- 需要固定表头时用 `TablePane(view)` 包一层，不要自己再造表头；
- 不要在 QSS 里再设置 `gridline-color` 与 `QHeaderView::section` 边框。
"""
from __future__ import annotations

from math import ceil

from PySide6.QtCore import QEvent, QPointF, QTimer, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHeaderView,
    QLayout,
    QTableView,
    QTableWidget,
    QVBoxLayout,
)

from .theme import TABLE_LINE_COLOR


def paint_pixel_lines(
    widget,
    xs=(),
    ys=(),
    bottom: float | None = None,
    outer: bool = False,
    heading: float = 0.0,
) -> None:
    """在 widget 上按 1 物理像素绘制纵向/横向分隔线。

    xs/ys 使用控件逻辑坐标；函数内部换算到设备像素后取整，保证每条线严格占
    一个物理像素。heading 大于 0 时先铺满表头底色，避免表头与内容之间透出画布。
    """
    ratio = widget.devicePixelRatioF()
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    transform = painter.deviceTransform()
    origin = transform.map(QPointF(0, 0))
    extent = transform.map(QPointF(widget.width(), widget.height()))
    # 子控件在整个窗口中的物理原点也可能是小数，不能只对自身宽高取整。
    left = ceil(origin.x() - 1e-6)
    top = ceil(origin.y() - 1e-6)
    right = round(extent.x()) - 1
    last = round(extent.y()) - 1
    if right <= left or last <= top:
        painter.end()
        return

    # 抵消设备矩阵：随后所有坐标都是设备像素，填充矩形即为精确的 1 像素线。
    inverse = transform.inverted()[0]
    painter.setWorldTransform(inverse)
    color = QColor(TABLE_LINE_COLOR)

    if heading > 0:
        heading_bottom = round(origin.y() + heading * ratio)
        painter.fillRect(
            left, top, right - left + 1, max(0, heading_bottom - top),
            QColor("#f3f6f9"),
        )

    end = min(last, round(origin.y() + bottom * ratio) - 1) if bottom is not None else last
    for x in xs:
        painter.fillRect(
            round(origin.x() + x * ratio) - 1, top, 1, max(0, end - top + 1), color
        )
    for y in ys:
        painter.fillRect(
            left, round(origin.y() + y * ratio) - 1, right - left + 1, 1, color
        )
    if outer:
        # 用完整落在裁切区内的像素矩形画四边，不在裁切边缘居中描边。
        painter.fillRect(left, top, right - left + 1, 1, color)
        painter.fillRect(left, last, right - left + 1, 1, color)
        painter.fillRect(left, top, 1, last - top + 1, color)
        painter.fillRect(right, top, 1, last - top + 1, color)
    painter.end()


class PixelGrid:
    """内容仍由 Qt 原生绘制，网格只额外绘制一次，且始终为 1 物理像素的 mixin。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setShowGrid(False)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        model = self.model()
        if model is None:
            return
        count = model.rowCount()
        if count <= 0:
            return
        first = self.rowAt(0)
        if first < 0:
            return
        last = self.rowAt(self.viewport().height() - 1)
        if last < 0:
            last = count - 1
        ys = [
            self.rowViewportPosition(row) + self.rowHeight(row)
            for row in range(first, last + 1)
            if not self.isRowHidden(row)
        ]
        header = self.horizontalHeader()
        xs = [
            header.sectionViewportPosition(index) + header.sectionSize(index)
            for index in range(header.count())
            if not header.isSectionHidden(index)
        ]
        if not self.verticalScrollBar().isVisible():
            xs = [x for x in xs if x < self.viewport().width()]
        paint_pixel_lines(
            self.viewport(),
            xs,
            [y for y in ys if y < self.viewport().height()],
            bottom=ys[-1] if ys else 0,
        )


class GridTableView(PixelGrid, QTableView):
    """带 1 物理像素网格的 QTableView。"""


class GridTableWidget(PixelGrid, QTableWidget):
    """带 1 物理像素网格的 QTableWidget。"""


class GridHeader(QHeaderView):
    """与内容列宽同步的表头；底部用 1 物理像素线与内容分隔。"""

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        xs = [
            self.sectionViewportPosition(index) + self.sectionSize(index)
            for index in range(self.count())
            if not self.isSectionHidden(index)
        ]
        paint_pixel_lines(
            self.viewport(),
            [x for x in xs if x < self.viewport().width()],
            [self.viewport().height()],
        )


class TablePane(QFrame):
    """固定表头 + 可滚动内容的组合容器。

    表头独占整行，内容表格独占下一行，滚动条仍由 Qt 原生布局管理，不干预
    内部几何；内容末列已填满视口，表头只额外跨过纵向滚动条所在位置。
    """

    def __init__(self, table: QTableView) -> None:
        super().__init__()
        self.setObjectName("tablePane")
        self.setContentsMargins(1, 1, 1, 1)
        self.table = table
        table.pane = self
        self.source_header = table.horizontalHeader()
        self.source_header.hide()
        self.source_header.setStretchLastSection(True)
        table.setProperty("tableBody", True)
        self.header = GridHeader(Qt.Orientation.Horizontal, self)
        self.header.setObjectName("tableHeading")
        self.header.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.header.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.header.setSectionsClickable(self.source_header.sectionsClickable())
        self.header.setHighlightSections(False)
        self._syncing = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        layout.addWidget(self.header)
        layout.addWidget(table, 1)

        self._sync_timer = QTimer(self)
        self._sync_timer.setSingleShot(True)
        self._sync_timer.timeout.connect(self.sync_header)
        for signal in (
            self.source_header.sectionResized,
            self.source_header.sectionCountChanged,
            self.source_header.geometriesChanged,
            table.horizontalScrollBar().valueChanged,
        ):
            signal.connect(self.schedule_sync)
        self.header.sectionResized.connect(self._resize_column)
        for widget in (table, table.viewport(), self.source_header):
            widget.installEventFilter(self)
        self.sync_header()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        paint_pixel_lines(
            self, outer=True, heading=self.header.geometry().bottom() + 1
        )

    def schedule_sync(self, *args) -> None:
        if not self._syncing:
            self._sync_timer.start(0)

    def eventFilter(self, watched, event) -> bool:
        if event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Show,
            QEvent.Type.FontChange,
            QEvent.Type.StyleChange,
        ):
            self.schedule_sync()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.schedule_sync()

    def _resize_column(self, index: int, old: int, new: int) -> None:
        # 可拖动列仍由内容表格持有宽度；固定和拉伸列不接受手动调整。
        if (
            not self._syncing
            and self.source_header.sectionResizeMode(index)
            == QHeaderView.ResizeMode.Interactive
        ):
            self.source_header.resizeSection(
                index, self.source_header.sectionSize(index) + new - old
            )
            self.schedule_sync()

    def sync_header(self) -> None:
        if self._syncing:
            return
        self._syncing = True
        try:
            source = self.source_header
            header = self.header
            if header.model() is not source.model():
                header.setModel(source.model())
            header.setFont(source.font())
            header.setMinimumSectionSize(source.minimumSectionSize())
            header.setFixedHeight(source.sizeHint().height())
            visible = [
                index
                for index in range(source.count())
                if not source.isSectionHidden(index)
            ]
            last = visible[-1] if visible else -1
            # 内容末列已填满视口；表头只额外跨过纵向滚动条所在位置。
            tail = max(
                0, header.viewport().width() - (source.length() - source.offset())
            )
            for index in range(source.count()):
                header.setSectionHidden(index, source.isSectionHidden(index))
                mode = source.sectionResizeMode(index)
                header.setSectionResizeMode(
                    index,
                    QHeaderView.ResizeMode.Interactive
                    if mode == QHeaderView.ResizeMode.Interactive
                    else QHeaderView.ResizeMode.Fixed,
                )
                header.resizeSection(
                    index, source.sectionSize(index) + (tail if index == last else 0)
                )
            header.setOffset(source.offset())
        finally:
            self._syncing = False


def style_table(
    table: QTableView,
    *,
    row_height: int = 30,
    font: QFont | None = None,
    stretch_last: bool = True,
) -> QTableView:
    """统一表格的通用交互语义；列宽仍由调用方按内容决定。"""
    table.setAlternatingRowColors(True)
    table.verticalHeader().hide()
    table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
    table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
    table.setWordWrap(False)
    table.setTextElideMode(Qt.TextElideMode.ElideRight)
    table.verticalHeader().setDefaultSectionSize(row_height)
    header = table.horizontalHeader()
    header.setHighlightSections(False)
    header.setMinimumSectionSize(46)
    header.setStretchLastSection(stretch_last)
    if font is not None:
        table.setFont(font)
        header.setFont(font)
    return table

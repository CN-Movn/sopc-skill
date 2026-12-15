"""无边框 Windows 窗口外壳：矢量标题栏、原生拖动/缩放与置顶窗口组。

关键行为（改动前请读 references/window_chrome.md）：

- 标题栏按钮全部用 QPainter 矢量绘制，不依赖系统字体中的 `— □ ×` 字形；
- 标题栏左键拖动调用 `WindowHandle.startSystemMove()`，保留 Windows 贴靠行为；
- 四边四角缩放使用 `startSystemResize()`，不使用依赖 nativeEvent 的平台分支；
- 置顶状态由 `WindowGroup` 在主窗与副窗之间同步，切换后恢复可见性与窗口状态；
- 最大化时边框、圆角和外边距归零，避免屏幕边缘缝隙。
"""
from __future__ import annotations

import weakref

from PySide6.QtCore import QEvent, QLineF, QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QCloseEvent, QCursor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .theme import APP_QSS, COLORS


class WindowGroup:
    """在主窗口与副窗口之间共享置顶状态。"""

    def __init__(self) -> None:
        self.enabled = False
        self.members: weakref.WeakSet[FramelessWindow] = weakref.WeakSet()

    def add(self, window: "FramelessWindow") -> None:
        self.members.add(window)

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        active = QApplication.activeWindow()
        for member in list(self.members):
            member._apply_always_on_top(self.enabled)
        if active is not None and active in self.members:
            active.raise_()
            active.activateWindow()


class WindowControlButton(QToolButton):
    """标题栏矢量按钮；不依赖系统符号字体，缩放时保持一致形状。"""

    def __init__(self, control: str, tooltip: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.control = control
        self.setToolTip(tooltip)
        self.setFixedSize(46, 35)
        self.setAutoRaise(True)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = QColor(
            COLORS["accent"]
            if self.control == "pin" and self.isChecked()
            else COLORS["text"]
        )
        if self.control == "close" and self.underMouse():
            color = QColor("#ffffff")
        painter.setPen(
            QPen(
                color,
                1.55,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        if self.control == "minimize":
            painter.drawLine(QLineF(cx - 5, cy + 1, cx + 5, cy + 1))
        elif self.control == "maximize":
            painter.drawRect(QRectF(cx - 5, cy - 5, 10, 10))
        elif self.control == "restore":
            painter.drawRect(QRectF(cx - 3, cy - 5, 8, 8))
            painter.drawLine(QLineF(cx - 5, cy - 2.5, cx - 3, cy - 2.5))
            painter.drawLine(QLineF(cx - 5, cy - 2.5, cx - 5, cy + 5))
            painter.drawLine(QLineF(cx - 5, cy + 5, cx + 2.5, cy + 5))
        elif self.control == "close":
            painter.drawLine(QLineF(cx - 4.5, cy - 4.5, cx + 4.5, cy + 4.5))
            painter.drawLine(QLineF(cx + 4.5, cy - 4.5, cx - 4.5, cy + 4.5))
        elif self.control == "pin":
            path = QPainterPath()
            path.moveTo(cx - 4.5, cy - 5)
            path.lineTo(cx + 4.5, cy - 5)
            path.moveTo(cx - 2.5, cy - 5)
            path.lineTo(cx - 2.5, cy - 1.5)
            path.moveTo(cx + 2.5, cy - 5)
            path.lineTo(cx + 2.5, cy - 1.5)
            path.moveTo(cx - 4, cy - 1.5)
            path.lineTo(cx + 4, cy - 1.5)
            path.moveTo(cx - 2.5, cy - 1.5)
            path.lineTo(cx, cy + 2)
            path.lineTo(cx + 2.5, cy - 1.5)
            path.moveTo(cx, cy + 2)
            path.lineTo(cx, cy + 6)
            painter.drawPath(path)
        painter.end()

    def set_control(self, control: str) -> None:
        if self.control != control:
            self.control = control
            self.update()


class WindowTitleBar(QWidget):
    """标题、置顶、最小化、最大化/还原与关闭按钮。"""

    def __init__(self, window: "FramelessWindow") -> None:
        super().__init__(window)
        self._window = window
        self.setFixedHeight(36)
        self.setObjectName("windowTitleBar")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 0, 0)
        layout.setSpacing(0)
        self.title_label = QLabel(window.windowTitle())
        layout.addWidget(self.title_label)
        layout.addStretch(1)
        self.pin_button = WindowControlButton("pin", "窗口置顶", self)
        self.pin_button.setCheckable(True)
        self.pin_button.toggled.connect(window._set_pin_group)
        self.minimize_button = WindowControlButton("minimize", "最小化", self)
        self.minimize_button.clicked.connect(window.showMinimized)
        self.maximize_button = WindowControlButton("maximize", "最大化", self)
        self.maximize_button.clicked.connect(self.toggle_maximized)
        self.close_button = WindowControlButton("close", "关闭", self)
        self.close_button.setObjectName("closeButton")
        self.close_button.clicked.connect(window.close)
        for button in (
            self.pin_button,
            self.minimize_button,
            self.maximize_button,
            self.close_button,
        ):
            layout.addWidget(button)
        self.set_maximized_style(False)

    def set_maximized_style(self, maximized: bool) -> None:
        radius = 0 if maximized else 4
        self.setStyleSheet(
            f"""
            QWidget#windowTitleBar {{
                background: {COLORS['titlebar']};
                border-bottom: 1px solid {COLORS['line_soft']};
                border-top-left-radius: {radius}px;
                border-top-right-radius: {radius}px;
            }}
            QToolButton {{ border: none; background: transparent; }}
            QToolButton:hover {{ background: #e3e7eb; }}
            QToolButton:checked {{ background: #d7e8ff; }}
            QToolButton#closeButton {{ border-top-right-radius: {radius}px; }}
            QToolButton#closeButton:hover {{ background: {COLORS['close_hover']}; }}
            """
        )

    def set_pin_state(self, enabled: bool) -> None:
        self.pin_button.blockSignals(True)
        self.pin_button.setChecked(enabled)
        self.pin_button.setToolTip("取消窗口置顶" if enabled else "窗口置顶")
        self.pin_button.blockSignals(False)

    def toggle_maximized(self) -> None:
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()
        self.update_maximize_icon()

    def update_maximize_icon(self) -> None:
        maximized = self._window.isMaximized()
        self.maximize_button.set_control("restore" if maximized else "maximize")
        self.maximize_button.setToolTip("还原" if maximized else "最大化")
        self.set_maximized_style(maximized)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self._window.windowHandle()
            if handle is not None:
                handle.startSystemMove()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_maximized()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class FramelessWindow(QMainWindow):
    """带原生拖动、四边四角缩放与统一置顶组的主窗口基类。"""

    RESIZE_MARGIN = 8
    TOP_RESIZE_MARGIN = 5

    def __init__(self, title: str, *, group: WindowGroup | None = None) -> None:
        super().__init__()
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setWindowTitle(title)
        self.window_group = group or WindowGroup()
        self.window_group.add(self)
        self._always_on_top = self.window_group.enabled
        self._edge_cursor_active = False
        self._resize_filter_installed = False

        self.window_frame = QWidget(self)
        self.window_frame.setObjectName("windowFrame")
        self.window_frame.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCentralWidget(self.window_frame)
        self.outer_layout = QVBoxLayout(self.window_frame)
        self.outer_layout.setContentsMargins(1, 1, 1, 1)
        self.outer_layout.setSpacing(0)
        self.title_bar = WindowTitleBar(self)
        self.outer_layout.addWidget(self.title_bar)
        self.content_host = QWidget(self.window_frame)
        self.content_layout = QVBoxLayout(self.content_host)
        self.content_layout.setContentsMargins(10, 9, 10, 8)
        self.outer_layout.addWidget(self.content_host, 1)
        self.setStyleSheet(APP_QSS)

        self.title_bar.set_pin_state(self._always_on_top)
        if self._always_on_top:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self._update_window_frame_style()
        self._install_resize_filter()

    # ----------------------------------------------------------- 窗口框架
    def _install_resize_filter(self) -> None:
        if not self._resize_filter_installed:
            app = QApplication.instance()
            if app is not None:
                app.installEventFilter(self)
                self._resize_filter_installed = True

    def _remove_resize_filter(self) -> None:
        if self._resize_filter_installed:
            app = QApplication.instance()
            if app is not None:
                app.removeEventFilter(self)
            self._resize_filter_installed = False

    def _set_pin_group(self, enabled: bool) -> None:
        self.window_group.set_enabled(enabled)

    def _apply_always_on_top(self, enabled: bool) -> None:
        # 修改 WindowStaysOnTopHint 会重建 native window，必须恢复可见性与状态。
        visible = self.isVisible()
        state = self.windowState()
        self._always_on_top = enabled
        self.title_bar.set_pin_state(enabled)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, enabled)
        if visible:
            self.show()
            self.setWindowState(state)

    def _update_window_frame_style(self) -> None:
        maximized = self.isMaximized()
        radius = 0 if maximized else 7
        border = 0 if maximized else 3
        margin = 0 if maximized else 3
        frame_color = (
            COLORS["frame_active"] if self.isActiveWindow() else COLORS["frame"]
        )
        self.outer_layout.setContentsMargins(margin, margin, margin, margin)
        self.window_frame.setStyleSheet(
            f"""
            QWidget#windowFrame {{
                background: {COLORS['canvas']};
                border: {border}px solid {frame_color};
                border-radius: {radius}px;
            }}
            """
        )
        self.title_bar.set_maximized_style(maximized)

    # ----------------------------------------------------------- 事件
    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self.title_bar.update_maximize_icon()
            self._update_window_frame_style()
        elif event.type() == QEvent.Type.ActivationChange:
            self._update_window_frame_style()

    def _resize_edges(self, global_pos: QPoint) -> Qt.Edge:
        # 最大化时把整个边缘让给系统，避免与系统贴靠冲突。
        if self.isMaximized() or self.isFullScreen():
            return Qt.Edge(0)
        point = self.mapFromGlobal(global_pos)
        if not self.rect().contains(point):
            return Qt.Edge(0)
        edges = Qt.Edge(0)
        if point.x() < self.RESIZE_MARGIN:
            edges |= Qt.Edge.LeftEdge
        elif point.x() >= self.width() - self.RESIZE_MARGIN:
            edges |= Qt.Edge.RightEdge
        if point.y() < self.TOP_RESIZE_MARGIN:
            edges |= Qt.Edge.TopEdge
        elif point.y() >= self.height() - self.RESIZE_MARGIN:
            edges |= Qt.Edge.BottomEdge
        return edges

    @staticmethod
    def _cursor_for_edges(edges: Qt.Edge) -> Qt.CursorShape | None:
        if not edges:
            return None
        horiz = bool(edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge))
        vert = bool(edges & (Qt.Edge.TopEdge | Qt.Edge.BottomEdge))
        if horiz and vert:
            if (edges & Qt.Edge.LeftEdge and edges & Qt.Edge.TopEdge) or (
                edges & Qt.Edge.RightEdge and edges & Qt.Edge.BottomEdge
            ):
                return Qt.CursorShape.SizeFDiagCursor
            return Qt.CursorShape.SizeBDiagCursor
        return Qt.CursorShape.SizeHorCursor if horiz else Qt.CursorShape.SizeVerCursor

    def eventFilter(self, watched, event) -> bool:
        # 应用级过滤器：子控件没有自己的边缘光标，需在移动到窗口边缘时统一更新。
        if not self.isVisible() or not isinstance(watched, QWidget):
            return super().eventFilter(watched, event)
        if watched.window() is not self:
            return super().eventFilter(watched, event)
        etype = event.type()
        if etype in (QEvent.Type.HoverMove, QEvent.Type.MouseMove):
            if QApplication.mouseButtons() == Qt.MouseButton.NoButton:
                edges = self._resize_edges(QCursor.pos())
                cursor = self._cursor_for_edges(edges)
                if cursor is not None:
                    self.setCursor(cursor)
                    self._edge_cursor_active = True
                elif self._edge_cursor_active:
                    self.unsetCursor()
                    self._edge_cursor_active = False
        elif etype == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            edges = self._resize_edges(QCursor.pos())
            if edges:
                handle = self.windowHandle()
                if handle is not None and handle.startSystemResize(edges):
                    return True
        elif etype == QEvent.Type.Leave and watched is self and self._edge_cursor_active:
            self.unsetCursor()
            self._edge_cursor_active = False
        return super().eventFilter(watched, event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._install_resize_filter()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._remove_resize_filter()
        if self._edge_cursor_active:
            self.unsetCursor()
            self._edge_cursor_active = False
        event.accept()

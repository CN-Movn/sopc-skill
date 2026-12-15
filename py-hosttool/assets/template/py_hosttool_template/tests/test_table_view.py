"""1 物理像素表格：表头与内容列宽同步、渲染不崩溃。"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QApplication

from hosttool.table_view import GridTableView, TablePane, style_table


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _model(rows: int = 3, columns: int = 3) -> QStandardItemModel:
    model = QStandardItemModel(rows, columns)
    for row in range(rows):
        for column in range(columns):
            model.setItem(row, column, QStandardItem(f"r{row}c{column}"))
    return model


def test_table_pane_syncs_header_with_body():
    app = _app()
    view = style_table(GridTableView(), row_height=26)
    view.setModel(_model())
    pane = TablePane(view)
    pane.resize(420, 200)
    pane.show()
    for _ in range(5):
        app.processEvents()
    assert pane.header.model() is view.horizontalHeader().model()
    assert pane.header.count() == 3
    assert not view.showGrid()
    # 末列在表头额外跨过纵向滚动条所在位置，其余列必须与内容完全一致。
    for column in range(2):
        assert pane.header.sectionSize(column) == view.horizontalHeader().sectionSize(column)
    assert pane.header.sectionSize(2) >= view.horizontalHeader().sectionSize(2)
    assert pane.header.height() > 0


def test_table_pane_renders_without_crash():
    app = _app()
    view = style_table(GridTableView(), row_height=26)
    view.setModel(_model(rows=8, columns=4))
    pane = TablePane(view)
    pane.resize(480, 260)
    pane.show()
    for _ in range(5):
        app.processEvents()
    pixmap = pane.grab()
    assert pixmap.width() > 0
    assert pixmap.height() > 0
    app.processEvents()

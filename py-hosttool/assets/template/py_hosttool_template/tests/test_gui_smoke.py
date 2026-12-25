"""模式 A 黄金骨架 GUI 冒烟：锁定布局、摘要条、页签与收发流程。"""

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from hosttool.config import DEFAULT_LAYOUT
from hosttool.main_window import MainWindow, WorkbenchWindow
from hosttool.toolbox_window import ToolboxWindow


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _pump(app, predicate, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


@pytest.fixture
def window(tmp_path):
    app = _app()
    win = WorkbenchWindow(settings_path=tmp_path / "settings.json")
    win.resize(1500, 920)
    win.show()
    win.enable_demo(stream=False)
    assert _pump(app, lambda: win._connected), "演示通道未在 5 s 内连接"
    yield app, win
    win.shutdown()
    win.close()
    app.processEvents()


def test_main_window_selects_configured_layout(tmp_path):
    app = _app()
    win = MainWindow(settings_path=tmp_path / "main.json")
    expected = ToolboxWindow if DEFAULT_LAYOUT == "toolbox" else WorkbenchWindow
    assert isinstance(win, expected)
    assert win.shutdown() is True
    win.close()
    app.processEvents()


def test_locked_layout_proportions_and_components(window):
    app, win = window
    # 四个固定页签
    assert win.tabs.count() == 4
    assert [win.tabs.tabText(i) for i in range(4)] == [
        "遥测监视",
        "遥控指令",
        "原始报文调试",
        "任务日志",
    ]
    # 状态摘要条 8 项
    assert len(win.summary_strip.metrics()) == 8
    # 左主工作区约 2/3，右侧收发记录约 1/3
    work = win.tabs.parentWidget()
    assert work.width() < win.width() * 0.75
    ratio = win.traffic_panel.width() / win.width()
    assert 0.29 <= ratio <= 0.36
    # 遥测左操作栏固定 250px，右表占据剩余宽度
    assert win.telemetry_page.width() > 700
    # 收发记录列宽足以显示时间/方向/长度
    header = win.traffic_panel.view.horizontalHeader()
    assert header.sectionSize(0) >= 88
    assert header.sectionSize(1) >= 44
    assert header.sectionSize(2) >= 40
    assert header.sectionSize(3) >= 100
    assert header.sectionSize(4) >= 80


def test_demo_frames_update_telemetry_summary_and_traffic(window):
    app, win = window
    win.demo_step()
    win.demo_step()
    app.processEvents()
    assert win.telemetry_page.model.rowCount() == len(win.telemetry_page.fields)
    assert win.telemetry_page.model.readings()[0].unsampled is False
    assert win._rx == 2
    assert win.traffic_panel.model.rowCount() >= 2
    labels = [metric.label for metric in win.summary_strip.metrics()]
    assert labels[0] == "链路"
    assert win.traffic_panel.model.entry(0).direction == "RX"


def test_command_page_sends_frame_and_handles_ack(window):
    app, win = window
    win.tabs.setCurrentIndex(1)
    win.command_page.select_command("set_output")
    assert win.command_page.values()["target"] == 500
    win.command_page._editors["target"].setValue(700)
    assert win.command_page.values()["target"] == 700
    assert win.command_page.build_frame() is not None
    assert win.command_page.preview.toPlainText().startswith("AA 55 20")

    win.command_page.send()
    assert _pump(app, lambda: win._tx >= 1)
    win.demo_ack(0x01, 0)
    assert _pump(app, lambda: win.command_page.result_badge.text() == "设备确认")
    assert "已确认" in win.status_label.text()
    assert win.traffic_panel.model.rowCount() >= 2

    win.demo_ack(0x01, 3)
    app.processEvents()
    assert win.command_page.result_badge.text() == "设备拒绝"
    assert "被拒绝" in win.status_label.text()

    win.command_page._pending_code = 0x01
    win.command_page._pending_name = "设置输出"
    win.command_page._on_ack_timeout()
    assert win.command_page.result_badge.text() == "应答超时"

    win.command_page.select_command("stop_acq")
    assert win.command_page.param_table.cellWidget(0, 1) is None
    win.command_page.select_command("set_output")
    assert win.command_page.param_table.cellWidget(0, 1) is not None


def test_command_template_values_apply(window):
    app, win = window
    win.tabs.setCurrentIndex(1)
    win.command_page.apply_values("set_output", {"enable": 0, "target": 900, "slew": 25})
    assert win.command_page.current_command().key == "set_output"
    assert win.command_page.values() == {"enable": 0, "target": 900, "slew": 25}
    assert win.command_page.build_frame() is not None


def test_summary_strip_updates_in_place(window):
    app, win = window
    before = win.summary_strip.metrics()
    win.demo_step()
    win.demo_step()
    app.processEvents()
    after = win.summary_strip.metrics()
    assert len(after) == len(before) == 8
    assert [m.label for m in after] == [m.label for m in before]
    assert after[0].value == "在线"


def test_telemetry_group_abnormal_and_freeze_filters(window):
    app, win = window
    win.demo_step()
    page = win.telemetry_page
    assert page.proxy.rowCount() == len(page.fields)

    page.group_combo.setCurrentIndex(page.group_combo.findData("快采"))
    assert page.proxy.rowCount() == 2
    page.group_combo.setCurrentIndex(0)

    page.abnormal_check.setChecked(True)
    assert page.proxy.rowCount() == 0
    page.abnormal_check.setChecked(False)

    page.freeze_check.setChecked(True)
    frozen_rows = page.model.readings()
    win.demo_step()
    assert page.model.readings() == frozen_rows
    page.freeze_check.setChecked(False)
    assert page.model.readings() != frozen_rows


def test_raw_page_parses_and_sends(window):
    app, win = window
    from hosttool import protocol

    win.tabs.setCurrentIndex(2)
    frame = protocol.encode_frame(0x20, 3, bytes([0x02, 0x10, 0x00]))
    win.raw_page.input_edit.setPlainText(" ".join(f"{byte:02X}" for byte in frame))
    frames = win.raw_page.parse_input()
    assert len(frames) == 1
    assert frames[0].seq == 3
    win.raw_page.send_raw()
    assert _pump(app, lambda: win._tx >= 1)

    win.raw_page.input_edit.setPlainText("04")
    wrapped = win.raw_page.wrap_protocol_frame()
    assert wrapped is not None and wrapped.startswith(b"\xAA\x55")


def test_waveform_window_and_field_order(window):
    app, win = window
    win.demo_step()
    win.demo_step()
    win._open_plot_window()
    plot = win._plot_window
    plot._load_current_group()
    assert len(plot.selected_fields()) >= 1
    plot.set_selected_fields(["bus_voltage", "board_temp"])
    app.processEvents()
    assert plot.selected_fields() == ["bus_voltage", "board_temp"]
    assert plot.card_container.cards[0].field_key == "bus_voltage"
    plot.set_selected_fields(["board_temp", "bus_voltage"])
    app.processEvents()
    assert plot.card_container.cards[0].field_key == "board_temp"
    assert len(plot._cards_by_key["bus_voltage"].canvas.points()) >= 1
    win.demo_step()
    assert plot._dirty is True
    win._plot_window.close()
    assert plot._refresh_timer.isActive() is False
    win._open_plot_window()
    assert plot._refresh_timer.isActive() is True
    win._plot_window.close()
    win._plot_window = None
    app.processEvents()


def test_shutdown_stops_worker_and_recorder(window):
    app, win = window
    win.demo_step()
    assert win.shutdown() is True
    assert win._transport is None
    assert win._recorder is None
    assert win.validation_state()["workers_stopped"] is True
    win.close()
    app.processEvents()


def test_reconnect_after_disconnect_reaches_connected(tmp_path):
    """回归：连接 → 断连 → 二次重连不得因两侧 generation 错位卡在“连接中…”。"""
    app = _app()
    win = WorkbenchWindow(settings_path=tmp_path / "reconnect.json")
    win.resize(1500, 920)
    win.show()
    try:
        win.enable_demo(stream=False)
        assert _pump(app, lambda: win._connected), "首次连接未在 5 s 内完成"
        first_generation = win._generation
        assert win._transport is not None
        assert win._transport._generation == first_generation

        assert win._disconnect() is True
        assert win._connected is False
        assert win._connecting is False
        assert win._transport is None

        win.enable_demo(stream=False)
        assert not win._connected
        assert win._connecting is True
        assert _pump(app, lambda: win._connected), "断开后的二次重连卡在连接中"
        assert win._generation > first_generation
        assert win._transport is not None
        assert win._transport._generation == win._generation
        assert "连接中" not in win.connection_label.text()

        win.demo_step()
        assert win._rx == 1
        assert win.validation_state()["connected"] is True
    finally:
        assert win.shutdown() is True
        win.close()
        app.processEvents()


def test_toolbox_remains_available(tmp_path):
    app = _app()
    win = ToolboxWindow(settings_path=tmp_path / "toolbox.json")
    win.show()
    app.processEvents()
    assert win.advanced.is_expanded() is False
    win.enable_demo()
    assert win._worker is not None
    assert win._worker.wait(5000) is True
    for _ in range(20):
        app.processEvents()
    assert win.progress_bar.value() == 100
    assert win.shutdown() is True
    win.close()
    app.processEvents()

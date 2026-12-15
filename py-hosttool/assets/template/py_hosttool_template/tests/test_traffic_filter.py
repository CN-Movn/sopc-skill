"""收发记录：过滤规则、有界模型与 CSV 导出。"""

import csv

from hosttool.traffic_panel import (
    DIRECTIONS,
    TrafficEntry,
    TrafficFilter,
    TrafficLogModel,
    TrafficPanel,
)


def _entry(direction="RX", summary="遥测", severity="info", payload=b"\xAA\x55"):
    return TrafficEntry(1700000000.0, direction, "main", payload, summary, severity)


def test_filter_directions_keyword_and_errors():
    rx = _entry("RX", "遥测 8 字段")
    tx = _entry("TX", "指令 cmd=0x01")
    err = _entry("RX", "校验失败", severity="error")
    assert TrafficFilter().accepts(rx) and TrafficFilter().accepts(tx)
    assert not TrafficFilter(directions=("TX",)).accepts(rx)
    assert TrafficFilter(keyword="cmd=0x01").accepts(tx)
    assert not TrafficFilter(keyword="cmd=0x01").accepts(rx)
    assert TrafficFilter(errors_only=True).accepts(err)
    assert not TrafficFilter(errors_only=True).accepts(rx)


def test_filter_channel_and_describe():
    entry = _entry("RX", "遥测")
    assert TrafficFilter(channel="aux").accepts(entry) is False
    assert "全部记录" in TrafficFilter().describe()


def test_model_is_bounded():
    model = TrafficLogModel(limit=50)
    for index in range(60):
        model.append(_entry(payload=bytes([index])))
    assert model.rowCount() == 50
    assert model.entry(0).payload == bytes([10])


def test_model_clear_and_columns():
    model = TrafficLogModel()
    model.append(_entry())
    assert model.columnCount() == 5
    assert model.data(model.index(0, 1)) == "RX"
    model.clear()
    assert model.rowCount() == 0


def test_panel_exports_filtered_rows(app, tmp_path):
    panel = TrafficPanel(log_directory=tmp_path)
    panel.append(_entry("RX", "遥测 A"))
    panel.append(_entry("TX", "指令 B"))
    panel.set_filter(TrafficFilter(directions=("TX",)))
    target = panel.export_csv(tmp_path / "traffic.csv")
    with target.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == ["时间", "方向", "长度", "原始数据", "解析"]
    assert len(rows) == 2
    assert rows[1][1] == "TX"
    assert len(DIRECTIONS) == 5

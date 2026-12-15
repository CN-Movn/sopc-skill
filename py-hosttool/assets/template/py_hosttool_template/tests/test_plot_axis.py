"""120 周期波形：-0 刻度、重复零刻度与常量序列。"""

from hosttool.telemetry_history import SeriesMeta, SeriesPoint
from hosttool.telemetry_plot_window import WaveformCanvas, axis_tick_labels, format_axis_value


def test_negative_zero_is_rendered_as_zero():
    assert format_axis_value(-0.0) == "0"
    assert format_axis_value(0.0) == "0"
    assert format_axis_value(-1e-12) == "0"


def test_axis_labels_are_unique_for_zero_range():
    labels = axis_tick_labels(-1.0, 1.0)
    assert labels == ["-1", "-0.5", "0", "0.5", "1"]
    assert len(set(labels)) == len(labels)


def test_constant_series_does_not_duplicate_zero(app):
    meta = SeriesMeta("v1", "快采", "W1", "电压", "V")
    canvas = WaveformCanvas(meta, max_cycles=120)
    canvas.set_series(0, [SeriesPoint(1, 0.0, 0.0, "0 V")])
    low, high = canvas._y_bounds()
    labels = axis_tick_labels(low, high)
    assert len(set(labels)) == len(labels)
    assert "-0" not in labels
    assert canvas.points()[0].value == 0.0


def test_canvas_accepts_full_120_points(app):
    meta = SeriesMeta("v1", "快采", "W1", "电压", "V")
    canvas = WaveformCanvas(meta, max_cycles=120)
    points = [SeriesPoint(index, float(index), float(index), f"{index} V") for index in range(120)]
    canvas.set_series(0, points)
    assert len(canvas.points()) == 120

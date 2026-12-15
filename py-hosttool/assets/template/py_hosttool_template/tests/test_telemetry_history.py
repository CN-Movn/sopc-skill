"""120 周期有界历史：内存上限、非法值过滤与通道隔离。"""
import pytest

from hosttool.telemetry_history import (
    DEFAULT_HISTORY_CYCLES,
    SeriesHistory,
    SeriesMeta,
    plottable_metas,
)

FIELDS = (
    SeriesMeta("v1", "快采", "W1", "电压", "V"),
    SeriesMeta("i1", "快采", "W2", "电流", "A"),
    SeriesMeta("state", "慢采", "W3", "状态", "", is_enum=True),
)


def test_default_is_120_cycles():
    assert DEFAULT_HISTORY_CYCLES == 120


def test_history_is_bounded_and_keeps_latest():
    history = SeriesHistory(3, FIELDS)
    for index in range(5):
        history.record(0, "快采", [("v1", index, f"{index} V", "ok")], timestamp=index)
    points = history.series(0, "v1")
    assert len(points) == 3
    assert [point.value for point in points] == [2.0, 3.0, 4.0]
    assert points[-1].cycle == 5


def test_invalid_values_are_skipped_not_zeroed():
    history = SeriesHistory(4, FIELDS)
    history.record(
        0,
        "快采",
        [
            ("v1", None, "-", "stale"),
            ("i1", float("nan"), "-", "stale"),
            ("unknown", 1.0, "1", "ok"),
            ("state", True, "1", "ok"),
        ],
        timestamp=0.0,
    )
    assert history.series(0, "v1") == []
    assert history.series(0, "i1") == []
    assert history.series(0, "state") == []


def test_cycles_and_clear_are_per_channel():
    history = SeriesHistory(4, FIELDS)
    history.record(0, "快采", [("v1", 1.0, "1", "ok")], timestamp=0.0)
    history.record(1, "快采", [("v1", 2.0, "2", "ok")], timestamp=0.0)
    assert history.cycle_count(0, "快采") == 1
    assert history.cycle_count(1, "快采") == 1
    history.clear(0)
    assert history.series(0, "v1") == []
    assert len(history.series(1, "v1")) == 1


def test_plottable_metas_excludes_enums_and_filters_group():
    metas = plottable_metas(list(FIELDS))
    assert [meta.key for meta in metas] == ["v1", "i1"]
    assert [meta.key for meta in plottable_metas(list(FIELDS), include_enums=True)] == [
        "v1",
        "i1",
        "state",
    ]
    assert [meta.key for meta in plottable_metas(list(FIELDS), group="慢采")] == []


def test_invalid_max_cycles_is_rejected():
    with pytest.raises(ValueError):
        SeriesHistory(0)

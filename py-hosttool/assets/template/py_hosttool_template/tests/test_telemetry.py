"""遥测槽位与显示分组：解码、判据、摘要映射与 JSON 持久化。"""

from hosttool import simulator, telemetry
from hosttool.telemetry_groups import ALL_GROUP, TelemetryGroups, default_groups


def test_decode_returns_all_fields_with_display():
    readings = telemetry.decode(simulator.telemetry_words(5))
    assert [reading.key for reading in readings] == [field.key for field in telemetry.FIELDS]
    by_key = {reading.key: reading for reading in readings}
    assert by_key["link_state"].display == "在线"
    assert by_key["work_mode"].display == "采集"
    assert by_key["bus_voltage"].display.endswith("V")


def test_decode_skips_missing_words_instead_of_faking_zero():
    readings = telemetry.decode([100, 200])
    assert [reading.key for reading in readings] == ["bus_voltage", "bus_current"]


def test_criteria_override_changes_severity():
    words = simulator.telemetry_words(0)
    field = telemetry.FIELD_MAP["bus_voltage"]
    raw = 1000  # 10.0 V
    words[field.index] = raw
    readings = {r.key: r for r in telemetry.decode(words)}
    assert readings["bus_voltage"].severity == "error"
    relaxed = {field.key: telemetry.Criteria(warn_low=0, warn_high=100)}
    readings = {r.key: r for r in telemetry.decode(words, relaxed)}
    assert readings["bus_voltage"].severity == "ok"


def test_enum_unknown_value_is_warning():
    words = simulator.telemetry_words(0)
    words[telemetry.FIELD_MAP["link_state"].index] = 9
    readings = {r.key: r for r in telemetry.decode(words)}
    assert readings["link_state"].severity == "warning"


def test_summary_metrics_map_to_fields_or_derived_sources():
    keys = {field.key for field in telemetry.FIELDS}
    assert len(telemetry.SUMMARY_METRICS) == 8
    for spec in telemetry.SUMMARY_METRICS:
        if spec.source.startswith("@"):
            assert spec.source in ("@link", "@rate", "@stale")
        else:
            assert spec.source in keys


def test_groups_filter_unknown_fields_and_roundtrip():
    known = [field.key for field in telemetry.FIELDS]
    groups = default_groups(telemetry.DEFAULT_GROUPS, known)
    assert "快采" in groups.names()
    assert groups.field_keys(ALL_GROUP) == known
    assert groups.field_keys("快采") == ["bus_voltage", "bus_current"]

    assert groups.add("自定义", ["board_temp", "unknown_key"]) is True
    assert groups.field_keys("自定义") == ["board_temp"]
    assert groups.add("快采") is False
    assert groups.rename("自定义", "温度") is True
    assert "温度" in groups.names()
    assert groups.remove("温度") is True

    restored = TelemetryGroups.from_settings(
        groups.to_settings(), known_fields=known, defaults=telemetry.DEFAULT_GROUPS
    )
    assert restored.names() == groups.names()


def test_groups_fall_back_to_defaults_on_bad_settings():
    groups = TelemetryGroups.from_settings(
        {"groups": "broken"}, known_fields=["a", "b"], defaults={"组一": ["a"]}
    )
    assert groups.names() == [ALL_GROUP, "组一"]


def test_unsampled_readings_cover_all_fields_and_signed_decode(monkeypatch):
    placeholders = telemetry.unsampled_readings()
    assert len(placeholders) == len(telemetry.FIELDS)
    assert all(item.unsampled and item.severity == "stale" for item in placeholders)

    signed_field = telemetry.TelemetryField(
        "signed_bias", "W9", "偏置", 0, "mV", 1.0, 0.0, 0, "快采", signed=True
    )
    monkeypatch.setattr(telemetry, "FIELDS", (signed_field,))
    readings = telemetry.decode([0xFFF6])  # -10 in 16-bit two's complement
    assert readings[0].value == -10.0

"""配置持久化：原子写入、类型白名单、损坏回退与相对路径。"""
import json
from pathlib import Path

import pytest

from hosttool.settings_store import SettingsStore, relativize, resolve_stored_path

DEFAULTS = {
    "schema_version": 1,
    "period_ms": 500,
    "plot_fields": [],
    "output_dir": "",
    "overwrite": True,
}


def test_roundtrip_and_atomic_file(tmp_path):
    path = tmp_path / "user_settings.json"
    store = SettingsStore(path, DEFAULTS)
    store.save({"period_ms": 750, "plot_fields": ["v1"]})
    assert json.loads(path.read_text(encoding="utf-8"))["period_ms"] == 750
    loaded = SettingsStore(path, DEFAULTS).load()
    assert loaded["period_ms"] == 750
    assert loaded["plot_fields"] == ["v1"]
    assert loaded["overwrite"] is True


def test_unknown_and_wrong_typed_keys_are_dropped(tmp_path):
    path = tmp_path / "user_settings.json"
    path.write_text(
        json.dumps({"period_ms": "fast", "legacy_field": 1, "overwrite": "yes"}),
        encoding="utf-8",
    )
    loaded = SettingsStore(path, DEFAULTS).load()
    assert loaded["period_ms"] == 500
    assert loaded["overwrite"] is True
    assert "legacy_field" not in loaded


def test_corrupt_file_falls_back_to_defaults(tmp_path):
    path = tmp_path / "user_settings.json"
    path.write_text("{not json", encoding="utf-8")
    assert SettingsStore(path, DEFAULTS).load() == DEFAULTS


def test_save_failure_raises_oserror(tmp_path):
    path = tmp_path / "missing" / "user_settings.json"
    store = SettingsStore(path, DEFAULTS)
    with pytest.raises(OSError):
        store.save({"period_ms": 600})


def test_relativize_keeps_paths_inside_root_relative(tmp_path):
    root = tmp_path / "project"
    inside = root / "artifacts" / "out.bin"
    inside.parent.mkdir(parents=True)
    inside.write_bytes(b"x")
    assert relativize(inside, root) == "artifacts/out.bin"
    assert resolve_stored_path("artifacts/out.bin", root) == Path(inside)
    outside = tmp_path / "elsewhere" / "out.bin"
    assert Path(relativize(outside, root)).is_absolute()

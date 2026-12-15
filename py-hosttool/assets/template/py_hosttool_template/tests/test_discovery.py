"""工程自识别：有界遍历、跳过目录、权重排序与摘要文本。"""
from pathlib import Path

from hosttool.discovery import Candidate, discover, safe_mtime, summarize, walk_limited


def _make_tree(root: Path) -> None:
    (root / "impl" / "run1").mkdir(parents=True)
    (root / "impl" / "run2").mkdir(parents=True)
    (root / "build").mkdir()
    (root / ".hidden").mkdir()
    (root / "impl" / "run1" / "download.bit").write_bytes(b"a")
    (root / "impl" / "run2" / "design_incr_cfg.bit").write_bytes(b"bb")
    (root / "build" / "cached.bit").write_bytes(b"ccc")
    (root / ".hidden" / "secret.bit").write_bytes(b"dddd")
    (root / "readme.txt").write_text("x", encoding="utf-8")


def test_walk_limited_respects_depth_and_skips(tmp_path):
    _make_tree(tmp_path)
    files = walk_limited(tmp_path, max_depth=3, skip_names=("build",))
    names = {path.name for path in files}
    assert "cached.bit" not in names
    assert "secret.bit" not in names
    assert "download.bit" in names

    shallow = walk_limited(tmp_path, max_depth=1)
    assert all(path.parent == tmp_path.resolve() for path in shallow)


def test_discover_ranks_by_booster_and_filters_suffix(tmp_path):
    _make_tree(tmp_path)
    candidates = discover(
        tmp_path,
        (".bit",),
        max_depth=3,
        skip_names=("build",),
        boosters=(("_incr_cfg", 10), ("download", -8)),
    )
    assert candidates
    assert all(item.path.suffix == ".bit" for item in candidates)
    assert "cached.bit" not in {item.path.name for item in candidates}
    assert candidates[0].path.name == "design_incr_cfg.bit"
    assert candidates[0].score > candidates[-1].score


def test_discover_accepts_single_file(tmp_path):
    target = tmp_path / "image.bin"
    target.write_bytes(b"x")
    candidates = discover(target, (".bin",))
    assert len(candidates) == 1
    assert candidates[0].label == "image.bin"
    assert discover(target, (".bit",)) == []


def test_summarize_reports_empty_and_truncates(tmp_path):
    assert "未识别" in summarize([])
    candidates = [
        Candidate(Path(f"run{index}.bit"), f"run{index}.bit", index)
        for index in range(5)
    ]
    text = summarize(candidates, limit=2)
    assert "匹配 5 个候选" in text
    assert "等 5 个" in text
    assert "run0.bit" in text


def test_safe_mtime_of_missing_path_is_zero(tmp_path):
    assert safe_mtime(tmp_path / "missing") == 0.0

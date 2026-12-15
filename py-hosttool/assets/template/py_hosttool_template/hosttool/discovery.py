"""工程/产物自识别：有界遍历、候选打分与摘要生成（纯函数，可单测）。

目标不是"猜"，而是"有证据地缩小候选范围"：

- 遍历深度、跳过目录和文件后缀都是显式参数，不扫描整盘；
- 打分规则以 (子串, 权重) 表达，权重反映工程约定而不是本机路径；
- 同一权重时用 mtime 取较新的产物，结果附带相对路径便于用户核对；
- 识别失败时返回空候选，由 UI 提示"未识别到可用输入"，不得自动猜测默认值。
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


@dataclass(frozen=True)
class Candidate:
    path: Path
    label: str
    score: int


def walk_limited(
    root: Path,
    *,
    max_depth: int = 4,
    skip_names: Sequence[str] = (),
    skip_prefixes: Sequence[str] = (".",),
    skip_contains: Sequence[str] = (),
) -> list[Path]:
    """收集 `root` 下指定深度内的文件，跳过隐藏目录与重目录。"""
    if not root.is_dir():
        return []
    root_resolved = root.resolve()
    skip = set(skip_names)
    contains = tuple(item.lower() for item in skip_contains)
    files: list[Path] = []
    for current, dirnames, filenames in os.walk(root_resolved):
        current_path = Path(current)
        try:
            depth = len(current_path.relative_to(root_resolved).parts)
        except ValueError:
            depth = max_depth
        if depth >= max_depth:
            # 超过允许深度：整层跳过，不再下潜，也不收集该层文件。
            dirnames[:] = []
            continue
        dirnames[:] = [
            name
            for name in dirnames
            if name not in skip
            and not any(name.startswith(prefix) for prefix in skip_prefixes)
            and not any(item in name.lower() for item in contains)
        ]
        for name in filenames:
            files.append(current_path / name)
    return files


def safe_mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def score_path(path: Path, boosters: Sequence[tuple[str, int]]) -> int:
    normalized = str(path).replace("\\", "/").lower()
    return sum(weight for token, weight in boosters if token.lower() in normalized)


def discover(
    root: Path | str,
    suffixes: Sequence[str],
    *,
    max_depth: int = 4,
    skip_names: Sequence[str] = (),
    skip_contains: Sequence[str] = (),
    boosters: Sequence[tuple[str, int]] = (),
) -> list[Candidate]:
    """按后缀与权重返回候选文件，分数高、修改时间新的排在前面。"""
    base = Path(root)
    wanted = {suffix.lower() for suffix in suffixes}
    if base.is_file():
        if base.suffix.lower() in wanted:
            return [Candidate(base.resolve(), base.name, score_path(base, boosters))]
        return []
    files = [
        path
        for path in walk_limited(
            base,
            max_depth=max_depth,
            skip_names=skip_names,
            skip_contains=skip_contains,
        )
        if path.suffix.lower() in wanted
    ]
    ranked = sorted(
        files,
        key=lambda item: (score_path(item, boosters), safe_mtime(item)),
        reverse=True,
    )
    result: list[Candidate] = []
    for path in ranked:
        try:
            relative = path.relative_to(base.resolve())
        except ValueError:
            relative = Path(path.name)
        result.append(Candidate(path, relative.as_posix(), score_path(path, boosters)))
    return result


def summarize(candidates: Sequence[Candidate], *, limit: int = 3) -> str:
    """生成一行人类可读证据；空候选时明确说明未识别。"""
    if not candidates:
        return "未识别到可用输入，请手动选择文件或工程目录"
    shown = "、".join(item.label for item in candidates[:limit])
    if len(candidates) > limit:
        shown += f" 等 {len(candidates)} 个"
    return f"匹配 {len(candidates)} 个候选：{shown}"

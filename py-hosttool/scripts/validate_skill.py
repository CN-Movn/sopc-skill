#!/usr/bin/env python3
"""Validate Agent Skill metadata, structure, baseline assets and generated projects.

检查分四层：

1. 结构：必需文件、manifest 精确清单、禁入产物；
2. 基线：关键设计资产（PixelGrid / WindowGroup / QSaveFile / 120 周期 / 附着式页签）
   仍存在于模板，防止重构时丢失能力；
3. 边界：旧工程名、厂家 DLL、本机绝对路径等残留；
4. 生成工程：workbench/toolbox 两种布局都能生成、无占位符残留、语法通过、
   offscreen pytest 通过。
"""
from __future__ import annotations

import argparse
import ast
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from validate_version import validate as validate_version_metadata


ROOT = Path(__file__).resolve().parents[1]

REQUIRED_REFERENCES = (
    "references/ui_design_language.md",
    "references/window_chrome.md",
    "references/layout_patterns.md",
    "references/telemetry_and_plotting.md",
    "references/serial_logging.md",
    "references/architecture_workflow.md",
    "references/can_hosttool_patterns.md",
    "references/concurrency_and_transport.md",
    "references/verification_and_delivery.md",
    "references/reuse_boundaries.md",
    "references/asset_catalog.md",
)

TEMPLATE = "assets/template/py_hosttool_template"
REQUIRED = (
    "VERSION",
    "SKILL.md",
    "README.md",
    "CHANGELOG.md",
    "review_questions.md",
    *REQUIRED_REFERENCES,
    "assets/reference_projects/SOURCE_PROVENANCE.md",
    "assets/reference_projects/README.md",
    f"{TEMPLATE}/main.py",
    f"{TEMPLATE}/HostTool.spec",
    f"{TEMPLATE}/HostToolOnefile.spec",
    f"{TEMPLATE}/build.bat",
    f"{TEMPLATE}/build_onefile.cmd",
    f"{TEMPLATE}/requirements.txt",
    f"{TEMPLATE}/README.md",
    f"{TEMPLATE}/hosttool/__init__.py",
    f"{TEMPLATE}/hosttool/config.py",
    f"{TEMPLATE}/hosttool/version.py",
    f"{TEMPLATE}/hosttool/theme.py",
    f"{TEMPLATE}/hosttool/window_chrome.py",
    f"{TEMPLATE}/hosttool/widgets.py",
    f"{TEMPLATE}/hosttool/table_view.py",
    f"{TEMPLATE}/hosttool/settings_store.py",
    f"{TEMPLATE}/hosttool/telemetry_history.py",
    f"{TEMPLATE}/hosttool/telemetry_plot_window.py",
    f"{TEMPLATE}/hosttool/telemetry_groups.py",
    f"{TEMPLATE}/hosttool/dialogs.py",
    f"{TEMPLATE}/hosttool/telemetry_page.py",
    f"{TEMPLATE}/hosttool/command_page.py",
    f"{TEMPLATE}/hosttool/raw_page.py",
    f"{TEMPLATE}/hosttool/traffic_panel.py",
    f"{TEMPLATE}/hosttool/protocol.py",
    f"{TEMPLATE}/hosttool/telemetry.py",
    f"{TEMPLATE}/hosttool/commands.py",
    f"{TEMPLATE}/hosttool/transport.py",
    f"{TEMPLATE}/hosttool/simulator.py",
    f"{TEMPLATE}/hosttool/worker.py",
    f"{TEMPLATE}/hosttool/discovery.py",
    f"{TEMPLATE}/hosttool/serial_worker.py",
    f"{TEMPLATE}/hosttool/serial_console.py",
    f"{TEMPLATE}/hosttool/recording.py",
    f"{TEMPLATE}/hosttool/main_window.py",
    f"{TEMPLATE}/hosttool/toolbox_window.py",
    f"{TEMPLATE}/hosttool/data/icons/down.svg",
    f"{TEMPLATE}/hosttool/data/icons/up.svg",
    f"{TEMPLATE}/hosttool/data/icons/check.svg",
    f"{TEMPLATE}/tests/conftest.py",
    f"{TEMPLATE}/tests/test_helpers.py",
    f"{TEMPLATE}/tests/test_gui_smoke.py",
    f"{TEMPLATE}/tests/test_recording.py",
    f"{TEMPLATE}/tests/test_telemetry_history.py",
    f"{TEMPLATE}/tests/test_settings_store.py",
    f"{TEMPLATE}/tests/test_discovery.py",
    f"{TEMPLATE}/tests/test_worker.py",
    f"{TEMPLATE}/tests/test_table_view.py",
    f"{TEMPLATE}/tests/test_protocol.py",
    f"{TEMPLATE}/tests/test_telemetry.py",
    f"{TEMPLATE}/tests/test_commands.py",
    f"{TEMPLATE}/tests/test_traffic_filter.py",
    f"{TEMPLATE}/tests/test_plot_axis.py",
    f"{TEMPLATE}/tests/test_transport.py",
    f"{TEMPLATE}/tools/build_release.py",
    f"{TEMPLATE}/verification/smoke_release.py",
    "scripts/bootstrap_project.py",
    "scripts/tests/test_bootstrap_project.py",
)

FORBIDDEN_DIRS = {"__pycache__", ".pytest_cache", "build", "release", "dist"}
FORBIDDEN_SUFFIXES = {".exe", ".pyc", ".pyo", ".log", ".dll", ".pdb"}
# 旧基线工程名、厂家私有驱动名和已停止维护的能力不得回流。
FORBIDDEN_TOKENS = (
    "ArqMinSystem",
    "MasterController",
    "can_hosttool",
    "ControlCAN",
    "deepseek-subagent",
)
# 禁止把本机绝对路径写进 skill（Windows 盘符、用户目录）。
ABSOLUTE_PATH = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:[\\/]|/Users/|/home/")
TEXT_SUFFIXES = {
    ".py", ".md", ".txt", ".bat", ".cmd", ".spec", ".svg", ".json", ".qss", "",
}

# 关键设计资产：模板被"简化"掉这些能力时，校验必须失败而不是静默通过。
TEMPLATE_FEATURES = {
    f"{TEMPLATE}/hosttool/theme.py": (
        "#f4f6f8",
        "#7d8fa3",
        "#0b57d0",
        "workspaceTabs",
        "summaryTile",
        "TABLE_LINE_COLOR",
    ),
    f"{TEMPLATE}/hosttool/window_chrome.py": (
        "class WindowGroup",
        "startSystemMove",
        "startSystemResize",
        "class FramelessWindow",
        "class WindowControlButton",
    ),
    f"{TEMPLATE}/hosttool/widgets.py": (
        "class SummaryStrip",
        "class SummaryMetric",
        "class DropdownComboBox",
        "class StableSpinBox",
        "def set_cell_editor",
    ),
    f"{TEMPLATE}/hosttool/table_view.py": (
        "class PixelGrid",
        "class GridTableView",
        "class TablePane",
        "paint_pixel_lines",
    ),
    f"{TEMPLATE}/hosttool/settings_store.py": ("QSaveFile", "class SettingsStore"),
    f"{TEMPLATE}/hosttool/telemetry_history.py": (
        "DEFAULT_HISTORY_CYCLES = 120",
        "class SeriesHistory",
    ),
    f"{TEMPLATE}/hosttool/telemetry_plot_window.py": (
        "class WaveformCanvas",
        "class TelemetryPlotWindow",
        "WindowGroup",
        "axis_tick_labels",
        "_load_current_group",
    ),
    f"{TEMPLATE}/hosttool/telemetry_groups.py": (
        "class TelemetryGroups",
        "ALL_GROUP",
        "to_settings",
    ),
    f"{TEMPLATE}/hosttool/telemetry_page.py": (
        "class TelemetryPage",
        "telemetrySidebar",
        "GroupDialog",
        "CriteriaDialog",
        "仅看异常",
        "QScrollArea",
        "poll_once_requested",
    ),
    f"{TEMPLATE}/hosttool/command_page.py": (
        "class CommandPage",
        "paramTable",
        "保存模板",
        "加载模板",
        "resultBadge",
        "_ack_timer",
        "set_work_mode",
    ),
    f"{TEMPLATE}/hosttool/raw_page.py": (
        "class RawPage",
        "wrap_protocol_frame",
        "stop_periodic",
    ),
    f"{TEMPLATE}/hosttool/traffic_panel.py": (
        "class TrafficFilter",
        "class TrafficPanel",
        "class RecordFilterDialog",
        "export_csv",
    ),
    f"{TEMPLATE}/hosttool/protocol.py": ("class Frame", "def encode_frame", "class FrameParser"),
    f"{TEMPLATE}/hosttool/telemetry.py": (
        "SUMMARY_METRICS",
        "DEFAULT_GROUPS",
        "def decode",
        "unsampled_readings",
    ),
    f"{TEMPLATE}/hosttool/commands.py": ("COMMANDS", "def validate", "def build_payload"),
    f"{TEMPLATE}/hosttool/transport.py": (
        "class TransportWorker",
        "class SerialTransportWorker",
        "generation",
        "shutdown",
    ),
    f"{TEMPLATE}/hosttool/main_window.py": (
        "workspaceTabs",
        "SummaryStrip",
        "TrafficPanel",
        "generation",
        "generation=self._generation",
        "QSplitter",
    ),
    f"{TEMPLATE}/verification/smoke_release.py": ("validation-report", "TemporaryDirectory"),
}

KNOWN_PLACEHOLDERS = (
    "{{APP_NAME}}",
    "{{APP_VERSION}}",
    "{{EXE_NAME}}",
    "{{LAYOUT}}",
    "{{APP_NAME_LITERAL}}",
    "{{APP_VERSION_LITERAL}}",
    "{{DEFAULT_BAUDRATE}}",
)
NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
BASELINE_KEYWORDS = (
    "PixelGrid",
    "QSaveFile",
    "generation",
    "120",
    "模式 A",
    "模式 B",
    "SummaryStrip",
    "黄金骨架",
)


def _frontmatter(skill: str) -> dict[str, str]:
    match = re.match(r"\A---\n(.*?)\n---(?:\n|\Z)", skill, flags=re.DOTALL)
    if not match:
        return {}
    fields: dict[str, str] = {}
    for raw in match.group(1).splitlines():
        if not raw.strip() or raw.lstrip().startswith("#") or ":" not in raw:
            continue
        key, value = raw.split(":", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        fields[key.strip()] = value
    return fields


CACHE_DIRS = {"__pycache__", ".pytest_cache"}


def _is_cache_path(path: Path) -> bool:
    return any(part in CACHE_DIRS for part in path.parts)


def _clean_caches(root: Path) -> None:
    for cache in root.rglob("*"):
        if cache.is_dir() and cache.name in CACHE_DIRS:
            shutil.rmtree(cache, ignore_errors=True)


def _validate_python_syntax(root: Path, label: str, errors: list[str]) -> None:
    """Parse Python sources and PyInstaller specs without writing bytecode.

    含双花括号占位符的文件是未渲染模板，跳过语法解析，由生成工程再校验。
    """
    for path in [*root.rglob("*.py"), *root.rglob("*.spec")]:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            errors.append(f"{label} cannot be read: {path.name}: {exc}")
            continue
        if "{{" in text:
            continue
        try:
            ast.parse(text, filename=str(path))
        except SyntaxError as exc:
            errors.append(f"{label} Python syntax failed: {path.relative_to(root)}: {exc}")


def _validate_boundaries(errors: list[str]) -> None:
    # 本文件自身是"禁止项"的定义处，包含 token 与正则字面量，跳过自检。
    policy_file = Path(__file__).resolve()
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() in FORBIDDEN_SUFFIXES:
            errors.append(f"forbidden file: {path.relative_to(ROOT)}")
        if path.suffix.lower() not in TEXT_SUFFIXES and path.name != ".gitignore":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        if path.resolve() == policy_file:
            continue
        # 已正式接入 reference 路由的 CAN 模式文档允许出现在路径名中；
        # 旧工程名的内容残留仍由其余扫描拦截。
        token_text = text.replace("can_hosttool_patterns.md", "")
        for token in FORBIDDEN_TOKENS:
            if token in token_text:
                errors.append(f"forbidden legacy token {token!r}: {path.relative_to(ROOT)}")
        match = ABSOLUTE_PATH.search(text)
        if match:
            errors.append(
                f"absolute local path {match.group(0)!r}: {path.relative_to(ROOT)}"
            )


def _validate_baseline(errors: list[str]) -> None:
    for relative, needles in TEMPLATE_FEATURES.items():
        path = ROOT / relative
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        for needle in needles:
            if needle not in text:
                errors.append(f"baseline asset missing: {relative} -> {needle}")


def _validate_reference_routing(skill: str, errors: list[str]) -> None:
    for reference in REQUIRED_REFERENCES:
        name = Path(reference).name
        if name not in skill:
            errors.append(f"SKILL.md does not route to {reference}")
    for match in re.finditer(r"references/[A-Za-z0-9_.-]+\.[A-Za-z0-9]+", skill):
        if not (ROOT / match.group(0)).is_file():
            errors.append(f"SKILL.md routes to missing reference: {match.group(0)}")
    references_dir = ROOT / "references"
    if references_dir.is_dir():
        for path in sorted(references_dir.iterdir()):
            if path.is_file() and path.name not in skill:
                errors.append(f"SKILL.md does not route orphan reference: {path.name}")
    for keyword in BASELINE_KEYWORDS:
        if keyword not in skill:
            errors.append(f"SKILL.md is missing baseline keyword: {keyword}")


def _validate_generated_projects(
    errors: list[str], notes: list[str], skipped: list[str]
) -> None:
    bootstrap = ROOT / "scripts" / "bootstrap_project.py"
    runtime_modules = ("PySide6", "serial", "pytest")
    missing = [name for name in runtime_modules if importlib.util.find_spec(name) is None]
    run_tests = not missing
    if missing:
        reason = "generated GUI pytest skipped: missing dependencies: " + ", ".join(missing)
        notes.append(reason)
        skipped.append(reason)

    with tempfile.TemporaryDirectory(prefix="py-hosttool-validate-") as temp:
        temp_root = Path(temp)
        for layout in ("workbench", "toolbox"):
            destination = temp_root / layout
            proc = subprocess.run(
                [
                    sys.executable,
                    str(bootstrap),
                    str(destination),
                    "--app-name",
                    f"Validation-{layout}",
                    "--version",
                    "9.9.9",
                    "--baudrate",
                    "115200",
                    "--layout",
                    layout,
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            if proc.returncode:
                errors.append(
                    f"bootstrap failed for {layout}: "
                    f"{proc.stderr.strip() or proc.stdout.strip()}"
                )
                continue
            for path in destination.rglob("*"):
                if not path.is_file():
                    continue
                try:
                    text = path.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    continue
                unresolved = [token for token in KNOWN_PLACEHOLDERS if token in text]
                if unresolved:
                    errors.append(
                        f"unresolved placeholder in generated {layout}: "
                        f"{path.relative_to(destination)}"
                    )
                residues = [token for token in FORBIDDEN_TOKENS if token in text]
                if residues:
                    errors.append(
                        f"legacy residue in generated {layout}: "
                        f"{path.relative_to(destination)} -> {', '.join(residues)}"
                    )
                if ABSOLUTE_PATH.search(text):
                    errors.append(
                        f"absolute path leaked into generated {layout}: "
                        f"{path.relative_to(destination)}"
                    )
            _validate_python_syntax(destination, f"generated {layout}", errors)
            if run_tests:
                env = os.environ.copy()
                env["QT_QPA_PLATFORM"] = "offscreen"
                env["PYTHONDONTWRITEBYTECODE"] = "1"
                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
                    cwd=destination,
                    env=env,
                    text=True,
                    capture_output=True,
                    check=False,
                )
                if proc.returncode:
                    output = proc.stdout.strip() or proc.stderr.strip()
                    errors.append(f"generated {layout} pytest failed: {output[-2000:]}")
                else:
                    notes.append(f"generated {layout} pytest passed")
            _clean_caches(destination)


def _validate_bootstrap_tests(errors: list[str], notes: list[str]) -> None:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", "scripts/tests", "-v"],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode:
        output = proc.stdout.strip() or proc.stderr.strip()
        errors.append(f"bootstrap regression tests failed: {output[-2000:]}")
    else:
        notes.append("bootstrap regression tests passed")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the py-hosttool skill package")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="return a non-zero status when runtime or reference checks are skipped",
    )
    args = parser.parse_args()
    errors: list[str] = []
    notes: list[str] = []
    skipped: list[str] = []
    _clean_caches(ROOT)

    for relative in REQUIRED:
        if not (ROOT / relative).is_file():
            errors.append(f"missing: {relative}")

    errors.extend(validate_version_metadata(ROOT))

    if (ROOT / "reference").exists():
        errors.append("legacy singular directory exists: reference/ (use references/)")
    if (ROOT / "assets" / "reference_projects").is_dir():
        unexpected = [
            path.name
            for path in (ROOT / "assets" / "reference_projects").iterdir()
            if path.is_dir()
        ]
        if unexpected:
            errors.append(
                "reference_projects must not ship full source trees: "
                + ", ".join(sorted(unexpected))
            )

    for path in ROOT.rglob("*"):
        if path.is_dir() and path.name in FORBIDDEN_DIRS and path.name not in CACHE_DIRS:
            errors.append(f"forbidden directory: {path.relative_to(ROOT)}")

    skill_path = ROOT / "SKILL.md"
    skill = skill_path.read_text(encoding="utf-8") if skill_path.exists() else ""
    fields = _frontmatter(skill)
    name = fields.get("name", "")
    description = fields.get("description", "")
    if not name:
        errors.append("SKILL.md frontmatter is missing name")
    else:
        if len(name) > 64:
            errors.append("skill name exceeds 64 characters")
        if not NAME_PATTERN.fullmatch(name):
            errors.append("skill name must use lowercase letters, digits and hyphens")
        if name != ROOT.name:
            errors.append(f"skill name {name!r} does not match parent directory {ROOT.name!r}")
    if not description:
        errors.append("SKILL.md frontmatter is missing description")
    elif len(description) > 1024:
        errors.append("skill description exceeds 1024 characters")

    for token in KNOWN_PLACEHOLDERS:
        if token in skill:
            errors.append(f"unresolved placeholder in SKILL.md: {token}")

    manifest_path = ROOT / "manifest.txt"
    if manifest_path.is_file():
        listed = [
            line.strip()
            for line in manifest_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        actual = sorted(
            str(path.relative_to(ROOT)).replace("\\", "/")
            for path in ROOT.rglob("*")
            if path.is_file() and not _is_cache_path(path)
        )
        if sorted(listed) != actual:
            missing = sorted(set(actual) - set(listed))
            stale = sorted(set(listed) - set(actual))
            if missing:
                errors.append("manifest missing: " + ", ".join(missing[:8]))
            if stale:
                errors.append("manifest stale: " + ", ".join(stale[:8]))
    else:
        errors.append("missing: manifest.txt")

    _validate_python_syntax(ROOT / "assets" / "template", "template", errors)
    _validate_python_syntax(ROOT / "scripts", "scripts", errors)
    _validate_boundaries(errors)
    _validate_baseline(errors)
    _validate_reference_routing(skill, errors)
    _validate_bootstrap_tests(errors, notes)
    _validate_generated_projects(errors, notes, skipped)

    skills_ref = shutil.which("skills-ref")
    if skills_ref:
        proc = subprocess.run(
            [skills_ref, "validate", str(ROOT)],
            text=True,
            capture_output=True,
            check=False,
        )
        if proc.returncode:
            errors.append(
                "skills-ref validation failed: "
                + (proc.stderr.strip() or proc.stdout.strip())
            )
        else:
            notes.append("skills-ref validation passed")
    else:
        reason = "skills-ref validation skipped: CLI not installed"
        notes.append(reason)
        skipped.append(reason)

    for note in notes:
        print(note)

    if errors:
        print("Validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1
    if skipped:
        print("py-hosttool structural validation passed with skipped checks")
        if args.strict:
            print("Strict validation failed because one or more checks were skipped")
            return 2
        return 0
    print("py-hosttool validation passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

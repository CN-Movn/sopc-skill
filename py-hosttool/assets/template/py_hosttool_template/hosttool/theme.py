"""统一设计令牌与全局 QSS：高对比浅色工业桌面风。

设计约束（改动前请读 references/ui_design_language.md）：

- 画布 `#f4f6f8`、标题栏 `#eef2f6`、卡片 `#ffffff`、清晰边框 `#7d8fa3`；
- 强调蓝 `#0b57d0` 只用于选中态、主按钮和焦点边框；
- 正文使用高对比 `#11161d`，次要说明使用 `#3b4552`，避免低对比灰字；
- 表格网格线由 table_view 以 1 物理像素自绘，QSS 不接管网格线；
- 下拉箭头和步进按钮使用 SVG 资源，不依赖系统符号字体。
"""
from __future__ import annotations

import sys
from pathlib import Path

# 所有表格外框、表头分隔线和内容网格共用同一颜色；实际线条由 table_view 按
# 1 物理像素绘制，避免 125%/150% 分数缩放下网格线忽粗忽细或缺失。
TABLE_LINE_COLOR = "#8c9db0"

COLORS = {
    "text": "#11161d",
    "muted": "#3b4552",
    "canvas": "#f4f6f8",
    "titlebar": "#eef2f6",
    "panel": "#ffffff",
    "line": "#7d8fa3",
    "line_soft": "#96a6b8",
    "frame": "#485666",
    "frame_active": "#2c4c78",
    "accent": "#0b57d0",
    "success": "#188038",
    "warning": "#e37400",
    "error": "#d93025",
    "close_hover": "#e81123",
    "stale": "#75808c",
}


def icons_dir() -> Path:
    """返回图标目录，兼容 PyInstaller onefile 解包目录。"""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "hosttool" / "data" / "icons"
    return Path(__file__).with_name("data") / "icons"


def _arrow(name: str) -> str:
    return (icons_dir() / name).as_posix()


def build_app_qss() -> str:
    """构造全局 QSS；在 QApplication 创建后再应用到主窗口。"""
    down = _arrow("down.svg")
    up = _arrow("up.svg")
    check = _arrow("check.svg")
    line = COLORS["line"]
    return f"""
QMainWindow {{ background: transparent; color: {COLORS['text']}; }}
QWidget {{ color: {COLORS['text']}; }}
QStatusBar {{ background: transparent; border: none; }}
QToolTip {{ background: #ffffff; color: {COLORS['text']}; border: 1px solid {line}; padding: 4px 6px; }}

/* ---------- 分组与页面容器 ---------- */
QGroupBox {{
    font-weight: 600;
    border: 1px solid {line};
    border-radius: 6px;
    margin-top: 8px;
    padding-top: 4px;
    background: {COLORS['panel']};
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 9px; padding: 0 4px; color: {COLORS['text']}; }}
QLabel[muted="true"] {{ color: {COLORS['muted']}; }}
QLabel[sectionTitle="true"] {{ font-weight: 600; color: {COLORS['text']}; }}
QLabel[mono="true"] {{ font-family: Consolas, "Courier New", monospace; font-size: 12px; }}
QLabel[badge="true"] {{ color: {COLORS['accent']}; font-weight: 600; }}
QFrame#hline {{ background: {COLORS['line_soft']}; max-height: 1px; border: none; }}

/* ---------- 按钮 ---------- */
QPushButton {{
    background: #ffffff;
    color: {COLORS['text']};
    border: 1px solid {line};
    border-radius: 4px;
    padding: 4px 12px;
    min-height: 24px;
}}
QPushButton:hover {{ background: #edf3fe; border-color: #6e8eb8; }}
QPushButton:pressed {{ background: #dae7fd; border-color: {COLORS['accent']}; }}
QPushButton:disabled {{ color: #6d7782; background: #f2f4f7; border-color: #b4c0cd; }}
QPushButton[primary="true"] {{
    background: {COLORS['accent']};
    color: #ffffff;
    border-color: {COLORS['accent']};
    font-weight: 600;
}}
QPushButton[primary="true"]:hover {{ background: #094db8; border-color: #094db8; }}
QPushButton[primary="true"]:pressed {{ background: #0849b3; }}
QPushButton[primary="true"]:disabled {{ background: #dce3ec; color: #657282; border-color: #9aa8b8; }}
QPushButton[linkBtn="true"] {{
    background: #ffffff;
    color: {COLORS['accent']};
    border: 1px solid #b5c9e6;
    border-radius: 4px;
    padding: 2px 10px;
    min-height: 20px;
    font-weight: 500;
}}
QPushButton[linkBtn="true"]:hover {{ background: #edf3fe; border-color: {COLORS['accent']}; }}
QPushButton[linkBtn="true"]:checked {{ background: #e5efff; border-color: {COLORS['accent']}; }}

/* ---------- 输入控件 ---------- */
QLineEdit {{
    background: #fbfcfd;
    color: {COLORS['text']};
    border: 1px solid {line};
    border-radius: 4px;
    padding: 4px 9px;
    min-height: 22px;
    selection-background-color: #cfe0fb;
    selection-color: {COLORS['text']};
}}
QLineEdit:focus {{ border-color: {COLORS['accent']}; background: #ffffff; }}
QLineEdit:disabled {{ color: #6d7782; background: #f2f4f7; border-color: #b4c0cd; }}
QLineEdit[cellEditor="true"] {{ min-height: 18px; padding: 3px 8px; }}

QComboBox {{
    background: #ffffff;
    color: {COLORS['text']};
    border: 1px solid {line};
    border-radius: 4px;
    padding: 4px 28px 4px 9px;
    min-height: 22px;
    combobox-popup: 0;
}}
QComboBox:hover {{ border-color: #6e8eb8; background: #fbfcff; }}
QComboBox:focus, QComboBox:on {{ border-color: {COLORS['accent']}; background: #f5f8ff; }}
QComboBox:disabled {{ color: #6d7782; background: #f2f4f7; border-color: #b4c0cd; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: top right; width: 24px; border: none; background: transparent; }}
QComboBox::down-arrow {{ image: url("{down}"); width: 12px; height: 10px; }}
QComboBox QAbstractItemView {{
    background: #ffffff;
    selection-background-color: #e5efff;
    selection-color: {COLORS['accent']};
    border: 1px solid {line};
    outline: none;
    padding: 3px;
}}
QComboBox QAbstractItemView::item {{ min-height: 26px; padding: 3px 9px; border: none; border-radius: 4px; }}
QComboBox QAbstractItemView::item:hover {{ background: #f0f5ff; }}

QSpinBox, QDoubleSpinBox {{
    background: #ffffff;
    color: {COLORS['text']};
    border: 1px solid {line};
    border-radius: 4px;
    padding: 4px 26px 4px 9px;
    min-height: 22px;
}}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: padding; subcontrol-position: top right; width: 20px; border: none; border-left: 1px solid {TABLE_LINE_COLOR}; background: transparent; border-top-right-radius: 3px; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: padding; subcontrol-position: bottom right; width: 20px; border: none; border-left: 1px solid {TABLE_LINE_COLOR}; background: transparent; border-bottom-right-radius: 3px; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{up}"); width: 10px; height: 8px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{down}"); width: 10px; height: 8px; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background: #e5efff; }}

QCheckBox {{ spacing: 6px; min-height: 20px; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {line}; border-radius: 3px; background: #ffffff; }}
QCheckBox::indicator:hover {{ border-color: {COLORS['accent']}; }}
QCheckBox::indicator:checked {{ background: {COLORS['accent']}; border-color: {COLORS['accent']}; image: url("{check}"); }}
QCheckBox::indicator:disabled {{ background: #f2f4f7; border-color: #b4c0cd; }}

/* ---------- 附着式页签（浏览器/资源管理器风格） ---------- */
QTabWidget::pane {{ background: transparent; border: none; }}
QTabWidget#workspaceTabs::pane {{
    background: #fbfcff;
    border: 1px solid #6e8eb8;
    border-top-left-radius: 0px;
    border-top-right-radius: 6px;
    border-bottom-left-radius: 6px;
    border-bottom-right-radius: 6px;
    padding: 8px;
    top: -1px;
}}
QTabWidget#workspaceTabs::tab-bar {{ left: 0px; }}
QTabBar {{ background: transparent; border: none; }}
QTabBar::tab {{
    min-width: 96px;
    padding: 8px 18px 7px 18px;
    margin: 2px 3px 0px 0px;
    background: #e9eff7;
    color: {COLORS['muted']};
    border: 1px solid #b5c5d8;
    border-bottom: none;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    border-bottom-left-radius: 0px;
    border-bottom-right-radius: 0px;
}}
QTabBar::tab:hover {{ background: #f2f6fc; color: {COLORS['accent']}; border-color: #6e8eb8; }}
QTabBar::tab:selected {{
    background: #fbfcff;
    color: {COLORS['accent']};
    font-weight: 600;
    margin-top: 0px;
    padding: 8px 18px 8px 18px;
    border-top: 2px solid {COLORS['accent']};
    border-left: 1px solid #6e8eb8;
    border-right: 1px solid #6e8eb8;
    border-bottom: 1px solid #fbfcff;
}}
QTabBar::tab:selected:hover {{ background: #fbfcff; }}

/* ---------- 表格 ---------- */
QTableView {{
    background: #ffffff;
    color: {COLORS['text']};
    alternate-background-color: #f8fafd;
    border: 1px solid {TABLE_LINE_COLOR};
    gridline-color: {TABLE_LINE_COLOR};
    selection-background-color: #e5efff;
    selection-color: {COLORS['text']};
}}
QTableView::item {{ padding: 3px 8px; }}
QTableView[tableBody="true"] {{ border: none; }}
QHeaderView::section {{
    background: {COLORS['titlebar']};
    color: {COLORS['muted']};
    border: none;
    border-right: 1px solid {TABLE_LINE_COLOR};
    border-bottom: 1px solid {TABLE_LINE_COLOR};
    padding: 6px 7px;
    font-weight: 600;
}}
QFrame#tablePane {{ background: #ffffff; border: none; }}
QHeaderView#tableHeading {{ background: {COLORS['titlebar']}; border: none; }}
QHeaderView#tableHeading::section {{ padding: 6px 4px; border: none; }}

/* ---------- 文本与日志 ---------- */
QPlainTextEdit, QTextEdit {{
    background: #fbfcfd;
    color: {COLORS['text']};
    border: 1px solid {line};
    border-radius: 4px;
    selection-background-color: #cfe0fb;
}}
QPlainTextEdit#hexView, QPlainTextEdit#logView, QTextEdit#logView {{
    font-family: Consolas, "Courier New", monospace;
    font-size: 12px;
    padding: 5px;
}}

/* ---------- 卡片与摘要 ---------- */
QWidget#summaryCard {{ background: #f4f8fd; border: 1px solid #c3d3e6; border-radius: 6px; }}
QWidget#previewCard {{ background: #f7f9fc; border: 1px solid #cbd2d9; border-radius: 5px; }}
QWidget#connectionCard {{ background: #f7f9fc; border: 1px solid {TABLE_LINE_COLOR}; border-radius: 6px; }}
QWidget#workspacePanel {{ background: #ffffff; border: 1px solid {line}; border-radius: 8px; }}
QWidget#statTile {{ background: #fbfcfd; border: 1px solid #cbd2d9; border-radius: 5px; }}
QLabel#statValue {{ font-weight: 700; font-size: 16px; }}
QLabel#statCaption {{ color: {COLORS['muted']}; }}

/* ---------- 波形卡片 ---------- */
QFrame#waveformFrame {{ background: {COLORS['panel']}; border: 1px solid {line}; border-radius: 6px; }}
QScrollArea#waveformScrollArea, QWidget#waveformContainer {{ background: {COLORS['panel']}; }}
QFrame#waveformCard {{ background: {COLORS['panel']}; border: 1px solid {line}; border-radius: 6px; }}
QLabel#plotBadge {{ background: #e5efff; color: {COLORS['accent']}; border-radius: 4px; padding: 1px 6px; font-weight: 600; }}
QPushButton#plotRemoveButton {{ padding: 2px 8px; min-height: 20px; color: {COLORS['muted']}; }}
QPushButton#plotRemoveButton:hover {{ color: {COLORS['error']}; border-color: #e08b84; background: #fff3f2; }}

/* ---------- 状态色（结果卡片 / 指示灯文案） ---------- */
QWidget#resultCard {{ background: #f7f9fb; border: 1px solid {line}; border-radius: 6px; }}
QLabel#resultBadge {{ background: #e2e8f0; color: {COLORS['muted']}; border-radius: 10px; padding: 4px 10px; font-weight: 600; }}
QWidget#resultCard[resultState="waiting"] {{ background: #eef4ff; border-color: #9ab8ec; }}
QLabel#resultBadge[resultState="waiting"] {{ background: #dce9fd; color: {COLORS['accent']}; }}
QWidget#resultCard[resultState="success"] {{ background: #f0f9f2; border-color: #8cc99b; }}
QLabel#resultBadge[resultState="success"] {{ background: #d7efdf; color: #137333; }}
QWidget#resultCard[resultState="error"] {{ background: #fff3f2; border-color: #e3968f; }}
QLabel#resultBadge[resultState="error"] {{ background: #fce0dd; color: #b3261e; }}
QWidget#resultCard[resultState="warning"] {{ background: #fff9eb; border-color: #dfba6d; }}
QLabel#resultBadge[resultState="warning"] {{ background: #ffedc2; color: #8a5700; }}

/* ---------- 进度与滚动条 ---------- */
QProgressBar {{
    background: #eef3f8;
    border: 1px solid {line};
    border-radius: 4px;
    min-height: 22px;
    text-align: center;
    color: {COLORS['text']};
}}
QProgressBar::chunk {{ background-color: #78a7f5; border-radius: 3px; margin: 1px; }}
QScrollBar:vertical {{ background: #eef2f6; width: 12px; margin: 2px; border: none; }}
QScrollBar::handle:vertical {{ background: #8d9eb0; border-radius: 4px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: #607894; }}
QScrollBar:horizontal {{ background: #eef2f6; height: 12px; margin: 2px; border: none; }}
QScrollBar::handle:horizontal {{ background: #8d9eb0; border-radius: 4px; min-width: 28px; }}
QScrollBar::handle:horizontal:hover {{ background: #607894; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""


APP_QSS = build_app_qss()


# 模式 A 黄金骨架的专用样式：摘要条、左操作栏、指令列表、参数表、收发记录。
APP_QSS += f"""
QFrame#summaryStrip {{
    background: #ffffff;
    border: 1px solid {COLORS['line']};
    border-radius: 6px;
}}
QFrame#summaryTile {{
    background: #fbfcfd;
    border: 1px solid #cbd2d9;
    border-radius: 5px;
}}
QFrame#summaryTile[severity="success"] {{ background: #f0f9f2; border-color: #8cc99b; }}
QFrame#summaryTile[severity="warning"] {{ background: #fff9eb; border-color: #dfba6d; }}
QFrame#summaryTile[severity="error"] {{ background: #fff3f2; border-color: #e3968f; }}
QFrame#summaryTile[severity="stale"] {{ background: #f2f4f7; border-color: #b4c0cd; }}
QLabel#summaryLabel {{ color: {COLORS['muted']}; font-size: 11px; }}
QLabel#summaryValue {{ font-weight: 700; font-size: 15px; color: {COLORS['text']}; }}
QLabel#summaryUnit {{ color: {COLORS['muted']}; font-size: 11px; }}

QWidget#telemetrySidebar, QWidget#commandSidebar {{
    background: #ffffff;
    border: 1px solid {COLORS['line']};
    border-radius: 6px;
}}
QListWidget#commandList {{ border: none; background: #ffffff; outline: none; }}
QListWidget#commandList::item {{ padding: 7px 9px; border-radius: 4px; margin: 1px 2px; }}
QListWidget#commandList::item:selected {{ background: #e5efff; color: {COLORS['accent']}; font-weight: 600; }}
QPlainTextEdit#paramPreview {{ min-height: 64px; max-height: 96px; }}
QTableView#trafficLog::item {{ padding: 1px 5px; }}
QTableView#paramTable::item {{ padding: 2px 6px; }}
QLabel#resultDetail {{ color: {COLORS['muted']}; }}
QSplitter::handle:horizontal {{ background: #d6dfe9; width: 4px; margin: 4px 1px; border-radius: 2px; }}
QSplitter::handle:horizontal:hover {{ background: {COLORS['accent']}; }}
QLabel#modeHint {{ border-radius: 4px; padding: 4px 8px; font-size: 12px; }}
QLabel#modeHint[compatible="true"] {{ background: #eef4ff; border: 1px solid #b5c9e6; color: {COLORS['muted']}; }}
QLabel#modeHint[compatible="false"] {{ background: #fff9eb; border: 1px solid #dfba6d; color: #8a5700; font-weight: 600; }}
"""

# 参考来源索引

本目录不存放来源工程源码，只回答两个问题：

1. 某个设计来自哪套成熟工程？
2. 它现在对应模板里的哪个文件？

| 设计 / 模式 | 来源 | 模板位置 |
|---|---|---|
| 高对比浅色工业令牌与 QSS | 多通道测控上位机 | `hosttool/theme.py` |
| 矢量标题栏、置顶组、四角缩放 | 多通道测控上位机 | `hosttool/window_chrome.py` |
| 附着式页签 | 多通道测控上位机 | `theme.py` + `main_window.py` |
| 1 物理像素表格 | 多通道测控上位机 | `hosttool/table_view.py` |
| 120 周期波形副窗 | 多通道测控上位机 | `hosttool/telemetry_plot_window.py` |
| 遥测历史与 stale 语义 | 多通道测控上位机 | `hosttool/telemetry_history.py` |
| 原子配置（QSaveFile） | 两套工程共用 | `hosttool/settings_store.py` |
| 双通道线程/记录/回放 | 多通道测控上位机 | `serial_worker.py`、`recording.py` |
| 单窗体智能工具台 | 轻量工具型上位机 | `hosttool/toolbox_window.py` |
| 自动识别 + 摘要卡 + 折叠高级参数 | 轻量工具型上位机 | `widgets.py`、`discovery.py` |
| 后台构建线程 | 轻量工具型上位机 | `hosttool/worker.py` |
| 外部工具链异步调度 | 轻量工具型上位机 | `hosttool/worker.py`（`stream_process`） |
| 隔离空目录 EXE 冒烟 | 两套工程共用 | `verification/smoke_release.py` |

详细来源、提炼方式与排除边界见 `SOURCE_PROVENANCE.md`。

使用建议：

- 先读 `SKILL.md` 选模式，再从 `assets/template/` 生成工程；
- 需要理解"为什么这样设计"时读 `../references/` 下对应文档；
- 不要把本目录当作代码库——这里没有可复制的业务实现。

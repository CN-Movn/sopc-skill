# Changelog

## [0.2.1] - 2026-12-25

### Added

- `widgets.py` 新增 `DropdownComboBox`（关闭态禁用滚轮 + 底部自动向上翻转）、
  `PortComboBox`（下拉自动刷新）、`StableSpinBox` / `StableDoubleSpinBox`（禁用滚轮误改）
  与 `set_cell_editor()`（自适应高 DPI 表格单元格行高）。
- `commands.py` / `command_page.py` 新增 `hex16` 参数类型、`position` / `note` 说明、
  `allowed_modes` 工作模式兼容性提示条，以及 `ack_timeout_ms` 应答超时保护。
- `telemetry.py` / `telemetry_page.py` 新增 `signed` 补码解码、`unsampled_readings()`
  未采样占位定义表、左操作栏 `QScrollArea` 防裁切包裹与「采集控制」单次/周期轮询入口。
- `raw_page.py` 新增「按协议封帧」自动补算 CRC 与可停止的定时发送。
- `telemetry_plot_window.py` 新增「加载分组」一键批量加载当前分组可绘图曲线。
- `transport.py` / `main_window.py` 新增模式 A 开箱可用的 `SerialTransportWorker`
  适配器，并将主工作区与收发记录分栏升级为不可折叠的 `QSplitter`。
- `references/can_hosttool_patterns.md` 正式接入 `SKILL.md` 的按需路由表，并在
  `validate_skill.py` 中增加 reference 路由存在性与孤儿文件校验。
- `SKILL.md` 与 `README.md` 明确 Model-invoked 调用方式、显式 `$py-hosttool`
  调用与按需 reference 路由；清理 `assets/reference_projects/` 遗留的来源工程源码目录，
  使 manifest、校验脚本与发布说明一致。

### Fixed

- 修复 `WorkbenchWindow` 断连后二次重连时 GUI 与新建 `TransportWorker` 的
  `generation` 各自自增导致错位、界面永久停在“连接中…”的缺陷：
  `request_open(settings, generation=...)` 接受 GUI 显式传入的 `generation`，
  并新增“连接 → 断连 → 二次重连”offscreen 回归测试。
- 修复 `SerialTransportWorker` / `SerialWorker` 打开串口失败时未发出 `closed` 信号、
  以及 `WorkbenchWindow` 通道意外关闭未重置连接状态导致按钮永久锁死的问题。
- 修复 `WorkbenchWindow` 收到遥测后未通知 `TelemetryPlotWindow.mark_dirty()`、
  且波形窗关闭再打开后刷新定时器未重启的问题。
- 修复全新环境首次保存配置时未创建父目录导致 `QSaveFile` 失败，以及 `ToolboxWindow`
  冻结态相对路径解析与运行中浏览按钮未禁用的问题。
- 修复 `CommandPage` 切换到无参指令时残留 `cellWidget`、非法的 `send` 拒绝/断连未同步
  结果卡、`TelemetryPage` 解冻丢失 `stale` 状态、`SerialConsolePanel` 追加日志抢占滚动条、
  以及 `RawPage` 断连后定时发送空转的问题。

## [0.2.0] - 2026-12-09

### Added

- 双标杆基线：多通道测控上位机（工作台/波形/遥测/记录）与轻量工具型上位机
  （单窗体/自动识别/渐进式披露/外部工具链），共用一套视觉与窗口底座。
- 模式 A 黄金骨架：左主工作区 66%~68% + 右侧全高收发记录 32%~34% + 底部状态栏；
  双行紧凑连接框、状态摘要条 `SummaryStrip`（6~8 项）、附着式页签。
- 遥测页固定左操作栏 250 px（快照/判据/分组/波形）+ 右遥测表
  （分组/搜索/仅异常/冻结/导出/打开目录）；新增 `telemetry_groups.py` 与 `dialogs.py`。
- 遥控页固定指令列表 + 参数表（内嵌编辑器）+ 报文预览 + 结果卡，支持参数模板
  JSON 保存/加载与复制报文；收到 ACK/NACK 后同步刷新结果卡与底部状态栏。
- 收发记录面板：有界模型、方向/关键字/仅异常/通道过滤、暂停缓冲、CSV 导出、
  打开记录目录，表格与文件日志共用同一过滤规则。
- 5 个协议/传输槽位：`protocol.py`、`telemetry.py`、`commands.py`、
  `transport.py`、`simulator.py`，均带可运行演示实现与 golden vector 单测。
- 新增 `table_view.py`（PixelGrid）、`settings_store.py`（QSaveFile）、
  `telemetry_history.py`、`telemetry_plot_window.py`、`worker.py`、
  `discovery.py`、`widgets.py`、`toolbox_window.py`，以及 `--demo`、
  `--validation-report`、隔离空目录 EXE 冒烟与 onefile 构建。
- 测试覆盖：协议向量、遥测解码、指令编码、分组、记录过滤、波形刻度、
  worker/transport、双布局 offscreen GUI 冒烟。

### Changed

- 主题升级为高对比浅色工业令牌；窗口外壳升级为矢量标题栏、原生拖动/四角缩放与
  `WindowGroup` 置顶同步。
- 波形窗修复全零/恒定值的 `-0` 刻度与重复零刻度，支持卡片/已选列表双向拖拽排序与
  配置持久化。
- 文档重构：SKILL 采用锁定骨架 + 5 槽位 + 标准工作流；layout_patterns 增加区域规则、
  10 条 Anti-Patterns 与骨架自检；其余 references 同步收敛。
- bootstrap 布局改为 workbench/toolbox；`validate_skill.py` 升级为结构、基线资产、
  边界与生成工程四层校验；统一发布版本收敛为 `0.2.0`。

### Removed

- 移除 `assets/reference_projects/` 下两套早期参考工程源码及全部引用，
  只保留来源说明与提炼索引。
- 移除旧的通用模式 reference（并入并发/传输与架构文档）。
- 移除模板中的占位式仪表盘页面，由可运行的模式 A/B 取代。

## [0.1.5] - 2026-10-29

### Added

- 将第三套通用上位机的工程模式沉淀为并发/记录专题 reference，记录协议来源核对、
  驱动/业务完成分层、generation、记录回放和分层验收边界。
- 在 starter template 中增加纯 Python 后台记录与 JSONL/CSV 回放资产，
  并增加二进制无损、方向过滤和显式关闭回归测试。

### Changed

- 统一发布版本为 `0.1.5`，同步 README、manifest 与仓库版本检查。
- 明确"驱动接受发送"不等于"对端解析或业务执行成功"。

## [1.2.2] - 2026-08-24

### Added

- 增加 staging/生成标记保护的 bootstrap 路径与纯 Python 回归测试。
- 为模板补充 `--smoke-test` 入口，并把 frozen smoke 纳入交付验证路径。

### Changed

- 收紧 bootstrap 的 `--force` 安全边界，安全注入应用名、版本和显式确认的初始波特率。
- 串口模板增加有界发送队列、控制命令优先级、写超时、部分写检查与可验证 shutdown。
- 默认构建先验证 onedir；明确模板、来源工程与 transport/parser/client 的复用边界。

## [1.2.1] - 2026-08-07

- 发布版本更新为 `1.2.1`，功能内容保持不变。

## [1.2.0] - 2026-08-07

- 清理 starter template 中来源项目名/版本号 provenance 注释。
- validator 增加生成工程残留检查。
- 依赖可用时自动对两种布局生成工程执行 pytest，缺失时明确打印 skipped。

## [1.1.0] - 2026-08-07

- 恢复成熟串口工作台的日志语义：灰色头部、RX 绿、TX 蓝、动态 HEX 行宽与滚动保持。
- 恢复周期发送"立即首发 → timer → 发送/停止"状态机。
- `reference/` 统一为 `references/`；validator 增加名称/描述/manifest/双布局检查。

## [1.0.0] - 2026-08-07

- 基于两套早期参考工程创建首个基线，提炼统一 PySide6 视觉语言、无边框窗口与两类布局。
- 提供可运行模板、串口工作台、仪表盘示例与创建脚本。

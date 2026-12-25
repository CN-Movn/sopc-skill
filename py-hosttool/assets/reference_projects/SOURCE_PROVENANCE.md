# 来源与提炼边界

本文件记录 py-hosttool（含 0.2.0 基线及 0.2.1 增强）的设计来源、提炼映射与排除边界；CAN 模式的通用工程机制另见 `references/can_hosttool_patterns.md`。
自 0.2.0 起，`assets/reference_projects/` **不再保存来源工程的完整源码**，
只保留本说明与提炼索引，避免业务协议、路径与版本被整体复制。

## 1. 来源工程

| 代号 | 类型 | 主要贡献 |
|---|---|---|
| `lzy_hosttool` | 复杂多通道/多协议测控上位机 | 高对比浅色工业视觉语言、无边框窗口与置顶组、附着式页签、1 物理像素表格、120 周期原生波形窗、JSON 驱动遥测字段、原子配置、串口/记录/回放、防滚轮误改控件、隔离冒烟 |
| `clg_hosttool` | 地面站串口测控上位机 | `QSplitter` 可调主分栏、工作模式位掩码前置校验、遥控 ACK 超时收敛、未采样协议定义占位表、Raw 自动封帧补算校验与定时发送、波形分组一键加载 |
| `fpga_image_builder` | 轻量单窗体工程工具 | 单窗体智能工具台信息架构、自动识别与摘要卡、渐进式披露高级参数、后台构建线程、外部工具链异步调度、QSaveFile 配置 |
| `can_upper_host` | CAN 多帧测控上位机 | 通用 CAN 模式 reference：协议来源核对、transport 请求生命周期、记录/回放、分层完成状态与断连恢复 |

前两者共享同一套视觉与窗口底座（第二者由第一者演化而来），因此本 skill 的 UI 资产可以
收敛为一份 `theme.py + window_chrome.py`，而不是两套风格。`can_upper_host` 的通用工程模式
沉淀在 `references/can_hosttool_patterns.md`。

## 2. 提炼映射

| 来源能力 | 模板落点 | 处理方式 |
|---|---|---|
| 颜色令牌 / 全局 QSS | `hosttool/theme.py` | 去业务选择性重写；保留色值与组件语义 |
| 矢量标题栏 / 置顶组 / 边缘缩放 | `hosttool/window_chrome.py` | 重写为通用基类，保留 `startSystemMove/Resize` 与 `WindowGroup` |
| 附着式页签 / 卡片 / 状态徽标 | `hosttool/theme.py` | 保留 QSS 规则，去掉业务对象名 |
| 1 物理像素表格与固定表头 | `hosttool/table_view.py` | 由压缩实现重写为带注释的通用模块 |
| 原子配置 | `hosttool/settings_store.py` | 通用化为 `SettingsStore` + 类型白名单 + 相对路径 |
| 120 周期历史 | `hosttool/telemetry_history.py` | 通用化为 `SeriesMeta/SeriesPoint/SeriesHistory`，去掉具体字段 |
| 波形副窗 | `hosttool/telemetry_plot_window.py` | 通用化为按 `SeriesMeta` 驱动，去掉采样类别常量 |
| 双通道线程/记录/回放 | `hosttool/serial_worker.py`、`recording.py` | 保留生命周期契约，去掉协议与设备事实 |
| 工作台布局 | `hosttool/main_window.py` | 模式 A 骨架；读数替换为确定性演示数据 |
| 自动识别与摘要卡 | `hosttool/discovery.py`、`toolbox_window.py` | 抽象为后缀+权重打分纯函数；去掉具体器件/工具链事实 |
| 后台任务/外部 CLI | `hosttool/worker.py` | 通用 `JobWorker` 与 `stream_process` |
| 隔离产物冒烟 | `verification/smoke_release.py`、`tools/build_release.py` | 去掉固定盘符/镜像目录，改为参数与环境变量 |
| 渐进式披露 | `hosttool/widgets.py`（`CollapsibleSection`） | 通用控件 |
| 防滚轮误触 / 单元格适配 | `hosttool/widgets.py`（`DropdownComboBox`、`StableSpinBox`、`set_cell_editor`） | 通用控件防滚动误改与高 DPI 行高适配 |
| 模式预检 / ACK 超时 / hex16 | `hosttool/commands.py`、`command_page.py` | 可选 `allowed_modes`、`ack_timeout_ms` 超时转 `warning` |
| 轮询 / 未采样表 / 串口直连 | `hosttool/telemetry_page.py`、`transport.py`、`main_window.py` | 补齐 `SerialTransportWorker`、采集控制与 `QSplitter` 主分栏 |

## 3. 排除边界

以下内容**没有**进入 skill：

- 业务协议：帧头、帧长语义、CRC 变体、CAN/RS422 业务字段、遥测公式、寄存器表、
  访问属性与写掩码、指令清单；
- 厂家私有驱动与 SDK（含任何 DLL）、设备序列号、通道绑定、板卡型号命名；
- 现场日志、抓包、用户配置、截图中的业务文本；
- `release/`、`build/`、`dist/`、`verification/` 产物、`.pytest_cache/`、`__pycache__/`；
- EXE、DLL、PDB、字体文件、图标位图；
- 本机绝对路径、用户名、机器名、桌面同步目录；
- 固定端口/固定波特率/固定设备索引（模板中的默认值必须由生成者显式提供）。

## 4. 提炼原则

1. **重写而不是搬运**：模板模块按通用契约重新实现，不保留来源文件结构与命名；
2. **只保留可验证的行为**：每条规则都能在模板或测试中找到对应实现；
3. **业务事实必须重建**：生成工程后按用户 source of truth 新建 protocol/client/
   services/workflows，并补 golden vectors；
4. **排除项可审计**：本文件的排除边界由 `scripts/validate_skill.py` 的边界检查兜底
   （禁止旧工程名、厂家驱动名、本机盘符路径、构建产物）。

## 5. 版本与校验

- 基线版本：见 `VERSION`（0.2.1）；
- 结构/边界/基线资产校验：`python scripts/validate_skill.py`；
- 版本元数据校验：`python scripts/validate_version.py`；
- 生成工程回归：`scripts/validate_skill.py` 会生成 workbench 与 toolbox 两个工程并运行
  offscreen pytest。

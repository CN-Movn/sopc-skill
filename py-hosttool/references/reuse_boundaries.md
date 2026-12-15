# 复用边界与脱敏

## 1. 可直接复用（UI 与外壳）

以下资产只需改文案/配置，仍需按目标布局做 smoke：

- `theme.py`：颜色令牌与全局 QSS；
- `window_chrome.py`：`WindowControlButton`、`WindowTitleBar`、`FramelessWindow`、
  `WindowGroup`；
- `widgets.py`：`button/combo/spin_box/group`、`ChannelIndicator`、`StatTile`、
  `SummaryCard`、`CollapsibleSection`；
- `table_view.py`：`PixelGrid`、`GridTableView`、`GridHeader`、`TablePane`、
  `style_table`；
- `settings_store.py`：`QSaveFile` 原子读写与类型白名单；
- `telemetry_history.py` + `telemetry_plot_window.py`：120 周期历史与波形副窗；
- `worker.py`：`JobWorker` 与 `stream_process`；
- `discovery.py`：有界遍历与打分；
- `serial_worker.py`、`serial_console.py`、`recording.py`；
- 模式 A 锁定骨架：`main_window.py`、`telemetry_page.py`、`command_page.py`、
  `raw_page.py`、`traffic_panel.py`、`dialogs.py`、`telemetry_groups.py`；
- 模式 B 的四段式页面与状态栏结构；
- pytest 的 offscreen GUI smoke 结构（不是协议/设备断言）。

## 2. 按契约复用（通信与业务）

可以参考实现，但必须先对齐新项目契约、线程生命周期与测试替身：

- `SerialWorker + queue.Queue + Qt signals`：按 transport 生命周期、generation、
  背压与 shutdown 契约适配；
- 流 parser、request client：按 source-of-truth、golden vectors、帧长度/CRC、
  sequence 与幂等重试规则重写或定点移植；
- 指令生成/上报分析面板；
- 诊断服务、控制服务、工作流服务；
- 性能计数器差分与趋势历史；
- 操作日志/诊断日志双导出；
- PyInstaller spec 的受控收集思路：按当前依赖与目标环境重新验证，不照搬 hidden imports
  或 DLL 过滤；
- 协议向量测试、fake transport、offscreen smoke：结构可复用，事实与断言必须重建。

## 3. 必须替换

- 5 个协议槽位的内容：`protocol.py`（帧/CRC）、`telemetry.py`（字段/判据/摘要映射）、
  `commands.py`（指令/参数）、`transport.py`（通道线程）、`simulator.py`（仿真数据）；
- 来源工程的业务名称、设备名、板卡型号；
- 协议帧头/帧长/CRC 变体、寄存器表、访问属性与写掩码；
- 固定端口、固定波特率、固定设备索引（除非新硬件同样约束）；
- 任何盘符绝对路径、用户目录、桌面同步目录；
- 旧版本号、旧窗口标题、旧日志文案；
- 业务专有诊断文本、自动流程顺序、厂家 SDK/DLL 调用；
- 来源工程的遥测字段与公式（必须由新项目文档重建）。

## 4. 脱敏与排除边界

两套来源工程只作为设计输入，以下内容**未进入** skill：

| 排除项 | 处理 |
|---|---|
| 业务协议字段/帧格式/寄存器地址 | 不复制；模板只保留通用结构 |
| 厂家私有 CAN/串口驱动 DLL | 不复制、不链接、不在资产中出现 |
| 现场日志、抓包、用户配置 | 不复制；示例数据全部为合成值 |
| `release/`、`build/`、`dist/`、`.pytest_cache/`、`__pycache__/` | 不复制 |
| EXE、DLL、PDB、字体文件 | 不复制 |
| 本机绝对路径、用户名、机器名 | 全部改为相对路径或运行时发现 |
| 截图/设计稿中的业务信息 | 只保留布局语义，不保留业务文本 |

字体从系统目录运行时加载，不打包字体文件；图标为自绘 SVG。

## 4.1 锁定骨架 vs 槽位

模式 A 的边界只有两类：

1. **锁定骨架**（§1 列表）：布局、交互、表格、摘要条、分组弹窗、记录过滤等，
   新项目直接复用，不得重排或删减；
2. **协议槽位**（§3 前五项）：只按新协议重写，公开接口保持不变。

若用户要求改布局，应先确认这是产品需求而不是"简化实现"，并在交付说明中记录偏差；
禁止 AI 以"更简洁"为由自行删掉左操作栏、参数表、分组或过滤功能。

## 5. 复用检查清单

复制或生成工程后搜索：

~~~text
旧工程名 / 来源项目名 / 厂家驱动名
COM1..COM99 硬编码 / 115200 硬编码（除非确认）
盘符绝对路径（系统盘/数据盘前缀）
旧版本号 / 旧窗口标题
固定设备序列号 / MAC / IP
来源业务字段名（如具体寄存器代号）
~~~

逐项判断是新项目真实需求还是残留。不能只改窗口标题；对 worker、parser、service 和
spec 还要核对接口契约、线程所有权、测试向量与目标环境。

## 6. 来源记录的角色

`assets/reference_projects/` 只保存 `SOURCE_PROVENANCE.md` 与提炼映射说明，
**不再保存来源工程源码**。原因：

- 完整源码会把业务协议、路径和版本带进 skill，诱导新项目"照着抄"；
- 模板已经把可复用资产收敛为无业务耦合的模块；
- 需要追溯"某个设计来自哪里"时，查 `SOURCE_PROVENANCE.md` 的提炼映射即可。

新工程从 `assets/template/` 起步，不要从来源工程整体复制。

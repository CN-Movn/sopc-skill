---
name: py-hosttool
description: Build or upgrade PySide6 desktop host tools for FPGA, SoPC, embedded boards and serial/CAN/protocol workflows. Use when creating a telemetry, control or debug application that needs the locked multi-tab workbench skeleton, status summary strip, pixel-grid tables, 120-cycle waveform windows, threaded transport, command parameter tables with JSON templates, bounded traffic logs, or PyInstaller delivery. Do not use for pure data analysis, web or CLI tools, or RTL/Verilog design.
---

# Python 上位机开发 Skill

面向 FPGA / SoPC / 嵌入式板卡的 PySide6 桌面上位机。模式 A（多页签测控工作台）是
**可直接克隆的黄金骨架**：布局锁定，新项目只替换 5 个协议/传输槽位。模式 B 用于工程
扫描、镜像打包、离线分析等单窗体工具。只提炼通用架构与交互，业务协议、厂家 DLL、
现场日志和本机构建产物不进入 skill（来源见 `assets/reference_projects/SOURCE_PROVENANCE.md`）。

## 一、选择信息架构

~~~text
是否存在"设备连接 + 周期采集 + 随时下发"的主循环？
├─ 是 → 模式 A：多页签测控工作台（黄金骨架，直接克隆）
└─ 否 → 输入是工程/镜像/离线数据，产出是文件或报告？
          ├─ 是 → 模式 B：单窗体智能工具台
          └─ 否 → 仅串口收发时用单窗串口控制台（模式 B 特例）
~~~

| 判据 | 模式 A | 模式 B |
|---|---|---|
| 主要对象 | 在线设备与通道 | 文件、工程目录、外部工具链 |
| 交互节奏 | 长连接、周期采集、随时下发 | 一次性任务、批处理、可取消 |
| 信息密度 | 摘要条 + 表格 + 收发记录 + 状态栏 | 默认只暴露核心操作 |
| 典型窗口 | 1500×920，左工作区 68% / 右记录 32% | 1000×820，四段式纵向 |

## 二、模式 A 黄金骨架（锁定）

~~~text
┌──────────────────────── 自定义标题栏 ────────────────────────┐
│ ┌──────────── 左主工作区 66%~68% ────────────┐ ┌ 右 32%~34% ┐ │
│ │ 设备连接（双行紧凑）                        │ │ 收发记录   │ │
│ │ 状态摘要条 SummaryStrip（6~8 项单行卡片）   │ │ 自动滚动   │ │
│ │ ┌ 遥测监视 │ 遥控指令 │ 原始报文 │ 任务日志 ┐│ │ 暂停/清空  │ │
│ │ │ 左操作栏 250 + 右遥测表                  ││ │ 导出/目录  │ │
│ │ │ 指令列表 + 参数表 + 预览 + 结果          ││ │ 过滤设置   │ │
│ │ └──────────────────────────────────────────┘│ │            │ │
│ └─────────────────────────────────────────────┘ └────────────┘ │
│ 状态栏：版本 | 状态 | RX | TX | 帧数 | generation               │
└───────────────────────────────────────────────────────────────┘
~~~

**锁定骨架层**（直接复用，禁止重排布局或删减功能）：

| 模块 | 职责 |
|---|---|
| `main_window.py` | 双行连接框、摘要条、页签、收发记录、状态栏装配 |
| `window_chrome.py` / `theme.py` / `table_view.py` | 无边框外壳、工业令牌、1 物理像素表格 |
| `widgets.py` | `SummaryStrip`、状态灯、摘要卡、折叠区 |
| `telemetry_page.py` | 左操作栏 250 px（快照/判据/分组/波形）+ 右遥测表 |
| `command_page.py` | 指令列表 + 参数表 + 报文预览 + 结果卡 + JSON 模板 |
| `raw_page.py` / `traffic_panel.py` | 原始报文调试；收发记录过滤/导出/目录 |
| `telemetry_groups.py` / `dialogs.py` | 自定义显示分组、异常判据弹窗 |
| `telemetry_history.py` / `telemetry_plot_window.py` | 120 周期历史与波形窗 |
| `settings_store.py` | `QSaveFile` 原子配置 |

**协议替换槽位**（新项目只改这 5 个文件）：

| 槽位 | 必须保留的接口 |
|---|---|
| `protocol.py` | `Frame`、`encode_frame`、`FrameParser.feed`、CRC |
| `telemetry.py` | `TelemetryField`、`Reading`、`decode`、`SUMMARY_METRICS`、`DEFAULT_GROUPS` |
| `commands.py` | `CommandSpec`、`ParamSpec`、`validate`、`build_payload` |
| `transport.py` | open/close/send/shutdown + 带 `generation` 的 signals |
| `simulator.py` | 确定性遥测/应答帧（`--demo` 与 offscreen 测试） |

**标准工作流**：

1. `bootstrap_project.py <目录> --layout workbench --baudrate ...` 克隆骨架；
2. 只按新协议重写 5 个槽位，字段 `key` 保持稳定；
3. 在 `telemetry.py` 绑定 `SUMMARY_METRICS`（6~8 项）与 `DEFAULT_GROUPS`；
4. 跑 pytest（协议向量、槽位单测、offscreen 骨架 GUI 冒烟）；
5. 渲染 offscreen 截图核对布局比例、摘要条、参数表与波形窗。

固定交互细节、区域规则与 10 条 Anti-Patterns 见
`references/layout_patterns.md`；视觉令牌见 `references/ui_design_language.md`。

## 三、设计语言与高价值能力

- **高对比浅色工业风**：画布 `#f4f6f8`、标题栏 `#eef2f6`、卡片 `#ffffff`、
  边框 `#7d8fa3`、强调蓝 `#0b57d0`、正文 `#11161d`；不用低对比灰字与装饰性渐变。
- **无边框窗口 + 置顶组**：矢量标题栏、原生拖动/四角缩放、`WindowGroup` 同步副窗。
- **附着式页签 + PixelGrid**：2 px 主题蓝顶边、选中页签盖缝；1 物理像素网格线。
- **摘要优先 + 渐进式披露**：模式 A 先给摘要条，细节进页签；模式 B 默认折叠高级参数。
- **120 周期原生波形**：自适应量程、悬停读数、异常高亮、双向拖拽排序并持久化。
- **数据驱动遥测**：字段/公式/分组/判据由数据定义，严格区分"未采集/陈旧"与"硬件故障"。

## 四、并发与安全铁律

- GUI 线程零阻塞；传输句柄只由工作线程持有，GUI 只发命令、收 signals。
- 每个接口独立线程、独立状态、独立 `generation`；切页签不中断后台传输。
- 断连顺序：停定时器 → 撤销在途请求 → 提升 `generation` → 清 pending/基线 → 更新指示灯。
- "传输层已发送" ≠ "对端执行成功"；结果卡与状态栏必须以 ACK/回读为准。
- 非幂等命令单次下发，禁止超时自动重发；只有明确幂等的读请求可有限重试。
- 高危操作前置检查，失败要给出原因；记录队列满必须显式报告。
- 配置用 `QSaveFile` 原子写入，失败显示错误；默认值不含本机绝对路径。

## 五、验证与交付

1. 纯函数单测：协议 golden vectors、遥测解码、指令编码、历史缓存、设置迁移；
2. transport/worker 测试：超时、失败收敛、取消、关闭；
3. `QT_QPA_PLATFORM=offscreen` GUI smoke：两种布局构造、切页签、开副窗、关窗；
4. `--demo` 无硬件演示（不打开任何物理设备）；
5. 受控 PyInstaller 构建（先 onedir）；
6. `verification/smoke_release.py`：EXE 复制到独立空目录运行并断言
   `frozen/exit_code/app_version/layout/workers_stopped`；
7. 真实 Windows 手工检查（拖动、四角缩放、DPI 125%/150%、置顶）与授权设备联调。

未执行的层级写"未验证"；详细清单见 `references/verification_and_delivery.md`。

## 六、Hard Rules

- 模式 A 必须从模板克隆；除 5 个槽位与摘要/分组绑定外，不得改动锁定布局。
- 标题栏按钮矢量绘制；无边框窗口保留拖动、双击最大化、四角缩放与置顶状态恢复。
- 表格网格线 1 物理像素；页签一体化附着；摘要条单行 6~8 项。
- 遥测左操作栏、遥控参数表、分组管理、记录过滤/导出/目录功能不得删除。
- 波形历史不少于 120 周期；坐标轴不得出现 `-0` 或重复零刻度。
- GUI 线程不得执行阻塞 I/O、sleep、批量解析或子进程等待。
- 协议流必须处理半帧、粘包、噪声、CRC 错误与剩余缓存。
- 所有异步结果带 `generation`；布尔 `connected` 不能单独接收旧连接数据。
- 写寄存器按访问属性与写掩码建立白名单；RO/保留/脉冲寄存器不得误写。
- 日志保留时间戳、方向、原始数据、语义结果与错误原因，并支持导出。
- 识别失败时返回空候选并提示手动选择，不得用来源工程默认值填空。
- 不把构建产物、缓存、EXE/DLL、日志、用户配置或本机路径带进 skill。
- 不声称未实际执行的 GUI、串口、设备联调或打包已经通过。

## 七、Reference Routing

| 需要决定的事 | 读这里 |
|---|---|
| 颜色、字体、摘要条、页签、表格规范 | `references/ui_design_language.md` |
| 标题栏、置顶组、拖动、最大化、边缘缩放 | `references/window_chrome.md` |
| 模式 A 区域规则、Anti-Patterns、模式 B 布局 | `references/layout_patterns.md` |
| 120 周期波形、字段/分组、stale、导出 | `references/telemetry_and_plotting.md` |
| 串口参数、ASCII/HEX、周期发送、彩色日志 | `references/serial_logging.md` |
| 分层、目录、线程/外部工具链、识别管线 | `references/architecture_workflow.md` |
| 队列、generation、超时分层、幂等、记录回放 | `references/concurrency_and_transport.md` |
| 验证阶梯、打包、隔离 EXE 冒烟 | `references/verification_and_delivery.md` |
| 可复用边界、必须替换项 | `references/reuse_boundaries.md` |
| 模板/脚本/来源资产索引 | `references/asset_catalog.md` |

开工前确认协议、通道、寄存器与交付方式：`review_questions.md`（先自动提取，再只问阻塞项）。

## 八、Asset Routing

- 新工程：`scripts/bootstrap_project.py <目录> --app-name ... --baudrate ... --layout workbench|toolbox`。
- 模式 A 骨架：`assets/template/py_hosttool_template/`；模式 B：`toolbox_window.py`。
- 模板是可运行外壳，不含项目协议；生成后按 source of truth 只重写 5 个槽位。

## 九、完成定义

- [ ] 模式 A 从模板克隆，未重排锁定区域；模式 B 使用四段式布局。
- [ ] 5 个槽位按 source of truth 重写，并有 golden vectors。
- [ ] 摘要条 6~8 项绑定完成，异常/陈旧状态正确。
- [ ] 遥测分组/判据/快照、遥控参数表/模板、收发记录过滤/导出/目录可用。
- [ ] 波形窗 120 周期、拖拽排序、持久化，无 `-0` 刻度。
- [ ] 断连、停止、取消、关闭路径清理定时器、pending 与线程。
- [ ] workbench/toolbox offscreen pytest 通过；`--demo` 不触碰真实设备。
- [ ] onedir 构建 + 独立空目录 EXE 冒烟通过；onefile 另行验证。
- [ ] 报告区分已执行与未执行的验证层级。

# 资产目录

## 1. 模板（新工程起点）

`assets/template/py_hosttool_template/`

### 1.1 锁定骨架（直接复用，禁止改结构）

| 文件 | 作用 |
|---|---|
| `main.py` | 入口；`--smoke-test/--demo/--exit-after/--validation-report` |
| `hosttool/config.py` | 身份、默认波特率、布局、扫描后缀 |
| `hosttool/version.py` | 版本/EXE 名单一来源 |
| `hosttool/theme.py` | 令牌 + QSS（摘要条/页签/表格/卡片/指令列表） |
| `hosttool/window_chrome.py` | 无边框窗口、矢量标题栏、置顶组、边缘缩放 |
| `hosttool/widgets.py` | 按钮/下拉/分组/状态灯/摘要卡/折叠区/**SummaryStrip** |
| `hosttool/table_view.py` | 1 物理像素表格与固定表头 |
| `hosttool/settings_store.py` | QSaveFile 原子配置、类型白名单、相对路径 |
| `hosttool/main_window.py` | 模式 A 装配：连接框 + 摘要条 + 页签 + 收发记录 + 状态栏 |
| `hosttool/telemetry_page.py` | 遥测页：左操作栏 + 右表 + 分组/判据/快照/波形入口 |
| `hosttool/command_page.py` | 遥控页：指令列表 + 参数表 + 预览 + 结果 + JSON 模板 |
| `hosttool/raw_page.py` | 原始报文：HEX 输入、发送、拆包预览 |
| `hosttool/traffic_panel.py` | 收发记录：有界模型、共享过滤、导出、目录 |
| `hosttool/telemetry_groups.py` | 自定义显示分组模型与 JSON 持久化 |
| `hosttool/dialogs.py` | 分组管理弹窗、异常判据弹窗 |
| `hosttool/telemetry_history.py` | 120 周期有界历史 |
| `hosttool/telemetry_plot_window.py` | 原生 QPainter 波形窗（防 `-0`/重复刻度） |
| `hosttool/worker.py` | `JobWorker`、`stream_process` |
| `hosttool/discovery.py` | 有界遍历、打分、摘要（模式 B） |
| `hosttool/serial_worker.py` / `serial_console.py` | 串口线程与控制台 |
| `hosttool/recording.py` | JSONL/CSV 记录与回放 |
| `hosttool/toolbox_window.py` | 模式 B：单窗体智能工具台 |
| `tests/` | 协议/遥测/指令/记录/波形/骨架 GUI 冒烟 |
| `tools/build_release.py` | 受控构建入口 |
| `verification/smoke_release.py` | 独立空目录 EXE 冒烟 |
| `HostTool.spec` / `HostToolOnefile.spec` | onedir / onefile 打包 |
| `build.bat` / `build_onefile.cmd` | 测试 → 构建 → 冒烟 |

### 1.2 协议替换槽位（新项目只改这 5 个文件）

| 槽位 | 内容 | 替换要求 |
|---|---|---|
| `hosttool/protocol.py` | 帧编解码、流式拆包、CRC | 保持 `Frame`/`encode_frame`/`FrameParser.feed` |
| `hosttool/telemetry.py` | 字段表、公式、判据、摘要映射、默认分组 | 保持 `decode()`/`SUMMARY_METRICS`/`DEFAULT_GROUPS` |
| `hosttool/commands.py` | 指令表、参数范围、载荷编码 | 保持 `CommandSpec`/`validate`/`build_payload` |
| `hosttool/transport.py` | 串口/CAN/网口线程适配器 | 保持 open/close/send/shutdown + generation signals |
| `hosttool/simulator.py` | 无硬件仿真数据源 | 保持确定性、不访问硬件 |

模板当前槽位是一套通用演示协议（`AA 55 | kind | seq | len | payload | CRC16`），
不含任何板卡型号、厂家 DLL 或真实业务字段。

## 2. 能力覆盖矩阵

| 能力 | 模板是否覆盖 | 复用方式与边界 |
|---|---|---|
| 双行连接框、摘要条、附着式页签 | 有 | 直接用；指标映射按项目改 |
| 遥测左操作栏 + 右表 | 有 | 直接用；字段表换槽位 |
| 自定义显示分组 + 判据弹窗 | 有 | 直接用；分组默认值按项目改 |
| 遥控参数表 + JSON 模板 + 结果卡 | 有 | 直接用；指令表换槽位 |
| 收发记录过滤/导出/目录 | 有 | 直接用；过滤规则保持共享 |
| 120 周期波形（拖拽/持久化/防 -0） | 有 | 直接用 |
| 后台任务与外部 CLI | 有（`JobWorker/stream_process`） | 继承并替换命令与产物校验 |
| 工程自识别（模式 B） | 有（纯函数） | 替换后缀/权重/摘要 |
| 真实设备联调 | 无 | 需硬件与授权 |

## 3. 脚本

| 脚本 | 作用 |
|---|---|
| `scripts/bootstrap_project.py` | 克隆模板并注入名称/版本/波特率/布局 |
| `scripts/validate_skill.py` | 结构 + 基线资产 + 边界 + 生成工程四层校验 |
| `scripts/validate_version.py` | VERSION/CHANGELOG/README/manifest 一致性 |
| `scripts/tests/` | bootstrap 与版本元数据回归测试 |

~~~bash
python scripts/bootstrap_project.py <目标目录> \
  --app-name MyHostTool --version 0.1.0 --baudrate 921600 --layout workbench
~~~

- `workbench`：模式 A 黄金骨架；
- `toolbox`：模式 B 单窗体工具台；
- `--baudrate` 必须显式提供并来自目标设备文档。

## 4. 来源记录

`assets/reference_projects/`：

- `SOURCE_PROVENANCE.md`：来源、提炼映射、排除边界；
- `README.md`：设计到模板文件的索引。

不保存来源工程完整源码，避免业务协议、路径和版本被整体复制。

## 5. 选择顺序

1. 读 `SKILL.md` 选模式；
2. 模式 A 直接克隆模板，只改 5 个槽位；
3. 模式 B 换识别规则与任务流水线；
4. 补 golden vectors、断连/取消用例与骨架断言；
5. offscreen 截图 → onedir → 隔离 EXE 冒烟 → 手工 UI → 设备联调。

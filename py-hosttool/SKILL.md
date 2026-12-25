---
name: py-hosttool
description: PySide6 desktop host tools for FPGA, SoC, and embedded boards. Use when building, upgrading, or testing serial/CAN/protocol workbenches and diagnostic GUIs with a locked multi-tab workbench skeleton, SummaryStrip, pixel-grid tables, 120-cycle waveform window, bounded traffic log, command parameter tables, threaded transport, or PyInstaller delivery; also single-window toolbox utilities. Do not use for pure data analysis, web/CLI tools, or RTL/Verilog design.
---

# Python 上位机开发 Skill

面向 FPGA / SoPC / 嵌入式板卡的 PySide6 桌面上位机。模式 A（多页签测控工作台）是**可直接克隆的黄金骨架**：布局锁定，新项目只替换 5 个协议/传输槽位；模式 B 用于工程扫描、镜像打包、离线分析等单窗体工具。业务协议、厂家 DLL、现场日志和本机构建产物不进入 skill（来源与排除边界见 `assets/reference_projects/SOURCE_PROVENANCE.md`）。

## Workflow

1. **Extract project facts first.** Use `review_questions.md`: auto-extract protocol, channels, registers, baudrate, and delivery targets from user material, then ask only blocking questions. Never invent protocol facts or fill gaps with source-project defaults.
2. **Choose the information architecture.**
   - Has a "device connection + periodic acquisition + on-demand command" main loop → **模式 A：多页签测控工作台（黄金骨架，直接克隆）**.
   - Input is a project/image/offline data and output is a file or report → **模式 B：单窗体智能工具台**.
   - Serial send/receive only → single-window serial console (模式 B 特例).
3. **Bootstrap instead of re-laying out.** Mode A: `python scripts/bootstrap_project.py <dir> --app-name ... --baudrate ... --layout workbench`. Mode B: `--layout toolbox`. The generated project is a runnable shell with deterministic demo data.
4. **Rewrite only the protocol slots.** Replace the 5 slot files from the user's source of truth, keep their public interfaces, bind `SUMMARY_METRICS` (6–8 items) and `DEFAULT_GROUPS`, and add golden-vector tests.
5. **Apply the locked design and concurrency contracts below**, reading the routed references for the branch you are touching.
6. **Verify by layer.** Run unit tests, transport/worker lifecycle tests, and `QT_QPA_PLATFORM=offscreen` GUI smoke; check `--demo` opens no hardware; render offscreen snapshots to verify proportions and controls.
7. **Package and report honestly.** Build onedir first, copy the EXE to an isolated empty directory, run `verification/smoke_release.py`, then manually check real Windows behavior and authorized devices. Mark every unrun layer as “未验证”.

## Mode A golden skeleton (locked)

```text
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
```

**Locked skeleton**（直接复用，不重排布局或删减功能；完整区域规则见 `references/layout_patterns.md`）：

| 模块 | 职责 |
|---|---|
| `main_window.py` | 双行连接框、摘要条、页签、收发记录、状态栏装配 |
| `window_chrome.py` / `theme.py` / `table_view.py` | 无边框外壳、工业令牌、1 物理像素 `PixelGrid` 表格 |
| `widgets.py` | `SummaryStrip`、状态灯、摘要卡、折叠区 |
| `telemetry_page.py` | 左操作栏 250 px（快照/判据/分组/波形）+ 右遥测表 |
| `command_page.py` | 指令列表 + 参数表 + 报文预览 + 结果卡 + JSON 模板 |
| `raw_page.py` / `traffic_panel.py` | 原始报文调试；收发记录过滤/导出/目录 |
| `telemetry_groups.py` / `dialogs.py` | 自定义显示分组、异常判据弹窗 |
| `telemetry_history.py` / `telemetry_plot_window.py` | 120 周期历史与波形窗 |
| `settings_store.py` | `QSaveFile` 原子配置 |

**5 个协议替换槽位**（新项目只改这 5 个文件，公开接口保持不变）：

| 槽位 | 必须保留的接口 |
|---|---|
| `protocol.py` | `Frame`、`encode_frame`、`FrameParser.feed`、CRC |
| `telemetry.py` | `TelemetryField`、`Reading`、`decode`、`SUMMARY_METRICS`、`DEFAULT_GROUPS` |
| `commands.py` | `CommandSpec`、`ParamSpec`、`validate`、`build_payload` |
| `transport.py` | open/close/send/shutdown + 带 `generation` 的 signals |
| `simulator.py` | 确定性遥测/应答帧（`--demo` 与 offscreen 测试） |

## Reference routing

Read only the branches that match the task:

| When the task needs... | Read |
|---|---|
| Mode choice, Mode A region rules, 10 anti-patterns, Mode B four-section layout, self-check | `references/layout_patterns.md` |
| Colors, fonts, SummaryStrip, tabs, 1 px tables, visual tokens | `references/ui_design_language.md` |
| Frameless title bar, always-on-top `WindowGroup`, drag, maximize, edge resize | `references/window_chrome.md` |
| 120-cycle waveform, telemetry fields/groups, stale semantics, export | `references/telemetry_and_plotting.md` |
| Serial parameters, ASCII/HEX, periodic send, colored logs | `references/serial_logging.md` |
| Layering, directory layout, threads/external toolchain, discovery pipeline | `references/architecture_workflow.md` |
| Queue bounds, generation contract, layered timeouts, idempotency, record/replay | `references/concurrency_and_transport.md` |
| Verification ladder, packaging, isolated EXE smoke | `references/verification_and_delivery.md` |
| Reuse boundaries, what must be replaced, desensitization | `references/reuse_boundaries.md` |
| Template/script/reference asset index | `references/asset_catalog.md` |
| CAN or multi-channel protocol host-tool patterns: protocol source verification, transport request lifecycle, record/replay, layered completion status, UI recovery | `references/can_hosttool_patterns.md` |

## Hard contracts

- **Skeleton**: Mode A clones the template and changes only the 5 slots plus summary/group bindings. Locked layout: left workspace 66%~68%, full-height traffic log 32%~34%, double-row compact connection box, single-row 6~8 item `SummaryStrip`, attached tabs, 1 physical-pixel tables, left telemetry sidebar 250 px, command parameter table with templates, bounded traffic log with filter/export/open directory. Vector title bar with drag, double-click maximize, corner resize, and restored pin state.
- **Threading**: GUI thread performs zero blocking I/O, sleep, bulk parsing, or subprocess waiting. Transport handles live only in worker threads; GUI submits commands and consumes signals. Each interface owns independent thread, state, and `generation`. All async results carry `generation`; a boolean `connected` must never admit stale-connection data. The GUI owns the current `generation` and passes it explicitly to new transports via `request_open(settings, generation=...)`.
- **Disconnect/shutdown order**: stop timers → invalidate in-flight requests and pending → raise `generation` → clear pending/baselines/parser → update indicator. Closing cancels work, stops threads within bounded time, closes the recorder, persists settings, and blocks close on timeout.
- **Protocol and commands**: frame parser handles partial frames, sticky packets, noise, CRC errors, and residual buffer. "Transport accepted send" ≠ "peer executed successfully"; result cards and status rely on ACK/readback. Non-idempotent commands send once with no automatic timeout retry; only explicitly idempotent reads get bounded retries. Register writes follow access attributes and write masks (RO/reserved/pulse registers are never written).
- **Honest UI state**: distinguish unsampled, stale, and hardware fault. Summary strip shows stale/offline when appropriate. High-risk actions check preconditions and explain failures; a full record queue is reported explicitly. Recognition failure returns empty candidates and prompts manual selection.
- **Data and delivery**: protocol flow logs keep timestamp, direction, raw bytes, semantic result, and error reason, and support export. Config writes use `QSaveFile` atomically and never default to machine-specific absolute paths. Build artifacts, caches, EXE/DLL, logs, user config, and local paths stay out of the skill. Never claim GUI, serial, device, or packaging verification that was not actually run.

## Verification and delivery

Use the ladder in `references/verification_and_delivery.md`:

1. Pure-function unit tests: protocol golden vectors, telemetry decode, command encoding, history, settings migration.
2. Transport/worker tests: timeout, failure convergence, cancel, shutdown, reconnect generation.
3. `QT_QPA_PLATFORM=offscreen` GUI smoke: both layouts construct, tabs switch, secondary window opens, reconnect works, windows close cleanly.
4. `--demo` without hardware.
5. Controlled PyInstaller build (onedir first).
6. `verification/smoke_release.py`: copy EXE to an isolated empty directory and assert `frozen/exit_code/app_version/layout/workers_stopped`.
7. Real Windows manual checks (drag, corner resize, 125%/150% DPI, always-on-top) and authorized device integration.

## Completion checklist

- [ ] Mode A cloned from template without re-laying out locked regions; Mode B uses the four-section layout.
- [ ] 5 slots rewritten from source of truth with golden vectors.
- [ ] Summary strip binds 6–8 items with correct warning/stale semantics.
- [ ] Telemetry snapshots/criteria/groups/waveform, command table/templates, traffic filter/export/directory work.
- [ ] Waveform keeps at least 120 cycles, drag reorder, persistence, and no `-0`/duplicate zero ticks.
- [ ] Disconnect, cancel, reconnect, and close clean timers, pending state, and threads.
- [ ] Workbench/toolbox offscreen pytest passes; `--demo` touches no real device.
- [ ] Onedir build and isolated EXE smoke pass; onefile is verified separately.
- [ ] Report separates executed from unexecuted verification layers.

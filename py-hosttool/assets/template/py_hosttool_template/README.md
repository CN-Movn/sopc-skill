# {{APP_NAME}} {{APP_VERSION}}

基于 py-hosttool 0.2.0 黄金骨架的 PySide6 上位机工程（布局：{{LAYOUT}}）。

## 模式 A 锁定骨架

- 左主工作区 66%~68% + 右侧全高收发记录 32%~34% + 底部状态栏；
- 左上双行紧凑设备连接框 + 状态摘要条 `SummaryStrip`（6~8 项）；
- 附着式页签：遥测监视 / 遥控指令 / 原始报文调试 / 任务日志；
- 遥测页：左操作栏 250 px + 右遥测表；遥控页：指令列表 + 参数表 + 预览 + 结果；
- 收发记录：自动滚动 / 暂停 / 清空 / 导出 / 打开目录 / 过滤；
- 120 周期波形窗：拖拽排序、持久化、防 `-0` 与重复刻度。

**不要重排以上结构。** 新项目只替换下面 5 个槽位。

## 协议替换槽位

| 文件 | 内容 |
|---|---|
| `hosttool/protocol.py` | 帧编解码、流式拆包、CRC |
| `hosttool/telemetry.py` | 字段表、公式、判据、`SUMMARY_METRICS`、`DEFAULT_GROUPS` |
| `hosttool/commands.py` | 指令表、参数范围、载荷编码 |
| `hosttool/transport.py` | 串口/CAN/网口线程适配器（当前为演示实现） |
| `hosttool/simulator.py` | 无硬件仿真数据源 |

## 结构

~~~text
main.py                     # --smoke-test / --demo / --exit-after / --validation-report
hosttool/
  version.py, config.py     # 身份与默认值
  theme.py                  # 令牌 + QSS（摘要条/页签/表格/指令列表）
  window_chrome.py          # 无边框窗口、矢量标题栏、置顶组
  widgets.py                # 通用控件 + SummaryStrip
  table_view.py             # 1 物理像素表格与固定表头
  settings_store.py         # QSaveFile 原子配置
  telemetry_history.py      # 120 周期历史
  telemetry_plot_window.py  # 波形副窗
  telemetry_groups.py       # 自定义显示分组
  dialogs.py                # 分组管理 / 异常判据弹窗
  telemetry_page.py         # 遥测页（左操作栏 + 右表）
  command_page.py           # 遥控页（参数表 + 预览 + 模板）
  raw_page.py               # 原始报文调试
  traffic_panel.py          # 收发记录（过滤/导出/目录）
  main_window.py            # 模式 A 装配
  toolbox_window.py         # 模式 B 工具台
  worker.py, discovery.py   # 后台任务 / 工程识别（模式 B）
  serial_worker.py, serial_console.py, recording.py
  protocol.py, telemetry.py, commands.py, transport.py, simulator.py  # 槽位
tests/                      # 协议/遥测/指令/记录/波形/骨架 GUI 回归测试
tools/build_release.py
verification/smoke_release.py
HostTool.spec / HostToolOnefile.spec / build.bat / build_onefile.cmd
~~~

## 启动

~~~powershell
python -m pip install -r requirements.txt
python main.py
python main.py --demo        # 无硬件演示（不打开任何设备）
~~~

## 测试

~~~powershell
python -m pytest -q
~~~

GUI 测试强制 `QT_QPA_PLATFORM=offscreen`，不依赖真实端口。

## 打包与冒烟

~~~powershell
build.bat          # pytest → onedir → 独立空目录 EXE 冒烟
build_onefile.cmd  # pytest → onefile → 独立空目录 EXE 冒烟
~~~

`verification/smoke_release.py` 会把 EXE 复制到系统临时目录的空文件夹运行，
并断言 `--validation-report` 中的 `frozen/exit_code/app_version/layout/workers_stopped`，
最后检查 onefile 解包目录是否清理。

自动冒烟不能替代目标机人工检查：标题栏拖动、四角缩放、DPI 125%/150%、置顶切换
仍需在真实 Windows 上手工验证。

## 模板边界

- 槽位当前是通用演示协议，不含板卡型号、厂家 DLL 或真实业务字段；
- `--baudrate` 只是串口控制台初始值，必须来自目标设备文档；
- 生成后按项目 source of truth 重写 5 个槽位，并补 golden vectors 与断连/取消用例。

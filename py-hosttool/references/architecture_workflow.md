# 架构、线程与识别管线

## 1. 目录与职责

~~~text
project/
├─ main.py                      # 入口：--smoke-test / --demo / --exit-after / --validation-report
├─ hosttool/
│  │  ── 锁定骨架（禁止改布局） ──────────────────────────────
│  ├─ version.py, config.py     # 身份、默认值（禁止业务字段与绝对路径）
│  ├─ theme.py                  # 令牌 + QSS（摘要条/页签/表格/指令列表）
│  ├─ window_chrome.py          # FramelessWindow / WindowGroup
│  ├─ widgets.py                # 通用控件 + SummaryStrip
│  ├─ table_view.py             # PixelGrid / TablePane
│  ├─ settings_store.py         # QSaveFile 原子配置
│  ├─ telemetry_history.py      # 120 周期历史
│  ├─ telemetry_plot_window.py  # 波形副窗（防 -0 / 重复刻度）
│  ├─ telemetry_groups.py       # 自定义显示分组模型
│  ├─ dialogs.py                # 分组管理 / 异常判据弹窗
│  ├─ telemetry_page.py         # 遥测页：左操作栏 + 右表
│  ├─ command_page.py           # 遥控页：参数表 + 预览 + 模板
│  ├─ raw_page.py               # 原始报文调试
│  ├─ traffic_panel.py          # 收发记录（过滤/导出/目录）
│  ├─ worker.py                 # JobWorker / stream_process（模式 B）
│  ├─ discovery.py              # 有界遍历 + 打分 + 摘要（模式 B）
│  ├─ serial_worker.py          # 串口线程
│  ├─ serial_console.py         # 串口控制台 UI
│  ├─ recording.py              # 有界 JSONL/CSV 记录与回放
│  │  ── 协议替换槽位（新项目只改这 5 个） ─────────────────
│  ├─ protocol.py               # 帧编解码 / 流解析 / CRC
│  ├─ telemetry.py              # 字段表 / 公式 / 判据 / 摘要映射 / 默认分组
│  ├─ commands.py               # 指令表 / 参数范围 / 载荷编码
│  ├─ transport.py              # 串口/CAN/网口线程适配器
│  ├─ simulator.py              # 无硬件仿真数据源
│  │  ── 项目业务层（按需新增） ───────────────────────────
│  ├─ client.py                 # 请求/响应、超时、幂等
│  ├─ services.py               # 业务操作
│  ├─ workflows.py              # 多步骤流程
│  ├─ models.py                 # 显示/性能模型
│  ├─ diagnostics.py            # 状态规则
│  └─ main_window.py | toolbox_window.py   # 只做装配
├─ tests/
├─ tools/build_release.py
├─ verification/smoke_release.py
└─ *.spec / build*.cmd
~~~

小工具可以合并文件，但**协议纯逻辑、传输线程、GUI 至少三分**。

## 2. 依赖方向

~~~text
GUI (窗口/控件)
  → services / workflows
    → client
      → protocol (纯函数)
        → transport (线程/句柄)
~~~

- protocol/recording/settings/worker/discovery **不得** import 窗口类；
- service 不得绕过 client 直接写 transport；
- model 不得读取控件状态；
- GUI 只做装配、格式校验、展示与用户意图翻译。

## 2.1 模式 A 黄金骨架的数据流

~~~text
transport 线程                GUI 线程
  收到 bytes ──signal(generation)──► FrameParser.feed
                                      ├─ TELEMETRY → telemetry.decode → 遥测表 / 摘要条 / 120 周期历史
                                      ├─ ACK       → command_page 结果卡
                                      └─ 其他      → 收发记录（warning）
  发送 frame ◄── command_page / raw_page ── transport.send
~~~

槽位边界：

- protocol 只做字节 ↔ Frame，不碰 UI 与线程；
- telemetry 只做 words → Reading + 摘要映射，不读控件；
- commands 只做参数校验与 payload 编码，不发送；
- transport 只做通道与线程生命周期，不解析业务字段；
- main_window 只做装配、generation 校验与状态机。

锁定骨架中的页面（telemetry_page / command_page / raw_page / traffic_panel）只依赖
上述槽位的公开接口；新项目替换槽位后不得再改页面结构。

## 3. 各层契约

### GUI

- 创建控件、布局、连接 signals；
- 读取输入并做格式级校验；
- 展示状态/日志/错误；
- 不拼复杂协议、不读写串口、不执行长流程、不 sleep。

### protocol

- 帧编码/解码、CRC、字节序、流式提取；
- 纯函数优先，便于 golden vectors 与 pytest；
- 记录长度字段语义、最大帧长、完整 CRC 参数；
- 来源工程的向量不能当作新项目证据。

### client

- sequence 分配、pending 表、超时、有限重试、响应匹配、主动事件分流；
- 请求身份 = `(connection_generation, sequence)`；
- 超时/取消/断连/响应只允许完成同一请求一次；迟到响应丢弃或记为诊断；
- 自动重试仅限明确幂等的读请求或带幂等键的请求；
- 断连时清空 pending 并提升 generation。

### services / workflows

- service 把"设置链路/读寄存器/清错误"翻译成 client 请求，发 issued/completed 信号；
- workflow 用显式 step 列表（请求、延时、等待空闲、回读确认），每步写日志；
- 每步有 label/目标/超时/重试策略/验收条件；失败立即停止；取消后旧回调按 generation 丢弃。

### models / diagnostics

- 原始寄存器 → normal/notice/error/stale；
- 差分计数考虑回绕、reset，配置/清统计后重建基线；
- 与视图分离，可无 GUI 单测。

## 4. Transport 生命周期契约

byte-channel 至少定义 `open(settings)`、`read`、`write(bytes)`、`close`、`shutdown` 语义：

- 句柄只在 worker 线程创建、读写、关闭；GUI 只提交命令并接收 signals；
- `start/open/close/shutdown` 幂等，命令顺序可解释；
- 阻塞读取有有限超时或可唤醒机制；shutdown 有界确认，超时必须报告；
- opened/received/sent/error/closed 携带 `generation`，或在 adapter 边界补齐；
- 命令队列有背压策略，控制命令不被周期发送饿死；
- 写入/读取/关闭异常收敛到**单一断连路径**；
- 可被 fake/loopback 替换，以测试半帧、断连、超时、迟到响应与关闭。

## 5. 后台任务（JobWorker）

~~~python
class MyJob(JobWorker):
    def execute(self, progress, log, is_cancelled):
        progress(10, "校验输入")
        ...
        if is_cancelled():
            raise JobCancelled("用户取消")
        return {"outputs": 3}
~~~

- `execute()` 在工作线程运行，不触碰 QWidget；
- 结果只经 `finished_ok / failed / cancelled` 三者之一返回，互斥；
- 取消用 `threading.Event`，不调用 `terminate()`；
- 关闭窗口：`request_cancel()` → `wait(timeout)` → 超时则阻止关闭并提示；
- 进度文本带阶段名，日志行带 `[STEP]`/`[OK]`/`[ERROR]` 前缀。

## 6. 外部工具链调度（stream_process）

- 用 `subprocess.Popen` 启动，`cwd` 固定到工作目录，`TEMP/TMP` 指向工作目录，
  避免系统临时目录权限/空间问题；
- stdout/stderr 合流写入工作目录下的临时日志文件，再增量读取按行回调：
  **不要用管道承接大量输出**（缓冲区满会阻塞子进程）；
- Windows 用 `CREATE_NO_WINDOW` 避免弹黑框；`.bat/.cmd` 通过 `cmd.exe /c`；
- 取消时先 `taskkill /T /F` 结束进程树，再 `terminate/kill` 兜底；
- 退出码非零 → `RuntimeError`，日志保留供复盘；
- 临时文件在 `finally` 中删除，工作目录中的中间产物由项目显式清理；
- 低完整性/受限权限环境下，不要假设可写系统目录或可枚举字体；失败要有可读提示。

## 7. 识别管线（discovery）

~~~text
输入路径
  → 类型判定（文件 / 目录）
  → 有界遍历（max_depth、skip_names、skip_contains）
  → 后缀过滤
  → 权重打分（工程约定，如 impl/boot/incr_cfg）
  → 同分按 mtime
  → 候选列表 + 摘要文本
~~~

- 扫描深度 3–4，跳过 `build/release/dist/.git/__pycache__/_bsp` 等；
- 打分规则用 (子串, 权重) 表达，权重代表工程约定，不编码本机路径；
- 返回相对路径标签；空候选返回 `[]`，UI 明确提示手动选择；
- 纯函数实现，测试覆盖深度/跳过/排序/空结果；
- 识别结果只是"候选 + 证据"，最终选择必须由用户或明确规则确认。

## 8. 实施顺序

1. 外壳与布局 smoke（两种布局都构造）；
2. transport worker 与连接状态；
3. protocol 纯函数 + golden vectors；
4. client 请求/响应 + generation；
5. 单项 service；
6. 表格/波形/诊断模型；
7. 自动 workflow；
8. 记录/导出/配置；
9. 打包 + 隔离 EXE 冒烟；
10. 上板联调。

## 9. 错误恢复测试面

打开不存在端口、设备拔出、异常关闭、请求超时、旧连接回调晚到、刷新中断后重连、
流程取消、清统计后首个样本、子窗口关闭、主窗口退出、后台任务取消、外部工具被杀。

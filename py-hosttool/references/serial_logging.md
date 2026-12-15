# 串口、日志与周期发送

## 1. 串口线程所有权

`SerialWorker(QThread)` 独占 pySerial 对象。GUI 只调用：

- `open_port(settings)`、`close_port()`、`send(data)`、`shutdown()`。

这些方法只向线程安全队列写命令。模板把低频、幂等的 open/close 控制队列与有界发送队列
分开，避免高频发送饿死关闭；GUI 应抑制重复连接操作，不能把控制队列当作业务任务队列。
worker 在线程 `run()` 中处理命令和读取数据，通过 signals 返回
`opened/closed/received/sent/error`。发送队列满使用 `command_rejected`/`False` 表达背压，
不能冒充 I/O `error`，否则 GUI 会错误显示断连。

这只是实现形状，不是完整生命周期契约。实际项目还必须明确：worker 的启动方、
`open/close/shutdown` 幂等性、有限 read timeout 或可唤醒关闭机制、停止确认与 `wait()`
超时处理、断连时待发送队列/周期任务的处理、队列背压，以及"异常 → closed"的唯一收敛路径。

裸串口控制台只展示同一 worker 按顺序发出的原始通道事件，可以不把 generation 暴露到 UI；
一旦接入 request/pending、自动重连或其他可能晚到的业务回调，必须由 transport adapter
或 client 在连接边界补齐并校验 `generation`。`SerialWorker` 应可被 fake/loopback 替换，
不能把测试绑定到真实 COM 口。

## 2. 多接口隔离

- 每个物理接口（CAN、RS422、双串口）一个 worker、一套状态、一个 `generation`；
- 一个接口断连不得改变另一个接口的在线灯、计数或错误状态；
- 切页签只改可见性，不停止其他接口的后台传输；
- 共享的只有日志/记录器和窗口组，不共享句柄。

## 3. 端口列表

- 使用 `serial.tools.list_ports.comports()`；
- `PortComboBox.showPopup()` 前刷新，解决"插入设备后下拉框仍旧"；
- 排序按数字：`COM4 < COM12 < USB0`，不能纯字符串排序；
- 刷新尽量保留当前选择；默认端口只能来自项目配置，不能硬编码为通用事实。

## 4. 参数处理

- 常用波特率列表可复用；固定 AXI UARTLite 波特率的项目应隐藏或锁定波特率控件；
- parity UI 文本映射到 pySerial 的 `N/O/E`；
- 打开失败必须保留原异常文本，并恢复未连接状态；
- 连接灯是辅助信息，打开/关闭按钮与状态栏也要同步。

## 5. ASCII / HEX 与日志视觉语义

发送：

- HEX 模式移除常规空白后校验偶数字符与十六进制合法性；
- ASCII 模式按明确编码（默认 UTF-8）编码；需要 CR/LF 时发送真实字节，
  不发送字面量 `\r\n`；
- 空输入不发送。

接收与显示：

- `QTextEdit` 使用 `Consolas` 并关闭 Qt 自动换行；
- **HEX 日志按日志 `viewport()` 实际宽度、字体 `fontMetrics()` 和 document margin
  动态计算每行 Byte 数，不得硬编码 16 Byte**；
- 窗口 `resizeEvent` 后重新渲染已有 HEX 日志，宽/窄窗口都保持整齐；
- ASCII 模式容错解码，真实换行保留；
- 原始 bytes 保留在内存日志条目中，便于重排与稳定导出。

串口资产自身的稳定方向色（不要用主题 accent/success 直接替代）：

| 内容 | 颜色 |
|---|---|
| `[时间] RX/TX/INFO/...` 头部 | 灰 `#72777f` |
| RX 数据 | 绿 `#237a32` |
| TX 数据 | 蓝 `#1565c0` |
| ERROR 数据 | 深红 `#b71c1c` |
| INFO 数据 | 灰 `#5f6368` |

## 6. 日志滚动保持

追加新日志前先记录：

~~~python
bar = log_view.verticalScrollBar()
at_bottom = bar.value() >= bar.maximum() - 2
~~~

- 用户原本在底部：新日志到来后继续跟随；
- 用户已滚到历史位置：追加后保持其阅读位置，**不得**无条件 `ensureCursorVisible()`
  把用户拉回底部；
- resize 重排全部日志时同样保存旧 scrollbar value 与 `was_at_bottom`，渲染后恢复。

## 7. 周期发送状态机

"周期发送"复选框表示**发送模式**，不是立即启动 timer：

1. 勾选"周期发送"；
2. 点击"发送"；
3. 校验连接、格式与非空；
4. 立即发送第一帧；
5. 启动 `QTimer`，之后按周期提交；
6. "发送"变为"停止发送"；
7. 再次点击同一按钮停止 timer 并恢复"发送"。

异常与关闭：

- 串口异常立即停止周期发送并恢复未连接显示；
- 窗口关闭先停 timer 再 `shutdown()` worker；
- 周期回调中的格式错误、空发送区或断连必须停止当前周期会话。

## 8. 日志模型

推荐条目：

~~~python
(timestamp, direction_or_level, plaintext, hex_bytes_or_none)
~~~

显示层按 `hex_bytes_or_none` 选择动态 HEX 或文本；导出层保留时间戳、方向/级别、
原始 HEX、语义文本，以及应用版本、端口和串口参数。
日志控件设置 `maximumBlockCount` 或环形缓冲，避免长时间运行无限增长。

## 9. 状态颜色优先级

~~~text
[ERROR] > [WARN] > [OK] > [INFO] > 普通文本
~~~

一行包含多个标签时按最严重状态着色；方向色与严重度色冲突时严重度优先。

## 10. 协议流缓存

worker 只负责 bytes 通道，帧提取在协议层 `FrameParser`（内部缓冲或显式 remainder 均可；
模板采用内置缓冲的 `frames = parser.feed(new_bytes)`）：

~~~python
frames = parser.feed(new_bytes)
~~~

- 连接/重连/断连时必须显式 `parser.reset()` 清空残留半帧与错误计数；
- 声明帧长度字段含义、最大帧长、噪声/缓存上限与错误后重新同步策略；
- 以 golden vectors 锁定编码结果；CRC/checksum 记录覆盖范围、poly、init、
  refin/refout、xorout 和结果字节序；
- 覆盖噪声前缀、半帧、多帧粘连、直接帧与封装帧、错误后重同步、缓存上限；
- 解析结果交给 client 前区分响应、主动上报、重复/迟到帧与未识别帧；
  `generation`/sequence 不匹配只能记录诊断，不能完成当前请求。

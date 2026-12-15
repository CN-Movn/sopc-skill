# 遥测历史与 120 周期波形

## 1. 目标

用**零重型依赖**（只用 Qt `QPainter`）实现可靠、可读、可复盘的实时波形副窗，
覆盖"多通道 × 多字段 × 最近 120 周期"的观察需求，并且不干扰采集线程。

## 2. 数据模型

模板 `hosttool/telemetry_history.py` 提供三个不可变类型：

~~~python
@dataclass(frozen=True)
class SeriesMeta:      # 字段的静态描述（由项目按协议事实构造）
    key: str           # 稳定键，写进配置，不能随显示名变化
    group: str         # 分组/采样类别（如快采/慢采），用于徽标与筛选
    code: str          # 参数代号（协议/寄存器地址或编号）
    name: str
    unit: str = ""
    is_enum: bool = False
    color: str = "#0b57d0"

@dataclass(frozen=True)
class SeriesPoint:     # 一个周期的一个采样
    cycle: int
    timestamp: float
    value: float
    display: str       # 带单位/枚举文本的显示值
    severity: str = "ok"   # ok / warning / error / stale

class SeriesHistory:   # 按 (channel, key) 保存 deque(maxlen=120)
    def record(self, channel, group, readings, timestamp) -> int
    def series(self, channel, key) -> list[SeriesPoint]
    def cycle_count(self, channel, group) -> int
    def clear(self, channel=None) -> None
~~~

契约：

- `max_cycles` 必须 > 0，默认 `DEFAULT_HISTORY_CYCLES = 120`，**项目不得低于 120**；
- 周期号按 `(channel, group)` 独立累计，快采/慢采互不拉高；
- 未知字段、`None`、布尔值、NaN/Inf **跳过而不是记 0**——"未采集"不是 0；
- 内存上限 = 字段数 × 通道数 × 120，可预测；
- `clear(channel)` 只清该通道，切通道/重连时按通道清理。

## 3. 字段体系（数据驱动）

字段定义来自数据（JSON 或 dataclass），不要写死在窗口里：

~~~json
{
  "fields": [
    {"key": "bus_voltage", "group": "快采", "code": "W1", "name": "母线电压",
     "start": 0, "end": 1, "formula": "x*0.01", "unit": "V",
     "warning": {"min": 26.0, "max": 29.0}}
  ]
}
~~~

要求：

- 记录长度字段语义、字节序、位域范围（`start/end` 或 `bit_offset/bit_width`）；
- 公式显式保存，并支持"多模式公式"（如飞行/地面模式）切换后重新解码；
- 枚举字段附 `enums: {"0": "离线", "1": "在线"}`，并在 UI 中按枚举显示；
- 异常判据分三类：越界、枚举异常、陈旧；判据属于字段元数据，不属于绘制代码；
- 字段 `key` 一旦写入用户配置就视为稳定 API，改名需要迁移。

## 3.1 自定义显示分组

分组是用户视角的显示集合，不是协议字段：

- `TelemetryGroups` 保存名称、成员与当前选择；同一字段可属于多个分组；
- 默认分组来自 `telemetry.DEFAULT_GROUPS`（如快采/慢采/状态/计数）；
- 分组管理弹窗支持新建/重命名/删除与勾选成员，未知字段自动忽略；
- 分组与选择写入 `user_settings.json`，重启恢复；
- 右表“分组筛选”只改变可见行，不改变采集与历史。

## 3.2 摘要条映射

摘要条不是另一套业务字段，而是字段 + 派生指标的投影：

~~~python
SummaryMetricSpec("link",   "链路",   "@link")
SummaryMetricSpec("temp",   "板卡温度", "board_temp")
SummaryMetricSpec("rate",   "帧率",   "@rate", "fps")
~~~

- `@link`：连接且数据新鲜 → 在线（success）；连接但陈旧 → 陈旧（stale）；断开 → 离线（stale）；
- `@rate`：最近 2 s 帧数推算；
- `@stale`：距最近遥测帧的毫秒数；
- 其余为字段 key，值取解码结果，单位取字段单位，severity 透传。

## 4. 严重度与 stale

| severity | 颜色 | 语义 |
|---|---|---|
| `ok` | 正文/曲线色 | 正常 |
| `warning` | `#e37400` | 越过预警阈值、枚举异常 |
| `error` | `#d93025` | 明确故障/校验失败 |
| `stale` | `#75808c` | 超过 N 个周期未更新，数据不新鲜 |

- "未采集"（从未收到）与"陈旧"（曾收到但过期）必须区分文案；
- stale 不得渲染成 error 红色，也不得画成 0 值折线；
- 表格单元格按严重度着色，波形异常点用 warning/error 圆点高亮。

## 5. 采集与刷新

- `transport` 线程负责收发原始字节；GUI 线程收到信号后按 `generation` 过滤，再通过
  `FrameParser.feed()` / `telemetry.decode()` 解码并写入 `SeriesHistory.record()`；
- 波形窗口用 100 ms 定时器 + `mark_dirty()` 被动刷新：主窗每周期只置脏，
  不在每个采样点重绘；
- 每个通道/字段独立序列，切换通道只换数据源，不重建窗口；
- 暂停刷新只停绘制，不停止采集；恢复后显示最新缓存（不是补播历史帧）；
- 清空只清当前通道，并同步清空该通道的周期号。

## 6. 画布绘制规范（`WaveformCanvas`）

- 画布白底，绘图区 `#fbfcfe`，边框 `#9eb0c4`；
- Y 轴 5 档刻度，等宽字体，量程 = [min-pad, max+pad]；单点或常量时给 ±10% 余量；
- 网格用 `#d2dde8` 虚线；只在 1/4、1/2、3/4 处画横线；
- 折线宽 1.8 px；枚举量画阶梯线（先水平再竖直）；
- 折线下方做 accent 渐变填充（alpha 34 → 4），不要用饱和实色块；
- 数据点：`count <= 24` 时全画；异常点始终画，半径 3.2，正常点 2.2；
- X 轴标注起止周期号与"共 n/120"；
- 全零/恒定值不得出现 `-0` 刻度；相邻刻度格式化结果重复时跳过重复文本，
  极窄范围改用更高有效数字，避免"重复零刻度"；
- 悬停：竖虚线准星 + 高亮圆点 + 圆角提示框（周期号、时间、显示值），
  提示框自动左右/上下避让，不超出绘图区；
- 无数据时居中显示"等待通道 X 的 Y 上报（最多显示 120 周期）"，不要显示空坐标轴。

## 7. 交互

- 左侧"已选波形"列表支持内部拖拽排序；卡片标题区可按住拖动重排，落点用蓝色横线提示；
- 勾选目录即可添加，取消勾选即移除；点击整行都能切换勾选；
- 排序结果、已选字段、通道编号写入 `user_settings.json`，重启恢复；
- "暂停刷新 / 继续刷新"、"清空当前通道"、"隐藏参数栏"放在顶部工具栏；
- 卡片右上角"移除"按钮只移除该字段，不关闭窗口。

## 8. 导出

- 快照 JSON：通道、分组、时间戳、原始 hex、解码后的字段值；
- CSV：位置、代号、名称、原始值、解析值、判据（`utf-8-sig`，Excel 可直接打开）；
- 导出只读当前快照或当前表格，不得触发新的设备请求；
- 文件名带时间戳，路径由用户选择，不写死目录。

## 9. 性能预算

| 项 | 目标 |
|---|---|
| 单次 record（20 字段） | < 1 ms |
| 波形刷新（8 张卡片） | < 16 ms |
| 120 周期 × 20 字段内存 | < 2 MB |
| 表格全量刷新 | 只重置变化行或整表 <= 5 ms |

- 不要在 `paintEvent` 里分配大量对象或做字符串格式化循环；
- 不要用 `QChart`/`pyqtgraph` 等重依赖实现 120 点折线；
- 大字段集（>50）时分页或分组显示，不要一次创建全部卡片。

## 10. 测试

- 历史缓存：上限、覆盖顺序、非法值跳过、通道隔离、清空；
- 画布：`set_series` 后 `points()` 一致；单点/常量/枚举不崩溃；
- 交互：`set_selected_fields` 去重、未知 key 忽略、排序回调顺序正确；
- GUI：offscreen 构造窗口 → 记录 2 个周期 → 打开波形窗 → 断言卡片与点数 → 关闭；
- 真实 Windows 手工：DPI 125%/150% 下曲线、文字、提示框清晰，拖动排序跟手。

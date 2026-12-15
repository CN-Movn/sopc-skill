# 无边框窗口外壳（FramelessWindow）

## 1. 结构

~~~text
FramelessWindow(QMainWindow)
└─ window_frame (QWidget, objectName="windowFrame")   # 背景、圆角、外框
   ├─ WindowTitleBar                                  # 36 px
   │  ├─ title_label
   │  └─ pin / minimize / maximize|restore / close    # 46×35 矢量按钮
   └─ content_host
      └─ content_layout                               # 页面内容
~~~

构造时：

~~~python
self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
~~~

`windowFrame` 正常态保留 3 px 外边距 + 3 px 边框、7 px 圆角；最大化时外边距、
边框、圆角全部归零，避免屏幕边缘缝隙。激活/失焦切换外框颜色（`frame_active`/`frame`）。

## 2. 矢量标题栏按钮

使用 `QToolButton + QPainter` 绘制 pin、minimize、maximize、restore、close：

- 线宽 1.55，抗锯齿，圆端点与圆连接；
- pin 选中为强调蓝，其余为正文色；
- close 悬停：图标变白、背景 `#e81123`；
- restore 图标是"两个错位方框"，必须与 maximize 明确区分。

原因：不同 Windows 版本/字体/缩放下，系统字体里的 `— □ ×` 会变形、错位或缺失。

## 3. 拖动与双击

标题栏左键按下：

~~~python
handle = window.windowHandle()
if handle is not None:
    handle.startSystemMove()
~~~

保留 Windows 贴靠（Aero Snap）行为。双击标题栏切换最大化/还原。不要手工记录鼠标
偏移做 `move()`，否则拖出屏幕、贴靠和 DPI 切换都会出错。

## 4. 最大化状态同步

在 `changeEvent(WindowStateChange)` 中统一处理：

- 切换 maximize/restore 图标与 tooltip；
- 更新标题栏顶角圆角（4 px ↔ 0）；
- 更新 `windowFrame` 的 border/radius/margin。

不要只在按钮点击回调里更新——用户可能用系统快捷键、任务栏菜单或贴靠改变状态。

## 5. 四边四角缩放

不要为 Windows 写 `nativeEvent(WM_NCHITTEST)` 分支，使用 Qt 6 原生接口：

- 安装应用级事件过滤器（`QApplication.installEventFilter(self)`），只处理
  `watched.window() is self` 的事件；
- 光标移动时按 8 px 边缘 / 5 px 顶边判定 `Qt.Edge`，设置对应 `SizeFDiag/SizeBDiag/
  SizeHor/SizeVer` 光标；
- 左键按下且位于边缘时调用 `windowHandle().startSystemResize(edges)`，返回 True 则吞掉事件；
- 最大化/全屏时不参与判定；
- 离开窗口或关闭时 `unsetCursor()`，避免光标残留。

## 6. 置顶与窗口组

修改 `WindowStaysOnTopHint` 会重建 native window，必须保存并恢复：

~~~python
visible = self.isVisible()
state = self.windowState()
self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, enabled)
if visible:
    self.show()
    self.setWindowState(state)
~~~

`WindowGroup` 用 `weakref.WeakSet` 保存成员：

- 主窗口创建 group，副窗（波形窗、子串口窗）构造时传入同一 group；
- 任一标题栏 pin 变化时，遍历成员同步置顶；
- 新窗口继承 group 当前状态；
- 已销毁窗口由弱引用自动移除，不得强引用导致泄漏；
- 同步后仅对当前激活窗口 `raise_()+activateWindow()`，不要把最小化窗口强行拉起。

## 7. 关闭路径

顶层窗口关闭前依次：

1. 停周期定时器（采集、刷新、周期发送）；
2. 取消在途请求/后台任务（`request_cancel()` + 有界 `wait()`）；
3. 关闭副窗（波形窗、子串口窗）；
4. 断开 transport，等待线程在限定时间内停止；
5. 持久化配置（`QSaveFile`）；
6. 任一步失败 → `event.ignore()` 并显示原因，不要带着活线程退出。

不得依赖 Python 进程退出自动清理串口/线程/临时目录。

## 8. 常见错误

| 现象 | 原因 | 修复 |
|---|---|---|
| 最大化后四周有缝 | 外边距/边框未归零 | 在 `changeEvent` 里更新 frame 样式 |
| 还原图标不切换 | 只在按钮回调更新 | 改用 `WindowStateChange` |
| 拖动时窗口跳变 | 手工计算偏移 | 用 `startSystemMove()` |
| 边缘无法缩放 | 只处理了 nativeEvent 且未安装过滤器 | 用 `startSystemResize()` + 应用级过滤器 |
| 置顶切换后窗口消失 | 未恢复 visible/state | 切换前保存，切换后 `show()` + `setWindowState()` |
| 副窗未跟随置顶 | 未共享 `WindowGroup` | 构造时传入主窗 group |
| 关闭后进程残留 | 关闭路径未 shutdown 线程 | 按第 7 节顺序处理并断言 |

## 9. 验证

- offscreen：构造窗口 → 切换 pin → 最大化/还原 → 关闭，断言无异常且线程停止；
- Windows 手工：拖动、双击、四边四角缩放、DPI 125%/150%、置顶切换、双屏移动、
  最小化后恢复；
- 副窗：主窗 pin 改变后副窗保持同一置顶状态且不丢失位置。

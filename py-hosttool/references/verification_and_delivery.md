# 验证与交付

## 1. 验证阶梯（逐级报告）

1. 静态检查（编译/语法/导入）；
2. 纯函数单测（协议 golden vectors、发现打分、历史缓存、设置迁移）；
3. worker/transport 测试（超时、失败收敛、取消、关闭）；
4. offscreen GUI smoke（两种布局构造、切页签、开副窗、关窗）；
5. `--demo` 无硬件演示（不打开物理设备）；
6. 受控 PyInstaller 构建（先 onedir）；
7. 独立空目录 EXE 冒烟（`smoke_release.py`）；
8. 真实 Windows UI 手工检查（拖动、缩放、DPI、置顶）；
9. 经授权的真实设备联调。

前一层通过不能证明后一层。**未执行就写"未验证"**，不得用"应该可以"替代。

## 2. Skill 包验证

在 py-hosttool 根目录：

~~~bash
python scripts/validate_skill.py
python scripts/validate_version.py
~~~

`--strict` 要求 GUI pytest 与外部参考验证器均实际执行；缺依赖时普通模式会明确打印
skipped。仓库级还要运行根目录的版本检查与 pytest。

## 3. 生成项目静态门槛

~~~bash
python -m compileall -q .
python -m pytest -q
~~~

从生成项目根目录、干净环境执行，记录 Python/PySide6/pyserial/pytest 版本。
不要为了工具形式引入与目标环境不兼容的 lint/type 工具。

## 4. 协议与 client 测试矩阵

每种帧至少覆盖：正确向量、长度字段与字节序、CRC/checksum、边界值、非法字段、
半帧、粘包、噪声前缀、错误后重新同步。

client 额外覆盖：超时、取消、断连、重连、迟到响应、generation 丢弃、主动上报分流、
不可幂等命令不自动重试。

向量必须来自项目 source of truth，并锁定长度语义、字节序与完整 CRC 变体。

槽位单测还应覆盖：遥测解码（字段缺失不伪造 0、枚举未定义、判据越界）、
指令校验/编码回环、记录过滤（方向/关键字/仅异常/通道）、
波形刻度（`-0` 与重复零刻度）。

## 5. offscreen GUI smoke

~~~bash
set QT_QPA_PLATFORM=offscreen
python -m pytest -q tests/test_gui_smoke.py
~~~

要求：

- 从公开入口 `from hosttool.main_window import MainWindow` 构造，断言布局与配置一致；
- 模式 A：页签数量、切页签、表格模型、打开/关闭波形窗；
- 模式 B：高级参数默认折叠、展开、后台任务完成/取消；
- 关闭路径：`shutdown()` 返回 True，线程 `isRunning()` 为 False；
- 不依赖真实端口/设备；不产生用户目录下的配置（测试传入临时 `settings_path`）。

Linux/offscreen 不能替代 Windows 原生拖动、四角缩放、置顶与 DPI 检查。

## 5.1 骨架截图核对

生成模式 A 工程后，用 `--demo` 注入 3~5 帧并渲染 offscreen 截图，逐项核对：

1. 左上双行紧凑连接框（不是单行长条）；
2. 摘要条单行 6~8 项，链路/年龄为 stale 语义；
3. 附着式页签 4 个，选中页签有 2 px 蓝顶边且与面板无缝；
4. 遥测页左操作栏 250 px（快照/判据/分组/波形）+ 右表工具栏齐全；
5. 遥控页参数表、报文预览、结果卡与模板按钮；
6. 右侧收发记录全高，时间/方向/长度/HEX/解析列可读；
7. 波形窗 120 周期，全零/恒定值无 `-0` 与重复零刻度。

截图是结构证据，不替代交互测试；发现比例或控件缺失应回到模板修复，不要在项目里局部打补丁。

## 6. 无硬件演示（--demo）

- 不打开任何物理设备、不加载厂家 SDK；
- 数据确定、可复现，UI 标注"演示"；
- 与真实路径共用同一套 UI/线程/波形/表格代码；
- `--smoke-test` 构造真实主窗口并走正常关闭；
- `--validation-report PATH` 输出：`frozen`、`app_name`、`app_version`、`exit_code`、
  `layout`、`workers_stopped`，以及布局特有字段（如 `cycles`、`candidates`）；
- 报告缺字段或 `workers_stopped=false` 视为失败。

## 7. 打包

- 使用项目固定 spec（`HostTool.spec` onedir、`HostToolOnefile.spec` onefile）；
- 使用 PyInstaller 原生 PySide6 hooks，不用无差别 `collect_all()`；
- hiddenimports 只加实际需要项（如 `serial.tools.list_ports`）；
- 数据文件（图标目录）必须在 `datas` 中显式声明；
- 构建前运行 pytest；构建后断言产物路径存在；
- 旧 EXE 正在运行时提示关闭，避免 `PermissionError` 中途失败；
- 调试阶段 onedir 用 `console=True`；正式 onefile 可 `console=False`。

## 8. 独立空目录 EXE 冒烟

~~~text
release/<EXE>.exe 或 release/<EXE>/<EXE>.exe
        ↓ 复制到系统临时目录的空文件夹
        ↓ 以 --demo --smoke-test --exit-after 2500 --validation-report report.json 运行
        ↓ 断言 frozen / exit_code=0 / app_version / layout / workers_stopped
        ↓ 断言没有残留 _MEI* 解包目录（onefile）
~~~

为什么必须复制到空目录：源码目录里的包会让缺失的数据/隐藏导入"看起来正常"；
只有单独放置 EXE 才能证明 onefile 解包、资源打包、无设备启动都成立。

`verification/smoke_release.py` 已实现上述流程，支持 `--exe` 指定产物、`--visible`
人工观察。注意：Windows 上自动化冒烟使用 offscreen 平台，真实窗口仍需手工验证。

## 9. Windows 手工检查

- 标题栏拖动、双击最大化、最大化/还原图标；
- 四边四角缩放光标与拖拽；
- DPI 100%/125%/150%：表格网格线、页签高亮边、文字清晰度；
- 置顶切换后窗口不消失、状态不丢；主/副窗置顶同步；
- 插拔串口后端口列表刷新；
- 断连时 timer/pending/刷新全部停止；
- 长跑日志不无限增长；
- RX 绿 / TX 蓝 / 灰头部语义未退化；HEX 行随宽度重排；
- 历史日志查看时新数据不强制拉回底部；
- 周期发送为"立即首发 → timer → 停止"。

## 10. 交付内容

源码、requirements、tests、spec/build 脚本、README、协议/寄存器文档、
已验证环境与未验证项、构建命令与产物哈希。

不提交：EXE（除非用户明确要求成品包）、build/release 缓存、日志、抓包敏感数据、
本机绝对路径、.pyc、临时截图。

## 11. 诚实报告模板

~~~text
已执行：
- 静态编译：通过（Python x.y / PySide6 a.b）
- 单测：N passed
- offscreen GUI smoke：两种布局通过
- onedir 构建：通过；隔离空目录 EXE 冒烟：通过（report 摘要）
未执行 / 未验证：
- 真实设备联调（无硬件）
- onefile 构建与目标机启动
- Windows 125%/150% DPI 手工检查
风险：
- 协议字段 X 的 source of truth 尚未确认
~~~

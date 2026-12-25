# py-hosttool

面向 FPGA / SoPC / 嵌入式板卡的 PySide6 上位机开发 skill。

Current release: v0.2.1

## 调用方式

- **Model-invoked（默认）**：不设置 `disable-model-invocation: true`。Agent 会依据 `SKILL.md` 的 `description` 在创建、改造、测试或打包 PySide6 上位机时自动发现并加载。
- **显式调用**：在提示词中使用 `$py-hosttool`，例如 `Use $py-hosttool to build a PySide6 telemetry workbench...`。
- 触发后先按 `SKILL.md` 的有序工作流选择模式（模式 A / 模式 B），再按路由表读取对应 `references/` 文件。

## 这一版是什么

0.2.0 把**模式 A（多页签测控工作台）升级为可直接克隆的黄金骨架**：后续 AI 接到同类
任务时，先克隆模板，再按新协议只替换 5 个槽位，不再自由发挥布局。

- **锁定布局**：左主工作区 66%~68% + 右侧全高收发记录 32%~34% + 底部状态栏；
  左上双行紧凑设备连接框、状态摘要条、附着式页签。
- **摘要条 SummaryStrip**：单行 6~8 项、字段映射驱动、success/warning/error/stale 配色。
- **遥测页**：左操作栏 250 px（快照/判据/自定义分组/波形）+ 右表
  （分组筛选/搜索/仅异常/冻结/导出 CSV/打开目录）。
- **遥控页**：指令列表 + 参数表格（内嵌编辑器）+ 报文预览 + 结果卡 +
  参数模板 JSON 保存/加载 + 复制报文。
- **收发记录**：自动滚动/暂停/清空/导出/打开目录/过滤设置，表格与文件日志共用规则。
- **120 周期波形**：拖拽排序、顺序持久化、全零/恒定值无 `-0` 与重复刻度。
- **5 个协议/传输槽位**：`protocol.py`、`telemetry.py`、`commands.py`、
  `transport.py`、`simulator.py`，均带可运行演示实现与单测。

## 模式 A 标准工作流

~~~text
bootstrap_project.py --layout workbench
        ↓ 克隆锁定骨架（不改布局）
只替换 5 个协议槽位
        ↓
绑定 SUMMARY_METRICS 与 DEFAULT_GROUPS
        ↓
pytest（协议/遥测/指令/记录/骨架 GUI）
        ↓
offscreen 截图核对 5 个区域
        ↓
onedir → 隔离 EXE 冒烟 → 真机
~~~

## 目录

- `SKILL.md`：入口工作流、锁定骨架、槽位契约、硬约束与按需 reference 路由。
- `references/`：UI/窗口/布局/波形/串口/架构/并发/验证/复用/资产/CAN 模式十一份规范。
- `assets/template/py_hosttool_template/`：模式 A 黄金骨架 + 模式 B 工具台。
- `assets/reference_projects/`：仅来源说明与提炼索引（不含来源工程源码）。
- `scripts/bootstrap_project.py`：克隆骨架。
- `scripts/validate_skill.py`：结构、基线资产、边界与生成工程四层校验。
- `scripts/validate_version.py`：版本元数据一致性。

## 快速创建

~~~bash
python scripts/bootstrap_project.py <目标目录> \
  --app-name MyHostTool --version 0.1.0 --baudrate 921600 --layout workbench
~~~

- `workbench`：模式 A 黄金骨架；
- `toolbox`：模式 B 单窗体工具台。

`--baudrate` 只设置串口控制台初始值，必须显式提供并按目标设备文档确认。

## 验证

~~~bash
python -B scripts/validate_skill.py
python -B scripts/validate_version.py
python -B -m unittest discover -s scripts/tests -v
~~~

`--strict` 在缺少运行时依赖或外部参考验证器时返回非零。

## 统一发布流程

~~~text
开发阶段 → CHANGELOG 顶部 Unreleased → 功能/规则/测试完成 → 判断 PATCH/MINOR/MAJOR
→ 更新 VERSION → Unreleased 转为带日期版本 → 新建空 Unreleased → README 当前版本
→ manifest 同步 → 运行 validator / tests → 打包 / commit / tag
~~~

仓库 `VERSION`、Skill `VERSION`、CHANGELOG 标题、README 当前版本与 `manifest.txt`
必须同步。版本规则采用 SemVer：规则修正/测试增强用 PATCH；新增向后兼容能力用 MINOR；
改变核心行为合同或兼容性才用 MAJOR。

## 边界

- 模式 A 的布局与交互是锁定骨架，修改必须在需求中明确说明；
- `assets/reference_projects/` 只保留来源说明与提炼索引，不保存来源工程完整源码，也不是业务代码库；
- 协议、CRC、寄存器权限、重试策略必须来自用户 source of truth；
- 设备日志、抓包、用户设置、凭据、构建目录、缓存、EXE/DLL 不进入仓库；
- 静态检查、模拟 transport 与 offscreen smoke 不能替代真实设备联调。

<div align="center">

# sopc-skill ⚙️

### 面向 SoPC / FPGA / 嵌入式工程的 AI Skill 集合

把真实工程中反复验证过的约束、模板、检查脚本和复用边界沉淀为 coding agent 可执行的能力。

<p>
  <img src="https://img.shields.io/badge/Domain-SoPC%20%2F%20FPGA-4c78a8?style=flat-square" alt="Domain">
  <img src="https://img.shields.io/badge/RTL-Vivado%20%2F%20Verilog-2f855a?style=flat-square" alt="RTL">
  <img src="https://img.shields.io/badge/HostTool-PySide6-7b61ff?style=flat-square" alt="Host Tool">
  <img src="https://img.shields.io/badge/Agent-Codex-a35ac7?style=flat-square" alt="Agent">
  <img src="https://img.shields.io/badge/Release-v0.2.1-555?style=flat-square" alt="Release">
</p>

<p>
  <a href="#-为什么有这个仓库">为什么有这个仓库</a> ·
  <a href="#-当前-skill">当前 Skill</a> ·
  <a href="#-rtl-style">rtl-style</a> ·
  <a href="#-py-hosttool">py-hosttool</a> ·
  <a href="#-使用方式">使用方式</a> ·
  <a href="#-验证与发布">验证与发布</a>
</p>

</div>

---

## ✨ 为什么有这个仓库

真实硬件工程的难点不只在生成代码，而在保持协议、时序、验证和交付边界的一致：

- RTL 要兼顾可综合语义、CDC、握手、时序结构、资源推断和可维护性；
- 上位机要把串口或字节通道、协议解析、GUI 生命周期、日志、记录与交付拆清楚；
- 没有实际运行过的仿真、综合、GUI、设备联调和打包，不能声称已经验证；
- 成熟经验应当转成模板、检查器和按需加载的 reference，避免每次从零重复。

这个仓库目前维护两个相互独立、可以单独安装的 Skill。

## 🚀 当前 Skill

本仓库当前统一发布版本为 **`0.2.1`**。

| Skill | 版本 | 适用任务 | 主要资产 |
| :--- | :---: | :--- | :--- |
| [`rtl-style`](./rtl-style) | **0.2.1** | 创建、修改、重构或评审 AMD/Xilinx Vivado Verilog RTL | 中文注释合同、Timing by Construction、AMD UG901/UG906/UG949 方法、RTL 模板、静态 checker |
| [`py-hosttool`](./py-hosttool) | **0.2.1** | 创建、改造、测试和打包 FPGA / SoPC / 嵌入式板卡 PySide6 上位机 | 模式 A 黄金骨架（摘要条/遥测页/遥控参数表/收发记录）、5 个协议槽位、120 周期波形窗、像素网格表格、隔离 EXE 冒烟 |

各 Skill 根目录的 `VERSION` 是当前版本的机器可读来源。根 README、Skill README 和 CHANGELOG 的一致性由仓库级脚本检查。

`deepseek-subagent` 已停止维护并从当前仓库移除；旧安装应直接卸载，不再依赖其本地 bridge、credential 或 handoff 状态。

---

## 🧠 rtl-style

[`rtl-style`](./rtl-style) 面向 Vivado / Verilog RTL 创建、修改和评审，重点让 AI 在编码前处理真正影响工程的约束。

- **注释硬合同**：模块头、FSM、握手、CDC、计数边界和 pipeline 必须说明设计意图。
- **Timing by Construction**：先识别深组合逻辑、高扇出、优先级链、RAM/DSP 和 backpressure 风险。
- **官方方法论落地**：把 AMD UG949、UG901、UG906 中可执行的规则映射成 reference 和 checker 提示。
- **模板与 preflight**：提供普通模块、AXI4-Stream registered stage 模板和 Python 静态检查器。
- **诚实验证**：静态检查、lint、仿真、综合、实现和上板结果分别报告。

适合 AXI4-Stream、FSM、scheduler、RAM/FIFO、DSP、CDC、reset、packet/video datapath 等 RTL 工作。

## 🖥️ py-hosttool

[`py-hosttool`](./py-hosttool) 面向 FPGA / SoPC / 嵌入式板卡的 PySide6 上位机。0.2.0 起，
**模式 A（多页签测控工作台）是可克隆的黄金骨架**：布局锁定，只替换协议槽位。

- **锁定布局**：左工作区 66%~68% + 右侧全高收发记录 + 状态栏；双行紧凑连接框、
  状态摘要条、附着式页签。
- **遥测页**：左操作栏（快照/判据/自定义分组/波形）+ 右表（筛选/搜索/仅异常/冻结/导出）。
- **遥控页**：指令列表 + 参数表格 + 报文预览 + 结果卡 + JSON 参数模板。
- **收发记录**：自动滚动/暂停/清空/导出/打开目录/过滤，表格与文件日志共用规则。
- **120 周期原生波形**：拖拽排序、持久化、防 `-0` 与重复刻度。
- **5 个协议槽位**：protocol / telemetry / commands / transport / simulator，均带演示实现与单测。

来源与排除边界见 `py-hosttool/assets/reference_projects/SOURCE_PROVENANCE.md`；该目录只保存来源说明与提炼索引，不保存来源工程完整源码。

## 🧩 两个 Skill 如何组合

```text
rtl-style
  └─ 约束 RTL 的接口、注释、CDC 与时序结构
       ↓
py-hosttool
  └─ 构建配套的串口/字节通道调试与诊断工具
```

RTL 开发可以先使用 `rtl-style` 做设计门禁和 code review，再使用 `py-hosttool` 构建对应的板级控制、遥测或协议调试工具。两者也可以独立使用。

## 📁 仓库结构

```text
sopc-skill/
├── .github/workflows/ci.yml
├── README.md
├── scripts/
│   └── validate_release_versions.py
├── tests/
│   └── test_release_versions.py
├── rtl-style/
│   ├── VERSION
│   ├── SKILL.md
│   ├── scripts/
│   ├── references/
│   └── tests/
└── py-hosttool/
    ├── VERSION
    ├── SKILL.md
    ├── scripts/
    ├── references/
    └── assets/
        ├── template/
        └── reference_projects/
            ├── README.md
            └── SOURCE_PROVENANCE.md
```

## 🚀 使用方式

两个 Skill 都采用 **Model-invoked** 调用方式（不设置 `disable-model-invocation: true`）：
Agent 会根据 `description` 在匹配任务上自动发现并加载，也可以由用户显式调用。将需要的 Skill 目录作为一个完整目录引入 ChatGPT / Codex；包含 `scripts/`、`references/` 或 `assets/` 的 Skill 不应只复制 `SKILL.md`。

- **自动触发**：描述任务时自然包含对应领域关键词（如 Verilog/Vivado timing review、PySide6 serial workbench），Agent 会按 `description` 路由到对应 Skill。
- **显式调用**：在提示词中直接写 `$rtl-style` 或 `$py-hosttool`。

```text
Use $rtl-style to review this AXI4-Stream scheduler and identify timing-by-construction risks before I run Vivado.
```

```text
Use $py-hosttool to build a PySide6 telemetry workbench with attached tabs, pixel-grid tables, a 120-cycle waveform window and offscreen GUI smoke tests.
```

## ✅ 验证与发布

在仓库根目录检查两个 Skill 的版本元数据与回归测试：

```powershell
python -B scripts/validate_release_versions.py
python -B -m pytest -q
```

根目录 `pytest.ini` 只收集 `tests/`、`py-hosttool/scripts/tests` 和 `rtl-style/tests`，
不会误收集 `assets/template` 下的模板测试或生成工程。

分别验证两个 Skill：

```powershell
python -B -m unittest discover -s rtl-style/tests -v
python -B py-hosttool/scripts/validate_skill.py
```

仓库 CI（`.github/workflows/ci.yml`）在 push 与 pull_request 时运行上述版本校验、根 `pytest`、`rtl-style` 单元测试和 `py-hosttool` 结构/边界校验；另设可选 GUI job 安装 PySide6 与 pyserial 后运行生成工程 offscreen pytest。

`py-hosttool` 的严格发布检查会要求 PySide6、pyserial、pytest 和可选外部 validator 均已安装：

```powershell
python -B py-hosttool/scripts/validate_skill.py --strict
```

验证结果必须区分静态检查、单元测试、offscreen GUI、真实 Windows UI、真实设备、frozen EXE 和目标机运行。未执行的项目明确标为未验证。

## 🔐 安全与边界

- `py-hosttool/assets/reference_projects/` 只保留来源说明与提炼索引（不含来源工程完整源码），用于追溯设计来源，不提供新项目协议和寄存器事实。
- 业务协议、CRC 变体、字节序、寄存器权限和自动重试策略必须来自用户提供的 source of truth。
- 设备日志、串口抓包、用户设置、凭据、构建目录、缓存和 EXE 不进入 Skill 仓库。
- 静态 checker、模拟 transport 和 offscreen smoke 不能替代真实设备联调或真实 Windows 交付验证。

## License

[MIT + NO CLAUDE (MITNC-1.0)](LICENSE) applies to original CN-Movn material. Earlier grants remain valid. Third-party material retains its own terms.

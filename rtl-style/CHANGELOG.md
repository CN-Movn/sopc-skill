# Changelog

## [0.2.1] - 2026-12-25

### Added

- 新增 checker 回归测试：UTF-8 BOM、头部字段空值/伪匹配、Testbench 区分、
  `default_nettype` 位置、版本元数据无匹配项，以及 SKILL reference 路由完整性。

### Changed

- `SKILL.md` 重构为 Model-invoked 工作流 + 按需 reference 路由表，精简 `description`
  上下文指针，消除与 references 重复的细则和泛化说明。
- `README.md` 补充自动触发与 `$rtl-style` 显式调用说明。

### Fixed

- `check_rtl_style.py` 使用 `utf-8-sig` 读取源码，兼容 UTF-8 BOM。
- 头部字段校验改为解析 `标签：值`，拒绝空值或仅标签子串出现的伪匹配。
- 识别 `tb_*` / `*_tb` / testbench 名称与显式仿真语句，避免把 Testbench 按可综合 RTL 误报。
- 收紧 `` `default_nettype `` 检查：`none` 必须位于首个 module 之前，`wire` 应在最后一个 `endmodule` 之后恢复。
- `validate_version.py` 要求 README 中存在且仅存在一条与 `VERSION` 一致的当前版本声明，缺失 README 也报错。

## [0.2.0] - 2026-12-09

### Changed

- 随仓库统一发布版本提升至 `0.2.0`；本 Skill 的规则、checker、模板与测试内容不变。

## [0.1.5] - 2026-10-29

### Changed

- 将 Skill 当前发布版本统一为 `0.1.5`，与仓库级发布清单保持一致。
- 根仓库 README 已移除已停止维护的 DeepSeek 子 Agent 能力声明，本 Skill 的说明与实际内容保持不变。

## [2.2.2] - 2026-08-24

### Added

- 增加 checker regression coverage，覆盖注释/字符串屏蔽、`case/endcase` 结构、多模块头部、SystemVerilog/`always_comb` 以及真实 ready 依赖告警。
- 强化 Timing Design Gate 与 Functional Verification Gate 的工作流说明，使非平凡 RTL 修改的架构与验证边界可复核。

### Changed

- 增强 checker 的轻量结构解析，避免注释、字符串和 `case/endcase` 等文本误导启发式检查。
- 将注释质量判断聚焦于设计意图与合同要求，不再按注释数量或密度评价模块。
- 优化随附 RTL 模板的 reset 策略，只复位必要的 valid/控制状态，避免无效 payload 机械引入 reset control set。

### Fixed

- 修正 checker 对 SystemVerilog/`always_comb`、连续多模块源码以及组合块内部结构的覆盖与误报问题。

## [2.2.1]

- Previous published baseline.
- Earlier detailed changelog is not reconstructed here.

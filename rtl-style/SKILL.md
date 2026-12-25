---
name: rtl-style
description: Verilog RTL design and review for AMD/Xilinx Vivado FPGA. Use when creating, modifying, refactoring, or reviewing synthesizable Verilog or SystemVerilog: AXI4-Stream datapaths, FSMs, counters, packet/video pipelines, RAM/FIFO/DSP wrappers, CDC/reset logic, arbitration/schedulers, or timing-closure regressions that need Chinese design-intent comments and timing-by-construction structure.
---

# RTL Style

Use this skill for synthesizable design RTL. Generated RTL must be functionally correct, documented in Chinese, predictable for Vivado inference, and timing-friendly by construction. Default to Verilog-2001; use SystemVerilog only when the user requests it or the project already uses it.

## Workflow

1. **Inspect the local contract.** Establish clocks, reset, interfaces, latency, throughput, CDC boundaries, functional invariants, and existing verification entry points from the supplied code/project. Never invent missing protocol facts.
2. **Load the comment contract.** Read `references/comment_contract.md` before writing or materially modifying any RTL module; it is always mandatory.
3. **Run the Timing Design Gate.** For any nontrivial or timing-sensitive path, read `references/timing_by_construction.md` and record its concise pre-coding design summary before final coding.
4. **Choose inference deliberately.** Consult the relevant UG949/UG901 reference from the routing table; do not rely on software-like HDL intuition.
5. **Write the RTL.** Follow the hard contracts below and the Chinese comment contract. Keep comments synchronized with the final implementation.
6. **Run static preflight.** Apply `references/rtl_review_checklist.md` and run `scripts/check_rtl_style.py` on every new or materially changed `.v`/`.sv` file when Python and the files are available. If it cannot run, state the reason. Treat its output as review prompts, not parser or timing sign-off.
7. **Pass functional verification.** Reuse the project's existing lint, testbench, or simulation entry points when available and in scope. Exercise the changed contract and boundary cases; if execution is unavailable, list unrun scenarios and do not claim functional verification.
8. **Escalate verification proportionally.** Launch Vivado synthesis/implementation or long simulations only when requested or required by acceptance criteria, using the real top, part, constraints, and project flow.
9. **Report verification honestly.** Separate static review, lightweight checker, lint/elaboration, simulation, synthesis, implementation, timing analysis, CDC analysis, and hardware validation.

## Reference routing

Read only the branches that match the task:

| When the task needs... | Read or run |
|---|---|
| Any RTL write or material modification (always) | `references/comment_contract.md` |
| Nontrivial datapath/control; AXI4-Stream/backpressure; CDC; RAM/DSP; arbitration/scheduler; wide mux/reduction/entry scan; timing-sensitive change | `references/timing_by_construction.md` (complete its Timing Design Gate) |
| High-speed datapaths, scheduling/arbitration, RAM/DSP, wide mux/reduction, AXIS backpressure, reset/control-set design | `references/amd_ug949_rtl_methodology.md` |
| Verilog syntax affecting inference: priority/case, RAM, DSP, FSM, reset/set/CE, width/sign | `references/amd_ug901_synthesis_coding.md` |
| Diagnosing existing Vivado timing evidence | `references/amd_ug906_timing_analysis.md` |
| Looking up `[UG949-*]`, `[UG901-*]`, `[UG906-*]` rule IDs | `references/amd_xilinx_official_guidance.md` |
| Verifying AMD/Xilinx source authenticity or version metadata | `references/official_source_verification.md` |
| Starting a new ordinary module | `references/verilog_module_skeleton.v` |
| Building an AXI4-Stream registered boundary | `references/axis_registered_stage_template.v` |
| Before delivery | `references/rtl_review_checklist.md` and `scripts/check_rtl_style.py` |
| Any stated Vivado timing or methodology result | Follow the evidence boundary below |

Simple local edits such as field renames, small register changes, or straightforward counters may rely on the concise timing hard contract below instead of loading the full timing reference.

## Priority order

When rules compete:

1. Preserve the user's stated protocol, interface, reset, latency, and functional behavior.
2. Preserve deliberate conventions already integrated into the project.
3. Prevent CDC/protocol violations, latches, combinational loops, and multi-driver registers.
4. Avoid preventable timing hazards in the RTL architecture.
5. Follow formatting and naming preferences.

Do not silently add observable latency. If latency is not fixed and a high-speed path is nontrivial, prefer an architecture that genuinely shortens the register-to-register combinational path.

## Hard contract: synthesizable RTL

- Generate synthesizable design RTL; keep simulation-only constructs in testbenches.
- Place `` `default_nettype none `` before the first module and restore `` `default_nettype wire `` at the end of standalone source files.
- Do not infer latches, create combinational loops, or assign one `reg` from multiple `always` blocks.
- Use nonblocking assignments (`<=`) in sequential logic and blocking assignments (`=`) in combinational logic.
- Give combinational next-state/output logic complete defaults and give each `case` a `default` unless a verified local convention deliberately replaces it.
- Replace unexplained magic numbers with named `parameter` or `localparam` values.
- Do not gate fabric clocks as a substitute for clock-enable logic.
- Do not directly sample signals across clock domains.
- Make arithmetic width and signedness intentional. `[UG901-V1]`
- Do not claim simulation, synthesis, implementation, timing closure, CDC, or hardware validation passed unless those checks were actually run.

## Hard contract: Chinese comments

Chinese comments are mandatory, not style polish.

- Every new RTL module, and every materially rewritten existing module, must contain the full Chinese header defined in `references/comment_contract.md`, with every field filled in.
- Add Chinese intent comments around nontrivial FSM/control, handshake/backpressure, counter boundaries, exception/drop paths, CDC, RAM/FIFO behavior, pipeline stages, and timing-specific implementation choices.
- Keep identifiers in English. Comments explain intent, boundaries, invariants, latency, or hardware consequences rather than translating syntax line by line.
- Keep comments proportional to design risk. Do not add comments to meet a line count or density target, repeat the same statement around every assignment, or narrate obvious syntax.

Missing required header fields, empty header fields, or undocumented nontrivial timing/CDC/control logic makes the module incomplete.

## Hard contract: Timing by Construction

Treat timing as an RTL architecture concern, not a post-implementation cleanup step. Before final coding, decide the register-stage plan, likely deepest combinational cone, large fan-in/entry-scan candidates, high-fanout controls, RAM/DSP boundaries, AXIS backpressure path, CDC boundaries, and sideband/valid alignment; make these decisions reviewable in a concise pre-coding summary. If target frequency is unknown, do not invent one; still avoid obviously deep single-cycle structures. `[UG949-T1/T2]`

The detailed rationale, examples, and alternatives live in `references/timing_by_construction.md`. The non-negotiable rules are:

- Break dependent decode/priority/mux/arithmetic/compare/reduction work across meaningful register stages when latency permits; a pipeline stage must actually reduce critical combinational work. `[UG949-T1/T2]`
- Make required priority explicit and documented; for non-priority selection prefer parallel structures over long `if/else if` chains. `[UG901-P1]`
- Treat large fan-in, wide reductions/equality checks, every-cycle scans, and high-fanout controls as timing-risk structures that require deliberate architecture. `[UG949-T2/T4]`
- Prefer registered logical boundaries on high-speed datapaths when the interface contract permits. `[UG949-T3]`
- Do not let AXI4-Stream `tready` form a long combinational chain through multiple functional blocks; use a register slice, skid buffer, or registered-ready boundary when needed. `[UG949-T3]`
- For high-speed inferred RAM/BRAM/URAM and DSP arithmetic, preserve known-good inference structures and place registers/pipeline stages where the target primitive can use them effectively. `[UG949-T5/T6] [UG901-M1/D1]`
- Preserve established reset semantics while avoiding needless datapath resets/control sets that hurt inference or timing. `[UG949-T7] [UG901-R1]`

Static red flags are preventive heuristics, not AMD sign-off thresholds. Actual timing conclusions require correctly constrained Vivado evidence.

## CDC contract

Make clock domains explicit.

- Single-bit level CDC: synchronizer chain.
- Pulse/event CDC: pulse/toggle synchronizer or handshake according to event rate.
- Multi-bit payload CDC: asynchronous FIFO, stable-data handshake, or another coherent CDC structure.
- Do not directly cross-sample a multi-bit bus.
- Apply synchronizer attributes only according to the local Vivado/project convention.

## Vivado evidence boundary

When the user provides or asks for Vivado analysis, useful reports include:

```tcl
report_methodology
report_timing_summary
report_design_analysis
report_high_fanout_nets
```

When timing evidence exists, diagnose with `references/amd_ug906_timing_analysis.md`: separate logic-depth, fanout, routing/physical-delay, and constraint problems before recommending RTL changes. Vivado 2026.1 UG901 also documents an RTL Linter through `synth_design ... -lint`; this skill does not launch Vivado by default.

Do not invent WNS, TNS, logic levels, fanout impact, or timing closure.

## Delivery

Use Chinese by default for explanations. For AXIS, CDC, FIFO/RAM, multiple clocks, high-speed datapaths, complex FSMs, or pipeline changes, include:

- 功能与接口摘要；
- 时钟/复位/CDC 假设；
- 流水级与可见延迟；
- 主动规避的时序风险及相关 `[UG949-*] / [UG901-*]` 规则；
- 完整 Verilog 代码或明确 patch；
- 建议的仿真场景；
- 实际运行的检查、命令/入口和结果；
- 未运行或无法运行的验证层级及剩余风险；
- 若未运行 Vivado，明确写“未验证综合/实现/时序”。

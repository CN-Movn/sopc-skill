from __future__ import annotations

import importlib.util
import re
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_rtl_style.py"
SPEC = importlib.util.spec_from_file_location("check_rtl_style", SCRIPT)
assert SPEC and SPEC.loader
CHECKER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECKER)


HEADER = """\
// 模块名称：{name}
// 功能说明：测试模块。
// 时钟复位：单时钟同步复位。
// 接口说明：测试接口。
// 数据流与延迟：测试延迟。
// CDC 说明：无 CDC。
// 时序设计：寄存边界。
// 边界说明：复位边界。
"""


def analyze(
    source: str, suffix: str = ".v", name: str | None = None
) -> tuple[list[str], list[str]]:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / (name or f"sample{suffix}")
        path.write_text(source, encoding="utf-8")
        return CHECKER.analyze_file(path)


def analyze_bytes(data: bytes, name: str = "sample.v") -> tuple[list[str], list[str]]:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / name
        path.write_bytes(data)
        return CHECKER.analyze_file(path)


class CheckerTests(unittest.TestCase):
    def test_shipped_templates_pass(self) -> None:
        reference_root = Path(__file__).resolve().parents[1] / "references"
        for name in ("verilog_module_skeleton.v", "axis_registered_stage_template.v"):
            with self.subTest(name=name):
                errors, warnings = CHECKER.analyze_file(reference_root / name)
                self.assertEqual([], errors)
                self.assertEqual([], warnings)

    def test_comment_density_is_not_a_quality_metric(self) -> None:
        body = "\n".join(f"    wire unused_{index} = 1'b0;" for index in range(90))
        source = (
            HEADER.format(name="large_but_simple")
            + "`default_nettype none\nmodule large_but_simple;\n"
            + body
            + "\nendmodule\n`default_nettype wire\n"
        )
        errors, warnings = analyze(source)
        self.assertEqual([], errors)
        self.assertFalse(any("中文注释" in warning and "行" in warning for warning in warnings))

    def test_comments_and_strings_do_not_create_structure(self) -> None:
        source = (
            HEADER.format(name="masked_tokens")
            + "`default_nettype none\nmodule masked_tokens(input wire clk);\n"
            + "    // module fake; always @(*) begin case (x) endcase\n"
            + "    /* always @(*) begin else if (x) fake = a ? b : c; end */\n"
            + '    wire [31:0] label = "case ? begin end";\n'
            + "    // 单语句时序逻辑：验证拆行 always 不吞掉后续代码。\n"
            + "    always @(posedge clk)\n        label_reg <= label;\n"
            + "    reg [31:0] label_reg;\nendmodule\n`default_nettype wire\n"
        )
        errors, warnings = analyze(source)
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

    def test_directive_text_inside_comment_does_not_satisfy_policy(self) -> None:
        source = (
            HEADER.format(name="commented_directive")
            + "// `default_nettype none\nmodule commented_directive;\n"
            + "endmodule\n`default_nettype wire\n"
        )
        errors, _warnings = analyze(source)
        self.assertIn("缺少 `default_nettype none`。", errors)

    def test_case_endcase_does_not_terminate_always_block_early(self) -> None:
        source = (
            HEADER.format(name="case_block")
            + "`default_nettype none\nmodule case_block(input wire a, output reg y);\n"
            + "    // 组合选择：case 明确表达互斥选择，末尾逻辑仍属于同一组合块。\n"
            + "    always @(*) begin\n        y = 1'b0;\n        case (a)\n"
            + "            1'b1: y = 1'b1;\n            default: y = 1'b0;\n"
            + "        endcase\n        if (!a) begin\n            y = 1'b0;\n        end\n    end\n"
            + "endmodule\n`default_nettype wire\n"
        )
        masked = CHECKER.mask_comments_and_strings(source)
        blocks = CHECKER.extract_always_blocks(source.splitlines(), masked.splitlines())
        self.assertEqual(1, len(blocks))
        self.assertIn("if (!a)", blocks[0][2])
        errors, _warnings = analyze(source)
        self.assertEqual([], errors)

    def test_second_module_cannot_reuse_previous_header(self) -> None:
        source = (
            HEADER.format(name="first")
            + "`default_nettype none\nmodule first; endmodule\n"
            + "module second; endmodule\n`default_nettype wire\n"
        )
        errors, _warnings = analyze(source)
        self.assertTrue(any("module second" in error for error in errors))

    def test_systemverilog_and_always_comb_are_checked(self) -> None:
        source = (
            HEADER.format(name="sv_module")
            + "`default_nettype none\nmodule sv_module(input logic a, output logic y);\n"
            + "    // 组合输出：完整赋值避免 latch，本例验证 always_comb 路由。\n"
            + "    always_comb begin\n        y = a;\n    end\n"
            + "endmodule\n`default_nettype wire\n"
        )
        errors, warnings = analyze(source, suffix=".sv")
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

    def test_real_ready_dependency_still_warns(self) -> None:
        source = (
            HEADER.format(name="ready_chain")
            + "`default_nettype none\nmodule ready_chain(\n"
            + "    input wire downstream_tready, output wire upstream_tready);\n"
            + "    assign upstream_tready = downstream_tready;\n"
            + "endmodule\n`default_nettype wire\n"
        )
        errors, warnings = analyze(source)
        self.assertEqual([], errors)
        self.assertTrue(any("ready" in warning for warning in warnings))

    def test_utf8_bom_is_accepted(self) -> None:
        source = (
            HEADER.format(name="bom_module")
            + "`default_nettype none\nmodule bom_module;\nendmodule\n`default_nettype wire\n"
        )
        errors, warnings = analyze_bytes(b"\xef\xbb\xbf" + source.encode("utf-8"))
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

    def test_header_field_values_must_not_be_empty(self) -> None:
        source = (
            HEADER.format(name="empty_field").replace("模块名称：empty_field", "模块名称：")
            + "`default_nettype none\nmodule empty_field;\nendmodule\n`default_nettype wire\n"
        )
        errors, _warnings = analyze(source)
        self.assertTrue(any("字段为空" in error and "模块名称" in error for error in errors))

    def test_header_label_mentions_in_prose_do_not_satisfy_fields(self) -> None:
        source = (
            "// 模块名称见设计文档。\n"
            + "".join(HEADER.format(name="prose_header").splitlines(True)[1:])
            + "`default_nettype none\nmodule prose_header;\nendmodule\n`default_nettype wire\n"
        )
        errors, _warnings = analyze(source)
        self.assertTrue(any("缺少字段" in error and "模块名称" in error for error in errors))

    def test_testbench_files_are_not_checked_as_synthesizable_rtl(self) -> None:
        tb_source = "module tb_counter;\n    reg clk;\n    initial clk = 0;\nendmodule\n"
        for name in ("tb_counter.v", "counter_tb.v", "counter_tb_wrapper.v", "testbench_top.sv"):
            with self.subTest(name=name):
                errors, warnings = analyze(tb_source, name=name)
                self.assertEqual([], errors)
                self.assertEqual([], warnings)

    def test_explicit_testbench_constructs_are_detected_by_content(self) -> None:
        tb_source = (
            "module scoreboard;\n"
            "    initial begin\n"
            "        $display(\"hello\");\n"
            "        $finish;\n"
            "    end\n"
            "endmodule\n"
        )
        errors, warnings = analyze(tb_source, name="scoreboard.v")
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

        design_source = "module scoreboard;\nendmodule\n"
        design_errors, _design_warnings = analyze(design_source, name="scoreboard_design.v")
        self.assertTrue(any("default_nettype none" in error for error in design_errors))

    def test_default_nettype_none_must_precede_first_module(self) -> None:
        source = (
            HEADER.format(name="late_directive")
            + "module late_directive;\nendmodule\n`default_nettype none\n`default_nettype wire\n"
        )
        errors, _warnings = analyze(source)
        self.assertTrue(any("必须位于首个 module" in error for error in errors))

    def test_default_nettype_wire_must_follow_last_module(self) -> None:
        source = (
            HEADER.format(name="early_restore")
            + "`default_nettype none\n`default_nettype wire\nmodule early_restore;\nendmodule\n"
        )
        errors, warnings = analyze(source)
        self.assertEqual([], errors)
        self.assertTrue(any("最后一个 endmodule 之后" in warning for warning in warnings))

    def test_default_nettype_must_be_an_exact_directive_line(self) -> None:
        source = (
            HEADER.format(name="inexact_directive")
            + "`default_nettype none_extra\nmodule inexact_directive;\nendmodule\n`default_nettype wire\n"
        )
        errors, _warnings = analyze(source)
        self.assertTrue(any("缺少 `default_nettype none`" in error for error in errors))


class SkillDocumentationTests(unittest.TestCase):
    def test_skill_routes_to_existing_references_without_orphans(self) -> None:
        root = Path(__file__).resolve().parents[1]
        skill = (root / "SKILL.md").read_text(encoding="utf-8")
        frontmatter = skill.split("---", 2)[1] if skill.startswith("---") else ""
        self.assertIn("description:", frontmatter)
        self.assertNotIn("disable-model-invocation", frontmatter)
        for match in re.finditer(r"references/[A-Za-z0-9_.-]+\.[A-Za-z0-9]+", skill):
            with self.subTest(reference=match.group(0)):
                self.assertTrue((root / match.group(0)).is_file())
        for path in sorted((root / "references").iterdir()):
            if path.is_file():
                with self.subTest(orphan=path.name):
                    self.assertIn(path.name, skill)


if __name__ == "__main__":
    unittest.main()

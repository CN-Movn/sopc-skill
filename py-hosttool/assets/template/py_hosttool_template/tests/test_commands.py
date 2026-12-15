"""指令槽位：参数校验、载荷编码与解码回环。"""

import pytest

from hosttool import commands


def test_default_values_validate_and_encode():
    command = commands.COMMAND_MAP["set_output"]
    values = commands.default_values(command)
    assert commands.validate(command, values) == []
    payload = commands.build_payload(command, values)
    assert payload[0] == command.code
    assert len(payload) == 1 + 2 * len(command.params)
    decoded, restored = commands.decode_payload(payload)
    assert decoded is command
    assert restored == values


def test_out_of_range_and_enum_are_rejected():
    command = commands.COMMAND_MAP["set_output"]
    problems = commands.validate(command, {"enable": 9, "target": 5000, "slew": 0})
    assert len(problems) == 3
    with pytest.raises(ValueError):
        commands.build_payload(command, {"enable": 1, "target": 5000, "slew": 10})


def test_unknown_command_code_decodes_to_none():
    assert commands.decode_payload(b"\xFE\x00") == (None, {})
    assert commands.decode_payload(b"") == (None, {})


def test_command_without_params_encodes_code_only():
    command = commands.COMMAND_MAP["stop_acq"]
    assert commands.build_payload(command, {}) == bytes([command.code])


def test_hex16_param_validation_and_encoding():
    spec = commands.CommandSpec(
        code=0x7F,
        key="write_reg",
        name="写寄存器",
        description="示例 hex16 参数",
        params=(
            commands.ParamSpec(
                "addr", "寄存器地址", "hex16", 0x0000, 0xFFFF, 1, 0x0010, position="D0~D1"
            ),
        ),
        allowed_modes=(0, 1),
        ack_timeout_ms=1500,
    )
    assert commands.validate(spec, {"addr": "0x12AB"}) == []
    assert commands.validate(spec, {"addr": "ZZZZ"}) != []
    payload = commands.build_payload(spec, {"addr": "12AB"})
    assert payload == bytes([0x7F, 0xAB, 0x12])

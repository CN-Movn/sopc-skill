"""协议槽位：golden vector、拆包恢复与 CRC 边界。"""

import pytest

from hosttool import protocol


def test_crc_ccitt_false_check_value():
    assert protocol.crc16_ccitt(b"123456789") == 0x29B1


def test_golden_frame_vector():
    frame = protocol.encode_frame(0x10, 1, bytes([0x34, 0x12]))
    assert frame.hex(" ").upper() == "AA 55 10 01 02 00 34 12 8F A8"


def test_roundtrip_frames():
    parser = protocol.FrameParser()
    first = protocol.encode_frame(0x10, 1, b"\x01\x02")
    second = protocol.encode_frame(0x30, 2, b"")
    frames = parser.feed(first + second)
    assert [(frame.kind, frame.seq, frame.payload) for frame in frames] == [
        (0x10, 1, b"\x01\x02"),
        (0x30, 2, b""),
    ]


def test_noise_prefix_and_split_delivery():
    parser = protocol.FrameParser()
    frame = protocol.encode_frame(0x20, 7, bytes(range(6)))
    assert parser.feed(b"noise" + frame[:4]) == []
    frames = parser.feed(frame[4:])
    assert len(frames) == 1
    assert frames[0].payload == bytes(range(6))
    assert parser.dropped_bytes == 5


def test_bad_crc_resynchronises():
    parser = protocol.FrameParser()
    good = protocol.encode_frame(0x10, 1, b"abc")
    bad = bytearray(good)
    bad[-1] ^= 0xFF
    frames = parser.feed(bytes(bad) + good)
    assert len(frames) == 1
    assert parser.crc_errors == 1


def test_oversize_length_is_rejected_without_unbounded_growth():
    parser = protocol.FrameParser(max_payload=8, max_buffer=64)
    parser.feed(protocol.SOF + bytes([0x10, 0x01, 0x40, 0x00]))
    assert parser.crc_errors == 1
    parser.feed(b"\x00" * 200)
    assert len(parser._buffer) <= parser.max_buffer


def test_encode_rejects_invalid_arguments():
    with pytest.raises(ValueError):
        protocol.encode_frame(0x100, 0, b"")
    with pytest.raises(ValueError):
        protocol.encode_frame(0x10, 256, b"")

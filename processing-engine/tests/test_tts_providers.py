import struct

from app.tts_providers import _frame


def test_frame_prefixes_payload_with_its_little_endian_length():
    payload = b"\x01\x02\x03\x04"
    framed = _frame(payload)

    length = struct.unpack("<I", framed[:4])[0]
    assert length == len(payload)
    assert framed[4:] == payload


def test_frame_handles_empty_payload():
    framed = _frame(b"")
    assert framed == struct.pack("<I", 0)


def test_frame_roundtrips_a_large_chunk():
    payload = bytes(range(256)) * 100  # 25,600 bytes
    framed = _frame(payload)

    length = struct.unpack("<I", framed[:4])[0]
    assert length == len(payload)
    assert framed[4 : 4 + length] == payload

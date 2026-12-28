"""Standard MIDI Variable-Length Quantity (VLQ) encoder and decoder."""

from __future__ import annotations

MAX_VLQ_VALUE = 0x0FFFFFFF  # 28-bit unsigned max per SMF 1.0 spec


def encode_vlq(value: int) -> bytes:
    """Encode a non-negative integer into SMF variable-length quantity bytes.

    Args:
        value: Integer in the range ``0 <= value <= 0x0FFFFFFF``.

    Returns:
        Big-endian 7-bit groups with MSB set on all bytes except the last.

    Raises:
        ValueError: If ``value`` is negative or exceeds 28 bits.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"VLQ value must be an int, got {type(value).__name__}")
    if value < 0 or value > MAX_VLQ_VALUE:
        raise ValueError(f"VLQ value out of range (0..{MAX_VLQ_VALUE}): {value}")

    groups = [value & 0x7F]
    value >>= 7
    while value > 0:
        groups.append((value & 0x7F) | 0x80)
        value >>= 7
    groups.reverse()
    return bytes(groups)


def decode_vlq(data: bytes | bytearray | memoryview, offset: int = 0) -> tuple[int, int]:
    """Decode an SMF variable-length quantity starting at ``offset``.

    Args:
        data: Source byte buffer.
        offset: Starting index within ``data``.

    Returns:
        A ``(value, next_offset)`` tuple where ``next_offset`` points to the
        first byte immediately after the VLQ sequence.

    Raises:
        ValueError: If the buffer ends mid-VLQ or the VLQ exceeds 4 bytes.
    """
    if offset < 0 or offset >= len(data):
        raise ValueError(f"VLQ offset {offset} out of range for buffer of length {len(data)}")

    value = 0
    for i in range(4):
        pos = offset + i
        if pos >= len(data):
            raise ValueError(f"Truncated VLQ starting at offset {offset}")
        byte = data[pos]
        value = (value << 7) | (byte & 0x7F)
        if not (byte & 0x80):
            return value, pos + 1

    raise ValueError(f"VLQ exceeds maximum length of 4 bytes at offset {offset}")

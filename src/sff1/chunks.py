"""Generic IFF/SMF 4-byte ASCII tag + uint32 big-endian chunk framing."""

from __future__ import annotations

from dataclasses import dataclass
import struct

CHUNK_HEADER_STRUCT = struct.Struct(">4sI")


@dataclass(frozen=True, slots=True)
class Chunk:
    """A raw framed binary chunk (4-byte tag, uint32 BE length, payload)."""

    tag: bytes
    payload: bytes

    def __post_init__(self) -> None:
        if len(self.tag) != 4:
            raise ValueError(f"Chunk tag must be exactly 4 bytes, got {self.tag!r}")

    @property
    def tag_str(self) -> str:
        """ASCII representation of the 4-byte chunk tag."""
        return self.tag.decode("ascii", errors="replace")


def read_chunks(
    data: bytes | bytearray | memoryview,
    *,
    allow_trailing: bool = False,
) -> tuple[list[Chunk], bytes]:
    """Parse sequential 4-byte tag + uint32 BE length chunks from ``data``.

    Args:
        data: Raw byte buffer to split into chunks.
        allow_trailing: If ``True``, return any trailing bytes shorter than an
            8-byte header instead of raising ``ValueError``.

    Returns:
        A tuple ``(chunks, trailing_bytes)``.

    Raises:
        ValueError: If a chunk length extends past the end of ``data`` or
            unexpected trailing bytes remain when ``allow_trailing`` is False.
    """
    view = memoryview(data)
    chunks: list[Chunk] = []
    pos = 0
    total = len(view)

    while pos < total:
        if pos + CHUNK_HEADER_STRUCT.size > total:
            trailing = bytes(view[pos:])
            if allow_trailing:
                return chunks, trailing
            raise ValueError(
                f"Truncated chunk header at offset {pos}: {len(trailing)} trailing bytes ({trailing.hex(' ')})"
            )

        tag, length = CHUNK_HEADER_STRUCT.unpack_from(view, pos)
        pos += CHUNK_HEADER_STRUCT.size
        end = pos + length
        if end > total:
            raise ValueError(
                f"Chunk {tag!r} at offset {pos - 8} declares length {length}, "
                f"exceeding remaining {total - pos} bytes"
            )
        chunks.append(Chunk(tag=tag, payload=bytes(view[pos:end])))
        pos = end

    return chunks, b""


def write_chunk(tag: bytes, payload: bytes) -> bytes:
    """Frame ``payload`` with a 4-byte ASCII tag and uint32 big-endian length."""
    if len(tag) != 4:
        raise ValueError(f"Chunk tag must be exactly 4 bytes, got {tag!r}")
    return CHUNK_HEADER_STRUCT.pack(tag, len(payload)) + payload


def write_chunks(chunks: list[Chunk], trailing: bytes = b"") -> bytes:
    """Serialize a list of ``Chunk`` objects plus any raw trailing bytes."""
    parts = [write_chunk(chunk.tag, chunk.payload) for chunk in chunks]
    if trailing:
        parts.append(trailing)
    return b"".join(parts)

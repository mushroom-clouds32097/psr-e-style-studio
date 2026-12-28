"""Top-level SFF1 style representation, binary I/O, and JSON serialization."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any

from .casm import CasmChunk, decode_casm, encode_casm
from .chunks import Chunk, read_chunks, write_chunks
from .constants import SCHEMA_VERSION
from .smf import MidiEvent, MidiHeader, parse_mtrk, parse_mthd, ticks_per_bar, write_mtrk, write_mthd


@dataclass(slots=True)
class Sff1Style:
    """Complete parsed representation of a Yamaha SFF1 ``.sty`` file."""

    header: MidiHeader
    events: list[MidiEvent]
    casm: CasmChunk | None = None
    trailing_chunks: list[Chunk] = field(default_factory=list)
    trailing_bytes: bytes = b""
    source_path: str | None = None

    def bar_length_ticks(self) -> int:
        """Return ticks per measure based on the initial Time Signature (default 4/4)."""
        for ev in self.events:
            ts = ev.time_signature()
            if ts is not None:
                return ticks_per_bar(self.header.division, ts[0], ts[1])
        return ticks_per_bar(self.header.division, 4, 2)

    def section_markers(self) -> list[tuple[int, str]]:
        """Return ``(tick, name)`` pairs for all MIDI Marker (0x06) meta events."""
        markers: list[tuple[int, str]] = []
        for ev in self.events:
            txt = ev.marker_text()
            if txt is not None:
                markers.append((ev.tick, txt))
        return markers

    def musical_sections(self) -> list[tuple[str, int, int]]:
        """Return ``(name, start_tick, end_tick)`` for non-header section markers."""
        raw = [(t, name) for t, name in self.section_markers() if name not in ("SFF1", "SFF2", "SInt")]
        end_tick = self.events[-1].tick if self.events else 0
        sections: list[tuple[str, int, int]] = []
        for idx, (start, name) in enumerate(raw):
            nxt = raw[idx + 1][0] if idx + 1 < len(raw) else end_tick
            sections.append((name, start, nxt))
        return sections


def parse_style(data: bytes, *, source_path: str | None = None) -> Sff1Style:
    """Parse raw ``.sty`` binary bytes into an ``Sff1Style`` object.

    Raises:
        ValueError: If mandatory ``MThd`` or ``MTrk`` chunks are missing or malformed.
    """
    chunks, trailing_bytes = read_chunks(data, allow_trailing=True)
    header: MidiHeader | None = None
    events: list[MidiEvent] | None = None
    casm: CasmChunk | None = None
    trailing_chunks: list[Chunk] = []
    seen_casm = False

    for chunk in chunks:
        if chunk.tag == b"MThd" and header is None:
            header = parse_mthd(chunk.payload)
        elif chunk.tag == b"MTrk" and events is None:
            events = parse_mtrk(chunk.payload)
        elif chunk.tag == b"CASM" and not seen_casm:
            casm = decode_casm(chunk.payload)
            seen_casm = True
        else:
            trailing_chunks.append(chunk)

    if header is None:
        raise ValueError("Invalid SFF1 file: missing MThd header chunk")
    if events is None:
        raise ValueError("Invalid SFF1 file: missing MTrk track chunk")

    return Sff1Style(
        header=header,
        events=events,
        casm=casm,
        trailing_chunks=trailing_chunks,
        trailing_bytes=trailing_bytes,
        source_path=source_path,
    )


def parse_style_file(path: str | Path) -> Sff1Style:
    """Read and parse an SFF1 ``.sty`` file from disk."""
    p = Path(path)
    return parse_style(p.read_bytes(), source_path=str(p))


def serialize_style(
    style: Sff1Style,
    *,
    use_running_status: bool = True,
    apply_sort: bool = True,
) -> bytes:
    """Compile an ``Sff1Style`` back into raw SFF1 ``.sty`` bytes."""
    chunks: list[Chunk] = [
        Chunk(tag=b"MThd", payload=write_mthd(style.header)),
        Chunk(
            tag=b"MTrk",
            payload=write_mtrk(
                style.events,
                use_running_status=use_running_status,
                apply_sort=apply_sort,
            ),
        ),
    ]
    if style.casm is not None:
        chunks.append(Chunk(tag=b"CASM", payload=encode_casm(style.casm)))
    chunks.extend(style.trailing_chunks)
    return write_chunks(chunks, trailing=style.trailing_bytes)


def style_to_dict(style: Sff1Style) -> dict[str, Any]:
    """Export an ``Sff1Style`` to an editable, lossless JSON dictionary."""
    out: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "format": "SFF1",
        "header": style.header.to_dict(),
        "events": [ev.to_dict() for ev in style.events],
        "casm": style.casm.to_dict() if style.casm is not None else None,
        "trailing_chunks": [
            {
                "tag": ch.tag_str,
                "tag_hex": ch.tag.hex(" "),
                "payload_hex": ch.payload.hex(" "),
            }
            for ch in style.trailing_chunks
        ],
    }
    if style.trailing_bytes:
        out["trailing_bytes_hex"] = style.trailing_bytes.hex(" ")
    return out


def style_from_dict(data: dict[str, Any]) -> Sff1Style:
    """Reconstruct an ``Sff1Style`` from its JSON dictionary representation."""
    version = data.get("schema_version")
    if version != SCHEMA_VERSION:
        raise ValueError(f"Unsupported schema_version: {version!r} (expected {SCHEMA_VERSION})")
    header = MidiHeader.from_dict(data["header"])
    events = [MidiEvent.from_dict(ev) for ev in data.get("events", [])]
    casm_data = data.get("casm")
    casm = CasmChunk.from_dict(casm_data) if casm_data is not None else None

    trailing_chunks: list[Chunk] = []
    for item in data.get("trailing_chunks", []):
        if "tag_hex" in item and item["tag_hex"]:
            tag = bytes.fromhex(str(item["tag_hex"]))
        else:
            tag = str(item["tag"]).encode("ascii")
        payload_hex = str(item.get("payload_hex", ""))
        trailing_chunks.append(Chunk(tag=tag, payload=bytes.fromhex(payload_hex) if payload_hex else b""))

    trailing_hex = str(data.get("trailing_bytes_hex", ""))
    trailing_bytes = bytes.fromhex(trailing_hex) if trailing_hex else b""
    return Sff1Style(
        header=header,
        events=events,
        casm=casm,
        trailing_chunks=trailing_chunks,
        trailing_bytes=trailing_bytes,
    )


def save_style_json(style: Sff1Style, path: str | Path) -> None:
    """Write editable JSON style representation to ``path``."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(style_to_dict(style), indent=2) + "\n", encoding="utf-8")


def load_style_json(path: str | Path) -> Sff1Style:
    """Load an ``Sff1Style`` from an exported JSON file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return style_from_dict(data)

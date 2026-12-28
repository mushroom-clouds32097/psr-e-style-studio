"""Automated tests for Phase 1 SFF1 binary engine, validator, and CLI."""

from __future__ import annotations

from pathlib import Path
import struct

import pytest

from sff1 import (
    CasmChunk,
    Chunk,
    CsegEntry,
    CtabEntry,
    MidiEvent,
    MidiHeader,
    RawSubChunk,
    Sff1Style,
    decode_casm,
    decode_vlq,
    diff_styles,
    encode_casm,
    encode_vlq,
    load_style_json,
    parse_mtrk,
    parse_style,
    read_chunks,
    serialize_style,
    sort_events,
    validate_style,
    write_chunks,
    write_mtrk,
)
from sff1.cli import main as cli_main

REFERENCE_STY = Path(__file__).resolve().parent.parent / "samples" / "reference.sty"


def _make_minimal_psr_e_style(*, extra_events: list[MidiEvent] | None = None) -> Sff1Style:
    """Build a valid strict PSR-E 2-main SFF1 style on Ch 9-16."""
    events: list[MidiEvent] = [
        MidiEvent(tick=0, kind="meta", meta_type=0x58, data=bytes([4, 2, 24, 8])),
        MidiEvent(tick=0, kind="meta", meta_type=0x51, data=(500_000).to_bytes(3, "big")),
        MidiEvent(tick=0, kind="meta", meta_type=0x06, data=b"SFF1"),
        MidiEvent(tick=0, kind="meta", meta_type=0x06, data=b"SInt"),
        MidiEvent(tick=0, kind="sysex", status=0xF0, data=bytes.fromhex("43104c00007e00f7")),
        # Drum Ch 10 (idx 9): CC0=127, CC32=0
        MidiEvent(tick=0, kind="cc", channel=9, controller=0, value=127),
        MidiEvent(tick=0, kind="cc", channel=9, controller=32, value=0),
        MidiEvent(tick=0, kind="program_change", channel=9, program=0),
        MidiEvent(tick=0, kind="cc", channel=9, controller=7, value=100),
        MidiEvent(tick=0, kind="cc", channel=9, controller=10, value=64),
        MidiEvent(tick=0, kind="cc", channel=9, controller=91, value=40),
        MidiEvent(tick=0, kind="cc", channel=9, controller=93, value=0),
        # Bass Ch 11 (idx 10)
        MidiEvent(tick=0, kind="cc", channel=10, controller=0, value=0),
        MidiEvent(tick=0, kind="cc", channel=10, controller=32, value=0),
        MidiEvent(tick=0, kind="program_change", channel=10, program=33),
        # Default 2-main layout starting at Measure 2 (tick 960 at 240 PPQ)
        MidiEvent(tick=960, kind="meta", meta_type=0x06, data=b"Intro A"),
        MidiEvent(tick=1920, kind="meta", meta_type=0x06, data=b"Main A"),
        MidiEvent(tick=1920, kind="note_on", channel=9, note=36, velocity=110),
        MidiEvent(tick=2040, kind="note_off", channel=9, note=36, velocity=0),
        MidiEvent(tick=2880, kind="meta", meta_type=0x06, data=b"Fill In AA"),
        MidiEvent(tick=3840, kind="meta", meta_type=0x06, data=b"Main B"),
        MidiEvent(tick=4800, kind="meta", meta_type=0x06, data=b"Fill In BB"),
        MidiEvent(tick=5760, kind="meta", meta_type=0x06, data=b"Ending A"),
        MidiEvent(tick=6720, kind="meta", meta_type=0x2F, data=b""),
    ]
    if extra_events:
        events.extend(extra_events)

    drum_ctab = CtabEntry(
        source_channel=9,
        name="Drum    ",
        dest_channel=9,
        note_mute=0x0FFF,
        chord_mute=bytes.fromhex("07ffffffff"),
        source_root=0,
        source_chord_type=0x02,
        ntr=1,
        ntt=0,
        high_key=7,
        note_low=0,
        note_high=127,
        rtr=1,
        extra=0,
    )
    casm = CasmChunk(
        entries=[
            CsegEntry(
                items=[
                    ("Sdec", "Intro A,Main A,Fill In AA,Main B,Fill In BB,Ending A"),
                    ("Ctab", drum_ctab),
                ]
            )
        ]
    )
    return Sff1Style(
        header=MidiHeader(format=0, num_tracks=1, division=240),
        events=events,
        casm=casm,
    )


# ---------------------------------------------------------------------------
# VLQ Tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value,expected",
    [
        (0x00, b"\x00"),
        (0x40, b"\x40"),
        (0x7F, b"\x7f"),
        (0x80, b"\x81\x00"),
        (0x2000, b"\xc0\x00"),
        (0x3FFF, b"\xff\x7f"),
        (0x4000, b"\x81\x80\x00"),
        (0x100000, b"\xc0\x80\x00"),
        (0x1FFFFF, b"\xff\xff\x7f"),
        (0x200000, b"\x81\x80\x80\x00"),
        (0x0FFFFFFF, b"\xff\xff\xff\x7f"),
    ],
)
def test_vlq_roundtrip_known_vectors(value: int, expected: bytes) -> None:
    encoded = encode_vlq(value)
    assert encoded == expected
    decoded, next_off = decode_vlq(encoded, 0)
    assert decoded == value
    assert next_off == len(encoded)


def test_vlq_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        encode_vlq(-1)
    with pytest.raises(ValueError):
        encode_vlq(0x10000000)
    with pytest.raises(ValueError):
        decode_vlq(b"\x81", 0)  # truncated
    with pytest.raises(ValueError):
        decode_vlq(b"\x81\x81\x81\x81\x00", 0)  # > 4 bytes
    with pytest.raises(ValueError):
        decode_vlq(b"", 0)


# ---------------------------------------------------------------------------
# Chunk Framing & Trailing Preservation
# ---------------------------------------------------------------------------


def test_chunk_framing_preserves_unknown_trailing_chunks() -> None:
    style = _make_minimal_psr_e_style()
    style.trailing_chunks.append(Chunk(tag=b"OTSc", payload=b"\x01\x02\x03\x04"))
    style.trailing_chunks.append(Chunk(tag=b"FNRP", payload=b"hello"))
    style.trailing_bytes = b"\xde\xad"

    raw = serialize_style(style)
    reparsed = parse_style(raw)
    assert reparsed.trailing_chunks == style.trailing_chunks
    assert reparsed.trailing_bytes == b"\xde\xad"


def test_read_chunks_rejects_truncated_chunk() -> None:
    bad = b"MThd" + struct.pack(">I", 10) + b"\x00\x00"
    with pytest.raises(ValueError, match="exceeding"):
        read_chunks(bad)


def test_write_and_read_chunks_roundtrip() -> None:
    chunks = [Chunk(b"ABCD", b"123"), Chunk(b"WXYZ", b"")]
    raw = write_chunks(chunks)
    parsed, trailing = read_chunks(raw)
    assert parsed == chunks
    assert trailing == b""


# ---------------------------------------------------------------------------
# Same-Tick Sorting & Running Status
# ---------------------------------------------------------------------------


def test_same_tick_event_sorting_strict_order() -> None:
    scrambled = [
        MidiEvent(tick=100, kind="note_on", channel=9, note=36, velocity=100),
        MidiEvent(tick=100, kind="note_on", channel=9, note=38, velocity=0),  # vel=0 => Note Off
        MidiEvent(tick=100, kind="note_off", channel=9, note=42, velocity=0),
        MidiEvent(tick=100, kind="program_change", channel=9, program=16),
        MidiEvent(tick=100, kind="cc", channel=9, controller=0, value=127),
        MidiEvent(tick=100, kind="cc", channel=9, controller=32, value=0),
        MidiEvent(tick=100, kind="sysex", status=0xF0, data=b"\x7e\x7f\x09\x01\xf7"),
        MidiEvent(tick=100, kind="meta", meta_type=0x06, data=b"Main A"),
        MidiEvent(tick=100, kind="meta", meta_type=0x2F, data=b""),
    ]
    ordered = sort_events(scrambled)
    kinds = [(e.kind, e.controller, e.velocity, e.meta_type) for e in ordered]
    assert kinds == [
        ("meta", None, None, 0x06),       # Meta
        ("sysex", None, None, None),      # SysEx
        ("cc", 0, None, None),            # CC 0 (stable before CC 32)
        ("cc", 32, None, None),           # CC 32
        ("program_change", None, None, None),  # Program Change
        ("note_on", None, 0, None),       # Note On vel=0 treated as Note Off (stable order)
        ("note_off", None, 0, None),      # Note Off
        ("note_on", None, 100, None),     # Note On
        ("meta", None, None, 0x2F),       # End of Track pinned last
    ]


def test_mtrk_running_status_roundtrip() -> None:
    events = [
        MidiEvent(tick=0, kind="meta", meta_type=0x51, data=(500_000).to_bytes(3, "big")),
        MidiEvent(tick=0, kind="note_on", channel=9, note=36, velocity=100),
        MidiEvent(tick=0, kind="note_on", channel=9, note=42, velocity=90),
        MidiEvent(tick=120, kind="note_off", channel=9, note=36, velocity=64),
        MidiEvent(tick=120, kind="note_off", channel=9, note=42, velocity=64),
        MidiEvent(tick=240, kind="meta", meta_type=0x2F, data=b""),
    ]
    compact = write_mtrk(events, use_running_status=True)
    explicit = write_mtrk(events, use_running_status=False)
    assert len(compact) < len(explicit)
    assert parse_mtrk(compact) == parse_mtrk(explicit) == sort_events(events)


# ---------------------------------------------------------------------------
# CASM Encoding / Decoding & Preservation
# ---------------------------------------------------------------------------


def test_casm_ctab_27byte_roundtrip_and_unknown_subchunk_preservation() -> None:
    ctab = CtabEntry(
        source_channel=1,
        name="BassMain",
        dest_channel=10,
        editable=0,
        note_mute=0x0FFF,
        chord_mute=bytes.fromhex("03ffffffff"),
        source_root=0,
        source_chord_type=0x00,
        ntr=0,
        ntt=3,
        high_key=3,
        note_low=0,
        note_high=127,
        rtr=2,
        extra=0,
    )
    raw_ctab = ctab.encode()
    assert len(raw_ctab) == 27
    assert CtabEntry.decode(raw_ctab) == ctab

    casm = CasmChunk(
        entries=[
            CsegEntry(
                items=[
                    ("Sdec", "Main A"),
                    ("Ctab", ctab),
                    ("CtbX", RawSubChunk(tag=b"CtbX", payload=b"\xaa\xbb\xcc")),
                ]
            ),
            RawSubChunk(tag=b"UNKN", payload=b"preserve-me"),
        ],
        trailing_bytes=b"\x99",
    )
    encoded = encode_casm(casm)
    decoded = decode_casm(encoded)
    assert encode_casm(decoded) == encoded
    assert decoded.segments[0].section_names == ["Main A"]
    assert decoded.segments[0].ctabs[0] == ctab
    assert decoded.trailing_bytes == b"\x99"


def test_ctab_preserves_extra_bytes_beyond_27() -> None:
    payload = CtabEntry(name="Pad     ", source_channel=13, dest_channel=13).encode() + b"\x11\x22"
    decoded = CtabEntry.decode(payload)
    assert decoded.extra_bytes == b"\x11\x22"
    assert decoded.encode() == payload


def test_ctab_preserves_short_non_standard_payload() -> None:
    short = b"\x09\x01\x02\x03"
    decoded = CtabEntry.decode(short)
    assert not decoded.is_standard
    assert decoded.encode() == short


# ---------------------------------------------------------------------------
# Validator Tests
# ---------------------------------------------------------------------------


def test_validator_passes_clean_psr_e_2main_style_strict() -> None:
    style = _make_minimal_psr_e_style()
    data = serialize_style(style)
    issues = validate_style(style, strict=True, output_size_bytes=len(data))
    assert issues == []


def test_validator_catches_psr_e_constraints() -> None:
    bad = _make_minimal_psr_e_style(
        extra_events=[
            # Non-accompaniment channel
            MidiEvent(tick=1920, kind="note_on", channel=1, note=60, velocity=100),
            # Note in Measure 1
            MidiEvent(tick=100, kind="note_on", channel=9, note=36, velocity=100),
        ]
    )
    # Remove CC0=127 from drum Ch 10
    bad.events = [e for e in bad.events if not (e.kind == "cc" and e.channel == 9 and e.controller == 0)]
    issues = validate_style(bad, strict=True, output_size_bytes=55_000)
    codes = {i.code: i.severity for i in issues}
    assert codes["NON_ACCOMP_CHANNEL"] == "error"
    assert codes["MEASURE1_NOTES"] == "error"
    assert codes["DRUM_BANK_SELECT"] == "error"
    assert codes["SIZE_EXCEEDS_50KB"] == "warning"


# ---------------------------------------------------------------------------
# Real reference.sty Round-Trip & CLI Tests
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not REFERENCE_STY.exists(), reason="samples/reference.sty not present")
def test_reference_sty_roundtrip_json_and_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    decoded_json = tmp_path / "reference.json"
    roundtrip_sorted = tmp_path / "roundtrip.sty"
    roundtrip_exact = tmp_path / "roundtrip_exact.sty"

    # CLI inspect
    rc = cli_main(["inspect", str(REFERENCE_STY)])
    assert rc == 0
    inspect_out = capsys.readouterr().out
    assert "division=240 PPQ" in inspect_out
    assert "Fill In AA" in inspect_out
    assert "Main A" in inspect_out
    assert "Ctab (27B):" in inspect_out

    # CLI decode
    rc = cli_main(["decode", str(REFERENCE_STY), str(decoded_json)])
    assert rc == 0
    capsys.readouterr()

    # CLI encode (canonical sorted)
    rc = cli_main(["encode", str(decoded_json), str(roundtrip_sorted)])
    assert rc == 0
    capsys.readouterr()

    # CLI encode (preserving exact original order)
    rc = cli_main(["encode", "--preserve-event-order", str(decoded_json), str(roundtrip_exact)])
    assert rc == 0
    capsys.readouterr()

    # Exact-order round-trip should preserve all bytes identically!
    assert roundtrip_exact.read_bytes() == REFERENCE_STY.read_bytes()

    # Canonical sorted round-trip preserves CASM, trailing, header, and per-tick event multiset
    report = diff_styles(REFERENCE_STY, roundtrip_sorted)
    assert report.casm_bytes_identical is True
    assert report.trailing_identical is True
    assert report.semantic_tick_bag_match is True

    # JSON reload sanity
    reloaded = load_style_json(decoded_json)
    assert reloaded.header.division == 240
    assert reloaded.casm is not None
    assert len(reloaded.casm.segments) == 6
    assert sum(len(seg.ctabs) for seg in reloaded.casm.segments) == 24

    # CLI diff
    rc = cli_main(["diff", str(REFERENCE_STY), str(roundtrip_sorted)])
    assert rc == 0
    diff_out = capsys.readouterr().out
    assert "CASM bytes identical: True" in diff_out
    assert "Semantic event multiset (per tick) identical: True" in diff_out

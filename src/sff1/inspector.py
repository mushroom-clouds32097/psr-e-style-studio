"""Human-readable inspector dump for Yamaha SFF1 .sty files."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from .casm import CsegEntry, CtabEntry, RawSubChunk
from .constants import (
    CC_NAMES,
    CHORD_TYPE_NAMES,
    META_TYPE_NAMES,
    NOTE_NAMES,
    NTR_NAMES,
    NTT_NAMES,
    RTR_NAMES,
    STYLE_CHANNEL_ROLES,
    SYSEX_GM_ON,
    SYSEX_XG_ON,
)
from .model import Sff1Style, parse_style
from .validator import validate_style


def inspect_style(style: Sff1Style, *, raw_size_bytes: int | None = None) -> str:
    """Format a human-readable dump of header, Measure 1 setup, sections, channels, and CASM."""
    lines: list[str] = []
    bar_ticks = style.bar_length_ticks()
    size_label = f"{raw_size_bytes:,} bytes" if raw_size_bytes is not None else "n/a"

    lines.append("=== SFF1 STYLE INSPECT ===")
    if style.source_path:
        lines.append(f"File: {style.source_path}")
    lines.append(f"Size: {size_label}")
    lines.append(
        f"MIDI Header (MThd): format={style.header.format}, tracks={style.header.num_tracks}, "
        f"division={style.header.division} PPQ (bar length={bar_ticks} ticks)"
    )
    lines.append(f"Total MTrk events: {len(style.events)}")

    # Measure 1 setup
    lines.append("")
    lines.append(f"--- Measure 1 Setup (tick 0..{bar_ticks - 1}) ---")
    m1_events = [ev for ev in style.events if ev.tick < bar_ticks]
    if not m1_events:
        lines.append("  (no events)")
    for ev in m1_events:
        lines.append(f"  tick {ev.tick:4d}: {_format_event(ev)}")

    # Section markers
    lines.append("")
    lines.append("--- Section Markers ---")
    for tick, name in style.section_markers():
        bar_num = tick / bar_ticks + 1 if bar_ticks else 1.0
        lines.append(f"  tick {tick:6d} (bar {bar_num:5.2f}): {name!r}")

    lines.append("")
    lines.append("--- Musical Section Spans ---")
    for name, start, end in style.musical_sections():
        bars = (end - start) / bar_ticks if bar_ticks else 0.0
        lines.append(f"  {name:12s}: tick {start:6d} -> {end:6d} ({bars:4.2f} bars)")

    # Per-channel summary
    lines.append("")
    lines.append("--- Per-Channel Events ---")
    ch_stats: dict[int, Counter[str]] = {}
    ch_ticks: dict[int, list[int]] = {}
    ch_notes: dict[int, list[int]] = {}
    for ev in style.events:
        if ev.channel is None:
            continue
        ch = ev.channel
        c = ch_stats.setdefault(ch, Counter())
        ch_ticks.setdefault(ch, []).append(ev.tick)
        if ev.is_note_on_audible():
            c["note_on"] += 1
            if ev.note is not None:
                ch_notes.setdefault(ch, []).append(ev.note)
        elif ev.is_note_off_equivalent():
            c["note_off"] += 1
        elif ev.kind == "cc":
            c["cc"] += 1
        elif ev.kind == "program_change":
            c["pc"] += 1
        elif ev.kind == "pitch_bend":
            c["pb"] += 1
        else:
            c[ev.kind] += 1

    if not ch_stats:
        lines.append("  (no channel events)")
    for ch in sorted(ch_stats):
        c = ch_stats[ch]
        ticks = ch_ticks[ch]
        notes = ch_notes.get(ch, [])
        note_range = f"notes {min(notes)}..{max(notes)}" if notes else "no notes"
        role = STYLE_CHANNEL_ROLES.get(ch, "Source/Other")
        lines.append(
            f"  Ch {ch + 1:2d} (idx {ch:2d}) [{role:20s}]: "
            f"NoteOn={c['note_on']:3d}, NoteOff={c['note_off']:3d}, "
            f"CC={c['cc']:2d}, PC={c['pc']:2d}, PB={c['pb']:2d} | "
            f"{note_range} | ticks {min(ticks)}..{max(ticks)}"
        )

    # CASM dump
    lines.append("")
    lines.append("--- CASM Chunk ---")
    if style.casm is None:
        lines.append("  (missing)")
    else:
        lines.append(f"  Entries: {len(style.casm.entries)}")
        for seg_idx, entry in enumerate(style.casm.entries):
            if isinstance(entry, RawSubChunk):
                lines.append(
                    f"  [{seg_idx}] UNKNOWN sub-chunk {entry.tag_str!r} ({len(entry.payload)} bytes): "
                    f"{entry.payload.hex(' ')}"
                )
                continue
            lines.append(_format_cseg(seg_idx, entry))
        if style.casm.trailing_bytes:
            lines.append(
                f"  CASM trailing bytes ({len(style.casm.trailing_bytes)}): "
                f"{style.casm.trailing_bytes.hex(' ')}"
            )

    # Trailing chunks
    lines.append("")
    lines.append("--- Trailing Chunks ---")
    if not style.trailing_chunks and not style.trailing_bytes:
        lines.append("  (none)")
    for ch in style.trailing_chunks:
        lines.append(f"  {ch.tag_str!r} ({len(ch.payload)} bytes): {ch.payload.hex(' ')}")
    if style.trailing_bytes:
        lines.append(f"  raw trailing ({len(style.trailing_bytes)} bytes): {style.trailing_bytes.hex(' ')}")

    # Validation summary
    issues = validate_style(style, strict=False, output_size_bytes=raw_size_bytes)
    lines.append("")
    lines.append(f"--- Validation (non-strict, {len(issues)} issue(s)) ---")
    if not issues:
        lines.append("  OK")
    for issue in issues:
        lines.append(f"  {issue.format()}")

    return "\n".join(lines)


def inspect_style_file(path: str | Path) -> str:
    """Read a ``.sty`` file and return its formatted inspection dump."""
    p = Path(path)
    raw = p.read_bytes()
    style = parse_style(raw, source_path=str(p))
    return inspect_style(style, raw_size_bytes=len(raw))


def _format_cseg(idx: int, seg: CsegEntry) -> str:
    lines = [f"  [{idx}] CSEG sections={seg.section_names}"]
    for kind, value in seg.items:
        if kind == "Sdec":
            if isinstance(value, bytes):
                lines.append(f"      Sdec (raw {len(value)}B): {value.hex(' ')}")
            else:
                lines.append(f"      Sdec: {value!r}")
        elif kind == "Ctab" and isinstance(value, CtabEntry):
            lines.append(_format_ctab(value))
        elif isinstance(value, RawSubChunk):
            lines.append(
                f"      UNKNOWN {value.tag_str!r} ({len(value.payload)}B): {value.payload.hex(' ')}"
            )
    if seg.trailing_bytes:
        lines.append(f"      CSEG trailing ({len(seg.trailing_bytes)}B): {seg.trailing_bytes.hex(' ')}")
    return "\n".join(lines)


def _format_ctab(ctab: CtabEntry) -> str:
    raw = ctab.encode()
    if not ctab.is_standard:
        return f"      Ctab (non-standard {len(raw)}B): {raw.hex(' ')}"
    src_root = NOTE_NAMES[ctab.source_root] if 0 <= ctab.source_root < 12 else f"#{ctab.source_root}"
    high_key = NOTE_NAMES[ctab.high_key] if 0 <= ctab.high_key < 12 else f"#{ctab.high_key}"
    ctype = CHORD_TYPE_NAMES.get(ctab.source_chord_type, f"0x{ctab.source_chord_type:02x}")
    ntr = NTR_NAMES.get(ctab.ntr, f"0x{ctab.ntr:02x}")
    bass_on = " +BassOn" if (ctab.ntt & 0x80) else ""
    ntt_base = ctab.ntt & 0x7F
    ntt = NTT_NAMES.get(ntt_base, f"0x{ntt_base:02x}") + bass_on
    rtr = RTR_NAMES.get(ctab.rtr, f"0x{ctab.rtr:02x}")
    dest_role = STYLE_CHANNEL_ROLES.get(ctab.dest_channel, "?")
    return (
        f"      Ctab ({len(raw)}B): src=Ch{ctab.source_channel + 1:2d}({ctab.source_channel:2d}) -> "
        f"dst=Ch{ctab.dest_channel + 1:2d}({ctab.dest_channel:2d} {dest_role}) "
        f"name={ctab.name!r} edit={ctab.editable} "
        f"noteMute=0x{ctab.note_mute:04x} chordMute={ctab.chord_mute.hex()} "
        f"srcChord={src_root} {ctype}(0x{ctab.source_chord_type:02x}) "
        f"NTR={ntr} NTT={ntt} highKey={high_key} "
        f"range={ctab.note_low}..{ctab.note_high} RTR={rtr} extra=0x{ctab.extra:02x}\n"
        f"        hex: {raw.hex(' ')}"
    )


def _format_event(ev) -> str:
    if ev.kind == "meta":
        mname = META_TYPE_NAMES.get(ev.meta_type or 0, f"0x{ev.meta_type or 0:02X}")
        if ev.meta_type == 0x51 and len(ev.data) == 3:
            us = int.from_bytes(ev.data, "big")
            bpm = 60_000_000 / us if us else 0
            return f"Meta {mname}: {us} us/qn ({bpm:.2f} BPM)"
        if ev.meta_type == 0x58 and len(ev.data) == 4:
            return f"Meta {mname}: {ev.data[0]}/{2 ** ev.data[1]} (cpc={ev.data[2]}, 32nd={ev.data[3]})"
        if ev.meta_type in (0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07):
            return f"Meta {mname}: {ev.data.decode('ascii', errors='replace')!r}"
        return f"Meta {mname}: {ev.data.hex(' ')}"
    if ev.kind == "sysex":
        tag = ""
        if ev.data == SYSEX_GM_ON:
            tag = " [GM System On]"
        elif ev.data == SYSEX_XG_ON:
            tag = " [XG System On]"
        return f"SysEx 0x{ev.status or 0xF0:02X} ({len(ev.data)}B){tag}: {ev.data.hex(' ')}"
    ch = f"Ch{(ev.channel or 0) + 1:2d}"
    if ev.kind == "cc":
        cname = CC_NAMES.get(ev.controller or 0, f"CC{ev.controller}")
        return f"{ch} CC {ev.controller} ({cname}) = {ev.value}"
    if ev.kind == "program_change":
        return f"{ch} Program Change = {ev.program}"
    if ev.kind == "note_on":
        return f"{ch} Note On note={ev.note} vel={ev.velocity}"
    if ev.kind == "note_off":
        return f"{ch} Note Off note={ev.note} vel={ev.velocity}"
    return f"{ch} {ev.kind} data={ev.data.hex(' ')}"

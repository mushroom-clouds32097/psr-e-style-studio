"""Byte-level and semantic MIDI/CASM diff report between two SFF1 .sty files."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import hashlib
from pathlib import Path

from .casm import encode_casm
from .model import parse_style
from .smf import MidiEvent


@dataclass(slots=True)
class DiffReport:
    """Structured comparison between two ``.sty`` files."""

    path_a: str
    path_b: str
    size_a: int
    size_b: int
    sha256_a: str
    sha256_b: str
    bytes_identical: bool
    first_diff_offset: int | None
    differing_byte_count: int
    casm_bytes_identical: bool
    trailing_identical: bool
    semantic_exact_match: bool
    semantic_tick_bag_match: bool
    notes: list[str] = field(default_factory=list)


def diff_styles(path_a: str | Path, path_b: str | Path) -> DiffReport:
    """Compute byte-level and semantic MIDI/CASM differences between two ``.sty`` files."""
    pa, pb = Path(path_a), Path(path_b)
    raw_a = pa.read_bytes()
    raw_b = pb.read_bytes()
    style_a = parse_style(raw_a, source_path=str(pa))
    style_b = parse_style(raw_b, source_path=str(pb))

    sha_a = hashlib.sha256(raw_a).hexdigest()
    sha_b = hashlib.sha256(raw_b).hexdigest()
    bytes_identical = raw_a == raw_b

    first_diff: int | None = None
    diff_count = 0
    min_len = min(len(raw_a), len(raw_b))
    for i in range(min_len):
        if raw_a[i] != raw_b[i]:
            if first_diff is None:
                first_diff = i
            diff_count += 1
    if len(raw_a) != len(raw_b):
        if first_diff is None:
            first_diff = min_len
        diff_count += abs(len(raw_a) - len(raw_b))

    notes: list[str] = []

    # Header comparison
    if style_a.header != style_b.header:
        notes.append(f"Header differs: A={style_a.header} vs B={style_b.header}")

    # Section markers
    sec_a = style_a.section_markers()
    sec_b = style_b.section_markers()
    if sec_a != sec_b:
        notes.append(f"Section markers differ: A={sec_a} vs B={sec_b}")

    # Events exact sequence vs tick-grouped multiset
    sig_a = [_event_sig(ev) for ev in style_a.events]
    sig_b = [_event_sig(ev) for ev in style_b.events]
    semantic_exact_match = sig_a == sig_b
    semantic_tick_bag_match = Counter(sig_a) == Counter(sig_b)

    if len(sig_a) != len(sig_b):
        notes.append(f"Event count differs: A={len(sig_a)} vs B={len(sig_b)}")
    elif not semantic_exact_match:
        if semantic_tick_bag_match:
            reordered_ticks = _find_reordered_ticks(sig_a, sig_b)
            notes.append(
                f"Same-tick event ordering differs at {len(reordered_ticks)} tick(s) "
                f"(identical event multiset per tick): ticks={reordered_ticks[:10]}"
            )
            for tick in reordered_ticks[:5]:
                a_at = [s for s in sig_a if s[0] == tick]
                b_at = [s for s in sig_b if s[0] == tick]
                # Show first differing index at this tick
                diffs = [
                    f"#{idx}: A={a_at[idx][1:]} | B={b_at[idx][1:]}"
                    for idx in range(min(len(a_at), len(b_at)))
                    if a_at[idx] != b_at[idx]
                ]
                notes.append(f"  tick {tick}: {len(diffs)} slot(s) reordered (first: {diffs[0]})")
        else:
            missing_in_b = Counter(sig_a) - Counter(sig_b)
            added_in_b = Counter(sig_b) - Counter(sig_a)
            notes.append(
                f"Semantic event multiset differs: -{sum(missing_in_b.values())} removed, "
                f"+{sum(added_in_b.values())} added"
            )
            for ev, cnt in list(missing_in_b.items())[:5]:
                notes.append(f"  - ({cnt}x) {ev}")
            for ev, cnt in list(added_in_b.items())[:5]:
                notes.append(f"  + ({cnt}x) {ev}")

    # CASM comparison
    casm_bytes_a = encode_casm(style_a.casm) if style_a.casm is not None else b""
    casm_bytes_b = encode_casm(style_b.casm) if style_b.casm is not None else b""
    casm_identical = (style_a.casm is None) == (style_b.casm is None) and casm_bytes_a == casm_bytes_b
    if not casm_identical:
        notes.append(
            f"CASM differs: A={len(casm_bytes_a)} bytes vs B={len(casm_bytes_b)} bytes"
        )

    # Trailing chunks comparison
    trailing_a = [(c.tag, c.payload) for c in style_a.trailing_chunks]
    trailing_b = [(c.tag, c.payload) for c in style_b.trailing_chunks]
    trailing_identical = trailing_a == trailing_b and style_a.trailing_bytes == style_b.trailing_bytes
    if not trailing_identical:
        notes.append(
            f"Trailing data differs: A={len(trailing_a)} chunk(s)+{len(style_a.trailing_bytes)}B "
            f"vs B={len(trailing_b)} chunk(s)+{len(style_b.trailing_bytes)}B"
        )

    return DiffReport(
        path_a=str(pa),
        path_b=str(pb),
        size_a=len(raw_a),
        size_b=len(raw_b),
        sha256_a=sha_a,
        sha256_b=sha_b,
        bytes_identical=bytes_identical,
        first_diff_offset=first_diff,
        differing_byte_count=diff_count,
        casm_bytes_identical=casm_identical,
        trailing_identical=trailing_identical,
        semantic_exact_match=semantic_exact_match,
        semantic_tick_bag_match=semantic_tick_bag_match,
        notes=notes,
    )


def format_diff_report(report: DiffReport) -> str:
    """Format a ``DiffReport`` into a human-readable text report."""
    lines = [
        "=== SFF1 DIFF REPORT ===",
        f"A: {report.path_a} ({report.size_a:,} bytes, sha256={report.sha256_a[:16]}...)",
        f"B: {report.path_b} ({report.size_b:,} bytes, sha256={report.sha256_b[:16]}...)",
        f"Size delta: {report.size_b - report.size_a:+d} bytes",
        f"Bytes identical: {report.bytes_identical}",
    ]
    if not report.bytes_identical:
        offset_str = f"0x{report.first_diff_offset:x} ({report.first_diff_offset})" if report.first_diff_offset is not None else "n/a"
        lines.append(f"First differing byte offset: {offset_str}")
        lines.append(f"Total differing bytes (positional): {report.differing_byte_count:,}")
    lines.extend(
        [
            f"CASM bytes identical: {report.casm_bytes_identical}",
            f"Trailing chunks/bytes identical: {report.trailing_identical}",
            f"Semantic event sequence identical: {report.semantic_exact_match}",
            f"Semantic event multiset (per tick) identical: {report.semantic_tick_bag_match}",
        ]
    )
    if report.notes:
        lines.append("Details:")
        for note in report.notes:
            lines.append(f"  {note}")
    else:
        lines.append("Details: No semantic or structural differences.")
    return "\n".join(lines)


def _event_sig(ev: MidiEvent) -> tuple:
    if ev.kind == "meta":
        return (ev.tick, "meta", ev.meta_type, ev.data)
    if ev.kind == "sysex":
        return (ev.tick, "sysex", ev.status, ev.data)
    return (
        ev.tick,
        ev.kind,
        ev.channel,
        ev.note,
        ev.velocity,
        ev.controller,
        ev.program,
        ev.value,
        ev.data,
    )


def _find_reordered_ticks(sig_a: list[tuple], sig_b: list[tuple]) -> list[int]:
    ticks: list[int] = []
    seen: set[int] = set()
    for a, b in zip(sig_a, sig_b):
        if a != b and a[0] not in seen:
            ticks.append(a[0])
            seen.add(a[0])
    return ticks

"""Analyzer inspecting SFF1 / SFF2 (.sty, .prs, .pst, .sst, .bcs, .fps) source files."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from project.model import ACCOMP_CHANNELS, DRUM_CHANNELS, VoiceSelection
from sff1.casm import CtabEntry, Ctb2Entry
from sff1.constants import SIZE_WARNING_BYTES
from sff1.model import Sff1Style, parse_style

from .model import (
    PSRE_TARGET_SECTIONS,
    SourceChannelInfo,
    SourceSectionInfo,
    SourceStyleInfo,
)

# Heuristic GM/PSR-E replacement suggestions for common Yamaha MegaVoices / S-Series voices.
_MEGAVOICE_SUGGESTIONS: tuple[tuple[str, VoiceSelection], ...] = (
    ("bass", VoiceSelection(0, 0, 33, "Electric Bass (finger)")),
    ("dist", VoiceSelection(0, 0, 30, "Distortion Guitar")),
    ("over", VoiceSelection(0, 0, 29, "Overdriven Guitar")),
    ("sngl", VoiceSelection(0, 0, 27, "Electric Guitar (clean)")),
    ("coil", VoiceSelection(0, 0, 27, "Electric Guitar (clean)")),
    ("nyl", VoiceSelection(0, 0, 24, "Acoustic Guitar (nylon)")),
    ("stl", VoiceSelection(0, 0, 25, "Acoustic Guitar (steel)")),
    ("steel", VoiceSelection(0, 0, 25, "Acoustic Guitar (steel)")),
    ("gtr", VoiceSelection(0, 0, 27, "Electric Guitar (clean)")),
    ("brass", VoiceSelection(0, 0, 61, "Brass Section")),
)


def suggest_psre_voice(dest_ch: int, casm_name: str, msb: int, lsb: int, pc: int) -> VoiceSelection:
    """Suggest a safe GM / PSR-E voice replacement for a high-end style channel."""
    if dest_ch in DRUM_CHANNELS:
        # Remap high Tyros/Genos Revo kits (>48) down to Rock Kit (16) or Standard Kit (0)
        if pc >= 80:
            return VoiceSelection(127, 0, 16, "Rock Kit")
        if pc > 48:
            return VoiceSelection(127, 0, 0, "Standard Kit 1")
        return VoiceSelection(127, 0, pc, f"Drum Kit #{pc}")

    if msb == 8:  # Yamaha MegaVoice bank
        low = casm_name.lower()
        for key, vs in _MEGAVOICE_SUGGESTIONS:
            if key in low:
                return VoiceSelection(vs.bank_msb, vs.bank_lsb, vs.program, vs.name)
        if dest_ch == 10:
            return VoiceSelection(0, 0, 33, "Electric Bass (finger)")
        return VoiceSelection(0, 0, 27, "Electric Guitar (clean)")

    if lsb >= 112:  # S-Series / Panel / Live! / Sweet! / Cool! bank -> GM base bank
        return VoiceSelection(0, 0, pc, f"GM Voice PC {pc}")

    if msb == 0 and lsb == 0:
        return VoiceSelection(0, 0, pc, f"GM Voice PC {pc}")

    return VoiceSelection(0, 0, pc, f"GM Fallback PC {pc}")


def default_section_mapping(available: list[str]) -> dict[str, str | None]:
    """Choose sensible default mappings from 4-main / multi-intro styles into 6 PSR-E slots."""
    avail_set = set(available)

    def pick(*candidates: str) -> str | None:
        for cand in candidates:
            if cand in avail_set:
                return cand
        return None

    return {
        "Intro A": pick("Intro A", "Intro B", "Intro C"),
        "Main A": pick("Main A", "Main B"),
        "Fill In AA": pick("Fill In AA", "Fill In BA", "Break"),
        "Main B": pick("Main C", "Main B", "Main D", "Main A"),
        "Fill In BB": pick("Fill In CC", "Fill In BB", "Fill In DD", "Break"),
        "Ending A": pick("Ending A", "Ending B", "Ending C"),
    }


def analyze_style(path: str | Path) -> tuple[Sff1Style, SourceStyleInfo]:
    """Parse and inspect a source SFF1 or SFF2 style file."""
    p = Path(path)
    raw = p.read_bytes()
    style = parse_style(raw, source_path=str(p))

    markers = style.section_markers()
    marker_names = [m for _, m in markers]
    sff_format = "SFF2" if "SFF2" in marker_names else "SFF1"

    bar_ticks = style.bar_length_ticks()
    tempo_bpm = 120.0
    ts_num, ts_pow = 4, 2
    for ev in style.events:
        if ev.tick == 0 and ev.kind == "meta":
            if ev.meta_type == 0x51:
                us = ev.tempo_us_per_qn()
                if us:
                    tempo_bpm = round(60_000_000 / us, 2)
            elif ev.meta_type == 0x58:
                ts = ev.time_signature()
                if ts:
                    ts_num, ts_pow = ts[0], ts[1]

    # Collect CASM info across all CSEG segments
    has_ctb2 = False
    has_guitar_ntr = False
    src_to_dst_global: dict[int, int] = {}
    dst_sources: dict[int, set[int]] = defaultdict(set)
    dst_names: dict[int, str] = {}
    dst_guitar: dict[int, bool] = defaultdict(bool)

    casm_by_section: dict[str, dict[int, int]] = {}
    if style.casm is not None:
        for seg in style.casm.segments:
            sec_map: dict[int, int] = {}
            for ct in seg.ctabs:
                if ct.is_standard and ct.dest_channel in ACCOMP_CHANNELS:
                    sec_map[ct.source_channel] = ct.dest_channel
                    src_to_dst_global.setdefault(ct.source_channel, ct.dest_channel)
                    dst_sources[ct.dest_channel].add(ct.source_channel)
                    dst_names.setdefault(ct.dest_channel, ct.name.strip())
            for c2 in seg.ctb2s:
                has_ctb2 = True
                if c2.is_standard and c2.dest_channel in ACCOMP_CHANNELS:
                    sec_map[c2.source_channel] = c2.dest_channel
                    src_to_dst_global.setdefault(c2.source_channel, c2.dest_channel)
                    dst_sources[c2.dest_channel].add(c2.source_channel)
                    dst_names.setdefault(c2.dest_channel, c2.name.strip())
                    if c2.uses_guitar_ntr:
                        has_guitar_ntr = True
                        dst_guitar[c2.dest_channel] = True
            for sname in seg.section_names:
                casm_by_section[sname] = sec_map

    # Gather raw channel bank/PC/mixer stats
    ch_bank: dict[int, dict[int, int]] = defaultdict(dict)
    ch_pc: dict[int, int] = {}
    ch_mixer: dict[int, dict[int, int]] = defaultdict(dict)
    for ev in style.events:
        if ev.channel is None or ev.tick >= bar_ticks * 2:
            continue
        if ev.kind == "cc":
            if ev.controller in (0, 32):
                ch_bank[ev.channel][ev.controller] = ev.value or 0
            elif ev.controller in (7, 10, 91, 93):
                ch_mixer[ev.channel][ev.controller] = ev.value or 0
        elif ev.kind == "program_change" and ev.channel not in ch_pc:
            ch_pc[ev.channel] = ev.program or 0

    # Sections summary
    sections: list[SourceSectionInfo] = []
    dst_notes: dict[int, int] = defaultdict(int)
    dst_vel_min: dict[int, int] = {}
    dst_vel_max: dict[int, int] = {}
    for sname, start, end in style.musical_sections():
        sec_map = casm_by_section.get(sname, src_to_dst_global)
        ncount = 0
        for ev in style.events:
            if start <= ev.tick < end and ev.is_note_on_audible() and ev.channel is not None:
                ncount += 1
                dst = sec_map.get(ev.channel, ev.channel if ev.channel in ACCOMP_CHANNELS else None)
                if dst in ACCOMP_CHANNELS:
                    dst_notes[dst] += 1
                    v = ev.velocity or 1
                    dst_vel_min[dst] = min(dst_vel_min.get(dst, v), v)
                    dst_vel_max[dst] = max(dst_vel_max.get(dst, v), v)
        bars = round((end - start) / bar_ticks, 2) if bar_ticks else 1.0
        sections.append(SourceSectionInfo(sname, start, end, bars, ncount))

    # Build destination channel info map
    channels: dict[int, SourceChannelInfo] = {}
    for dst in ACCOMP_CHANNELS:
        srcs = sorted(dst_sources.get(dst, set()))
        if not srcs and dst_notes.get(dst, 0) == 0:
            continue
        # Pick primary source channel (prefer matching dst if present)
        primary = dst if dst in srcs else (srcs[0] if srcs else dst)
        bank = ch_bank.get(primary, {})
        msb = bank.get(0, 127 if dst in DRUM_CHANNELS else 0)
        lsb = bank.get(32, 0)
        pc = ch_pc.get(primary, 0)
        mx = ch_mixer.get(primary, {})
        cname = dst_names.get(dst, f"Ch {dst + 1}")
        is_mega = (dst not in DRUM_CHANNELS) and (msb == 8)
        is_s_voice = (dst not in DRUM_CHANNELS) and (lsb >= 112)
        is_high_kit = (dst in DRUM_CHANNELS) and (pc > 48)
        channels[dst] = SourceChannelInfo(
            dest_channel=dst,
            casm_name=cname,
            source_channels=srcs or [primary],
            bank_msb=msb,
            bank_lsb=lsb,
            program=pc,
            note_count=dst_notes.get(dst, 0),
            min_velocity=dst_vel_min.get(dst, 0),
            max_velocity=dst_vel_max.get(dst, 0),
            volume=mx.get(7, 100),
            pan=mx.get(10, 64),
            reverb=mx.get(91, 40),
            chorus=mx.get(93, 0),
            is_megavoice=is_mega,
            is_s_series_voice=is_s_voice,
            is_high_drum_kit=is_high_kit,
            uses_guitar_ntr=dst_guitar.get(dst, False),
            suggested_voice=suggest_psre_voice(dst, cname, msb, lsb, pc),
        )

    ots_bytes = sum(len(ch.payload) for ch in style.trailing_chunks if ch.tag == b"OTSc")
    trailing_names = [ch.tag_str for ch in style.trailing_chunks]

    warnings: list[str] = []
    if sff_format == "SFF2":
        warnings.append("Source is SFF2 (SFF GE) — must be down-converted to SFF1 for PSR-E keyboards.")
    if has_ctb2:
        warnings.append("Contains SFF2 Ctb2 extended CASM tables — will convert MID range rules to 27B Ctab.")
    if has_guitar_ntr:
        warnings.append("Contains SFF2 Guitar NTR (0x02) — will convert to SFF1 Root Fixed + Chord NTT.")
    mega_chs = [f"Ch {ch + 1} ({info.casm_name})" for ch, info in sorted(channels.items()) if info.is_megavoice]
    if mega_chs:
        warnings.append("MegaVoice tracks detected (Bank MSB=8): " + ", ".join(mega_chs))
    high_kits = [f"Ch {ch + 1} (Kit {info.program})" for ch, info in sorted(channels.items()) if info.is_high_drum_kit]
    if high_kits:
        warnings.append("High-end drum kit detected (may not exist on PSR-E): " + ", ".join(high_kits))
    if len(raw) > SIZE_WARNING_BYTES:
        warnings.append(
            f"Source size ({len(raw) / 1024:.1f} KB) exceeds typical ~50 KB PSR-E limit "
            f"(OTSc alone is {ots_bytes / 1024:.1f} KB)."
        )

    info = SourceStyleInfo(
        source_path=str(p),
        file_size_bytes=len(raw),
        sff_format=sff_format,
        division=style.header.division,
        tempo_bpm=tempo_bpm,
        time_sig_num=ts_num,
        time_sig_denom_pow=ts_pow,
        bar_ticks=bar_ticks,
        has_ctb2=has_ctb2,
        has_guitar_ntr=has_guitar_ntr,
        ots_size_bytes=ots_bytes,
        trailing_chunk_names=trailing_names,
        sections=sections,
        channels=channels,
        warnings=warnings,
    )
    return style, info

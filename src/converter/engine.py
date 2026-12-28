"""Core SFF2 / 4-main SFF1 -> PSR-E 2-main SFF1 conversion engine."""

from __future__ import annotations

from collections import defaultdict

from project.model import ACCOMP_CHANNELS, DRUM_CHANNELS
from sff1.casm import CasmChunk, CsegEntry, CtabEntry, Ctb2Entry
from sff1.constants import SYSEX_GM_ON, SYSEX_XG_ON
from sff1.model import Sff1Style
from sff1.smf import MidiEvent, MidiHeader, sort_events, ticks_per_bar

from .analyzer import default_section_mapping
from .model import ConversionOptions, PSRE_TARGET_SECTIONS, SourceStyleInfo


def _normalize_megavoice_velocity(vel: int, mode: str) -> int | None:
    if mode == "keep":
        return vel
    if mode == "drop_low":
        # MegaVoices often trigger fret noise / mutes / slides at very low velocities.
        return None if vel < 32 else min(115, vel)
    # "normalize": compress articulation spikes into a smooth musical dynamic range.
    if vel < 24:
        return None
    return max(60, min(112, int(60 + (vel / 127.0) * 52)))


def convert_to_psre(
    source: Sff1Style,
    info: SourceStyleInfo,
    options: ConversionOptions | None = None,
) -> tuple[Sff1Style, list[str]]:
    """Convert a source SFF1/SFF2 multi-main style into a strict PSR-E 2-main SFF1 style."""
    opts = options or ConversionOptions()
    available_names = [s.name for s in info.sections]
    sec_map = opts.section_map or default_section_mapping(available_names)
    src_sections_by_name = {s.name: s for s in info.sections}
    log: list[str] = []

    src_div = source.header.division
    dst_div = opts.target_ppq if opts.target_ppq and opts.target_ppq > 0 else src_div
    tick_scale = dst_div / src_div
    bar_ticks_dst = ticks_per_bar(dst_div, info.time_sig_num, info.time_sig_denom_pow)
    us_per_qn = int(round(60_000_000 / max(20.0, min(300.0, info.tempo_bpm))))

    # Build lookup of section -> {source_channel: CtabEntry | Ctb2Entry}
    casm_by_section: dict[str, dict[int, CtabEntry | Ctb2Entry]] = {}
    global_map: dict[int, CtabEntry | Ctb2Entry] = {}
    if source.casm is not None:
        for seg in source.casm.segments:
            local: dict[int, CtabEntry | Ctb2Entry] = {}
            for ct in seg.ctabs:
                if ct.is_standard and ct.dest_channel in ACCOMP_CHANNELS:
                    local[ct.source_channel] = ct
                    global_map.setdefault(ct.source_channel, ct)
            for c2 in seg.ctb2s:
                if c2.is_standard and c2.dest_channel in ACCOMP_CHANNELS:
                    local[c2.source_channel] = c2
                    global_map.setdefault(c2.source_channel, c2)
            for sname in seg.section_names:
                casm_by_section[sname] = local

    log.append(f"Format: {info.sff_format} -> SFF1 | PPQ: {src_div} -> {dst_div} | Tempo: {info.tempo_bpm:.1f} BPM")

    # Measure 1 initialization (strict SFF1 + SInt + GM/XG On + Ch 9-16 voices/mixer)
    events: list[MidiEvent] = [
        MidiEvent(
            tick=0,
            kind="meta",
            meta_type=0x58,
            data=bytes([info.time_sig_num, info.time_sig_denom_pow, 24, 8]),
        ),
        MidiEvent(tick=0, kind="meta", meta_type=0x51, data=us_per_qn.to_bytes(3, "big")),
        MidiEvent(tick=0, kind="meta", meta_type=0x02, data=b"PSR-E Style Studio"),
        MidiEvent(tick=0, kind="meta", meta_type=0x03, data=info.source_path.encode("ascii", errors="replace")[:32]),
        MidiEvent(tick=0, kind="meta", meta_type=0x06, data=b"SFF1"),
        MidiEvent(tick=0, kind="meta", meta_type=0x06, data=b"SInt"),
        MidiEvent(tick=0, kind="sysex", status=0xF0, data=SYSEX_GM_ON),
        MidiEvent(tick=min(20, max(1, bar_ticks_dst // 24)), kind="sysex", status=0xF0, data=SYSEX_XG_ON),
    ]

    setup_tick = min(40, max(2, bar_ticks_dst // 12))
    mixer_tick = min(50, max(3, bar_ticks_dst // 10))
    mega_channels: set[int] = set()
    muted_channels = set(opts.muted_channels)
    for dst_ch in ACCOMP_CHANNELS:
        ch_info = info.channels.get(dst_ch)
        if ch_info is None:
            continue
        if dst_ch in muted_channels:
            log.append(f"Muted (excluded from .sty): Ch {dst_ch + 1} ({ch_info.casm_name})")
            continue
        if ch_info.is_megavoice:
            mega_channels.add(dst_ch)
        voice = opts.voice_overrides.get(dst_ch, ch_info.suggested_voice)
        msb = 127 if dst_ch in DRUM_CHANNELS else voice.bank_msb
        lsb = 0 if dst_ch in DRUM_CHANNELS else voice.bank_lsb
        events.append(MidiEvent(tick=setup_tick, kind="cc", channel=dst_ch, controller=0, value=msb))
        events.append(MidiEvent(tick=setup_tick, kind="cc", channel=dst_ch, controller=32, value=lsb))
        events.append(MidiEvent(tick=setup_tick, kind="program_change", channel=dst_ch, program=voice.program))
        events.append(MidiEvent(tick=mixer_tick, kind="cc", channel=dst_ch, controller=7, value=ch_info.volume))
        events.append(MidiEvent(tick=mixer_tick, kind="cc", channel=dst_ch, controller=10, value=ch_info.pan))
        events.append(MidiEvent(tick=mixer_tick, kind="cc", channel=dst_ch, controller=91, value=ch_info.reverb))
        events.append(MidiEvent(tick=mixer_tick, kind="cc", channel=dst_ch, controller=93, value=ch_info.chorus))
        if voice.bank_msb != ch_info.bank_msb or voice.bank_lsb != ch_info.bank_lsb or voice.program != ch_info.program:
            log.append(
                f"Voice remap Ch {dst_ch + 1}: {ch_info.bank_msb}/{ch_info.bank_lsb}/{ch_info.program} "
                f"-> {msb}/{lsb}/{voice.program} ({voice.name})"
            )

    # Convert mapped sections into PSR-E 2-main slots starting at Measure 2
    cseg_entries: list[CsegEntry] = []
    cursor = bar_ticks_dst
    dropped_notes = 0
    guitar_converted = 0

    for target_name in PSRE_TARGET_SECTIONS:
        src_name = sec_map.get(target_name)
        events.append(
            MidiEvent(tick=cursor, kind="meta", meta_type=0x06, data=target_name.encode("ascii"))
        )
        if not src_name or src_name not in src_sections_by_name:
            log.append(f"Section {target_name}: (empty)")
            cseg_entries.append(CsegEntry(items=[("Sdec", target_name)]))
            cursor += bar_ticks_dst
            continue

        sinfo = src_sections_by_name[src_name]
        sec_len_dst = max(bar_ticks_dst, int(round((sinfo.end_tick - sinfo.start_tick) * tick_scale)))
        sec_casm = casm_by_section.get(src_name, global_map)
        used_dst_channels: set[int] = set()
        open_notes: dict[tuple[int, int], int] = defaultdict(int)
        kept_notes = 0

        for ev in source.events:
            if ev.tick < sinfo.start_tick or ev.tick >= sinfo.end_tick:
                continue
            if ev.kind == "meta":
                continue  # skip source markers/text/tempo overrides inside sections
            if ev.kind == "sysex":
                if opts.strip_panel_sysex:
                    continue
                new_t = cursor + int(round((ev.tick - sinfo.start_tick) * tick_scale))
                events.append(MidiEvent(tick=new_t, kind="sysex", status=ev.status, data=ev.data))
                continue
            if ev.channel is None:
                continue

            entry = sec_casm.get(ev.channel) or global_map.get(ev.channel)
            if entry is not None:
                dst_ch = entry.dest_channel
            elif ev.channel in ACCOMP_CHANNELS:
                dst_ch = ev.channel
            else:
                continue
            if dst_ch not in ACCOMP_CHANNELS or dst_ch in muted_channels:
                continue

            new_t = cursor + int(round((ev.tick - sinfo.start_tick) * tick_scale))
            new_t = min(cursor + sec_len_dst - 1, max(cursor, new_t))

            if ev.is_note_on_audible():
                vel = ev.velocity or 90
                if dst_ch in mega_channels:
                    adj = _normalize_megavoice_velocity(vel, opts.mega_velocity_mode)
                    if adj is None:
                        dropped_notes += 1
                        continue
                    vel = adj
                events.append(
                    MidiEvent(tick=new_t, kind="note_on", channel=dst_ch, note=ev.note, velocity=vel)
                )
                open_notes[(dst_ch, ev.note or 0)] += 1
                used_dst_channels.add(dst_ch)
                kept_notes += 1
            elif ev.is_note_off_equivalent():
                key = (dst_ch, ev.note or 0)
                if open_notes.get(key, 0) > 0:
                    open_notes[key] -= 1
                    events.append(
                        MidiEvent(tick=new_t, kind="note_off", channel=dst_ch, note=ev.note, velocity=0)
                    )
            elif ev.kind == "pitch_bend":
                events.append(
                    MidiEvent(tick=new_t, kind="pitch_bend", channel=dst_ch, value=ev.value or 0)
                )

        # Close any hanging notes right at section boundary
        for (dst_ch, note_num), count in open_notes.items():
            for _ in range(count):
                events.append(
                    MidiEvent(tick=cursor + sec_len_dst, kind="note_off", channel=dst_ch, note=note_num, velocity=0)
                )

        # Build strict 27-byte SFF1 Ctab entries for each destination channel used in this section
        dst_to_entry: dict[int, CtabEntry] = {}
        for src_ch, entry in sec_casm.items():
            dst_ch = entry.dest_channel
            if dst_ch not in used_dst_channels or dst_ch in dst_to_entry:
                continue
            if isinstance(entry, Ctb2Entry):
                if entry.uses_guitar_ntr:
                    guitar_converted += 1
                dst_to_entry[dst_ch] = entry.to_sff1_ctab(
                    source_channel=dst_ch,
                    dest_channel=dst_ch,
                    convert_guitar_ntr=opts.convert_guitar_ntr,
                )
            elif isinstance(entry, CtabEntry):
                dst_to_entry[dst_ch] = CtabEntry(
                    source_channel=dst_ch,
                    name=entry.name[:8].ljust(8, " "),
                    dest_channel=dst_ch,
                    editable=0,
                    note_mute=entry.note_mute,
                    chord_mute=entry.chord_mute,
                    source_root=entry.source_root % 12,
                    source_chord_type=entry.source_chord_type,
                    ntr=1 if dst_ch in DRUM_CHANNELS else (entry.ntr if entry.ntr in (0, 1) else 1),
                    ntt=0 if dst_ch in DRUM_CHANNELS else (entry.ntt & 0x7F if (entry.ntt & 0x7F) <= 5 else 2),
                    high_key=entry.high_key % 12,
                    note_low=entry.note_low,
                    note_high=max(entry.note_low, entry.note_high),
                    rtr=entry.rtr if 0 <= entry.rtr <= 5 else 1,
                    extra=0,
                )
        for dst_ch in sorted(used_dst_channels):
            if dst_ch not in dst_to_entry:
                dst_to_entry[dst_ch] = CtabEntry(
                    source_channel=dst_ch,
                    name="Drum    " if dst_ch in DRUM_CHANNELS else f"Ch{dst_ch + 1:<6}",
                    dest_channel=dst_ch,
                    ntr=1 if dst_ch in DRUM_CHANNELS else 0,
                    ntt=0 if dst_ch in DRUM_CHANNELS else (3 if dst_ch == 10 else 2),
                    high_key=7,
                    chord_mute=bytes.fromhex("07ffffffff" if dst_ch in DRUM_CHANNELS else "03ffffffff"),
                )

        cseg_items: list[tuple[str, str | bytes | CtabEntry]] = [("Sdec", target_name)]
        for dst_ch in sorted(dst_to_entry):
            cseg_items.append(("Ctab", dst_to_entry[dst_ch]))
        cseg_entries.append(CsegEntry(items=cseg_items))

        bars_out = sec_len_dst / bar_ticks_dst
        log.append(f"Section {target_name:10s} <- {src_name:10s} ({bars_out:.1f} bars, {kept_notes} notes)")
        cursor += sec_len_dst

    events.append(MidiEvent(tick=cursor, kind="meta", meta_type=0x2F, data=b""))
    if guitar_converted:
        log.append(f"Converted {guitar_converted} SFF2 Guitar NTR block(s) -> SFF1 Root Fixed + Chord NTT.")
    if dropped_notes:
        log.append(f"Cleaned {dropped_notes} low-velocity MegaVoice trigger note(s) (mode={opts.mega_velocity_mode}).")
    if opts.strip_extra_chunks and info.trailing_chunk_names:
        log.append(
            f"Stripped extra chunk(s): {', '.join(info.trailing_chunk_names)} "
            f"(saved {info.ots_size_bytes:,}B OTSc)."
        )

    out_style = Sff1Style(
        header=MidiHeader(format=0, num_tracks=1, division=dst_div),
        events=sort_events(events),
        casm=CasmChunk(entries=cseg_entries),
        trailing_chunks=[] if opts.strip_extra_chunks else list(source.trailing_chunks),
        trailing_bytes=b"" if opts.strip_extra_chunks else source.trailing_bytes,
    )
    return out_style, log

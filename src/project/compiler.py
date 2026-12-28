"""Compiler and importer between editable StyleProject and binary Sff1Style."""

from __future__ import annotations

from collections import defaultdict

from sff1.casm import CasmChunk, CsegEntry, CtabEntry
from sff1.constants import SYSEX_GM_ON, SYSEX_XG_ON
from sff1.model import Sff1Style
from sff1.smf import MidiEvent, MidiHeader, sort_events

from .model import (
    ACCOMP_CHANNELS,
    DRUM_CHANNELS,
    CasmRule,
    ChannelConfig,
    MixerSettings,
    NoteEvent,
    Section,
    SectionTrack,
    StyleProject,
    VoiceSelection,
    default_casm_rule,
    default_channel_config,
)


def project_to_sff1(project: StyleProject) -> Sff1Style:
    """Compile a ``StyleProject`` into a strict PSR-E SFF1 ``Sff1Style``.

    Emits:
        - Measure 1 initialization (TimeSig, Tempo, Copyright, TrackName,
          ``SFF1`` / ``SInt`` markers, GM System On, XG System On, Bank MSB/LSB,
          Program Change, mixer CCs 7/10/91/93 for all 8 accompaniment channels).
        - Drum bank select enforced as ``CC 0=127, CC 32=0`` on Ch 9-10.
        - Musical notes starting strictly at Measure 2 (bar length ticks).
        - One ``CSEG`` per section with 27-byte ``Ctab`` entries.
    """
    if not project.sections:
        raise ValueError("StyleProject must contain at least one section before export")

    bar_ticks = project.bar_length_ticks()
    us_per_qn = int(round(60_000_000 / project.tempo_bpm))

    events: list[MidiEvent] = [
        MidiEvent(
            tick=0,
            kind="meta",
            meta_type=0x58,
            data=bytes([project.time_sig_num, project.time_sig_denom_pow, 24, 8]),
        ),
        MidiEvent(tick=0, kind="meta", meta_type=0x51, data=us_per_qn.to_bytes(3, "big")),
        MidiEvent(
            tick=0,
            kind="meta",
            meta_type=0x02,
            data=project.copyright_text.encode("ascii", errors="replace"),
        ),
        MidiEvent(
            tick=0,
            kind="meta",
            meta_type=0x03,
            data=project.name.encode("ascii", errors="replace"),
        ),
        MidiEvent(tick=0, kind="meta", meta_type=0x06, data=b"SFF1"),
        MidiEvent(tick=0, kind="meta", meta_type=0x06, data=b"SInt"),
        MidiEvent(tick=0, kind="sysex", status=0xF0, data=SYSEX_GM_ON),
        MidiEvent(tick=min(20, max(1, bar_ticks // 24)), kind="sysex", status=0xF0, data=SYSEX_XG_ON),
    ]

    setup_tick = min(40, max(2, bar_ticks // 12))
    mixer_tick = min(50, max(3, bar_ticks // 10))
    for ch in ACCOMP_CHANNELS:
        cfg = project.channels[ch]
        msb = 127 if ch in DRUM_CHANNELS else cfg.voice.bank_msb
        lsb = 0 if ch in DRUM_CHANNELS else cfg.voice.bank_lsb
        events.append(MidiEvent(tick=setup_tick, kind="cc", channel=ch, controller=0, value=msb))
        events.append(MidiEvent(tick=setup_tick, kind="cc", channel=ch, controller=32, value=lsb))
        events.append(
            MidiEvent(tick=setup_tick, kind="program_change", channel=ch, program=cfg.voice.program)
        )
        events.append(MidiEvent(tick=mixer_tick, kind="cc", channel=ch, controller=7, value=cfg.mixer.volume))
        events.append(MidiEvent(tick=mixer_tick, kind="cc", channel=ch, controller=10, value=cfg.mixer.pan))
        events.append(MidiEvent(tick=mixer_tick, kind="cc", channel=ch, controller=91, value=cfg.mixer.reverb))
        events.append(MidiEvent(tick=mixer_tick, kind="cc", channel=ch, controller=93, value=cfg.mixer.chorus))

    cseg_entries: list[CsegEntry] = []
    cursor = bar_ticks  # Measure 2 start

    for section in project.sections:
        sec_len = project.section_length_ticks(section)
        events.append(
            MidiEvent(
                tick=cursor,
                kind="meta",
                meta_type=0x06,
                data=section.name.encode("ascii", errors="replace"),
            )
        )

        cseg_items: list[tuple[str, str | bytes | CtabEntry]] = [("Sdec", section.name)]
        for ch in ACCOMP_CHANNELS:
            track = section.tracks[ch]
            if not track.notes:
                continue
            for n in track.notes:
                start = cursor + n.tick
                if start >= cursor + sec_len:
                    continue
                end = min(cursor + sec_len, start + n.length)
                if end <= start:
                    end = min(cursor + sec_len, start + 1)
                events.append(
                    MidiEvent(tick=start, kind="note_on", channel=ch, note=n.note, velocity=n.velocity)
                )
                events.append(
                    MidiEvent(tick=end, kind="note_off", channel=ch, note=n.note, velocity=0)
                )

            rule = track.casm
            chord_mute = bytes.fromhex(rule.chord_mute_hex)
            cseg_items.append(
                (
                    "Ctab",
                    CtabEntry(
                        source_channel=ch,
                        name=rule.name[:8].ljust(8, " "),
                        dest_channel=ch,
                        editable=rule.editable,
                        note_mute=rule.note_mute,
                        chord_mute=chord_mute,
                        source_root=rule.source_root,
                        source_chord_type=rule.source_chord_type,
                        ntr=rule.ntr,
                        ntt=rule.ntt,
                        high_key=rule.high_key,
                        note_low=rule.note_low,
                        note_high=rule.note_high,
                        rtr=rule.rtr,
                        extra=rule.extra,
                    ),
                )
            )

        cseg_entries.append(CsegEntry(items=cseg_items))
        cursor += sec_len

    events.append(MidiEvent(tick=cursor, kind="meta", meta_type=0x2F, data=b""))
    sorted_events = sort_events(events)

    return Sff1Style(
        header=MidiHeader(format=0, num_tracks=1, division=project.division),
        events=sorted_events,
        casm=CasmChunk(entries=cseg_entries),
    )


def sff1_to_project(style: Sff1Style, *, name: str | None = None) -> StyleProject:
    """Import an ``Sff1Style`` into an editable ``StyleProject`` on Ch 9-16.

    Legacy styles that store events on Ch 1-8 and remap them via ``CASM``
    ``dest_channel`` (such as ``samples/reference.sty``) are automatically
    remapped onto their destination accompaniment channels ``8..15``.
    """
    division = style.header.division
    tempo_bpm = 120.0
    ts_num, ts_pow = 4, 2
    proj_name = name or "Imported Style"
    copyright_text = "PSR-E Style Composer"

    for ev in style.events:
        if ev.tick == 0 and ev.kind == "meta":
            if ev.meta_type == 0x51:
                us = ev.tempo_us_per_qn()
                if us and us > 0:
                    tempo_bpm = round(60_000_000 / us, 2)
            elif ev.meta_type == 0x58:
                ts = ev.time_signature()
                if ts:
                    ts_num, ts_pow = ts[0], ts[1]
            elif ev.meta_type == 0x03 and name is None:
                decoded = ev.data.decode("ascii", errors="replace").strip()
                if decoded:
                    proj_name = decoded
            elif ev.meta_type == 0x02:
                copyright_text = ev.data.decode("ascii", errors="replace").strip() or copyright_text

    # Build global source->dest channel map from CASM (supports both SFF1 Ctab and SFF2 Ctb2).
    global_src_to_dst: dict[int, int] = {}
    casm_by_section: dict[str, dict[int, CtabEntry]] = {}
    if style.casm is not None:
        for seg in style.casm.segments:
            sec_map: dict[int, CtabEntry] = {}
            for ct in seg.ctabs:
                if ct.is_standard:
                    sec_map[ct.source_channel] = ct
                    if ct.dest_channel in ACCOMP_CHANNELS:
                        global_src_to_dst.setdefault(ct.source_channel, ct.dest_channel)
            for c2 in seg.ctb2s:
                if c2.is_standard:
                    converted = c2.to_sff1_ctab(convert_guitar_ntr=True)
                    sec_map[converted.source_channel] = converted
                    if converted.dest_channel in ACCOMP_CHANNELS:
                        global_src_to_dst.setdefault(converted.source_channel, converted.dest_channel)
            for sname in seg.section_names:
                casm_by_section[sname] = sec_map

    channels: dict[int, ChannelConfig] = {ch: default_channel_config(ch) for ch in ACCOMP_CHANNELS}
    bar_ticks = style.bar_length_ticks()
    for ev in style.events:
        if ev.tick >= bar_ticks or ev.channel is None:
            continue
        dst = ev.channel if ev.channel in ACCOMP_CHANNELS else global_src_to_dst.get(ev.channel)
        if dst not in ACCOMP_CHANNELS:
            continue
        cfg = channels[dst]
        if ev.kind == "cc":
            if ev.controller == 0:
                cfg.voice.bank_msb = ev.value or 0
            elif ev.controller == 32:
                cfg.voice.bank_lsb = ev.value or 0
            elif ev.controller == 7:
                cfg.mixer.volume = ev.value or 0
            elif ev.controller == 10:
                cfg.mixer.pan = ev.value or 0
            elif ev.controller == 91:
                cfg.mixer.reverb = ev.value or 0
            elif ev.controller == 93:
                cfg.mixer.chorus = ev.value or 0
        elif ev.kind == "program_change":
            cfg.voice.program = ev.program or 0

    sections: list[Section] = []
    for sec_name, start_tick, end_tick in style.musical_sections():
        length_ticks = max(bar_ticks, end_tick - start_tick)
        bars = max(1, round(length_ticks / bar_ticks))
        sec_ctabs = casm_by_section.get(sec_name, {})
        sec_tracks: dict[int, SectionTrack] = {}
        for ch in ACCOMP_CHANNELS:
            sec_tracks[ch] = SectionTrack(channel=ch, casm=default_casm_rule(ch), notes=[])

        for src_ch, ct in sec_ctabs.items():
            dst_ch = ct.dest_channel if ct.dest_channel in ACCOMP_CHANNELS else src_ch
            if dst_ch in ACCOMP_CHANNELS:
                sec_tracks[dst_ch].casm = CasmRule(
                    name=ct.name,
                    source_root=ct.source_root,
                    source_chord_type=ct.source_chord_type,
                    ntr=ct.ntr,
                    ntt=ct.ntt,
                    rtr=ct.rtr,
                    high_key=ct.high_key,
                    note_low=ct.note_low,
                    note_high=ct.note_high,
                    note_mute=ct.note_mute,
                    chord_mute_hex=ct.chord_mute.hex(" "),
                    editable=ct.editable,
                    extra=ct.extra,
                )

        # Pair Note On / Note Off within [start_tick, end_tick)
        open_notes: dict[tuple[int, int], list[tuple[int, int]]] = defaultdict(list)
        for ev in style.events:
            if ev.tick < start_tick or ev.tick > end_tick:
                continue
            if ev.channel is None or ev.note is None:
                continue
            ct = sec_ctabs.get(ev.channel)
            if ct is not None and ct.dest_channel in ACCOMP_CHANNELS:
                dst_ch = ct.dest_channel
            elif ev.channel in ACCOMP_CHANNELS:
                dst_ch = ev.channel
            else:
                dst_ch = global_src_to_dst.get(ev.channel)
            if dst_ch not in ACCOMP_CHANNELS:
                continue

            if ev.is_note_on_audible() and ev.tick < end_tick:
                open_notes[(dst_ch, ev.note)].append((ev.tick, ev.velocity or 100))
            elif ev.is_note_off_equivalent():
                stack = open_notes.get((dst_ch, ev.note))
                if stack:
                    on_tick, vel = stack.pop(0)
                    dur = max(1, ev.tick - on_tick)
                    sec_tracks[dst_ch].notes.append(
                        NoteEvent(tick=on_tick - start_tick, length=dur, note=ev.note, velocity=vel)
                    )

        # Close any hanging notes at section end
        for (dst_ch, note), stack in open_notes.items():
            for on_tick, vel in stack:
                dur = max(1, end_tick - on_tick)
                sec_tracks[dst_ch].notes.append(
                    NoteEvent(tick=on_tick - start_tick, length=dur, note=note, velocity=vel)
                )

        for tr in sec_tracks.values():
            tr.notes.sort(key=lambda n: (n.tick, n.note))
        sections.append(Section(name=sec_name, bars=bars, tracks=sec_tracks))

    return StyleProject(
        name=proj_name,
        copyright_text=copyright_text,
        tempo_bpm=max(20.0, min(300.0, tempo_bpm)),
        time_sig_num=ts_num,
        time_sig_denom_pow=ts_pow,
        division=division,
        channels=channels,
        sections=sections,
    )

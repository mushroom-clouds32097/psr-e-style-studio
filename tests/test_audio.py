"""Tests for Phase 2 real-time StylePlayer and MIDI backends."""

from __future__ import annotations

import time

import pytest

from audio import (
    FluidSynthBackend,
    RecordingMidiBackend,
    StylePlayer,
    is_fluidsynth_available,
)
from project import NoteEvent, StyleProject


def _make_fast_test_project(bpm: float = 240.0) -> StyleProject:
    proj = StyleProject.create_default(name="Fast Test", tempo_bpm=bpm, division=240)
    main_a = proj.get_section("Main A")
    main_a.bars = 1  # 960 ticks = 1.0 sec at 240 BPM
    main_a.tracks[9].notes = [
        NoteEvent(tick=0, length=120, note=36, velocity=110),
        NoteEvent(tick=240, length=120, note=38, velocity=100),
    ]
    main_a.tracks[10].notes = [
        NoteEvent(tick=0, length=240, note=36, velocity=105),
    ]
    return proj


def test_player_emits_init_loops_and_cleans_up_notes() -> None:
    proj = _make_fast_test_project(bpm=300.0)  # 0.8s per bar (960 ticks @ 240 PPQ)
    backend = RecordingMidiBackend()
    player = StylePlayer(proj, backend, section_name="Main A")
    player.start()
    time.sleep(0.95)
    player.stop()

    assert backend.messages
    assert any(m.kind == "sysex" for m in backend.messages)
    # Init CC0=127, CC32=0 for Ch 10 (idx 9)
    assert any(m.kind == "cc" and m.channel == 9 and m.data1 == 0 and m.data2 == 127 for m in backend.messages)
    assert any(m.kind == "cc" and m.channel == 9 and m.data1 == 32 and m.data2 == 0 for m in backend.messages)

    kicks = [m for m in backend.messages if m.kind == "note_on" and m.channel == 9 and m.data1 == 36]
    assert len(kicks) >= 2  # looped cleanly into bar 2
    assert player.loop_count >= 1
    assert not player.is_playing
    # End of stop emits All Notes Off (CC 123)
    assert any(m.kind == "cc" and m.data1 == 123 for m in backend.messages[-16:])


def test_player_respects_mute_and_note_transform_hook() -> None:
    proj = _make_fast_test_project(bpm=300.0)
    proj.channels[9].muted = True  # mute drums
    backend = RecordingMidiBackend()
    # Transpose bass up a fifth (+7 semitones)
    player = StylePlayer(
        proj,
        backend,
        section_name="Main A",
        note_transform=lambda ch, note, _casm: note + 7 if ch == 10 else note,
    )
    player.start(send_init=False)
    time.sleep(0.25)
    player.stop()

    drum_notes = [m for m in backend.messages if m.kind == "note_on" and m.channel == 9]
    bass_notes = [m for m in backend.messages if m.kind == "note_on" and m.channel == 10]
    assert drum_notes == []
    assert len(bass_notes) >= 1
    assert bass_notes[0].data1 == 43  # 36 + 7 = G2


def test_player_quantized_section_switch_and_live_tempo() -> None:
    proj = _make_fast_test_project(bpm=300.0)
    main_b = proj.get_section("Main B")
    main_b.bars = 1
    main_b.tracks[9].notes = [NoteEvent(tick=0, length=120, note=49, velocity=115)]

    backend = RecordingMidiBackend()
    player = StylePlayer(proj, backend, section_name="Main A")
    player.start(send_init=False)
    player.set_section("Main B", quantized=True)
    assert player.queued_section_name == "Main B"
    player.set_tempo(300.0)
    time.sleep(1.0)
    player.stop()

    assert player.current_section_name == "Main B"
    assert any(m.kind == "note_on" and m.channel == 9 and m.data1 == 49 for m in backend.messages)


def test_fluidsynth_backend_reports_cleanly_when_missing() -> None:
    if is_fluidsynth_available():
        return
    backend = FluidSynthBackend("nonexistent.sf2")
    with pytest.raises(RuntimeError, match="FluidSynth is not installed"):
        backend.open()

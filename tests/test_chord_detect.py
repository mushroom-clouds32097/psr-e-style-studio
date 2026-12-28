"""Tests for live MIDI In chord detection and listener filtering."""

from __future__ import annotations

from audio.chord_detect import detect_chord
from audio.midi_in import MidiInChordListener


def test_detect_common_triads_and_inversions() -> None:
    assert detect_chord({48, 52, 55}).label == "C"
    assert detect_chord({52, 55, 60}).label == "C"   # 1st inversion
    assert detect_chord({50, 53, 57}).label == "Dm"
    assert detect_chord({53, 57, 60}).label == "F"
    assert detect_chord({45, 48, 52}).label == "Am"


def test_detect_sevenths_and_extensions() -> None:
    assert detect_chord({43, 47, 50, 53}).label == "G7"
    assert detect_chord({48, 52, 55, 59}).label == "CM7"
    assert detect_chord({45, 48, 52, 55}).label == "Am7"
    assert detect_chord({48, 53, 55}).label == "Csus4"
    assert detect_chord({48, 51, 54}).label == "Cdim"
    assert detect_chord({48, 52, 56}).label == "Caug"


def test_detect_single_note_and_empty() -> None:
    assert detect_chord(set()) is None
    assert detect_chord({41}).label == "F"


def test_midi_in_listener_respects_split_and_ignores_drums() -> None:
    seen: list[str] = []
    listener = MidiInChordListener(lambda c: seen.append(c.label), split_max_note=59)

    # Play F major below split (<= 59 = B3)
    listener.process_raw_message([0x90, 53, 90])
    listener.process_raw_message([0x90, 57, 90])
    listener.process_raw_message([0x90, 48, 90])
    assert seen[-1] == "F"

    # Right-hand melody above split (C5 = 72) and drum Ch 10 must be ignored
    before = list(seen)
    listener.process_raw_message([0x90, 72, 100])
    listener.process_raw_message([0x99, 36, 120])
    assert seen == before

    # Release all keys -> last chord stays latched until next chord
    listener.process_raw_message([0x80, 53, 0])
    listener.process_raw_message([0x80, 57, 0])
    listener.process_raw_message([0x80, 48, 0])
    assert seen[-1] == "F"

    # Play Am below split
    listener.process_raw_message([0x90, 45, 95])
    listener.process_raw_message([0x90, 48, 95])
    listener.process_raw_message([0x90, 52, 95])
    assert seen[-1] == "Am"

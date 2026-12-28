"""Tests for Phase 4 approximate NTR/NTT chord-audition transposition simulator."""

from __future__ import annotations

from audio.chord_sim import QUICK_CHORDS, TargetChord, chord_pitch_classes, transpose_note
from project.model import CasmRule


def test_quick_chords_list() -> None:
    assert [c.label for c in QUICK_CHORDS] == ["C", "Dm", "F", "G7", "Am"]


def test_drum_channel_never_transposed() -> None:
    rule = CasmRule(ntr=1, ntt=0)
    for chord in QUICK_CHORDS:
        assert transpose_note(9, 36, rule, chord) == 36
        assert transpose_note(8, 54, rule, chord) == 54


def test_bass_root_trans_follows_target_root_and_quality() -> None:
    # Bass rule: source C Maj, NTR=Root Trans (0), NTT=Bass (3), highKey=G (7)
    rule = CasmRule(source_root=0, source_chord_type=0x00, ntr=0, ntt=3, high_key=7, note_low=28, note_high=60)
    # C2 -> F2 on F Maj
    assert transpose_note(10, 36, rule, TargetChord(5, 0x00)) == 41
    # C2 -> D2 on Dm
    assert transpose_note(10, 36, rule, TargetChord(2, 0x08)) == 38
    # C2 -> A1 on Am (wrapped down because A=9 > high_key G=7)
    res_am = transpose_note(10, 36, rule, TargetChord(9, 0x08))
    assert res_am % 12 == 9
    assert 28 <= res_am <= 60
    # E2 (major 3rd of C) -> F2 (minor 3rd of Dm) on Dm
    res_3rd = transpose_note(10, 40, rule, TargetChord(2, 0x08))
    assert res_3rd % 12 == 5  # F


def test_chord_root_fixed_voice_leads_to_target_chord_tones() -> None:
    # Chord track: C Maj7 (0x02), NTR=Root Fixed (1), NTT=Chord (2)
    rule = CasmRule(source_root=0, source_chord_type=0x02, ntr=1, ntt=2, high_key=7, note_low=48, note_high=72)
    source_voicing = [48, 55, 59, 64]  # C3, G3, B3, E4
    dm_pcs = chord_pitch_classes(2, 0x08)  # D, F, A
    g7_pcs = chord_pitch_classes(7, 0x13)  # G, B, D, F

    for note in source_voicing:
        out_dm = transpose_note(11, note, rule, TargetChord(2, 0x08))
        out_g7 = transpose_note(11, note, rule, TargetChord(7, 0x13))
        assert out_dm % 12 in dm_pcs
        assert out_g7 % 12 in g7_pcs
        assert 48 <= out_dm <= 72
        assert 48 <= out_g7 <= 72


def test_note_mute_silences_muted_pitch_class() -> None:
    # Mute C (bit 0 cleared -> 0x0FFE)
    rule = CasmRule(source_root=0, source_chord_type=0x00, ntr=0, ntt=2, note_mute=0x0FFE)
    assert transpose_note(11, 60, rule, TargetChord(5, 0x00)) is None
    assert transpose_note(11, 64, rule, TargetChord(5, 0x00)) is not None

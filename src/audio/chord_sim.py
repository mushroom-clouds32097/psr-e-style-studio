"""Approximate real-time Yamaha SFF1 NTR/NTT chord-audition transposition simulator."""

from __future__ import annotations

from dataclasses import dataclass

from project.model import DRUM_CHANNELS, CasmRule
from sff1.constants import CHORD_TYPE_NAMES, NOTE_NAMES

from .player import NoteTransform

# Chord pitch-class intervals relative to root (0..11) for common SFF1 chord types.
CHORD_INTERVALS: dict[int, tuple[int, ...]] = {
    0x00: (0, 4, 7),         # Maj
    0x01: (0, 4, 7, 9),      # Maj6
    0x02: (0, 4, 7, 11),     # Maj7
    0x03: (0, 4, 6, 7, 11),  # Maj7(#11)
    0x04: (0, 2, 4, 7),      # Maj(9)
    0x05: (0, 2, 4, 7, 11),  # Maj7(9)
    0x06: (0, 2, 4, 7, 9),   # Maj6(9)
    0x07: (0, 4, 8),         # aug
    0x08: (0, 3, 7),         # min
    0x09: (0, 3, 7, 9),      # min6
    0x0A: (0, 3, 7, 10),     # min7
    0x0B: (0, 3, 6, 10),     # min7(b5)
    0x0C: (0, 2, 3, 7),      # min(9)
    0x0D: (0, 2, 3, 7, 10),  # min7(9)
    0x0E: (0, 3, 5, 7, 10),  # min7(11)
    0x0F: (0, 3, 7, 11),     # minMaj7
    0x10: (0, 2, 3, 7, 11),  # minMaj7(9)
    0x11: (0, 3, 6),         # dim
    0x12: (0, 3, 6, 9),      # dim7
    0x13: (0, 4, 7, 10),     # 7th
    0x14: (0, 5, 7, 10),     # 7sus4
    0x15: (0, 4, 6, 10),     # 7(b5)
    0x16: (0, 2, 4, 7, 10),  # 7(9)
    0x17: (0, 4, 6, 7, 10),  # 7(#11)
    0x18: (0, 4, 7, 9, 10),  # 7(13)
    0x19: (0, 1, 4, 7, 10),  # 7(b9)
    0x1A: (0, 4, 7, 8, 10),  # 7(b13)
    0x1B: (0, 3, 4, 7, 10),  # 7(#9)
    0x1C: (0, 4, 8, 11),     # Maj7aug
    0x1D: (0, 4, 8, 10),     # 7aug
    0x1E: (0,),              # 1+8
    0x1F: (0, 7),            # 1+5
    0x20: (0, 5, 7),         # sus4
    0x21: (0, 2, 7),         # 1+2+5
}

# Scale templates matching chord quality for Melody NTT mapping.
_SCALE_MAJOR = (0, 2, 4, 5, 7, 9, 11)
_SCALE_DOM = (0, 2, 4, 5, 7, 9, 10)
_SCALE_MINOR = (0, 2, 3, 5, 7, 8, 10)
_SCALE_HARMONIC_MINOR = (0, 2, 3, 5, 7, 8, 11)
_SCALE_MELODIC_MINOR = (0, 2, 3, 5, 7, 9, 11)
_SCALE_DIM = (0, 2, 3, 5, 6, 8, 9, 11)


@dataclass(frozen=True, slots=True)
class TargetChord:
    """Target chord selected for real-time audition preview."""

    root: int  # 0=C .. 11=B
    chord_type: int  # SFF1 chord type ID (e.g. 0x00=Maj, 0x08=min, 0x13=7th)

    @property
    def label(self) -> str:
        root_name = NOTE_NAMES[self.root % 12]
        suffix = {
            0x00: "",
            0x08: "m",
            0x13: "7",
            0x02: "M7",
            0x0A: "m7",
            0x11: "dim",
            0x07: "aug",
            0x20: "sus4",
            0x14: "7sus4",
            0x01: "6",
            0x09: "m6",
            0x0B: "m7b5",
        }.get(self.chord_type, CHORD_TYPE_NAMES.get(self.chord_type, ""))
        return f"{root_name}{suffix}"


# Default quick chord-audition buttons requested for Phase 4.
QUICK_CHORDS: tuple[TargetChord, ...] = (
    TargetChord(0, 0x00),   # C
    TargetChord(2, 0x08),   # Dm
    TargetChord(5, 0x00),   # F
    TargetChord(7, 0x13),   # G7
    TargetChord(9, 0x08),   # Am
)

AUDITION_CHORD_TYPES: tuple[tuple[int, str], ...] = (
    (0x00, "Maj"),
    (0x02, "Maj7"),
    (0x01, "Maj6"),
    (0x04, "Maj(9)"),
    (0x08, "min"),
    (0x0A, "min7"),
    (0x09, "min6"),
    (0x0B, "min7(b5)"),
    (0x0E, "min7(11)"),
    (0x13, "7th"),
    (0x14, "7sus4"),
    (0x20, "sus4"),
    (0x11, "dim"),
    (0x12, "dim7"),
    (0x07, "aug"),
)


def chord_pitch_classes(root: int, chord_type: int) -> set[int]:
    """Return pitch classes (0..11) belonging to the given chord."""
    intervals = CHORD_INTERVALS.get(chord_type, (0, 4, 7))
    return {(root + iv) % 12 for iv in intervals}


def _scale_for_chord(chord_type: int, ntt_base: int) -> tuple[int, ...]:
    if ntt_base == 4:
        return _SCALE_MELODIC_MINOR
    if ntt_base == 5:
        return _SCALE_HARMONIC_MINOR
    if chord_type in (0x08, 0x09, 0x0A, 0x0C, 0x0D, 0x0E, 0x0F, 0x10):
        return _SCALE_MINOR
    if chord_type in (0x0B, 0x11, 0x12):
        return _SCALE_DIM
    if chord_type in (0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B, 0x1D):
        return _SCALE_DOM
    return _SCALE_MAJOR


def _map_degree_interval(src_iv: int, target_type: int, ntt_base: int) -> int:
    """Map a source pitch interval (0..11 relative to source root) into target chord/scale."""
    target_ivs = CHORD_INTERVALS.get(target_type, (0, 4, 7))
    target_set = set(target_ivs)

    # Exact root always stays root.
    if src_iv == 0:
        return 0

    # Identify common harmonic roles (3rd, 5th, 7th) for Bass and Chord NTTs.
    third = 3 if 3 in target_set else (4 if 4 in target_set else (5 if 5 in target_set else 0))
    fifth = 7 if 7 in target_set else (6 if 6 in target_set else (8 if 8 in target_set else 0))
    seventh = (
        11 if 11 in target_set else (10 if 10 in target_set else (9 if 9 in target_set else 0))
    )

    if ntt_base in (2, 3):  # Chord or Bass
        if src_iv in (3, 4):
            return third
        if src_iv in (6, 7, 8):
            return fifth
        if src_iv in (9, 10, 11):
            return seventh if seventh else _nearest_interval(src_iv, target_ivs)
        if ntt_base == 2:
            # Snap tensions/passing notes cleanly to nearest target chord tone
            return _nearest_interval(src_iv, target_ivs)
        return src_iv

    # Melody / Melodic Minor / Harmonic Minor
    scale = _scale_for_chord(target_type, ntt_base)
    if src_iv in (3, 4):
        return third
    if src_iv in (6, 7, 8):
        return fifth
    return _nearest_interval(src_iv, scale)


def _nearest_interval(iv: int, candidates: tuple[int, ...]) -> int:
    best = candidates[0]
    best_dist = 99
    for cand in candidates:
        diff = abs(cand - iv)
        dist = min(diff, 12 - diff)
        if dist < best_dist:
            best_dist = dist
            best = cand
    return best


def _fold_into_range(note: int, low: int, high: int) -> int:
    low = max(0, min(127, low))
    high = max(low, min(127, high))
    out = note
    while out < low and out + 12 <= 127:
        out += 12
    while out > high and out - 12 >= 0:
        out -= 12
    return max(low, min(high, out))


def transpose_note(
    channel: int,
    note: int,
    casm: CasmRule,
    target: TargetChord | None,
) -> int | None:
    """Apply an approximate SFF1 NTR/NTT transposition to ``note`` for ``target`` chord.

    Returns ``None`` if the pitch class is muted by ``casm.note_mute``.
    """
    if target is None or channel in DRUM_CHANNELS:
        return note

    # Respect note mute bitmask for non-drum tracks (default 0x0FFF = all active).
    if not (casm.note_mute & (1 << (note % 12))):
        return None

    ntt_base = casm.ntt & 0x7F
    if casm.ntr == 1 and ntt_base == 0:
        # Root Fixed + Bypass: leave completely untouched (e.g. SFX/percussion).
        return note

    src_root = casm.source_root % 12
    tgt_root = target.root % 12
    root_delta = tgt_root - src_root

    if ntt_base == 0:
        # Bypass NTT with Root Trans: pure parallel transposition wrapping around high_key.
        trans = root_delta
        if tgt_root > casm.high_key:
            trans -= 12
        return _fold_into_range(note + trans, casm.note_low, casm.note_high)

    # Compute interval relative to source root and map to target chord/scale.
    src_iv = (note - src_root) % 12
    mapped_iv = _map_degree_interval(src_iv, target.chord_type, ntt_base)
    target_pc = (tgt_root + mapped_iv) % 12

    if casm.ntr == 0:
        # Root Trans: move relative to root delta, wrapping down an octave past high_key.
        delta = (target_pc - (note % 12)) % 12
        if delta > 6:
            delta -= 12
        # Anchor octave shift to root movement so bass stays rooted cleanly.
        naive = note + root_delta + (mapped_iv - src_iv)
        # Apply high_key wrap: if target root exceeds high_key, shift down an octave.
        if tgt_root > casm.high_key and naive >= note + 7:
            naive -= 12
        elif tgt_root <= casm.high_key and naive < note - 6:
            naive += 12
        # Make sure pitch class matches target_pc exactly.
        pc_fix = (target_pc - (naive % 12)) % 12
        if pc_fix > 6:
            pc_fix -= 12
        result = naive + pc_fix
    else:
        # Root Fixed: closest-voice-leading octave to original played note.
        delta = (target_pc - (note % 12)) % 12
        if delta > 6:
            delta -= 12
        result = note + delta

    return _fold_into_range(result, casm.note_low, casm.note_high)


def make_chord_transform(target: TargetChord | None) -> NoteTransform | None:
    """Create a ``StylePlayer`` ``NoteTransform`` callback for ``target`` chord."""
    if target is None:
        return None
    return lambda ch, note, casm: transpose_note(ch, note, casm, target)

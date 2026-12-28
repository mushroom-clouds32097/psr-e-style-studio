"""Real-time chord recognizer mapping held MIDI notes to SFF1 TargetChord values."""

from __future__ import annotations

from .chord_sim import TargetChord

# Ordered by priority (exact matches scored first; simpler common chords win ties).
_CHORD_TEMPLATES: tuple[tuple[int, frozenset[int], int], ...] = (
    # (sff1_chord_type, intervals_mod_12, tie_priority_lower_is_better)
    (0x00, frozenset({0, 4, 7}), 1),         # Maj
    (0x08, frozenset({0, 3, 7}), 1),         # min
    (0x13, frozenset({0, 4, 7, 10}), 2),     # 7th
    (0x02, frozenset({0, 4, 7, 11}), 2),     # Maj7
    (0x0A, frozenset({0, 3, 7, 10}), 2),     # min7
    (0x11, frozenset({0, 3, 6}), 3),         # dim
    (0x07, frozenset({0, 4, 8}), 3),         # aug
    (0x20, frozenset({0, 5, 7}), 3),         # sus4
    (0x14, frozenset({0, 5, 7, 10}), 4),     # 7sus4
    (0x01, frozenset({0, 4, 7, 9}), 5),      # Maj6
    (0x09, frozenset({0, 3, 7, 9}), 5),      # min6
    (0x0B, frozenset({0, 3, 6, 10}), 5),     # min7(b5)
    (0x12, frozenset({0, 3, 6, 9}), 5),      # dim7
    (0x0F, frozenset({0, 3, 7, 11}), 6),     # minMaj7
    (0x04, frozenset({0, 2, 4, 7}), 6),      # Maj(9)
    (0x0C, frozenset({0, 2, 3, 7}), 6),      # min(9)
    (0x16, frozenset({0, 2, 4, 7, 10}), 7),  # 7(9)
    (0x05, frozenset({0, 2, 4, 7, 11}), 7),  # Maj7(9)
    (0x0D, frozenset({0, 2, 3, 7, 10}), 7),  # min7(9)
    (0x0E, frozenset({0, 3, 5, 7, 10}), 8),  # min7(11)
)


def detect_chord(notes: set[int] | frozenset[int]) -> TargetChord | None:
    """Detect the best-matching SFF1 ``TargetChord`` from currently held MIDI notes.

    - 0 notes -> ``None`` (caller typically keeps the previous chord latched).
    - 1 note  -> Major chord rooted on that note (PSR-E single-finger style).
    - 2 notes -> Power chord (1+5), Maj (1+3), min (1+b3), or 7th (1+b7) from bass note.
    - 3+ notes -> Exact template match first, preferring lowest note as root on ties;
      falls back to highest Jaccard overlap across all chord templates.
    """
    if not notes:
        return None

    sorted_notes = sorted(notes)
    bass_pc = sorted_notes[0] % 12
    pcs = frozenset(n % 12 for n in sorted_notes)

    if len(pcs) == 1:
        return TargetChord(root=bass_pc, chord_type=0x00)

    if len(pcs) == 2:
        other = next(pc for pc in pcs if pc != bass_pc)
        iv = (other - bass_pc) % 12
        if iv == 7:
            return TargetChord(root=bass_pc, chord_type=0x1F)  # 1+5
        if iv == 3:
            return TargetChord(root=bass_pc, chord_type=0x08)  # min
        if iv == 4:
            return TargetChord(root=bass_pc, chord_type=0x00)  # Maj
        if iv == 10:
            return TargetChord(root=bass_pc, chord_type=0x13)  # 7th
        if iv == 5:
            # Inverted 5th (e.g. G + C -> C Maj/1+5)
            return TargetChord(root=other, chord_type=0x00)
        return TargetChord(root=bass_pc, chord_type=0x00)

    # First pass: exact pitch-class match
    exact_matches: list[tuple[tuple[int, int, int], TargetChord]] = []
    for root in pcs:
        norm = frozenset((pc - root) % 12 for pc in pcs)
        for ctype, template, prio in _CHORD_TEMPLATES:
            if norm == template:
                root_is_bass = 0 if root == bass_pc else 1
                exact_matches.append(((prio, root_is_bass, root), TargetChord(root=root, chord_type=ctype)))
    if exact_matches:
        exact_matches.sort(key=lambda item: item[0])
        return exact_matches[0][1]

    # Second pass: best overlap fallback for extended/sloppy voicings
    best_score = (-1.0, 99, 1)
    best_chord = TargetChord(root=bass_pc, chord_type=0x00)
    for root in pcs:
        norm = frozenset((pc - root) % 12 for pc in pcs)
        root_is_bass = 0 if root == bass_pc else 1
        for ctype, template, prio in _CHORD_TEMPLATES:
            inter = len(norm & template)
            union = len(norm | template)
            jaccard = inter / union if union else 0.0
            key = (jaccard, -prio, -root_is_bass)
            if key > best_score:
                best_score = key
                best_chord = TargetChord(root=root, chord_type=ctype)
    return best_chord

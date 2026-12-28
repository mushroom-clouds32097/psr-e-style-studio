"""Starter demo style builder producing a clean original PSR-E 2-main style."""

from __future__ import annotations

from .model import NoteEvent, StyleProject


def create_demo_rock_style(name: str = "Starter Pop Rock", tempo_bpm: float = 118.0) -> StyleProject:
    """Create a complete original 2-main style in C Major / CM7 (strict Ch 9-16)."""
    proj = StyleProject.create_default(name=name, tempo_bpm=tempo_bpm, division=480)
    beat = 480
    step = 120  # 16th note at 480 PPQ

    def fill_drums(sec_name: str, *, ride: bool = False, fill_bar: bool = False) -> None:
        sec = proj.get_section(sec_name)
        drum = sec.tracks[9].notes
        hat_note = 51 if ride else 42
        for bar in range(sec.bars):
            base = bar * 4 * beat
            if fill_bar and bar == sec.bars - 1:
                # Simple tom/snare fill
                drum.append(NoteEvent(base + 0 * beat, 90, 36, 112))
                drum.append(NoteEvent(base + 0 * beat, 90, 38, 100))
                drum.append(NoteEvent(base + 1 * beat, 90, 38, 104))
                drum.append(NoteEvent(base + 2 * beat, 90, 47, 108))
                drum.append(NoteEvent(base + 2 * beat + 2 * step, 90, 45, 110))
                drum.append(NoteEvent(base + 3 * beat, 90, 43, 116))
                drum.append(NoteEvent(base + 3 * beat + 2 * step, 90, 38, 120))
                drum.append(NoteEvent(base + 3 * beat + 3 * step, 90, 49, 115))
                continue
            for b in range(4):
                t = base + b * beat
                if b in (0, 2):
                    drum.append(NoteEvent(t, 120, 36, 112))  # Kick
                if b in (1, 3):
                    drum.append(NoteEvent(t, 120, 38, 106))  # Snare
                drum.append(NoteEvent(t, 100, hat_note, 92 if b % 2 == 0 else 80))
                drum.append(NoteEvent(t + 2 * step, 100, hat_note, 72))

    def fill_bass(sec_name: str, *, busy: bool = False) -> None:
        sec = proj.get_section(sec_name)
        bass = sec.tracks[10].notes
        for bar in range(sec.bars):
            base = bar * 4 * beat
            if not busy:
                bass.append(NoteEvent(base + 0 * beat, beat - 40, 36, 105))  # C2
                bass.append(NoteEvent(base + 2 * beat, beat - 40, 36, 100))
                bass.append(NoteEvent(base + 3 * beat, beat - 40, 43, 96))   # G2
            else:
                for eighth in range(8):
                    note = 43 if eighth == 7 else 36
                    vel = 108 if eighth % 2 == 0 else 92
                    bass.append(NoteEvent(base + eighth * 2 * step, 2 * step - 30, note, vel))

    def fill_piano(sec_name: str, *, dense: bool = False) -> None:
        sec = proj.get_section(sec_name)
        ch1 = sec.tracks[11].notes
        voicing = (48, 55, 59, 64)  # C3, G3, B3, E4 (CM7)
        for bar in range(sec.bars):
            base = bar * 4 * beat
            beats = (0, 1, 2, 3) if dense else (0, 2)
            length = beat - 60 if dense else 2 * beat - 80
            for b in beats:
                for note in voicing:
                    ch1.append(NoteEvent(base + b * beat, length, note, 84))

    # Populate all 6 default 2-main sections
    fill_drums("Intro A", ride=False)
    fill_bass("Intro A", busy=False)
    fill_piano("Intro A", dense=False)

    fill_drums("Main A", ride=False)
    fill_bass("Main A", busy=False)
    fill_piano("Main A", dense=False)

    fill_drums("Fill In AA", fill_bar=True)
    fill_bass("Fill In AA", busy=False)

    fill_drums("Main B", ride=True)
    fill_bass("Main B", busy=True)
    fill_piano("Main B", dense=True)

    fill_drums("Fill In BB", fill_bar=True)
    fill_bass("Fill In BB", busy=True)

    end_sec = proj.get_section("Ending A")
    end_sec.tracks[9].notes.extend(
        [
            NoteEvent(0, 120, 49, 118),
            NoteEvent(0, 120, 36, 116),
            NoteEvent(4 * beat, 240, 49, 122),
            NoteEvent(4 * beat, 240, 36, 120),
        ]
    )
    end_sec.tracks[10].notes.append(NoteEvent(0, 4 * beat, 36, 108))
    end_sec.tracks[10].notes.append(NoteEvent(4 * beat, 3 * beat, 36, 110))
    for note in (48, 55, 59, 64):
        end_sec.tracks[11].notes.append(NoteEvent(0, 4 * beat - 40, note, 88))
        end_sec.tracks[11].notes.append(NoteEvent(4 * beat, 3 * beat, note, 92))

    return proj

"""Named constants for Yamaha SFF1 / PSR-E style files."""

from __future__ import annotations

SCHEMA_VERSION = 1

# Typical PSR-E entry/mid style file size limit warning threshold (~50 KB).
SIZE_WARNING_BYTES = 50 * 1024

# Default PSR-E 2-main layout section markers.
DEFAULT_2MAIN_SECTIONS: tuple[str, ...] = (
    "Intro A",
    "Main A",
    "Fill In AA",
    "Main B",
    "Fill In BB",
    "Ending A",
)

# Valid Yamaha SFF1 section marker names.
KNOWN_SECTION_MARKERS: frozenset[str] = frozenset(
    {
        "SFF1",
        "SFF2",
        "SInt",
        "Intro A",
        "Intro B",
        "Intro C",
        "Intro D",
        "Main A",
        "Main B",
        "Main C",
        "Main D",
        "Fill In AA",
        "Fill In AB",
        "Fill In BA",
        "Fill In BB",
        "Fill In CC",
        "Fill In DD",
        "Break",
        "Ending A",
        "Ending B",
        "Ending C",
        "Ending D",
    }
)

# Standard PSR-E accompaniment channel roles (0-indexed MIDI channels 8..15).
STYLE_CHANNEL_ROLES: dict[int, str] = {
    8: "Rhythm 1 (Sub)",
    9: "Rhythm 2 (Main Drum)",
    10: "Bass",
    11: "Chord 1",
    12: "Chord 2",
    13: "Pad",
    14: "Phrase 1",
    15: "Phrase 2",
}

NOTE_NAMES: tuple[str, ...] = (
    "C",
    "C#",
    "D",
    "Eb",
    "E",
    "F",
    "F#",
    "G",
    "Ab",
    "A",
    "Bb",
    "B",
)

# Standard Yamaha SFF1 chord type IDs (verified: 0x00=Maj, 0x02=Maj7, 0x0E=min7(11) in reference.sty).
CHORD_TYPE_NAMES: dict[int, str] = {
    0x00: "Maj",
    0x01: "Maj6",
    0x02: "Maj7",
    0x03: "Maj7(#11)",
    0x04: "Maj(9)",
    0x05: "Maj7(9)",
    0x06: "Maj6(9)",
    0x07: "aug",
    0x08: "min",
    0x09: "min6",
    0x0A: "min7",
    0x0B: "min7(b5)",
    0x0C: "min(9)",
    0x0D: "min7(9)",
    0x0E: "min7(11)",
    0x0F: "minMaj7",
    0x10: "minMaj7(9)",
    0x11: "dim",
    0x12: "dim7",
    0x13: "7th",
    0x14: "7sus4",
    0x15: "7(b5)",
    0x16: "7(9)",
    0x17: "7(#11)",
    0x18: "7(13)",
    0x19: "7(b9)",
    0x1A: "7(b13)",
    0x1B: "7(#9)",
    0x1C: "Maj7aug",
    0x1D: "7aug",
    0x1E: "1+8",
    0x1F: "1+5",
    0x20: "sus4",
    0x21: "1+2+5",
    0x22: "cc (Cancel)",
}

NTR_NAMES: dict[int, str] = {
    0: "Root Trans",
    1: "Root Fixed",
}

# NTT base values (low 7 bits; bit 7 = Bass On flag in SFF1).
NTT_NAMES: dict[int, str] = {
    0: "Bypass",
    1: "Melody",
    2: "Chord",
    3: "Bass",
    4: "Melodic Minor",
    5: "Harmonic Minor",
}

RTR_NAMES: dict[int, str] = {
    0: "Stop",
    1: "Pitch Shift",
    2: "Pitch Shift to Root",
    3: "Retrigger",
    4: "Retrigger to Root",
    5: "Note Generator",
}

# Verified fixed byte length of standard SFF1 Ctab payload (observed in samples/reference.sty).
STANDARD_CTAB_LENGTH = 27

# Common SysEx signatures for human-readable inspection.
SYSEX_GM_ON = bytes.fromhex("7e7f0901f7")
SYSEX_XG_ON = bytes.fromhex("43104c00007e00f7")

# Mixer/bank CC names shown in inspector.
CC_NAMES: dict[int, str] = {
    0: "Bank MSB",
    1: "Modulation",
    7: "Volume",
    10: "Pan",
    11: "Expression",
    32: "Bank LSB",
    64: "Sustain",
    91: "Reverb",
    93: "Chorus",
    121: "Reset All Ctrls",
    123: "All Notes Off",
}

META_TYPE_NAMES: dict[int, str] = {
    0x00: "Sequence Number",
    0x01: "Text",
    0x02: "Copyright",
    0x03: "Track Name",
    0x04: "Instrument Name",
    0x05: "Lyric",
    0x06: "Marker",
    0x07: "Cue Point",
    0x20: "Channel Prefix",
    0x2F: "End of Track",
    0x51: "Set Tempo",
    0x54: "SMPTE Offset",
    0x58: "Time Signature",
    0x59: "Key Signature",
    0x7F: "Sequencer Specific",
}

# Strict same-tick sort priority: Meta -> SysEx -> CC -> Program Change -> Note Off -> Note On.
SORT_PRIORITY_META = 0
SORT_PRIORITY_SYSEX = 1
SORT_PRIORITY_CC = 2
SORT_PRIORITY_PROGRAM_CHANGE = 3
SORT_PRIORITY_NOTE_OFF = 4
SORT_PRIORITY_NOTE_ON = 5
SORT_PRIORITY_OTHER_CHANNEL = 6
SORT_PRIORITY_END_OF_TRACK = 99

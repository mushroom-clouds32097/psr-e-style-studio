"""Editable StyleProject data model covering sections x 8 PSR-E accompaniment channels."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any

from sff1.constants import DEFAULT_2MAIN_SECTIONS, STYLE_CHANNEL_ROLES
from sff1.smf import ticks_per_bar

PROJECT_SCHEMA_VERSION = 1
ACCOMP_CHANNELS: tuple[int, ...] = (8, 9, 10, 11, 12, 13, 14, 15)  # MIDI Ch 9..16
DRUM_CHANNELS: frozenset[int] = frozenset({8, 9})  # MIDI Ch 9..10

DEFAULT_SECTION_BARS: dict[str, int] = {
    "Intro A": 2,
    "Main A": 2,
    "Fill In AA": 1,
    "Main B": 2,
    "Fill In BB": 1,
    "Ending A": 2,
}


@dataclass(slots=True)
class VoiceSelection:
    """Bank MSB / Bank LSB / Program voice selection."""

    bank_msb: int = 0
    bank_lsb: int = 0
    program: int = 0
    name: str = "Acoustic Grand Piano"

    def to_dict(self) -> dict[str, Any]:
        return {
            "bank_msb": self.bank_msb,
            "bank_lsb": self.bank_lsb,
            "program": self.program,
            "name": self.name,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VoiceSelection:
        return cls(
            bank_msb=_u7(int(data.get("bank_msb", 0)), "bank_msb"),
            bank_lsb=_u7(int(data.get("bank_lsb", 0)), "bank_lsb"),
            program=_u7(int(data.get("program", 0)), "program"),
            name=str(data.get("name", "")),
        )


@dataclass(slots=True)
class MixerSettings:
    """Per-channel mixer CC values (CC 7 volume, 10 pan, 91 reverb, 93 chorus)."""

    volume: int = 100
    pan: int = 64
    reverb: int = 40
    chorus: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "volume": self.volume,
            "pan": self.pan,
            "reverb": self.reverb,
            "chorus": self.chorus,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MixerSettings:
        return cls(
            volume=_u7(int(data.get("volume", 100)), "volume"),
            pan=_u7(int(data.get("pan", 64)), "pan"),
            reverb=_u7(int(data.get("reverb", 40)), "reverb"),
            chorus=_u7(int(data.get("chorus", 0)), "chorus"),
        )


@dataclass(slots=True)
class CasmRule:
    """Editable per-section, per-channel CASM Ctab transposition parameters."""

    name: str = "Channel "
    source_root: int = 0  # 0=C .. 11=B
    source_chord_type: int = 0x02  # 0x02 = Maj7
    ntr: int = 0  # 0=Root Trans, 1=Root Fixed
    ntt: int = 2  # 0=Bypass, 1=Melody, 2=Chord, 3=Bass, 4=MelMin, 5=HarmMin
    rtr: int = 1  # 0=Stop, 1=Pitch Shift, 2=Pitch Shift to Root, ...
    high_key: int = 7  # 0..11 (7=G)
    note_low: int = 0
    note_high: int = 127
    note_mute: int = 0x0FFF
    chord_mute_hex: str = "03 ff ff ff ff"
    editable: int = 0
    extra: int = 0

    def copy(self) -> CasmRule:
        return CasmRule(
            name=self.name,
            source_root=self.source_root,
            source_chord_type=self.source_chord_type,
            ntr=self.ntr,
            ntt=self.ntt,
            rtr=self.rtr,
            high_key=self.high_key,
            note_low=self.note_low,
            note_high=self.note_high,
            note_mute=self.note_mute,
            chord_mute_hex=self.chord_mute_hex,
            editable=self.editable,
            extra=self.extra,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "source_root": self.source_root,
            "source_chord_type": self.source_chord_type,
            "ntr": self.ntr,
            "ntt": self.ntt,
            "rtr": self.rtr,
            "high_key": self.high_key,
            "note_low": self.note_low,
            "note_high": self.note_high,
            "note_mute_hex": f"{self.note_mute:04x}",
            "chord_mute_hex": self.chord_mute_hex,
            "editable": self.editable,
            "extra": self.extra,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CasmRule:
        note_low = _u7(int(data.get("note_low", 0)), "note_low")
        note_high = _u7(int(data.get("note_high", 127)), "note_high")
        if note_low > note_high:
            raise ValueError(f"note_low ({note_low}) cannot exceed note_high ({note_high})")
        src_root = int(data.get("source_root", 0))
        high_key = int(data.get("high_key", 7))
        if not (0 <= src_root <= 11):
            raise ValueError(f"source_root must be 0..11, got {src_root}")
        if not (0 <= high_key <= 11):
            raise ValueError(f"high_key must be 0..11, got {high_key}")
        return cls(
            name=str(data.get("name", "Channel ")),
            source_root=src_root,
            source_chord_type=int(data.get("source_chord_type", 0x02)),
            ntr=int(data.get("ntr", 0)),
            ntt=int(data.get("ntt", 0)),
            rtr=int(data.get("rtr", 1)),
            high_key=high_key,
            note_low=note_low,
            note_high=note_high,
            note_mute=int(str(data.get("note_mute_hex", "0fff")).replace(" ", ""), 16),
            chord_mute_hex=str(data.get("chord_mute_hex", "03 ff ff ff ff")),
            editable=int(data.get("editable", 0)),
            extra=int(data.get("extra", 0)),
        )


@dataclass(slots=True)
class NoteEvent:
    """A musical note relative to the start of a section."""

    tick: int
    length: int
    note: int
    velocity: int = 100

    def __post_init__(self) -> None:
        if self.tick < 0:
            raise ValueError(f"Note tick must be >= 0, got {self.tick}")
        if self.length <= 0:
            raise ValueError(f"Note length must be > 0, got {self.length}")
        _u7(self.note, "note")
        _u7(self.velocity, "velocity")

    def copy(self) -> NoteEvent:
        return NoteEvent(tick=self.tick, length=self.length, note=self.note, velocity=self.velocity)

    def to_dict(self) -> dict[str, int]:
        return {
            "tick": self.tick,
            "length": self.length,
            "note": self.note,
            "velocity": self.velocity,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NoteEvent:
        return cls(
            tick=int(data["tick"]),
            length=int(data["length"]),
            note=int(data["note"]),
            velocity=int(data.get("velocity", 100)),
        )


@dataclass(slots=True)
class ChannelConfig:
    """Global Measure 1 voice, mixer, and monitoring state for an accompaniment channel."""

    channel: int  # 8..15 (MIDI Ch 9..16)
    voice: VoiceSelection = field(default_factory=VoiceSelection)
    mixer: MixerSettings = field(default_factory=MixerSettings)
    muted: bool = False
    solo: bool = False

    @property
    def role(self) -> str:
        return STYLE_CHANNEL_ROLES.get(self.channel, f"Ch {self.channel + 1}")

    @property
    def is_drum(self) -> bool:
        return self.channel in DRUM_CHANNELS

    def to_dict(self) -> dict[str, Any]:
        return {
            "channel": self.channel,
            "voice": self.voice.to_dict(),
            "mixer": self.mixer.to_dict(),
            "muted": self.muted,
            "solo": self.solo,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChannelConfig:
        ch = int(data["channel"])
        if ch not in ACCOMP_CHANNELS:
            raise ValueError(f"ChannelConfig channel must be in 8..15 (MIDI Ch 9-16), got {ch}")
        return cls(
            channel=ch,
            voice=VoiceSelection.from_dict(data.get("voice", {})),
            mixer=MixerSettings.from_dict(data.get("mixer", {})),
            muted=bool(data.get("muted", False)),
            solo=bool(data.get("solo", False)),
        )


@dataclass(slots=True)
class SectionTrack:
    """Notes and CASM transposition rule for one channel inside one section."""

    channel: int
    casm: CasmRule
    notes: list[NoteEvent] = field(default_factory=list)

    def copy(self) -> SectionTrack:
        return SectionTrack(
            channel=self.channel,
            casm=self.casm.copy(),
            notes=[n.copy() for n in self.notes],
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "channel": self.channel,
            "casm": self.casm.to_dict(),
            "notes": [n.to_dict() for n in self.notes],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SectionTrack:
        ch = int(data["channel"])
        if ch not in ACCOMP_CHANNELS:
            raise ValueError(f"SectionTrack channel must be in 8..15 (MIDI Ch 9-16), got {ch}")
        return cls(
            channel=ch,
            casm=CasmRule.from_dict(data.get("casm", {})),
            notes=[NoteEvent.from_dict(n) for n in data.get("notes", [])],
        )


@dataclass(slots=True)
class Section:
    """A style section (e.g. Main A, Fill In AA) with bar length and 8 channel tracks."""

    name: str
    bars: int = 2
    tracks: dict[int, SectionTrack] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.bars <= 0:
            raise ValueError(f"Section {self.name!r} bar length must be >= 1, got {self.bars}")
        for ch in ACCOMP_CHANNELS:
            if ch not in self.tracks:
                self.tracks[ch] = SectionTrack(channel=ch, casm=default_casm_rule(ch))

    def copy(self, new_name: str | None = None) -> Section:
        return Section(
            name=new_name if new_name is not None else self.name,
            bars=self.bars,
            tracks={ch: tr.copy() for ch, tr in self.tracks.items()},
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "bars": self.bars,
            "tracks": {str(ch): self.tracks[ch].to_dict() for ch in ACCOMP_CHANNELS},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Section:
        raw_tracks = data.get("tracks", {})
        tracks = {int(k): SectionTrack.from_dict(v) for k, v in raw_tracks.items()}
        return cls(name=str(data["name"]), bars=int(data.get("bars", 2)), tracks=tracks)


@dataclass(slots=True)
class StyleProject:
    """Top-level editable composer project for a Yamaha PSR-E SFF1 style."""

    name: str = "New Style"
    tempo_bpm: float = 120.0
    time_sig_num: int = 4
    time_sig_denom_pow: int = 2  # 2 => quarter note (4/4)
    division: int = 480  # PPQ
    channels: dict[int, ChannelConfig] = field(default_factory=dict)
    sections: list[Section] = field(default_factory=list)
    copyright_text: str = "PSR-E Style Composer"

    def __post_init__(self) -> None:
        if not (20.0 <= self.tempo_bpm <= 300.0):
            raise ValueError(f"Tempo BPM out of range (20..300): {self.tempo_bpm}")
        if self.division <= 0:
            raise ValueError(f"Division (PPQ) must be positive, got {self.division}")
        for ch in ACCOMP_CHANNELS:
            if ch not in self.channels:
                self.channels[ch] = default_channel_config(ch)

    @classmethod
    def create_default(
        cls,
        name: str = "New Style",
        *,
        tempo_bpm: float = 120.0,
        division: int = 480,
    ) -> StyleProject:
        """Create a blank project pre-populated with the PSR-E 2-main layout."""
        sections = [
            Section(name=sec_name, bars=DEFAULT_SECTION_BARS.get(sec_name, 2))
            for sec_name in DEFAULT_2MAIN_SECTIONS
        ]
        return cls(
            name=name,
            tempo_bpm=tempo_bpm,
            division=division,
            channels={ch: default_channel_config(ch) for ch in ACCOMP_CHANNELS},
            sections=sections,
        )

    def bar_length_ticks(self) -> int:
        """Return ticks per measure based on ``division`` and time signature."""
        return ticks_per_bar(self.division, self.time_sig_num, self.time_sig_denom_pow)

    def section_length_ticks(self, section: Section) -> int:
        """Return total tick duration of ``section``."""
        return self.bar_length_ticks() * section.bars

    def get_section(self, name: str) -> Section:
        """Return the section with matching ``name``, raising ``KeyError`` if absent."""
        for sec in self.sections:
            if sec.name == name:
                return sec
        raise KeyError(f"Section not found: {name!r}")

    def add_section(self, name: str, bars: int = 2) -> Section:
        """Add a new empty section with unique name."""
        if any(s.name == name for s in self.sections):
            raise ValueError(f"Section {name!r} already exists")
        sec = Section(name=name, bars=bars)
        self.sections.append(sec)
        return sec

    def duplicate_section(self, source_name: str, new_name: str) -> Section:
        """Duplicate an existing section under ``new_name``."""
        if any(s.name == new_name for s in self.sections):
            raise ValueError(f"Section {new_name!r} already exists")
        src = self.get_section(source_name)
        dup = src.copy(new_name=new_name)
        self.sections.append(dup)
        return dup

    def remove_section(self, name: str) -> None:
        """Remove section ``name`` from the project."""
        for idx, sec in enumerate(self.sections):
            if sec.name == name:
                del self.sections[idx]
                return
        raise KeyError(f"Section not found: {name!r}")

    def audible_channels(self) -> set[int]:
        """Return the set of channels currently audible after Mute/Solo rules."""
        soloed = {ch for ch, cfg in self.channels.items() if cfg.solo}
        if soloed:
            return soloed
        return {ch for ch, cfg in self.channels.items() if not cfg.muted}

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_schema_version": PROJECT_SCHEMA_VERSION,
            "name": self.name,
            "copyright_text": self.copyright_text,
            "tempo_bpm": self.tempo_bpm,
            "time_sig_num": self.time_sig_num,
            "time_sig_denom_pow": self.time_sig_denom_pow,
            "division": self.division,
            "channels": {str(ch): self.channels[ch].to_dict() for ch in ACCOMP_CHANNELS},
            "sections": [sec.to_dict() for sec in self.sections],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyleProject:
        ver = data.get("project_schema_version")
        if ver != PROJECT_SCHEMA_VERSION:
            raise ValueError(f"Unsupported project_schema_version: {ver!r}")
        raw_channels = data.get("channels", {})
        channels = {int(k): ChannelConfig.from_dict(v) for k, v in raw_channels.items()}
        sections = [Section.from_dict(s) for s in data.get("sections", [])]
        return cls(
            name=str(data.get("name", "Untitled")),
            copyright_text=str(data.get("copyright_text", "PSR-E Style Composer")),
            tempo_bpm=float(data.get("tempo_bpm", 120.0)),
            time_sig_num=int(data.get("time_sig_num", 4)),
            time_sig_denom_pow=int(data.get("time_sig_denom_pow", 2)),
            division=int(data.get("division", 480)),
            channels=channels,
            sections=sections,
        )


def default_channel_config(channel: int) -> ChannelConfig:
    """Return sensible default voice and mixer values for PSR-E channel ``8..15``."""
    defaults: dict[int, tuple[VoiceSelection, MixerSettings]] = {
        8: (VoiceSelection(127, 0, 0, "Standard Kit 1"), MixerSettings(100, 64, 30, 0)),
        9: (VoiceSelection(127, 0, 0, "Standard Kit 1"), MixerSettings(110, 64, 30, 0)),
        10: (VoiceSelection(0, 0, 33, "Fingered Bass"), MixerSettings(105, 64, 15, 0)),
        11: (VoiceSelection(0, 0, 0, "Acoustic Grand Piano"), MixerSettings(90, 52, 40, 0)),
        12: (VoiceSelection(0, 0, 24, "Nylon Guitar"), MixerSettings(85, 76, 40, 10)),
        13: (VoiceSelection(0, 0, 48, "String Ensemble 1"), MixerSettings(75, 64, 55, 20)),
        14: (VoiceSelection(0, 0, 27, "Electric Guitar (clean)"), MixerSettings(85, 42, 40, 15)),
        15: (VoiceSelection(0, 0, 65, "Alto Sax"), MixerSettings(85, 86, 45, 10)),
    }
    voice, mixer = defaults.get(channel, (VoiceSelection(), MixerSettings()))
    return ChannelConfig(channel=channel, voice=voice, mixer=mixer)


def default_casm_rule(channel: int) -> CasmRule:
    """Return sensible default SFF1 CASM parameters for accompaniment channel ``8..15``."""
    if channel == 8:
        return CasmRule(
            name="Perc    ",
            source_root=0,
            source_chord_type=0x02,
            ntr=1,
            ntt=0,
            rtr=1,
            high_key=7,
            chord_mute_hex="07 ff ff ff ff",
        )
    if channel == 9:
        return CasmRule(
            name="Drum    ",
            source_root=0,
            source_chord_type=0x02,
            ntr=1,
            ntt=0,
            rtr=1,
            high_key=7,
            chord_mute_hex="07 ff ff ff ff",
        )
    if channel == 10:
        return CasmRule(
            name="Bass    ",
            source_root=0,
            source_chord_type=0x00,
            ntr=0,
            ntt=3,
            rtr=2,
            high_key=7,
            chord_mute_hex="03 ff ff ff ff",
        )
    names = {
        11: "Chord1  ",
        12: "Chord2  ",
        13: "Pad     ",
        14: "Phrase1 ",
        15: "Phrase2 ",
    }
    ntt = 1 if channel in (14, 15) else 2
    return CasmRule(
        name=names.get(channel, "Channel "),
        source_root=0,
        source_chord_type=0x02,
        ntr=0,
        ntt=ntt,
        rtr=1,
        high_key=7,
        chord_mute_hex="03 ff ff ff ff",
    )


def save_project_json(project: StyleProject, path: str | Path) -> None:
    """Write ``project`` to an editable JSON file."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(project.to_dict(), indent=2) + "\n", encoding="utf-8")


def load_project_json(path: str | Path) -> StyleProject:
    """Load a ``StyleProject`` from a JSON file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return StyleProject.from_dict(data)


def _u7(val: int, name: str) -> int:
    if not (0 <= val <= 127):
        raise ValueError(f"{name} must be in 0..127, got {val}")
    return val

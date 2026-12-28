"""Data models for inspecting and configuring high-end style conversions."""

from __future__ import annotations

from dataclasses import dataclass, field

from project.model import VoiceSelection

PSRE_TARGET_SECTIONS: tuple[str, ...] = (
    "Intro A",
    "Main A",
    "Fill In AA",
    "Main B",
    "Fill In BB",
    "Ending A",
)


@dataclass(slots=True)
class SourceSectionInfo:
    """Summary of a single section inside the source style."""

    name: str
    start_tick: int
    end_tick: int
    bars: float
    note_count: int


@dataclass(slots=True)
class SourceChannelInfo:
    """Detected voice, note statistics, and compatibility flags for one destination channel."""

    dest_channel: int  # 8..15 (MIDI Ch 9..16)
    casm_name: str
    source_channels: list[int]
    bank_msb: int
    bank_lsb: int
    program: int
    note_count: int
    min_velocity: int
    max_velocity: int
    volume: int = 100
    pan: int = 64
    reverb: int = 40
    chorus: int = 0
    is_megavoice: bool = False
    is_s_series_voice: bool = False
    is_high_drum_kit: bool = False
    uses_guitar_ntr: bool = False
    suggested_voice: VoiceSelection = field(default_factory=VoiceSelection)

    @property
    def flags(self) -> list[str]:
        tags: list[str] = []
        if self.is_megavoice:
            tags.append("MEGA")
        if self.is_s_series_voice:
            tags.append("S-Voice")
        if self.is_high_drum_kit:
            tags.append("High Kit")
        if self.uses_guitar_ntr:
            tags.append("Guitar NTR")
        return tags


@dataclass(slots=True)
class SourceStyleInfo:
    """Full inspection report of a source SFF1 or SFF2 style file."""

    source_path: str
    file_size_bytes: int
    sff_format: str  # "SFF1" or "SFF2"
    division: int
    tempo_bpm: float
    time_sig_num: int
    time_sig_denom_pow: int
    bar_ticks: int
    has_ctb2: bool
    has_guitar_ntr: bool
    ots_size_bytes: int
    trailing_chunk_names: list[str]
    sections: list[SourceSectionInfo]
    channels: dict[int, SourceChannelInfo]  # keyed by dest_channel 8..15
    warnings: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ConversionOptions:
    """User-configurable options for converting SFF2 / 4-main styles to PSR-E SFF1."""

    # Maps each PSR-E target section name -> source section name (or None to leave blank)
    section_map: dict[str, str | None] = field(default_factory=dict)
    # Overrides destination channel voice (keyed by 8..15)
    voice_overrides: dict[int, VoiceSelection] = field(default_factory=dict)
    # Strip OTSc / MDB / FNRP trailing chunks (saves ~10-25 KB!)
    strip_extra_chunks: bool = True
    # Downsample high PPQ (e.g. 1920) to 480 PPQ for clean PSR-E compatibility & smaller size
    target_ppq: int | None = 480
    # Convert SFF2 Guitar NTR (0x02) -> SFF1 Root Fixed + Chord NTT
    convert_guitar_ntr: bool = True
    # MegaVoice velocity handling: "normalize" | "drop_low" | "keep"
    mega_velocity_mode: str = "normalize"
    # Strip non-standard Yamaha panel SysEx (43 76 ..., 43 73 ...)
    strip_panel_sysex: bool = True
    # Destination channels (8..15) completely excluded from the exported .sty
    muted_channels: set[int] = field(default_factory=set)

"""MIDI output backends: python-rtmidi (primary), optional FluidSynth, and test recorder."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import threading
import time
from typing import Iterable, Protocol, runtime_checkable


@runtime_checkable
class MidiOutputBackend(Protocol):
    """Protocol implemented by all live and offline MIDI output targets."""

    @property
    def name(self) -> str: ...

    @property
    def is_open(self) -> bool: ...

    def open(self) -> None: ...

    def close(self) -> None: ...

    def send_note_on(self, channel: int, note: int, velocity: int) -> None: ...

    def send_note_off(self, channel: int, note: int, velocity: int = 0) -> None: ...

    def send_cc(self, channel: int, controller: int, value: int) -> None: ...

    def send_program_change(self, channel: int, program: int) -> None: ...

    def send_sysex(self, data: bytes) -> None: ...

    def all_notes_off(self, channels: Iterable[int] = range(16)) -> None: ...


def list_midi_output_ports() -> list[str]:
    """Return names of available system MIDI output ports (USB-TO-HOST / ALSA / CoreMIDI)."""
    try:
        import rtmidi
    except ImportError:
        return []
    try:
        midi_out = rtmidi.MidiOut()
    except Exception:
        return []
    try:
        return list(midi_out.get_ports())
    except Exception:
        return []
    finally:
        midi_out.delete()


class RtMidiBackend:
    """Live MIDI output via ``python-rtmidi`` (primary workflow for PSR-E USB-TO-HOST)."""

    def __init__(self, port_index: int | None = None, port_name: str | None = None) -> None:
        self._requested_index = port_index
        self._requested_name = port_name
        self._midi_out = None
        self._opened_name = ""
        self._lock = threading.Lock()

    @property
    def name(self) -> str:
        return self._opened_name or self._requested_name or f"MIDI Port #{self._requested_index}"

    @property
    def is_open(self) -> bool:
        return self._midi_out is not None and bool(self._midi_out.is_port_open())

    def open(self) -> None:
        import rtmidi

        with self._lock:
            if self.is_open:
                return
            midi_out = rtmidi.MidiOut()
            ports = list(midi_out.get_ports())
            if not ports:
                midi_out.delete()
                raise RuntimeError("No Windows MIDI output ports found")

            idx: int | None = None
            if self._requested_name is not None:
                needle = self._requested_name.lower()
                for i, p in enumerate(ports):
                    if needle in p.lower():
                        idx = i
                        break
                if idx is None:
                    midi_out.delete()
                    raise RuntimeError(
                        f"MIDI port matching {self._requested_name!r} not found. Available: {ports}"
                    )
            elif self._requested_index is not None:
                if not (0 <= self._requested_index < len(ports)):
                    midi_out.delete()
                    raise RuntimeError(
                        f"MIDI port index {self._requested_index} out of range (0..{len(ports) - 1}). "
                        f"Available: {ports}"
                    )
                idx = self._requested_index
            else:
                idx = 0

            midi_out.open_port(idx)
            self._midi_out = midi_out
            self._opened_name = ports[idx]

    def close(self) -> None:
        with self._lock:
            if self._midi_out is not None:
                try:
                    if self._midi_out.is_port_open():
                        self._midi_out.close_port()
                finally:
                    self._midi_out.delete()
                    self._midi_out = None
                    self._opened_name = ""

    def _send(self, msg: list[int]) -> None:
        with self._lock:
            if self._midi_out is not None and self._midi_out.is_port_open():
                self._midi_out.send_message(msg)

    def send_note_on(self, channel: int, note: int, velocity: int) -> None:
        self._send([0x90 | (channel & 0x0F), note & 0x7F, velocity & 0x7F])

    def send_note_off(self, channel: int, note: int, velocity: int = 0) -> None:
        self._send([0x80 | (channel & 0x0F), note & 0x7F, velocity & 0x7F])

    def send_cc(self, channel: int, controller: int, value: int) -> None:
        self._send([0xB0 | (channel & 0x0F), controller & 0x7F, value & 0x7F])

    def send_program_change(self, channel: int, program: int) -> None:
        self._send([0xC0 | (channel & 0x0F), program & 0x7F])

    def send_sysex(self, data: bytes) -> None:
        payload = bytearray(data)
        if not payload or payload[0] != 0xF0:
            payload.insert(0, 0xF0)
        if payload[-1] != 0xF7:
            payload.append(0xF7)
        self._send(list(payload))

    def all_notes_off(self, channels: Iterable[int] = range(16)) -> None:
        for ch in channels:
            self.send_cc(ch, 123, 0)
            self.send_cc(ch, 64, 0)


def is_fluidsynth_available() -> bool:
    """Return True if ``pyfluidsynth`` and its native FluidSynth library can be imported."""
    try:
        import fluidsynth  # noqa: F401
    except (ImportError, OSError):
        return False
    return True


class FluidSynthBackend:
    """Optional offline GM/XG ``.sf2`` playback backend via ``pyfluidsynth``.

    Intended strictly as an unplugged fallback when no PSR-E keyboard is connected.
    """

    def __init__(self, soundfont_path: str | Path, *, sample_rate: int = 44100, gain: float = 0.5) -> None:
        self._sf2_path = Path(soundfont_path)
        self._sample_rate = sample_rate
        self._gain = gain
        self._synth = None
        self._sfid: int | None = None
        self._lock = threading.Lock()

    @property
    def name(self) -> str:
        return f"FluidSynth ({self._sf2_path.name})"

    @property
    def is_open(self) -> bool:
        return self._synth is not None

    def open(self) -> None:
        if not is_fluidsynth_available():
            raise RuntimeError(
                "FluidSynth is not installed. Install `pyfluidsynth` and the FluidSynth "
                "Windows DLL, or select a live Windows MIDI Out port instead."
            )
        if not self._sf2_path.is_file():
            raise FileNotFoundError(f"SoundFont file not found: {self._sf2_path}")

        import fluidsynth

        with self._lock:
            if self._synth is not None:
                return
            synth = fluidsynth.Synth(gain=self._gain, samplerate=float(self._sample_rate))
            synth.start(driver="dsound")
            sfid = synth.sfload(str(self._sf2_path))
            if sfid == -1:
                synth.delete()
                raise RuntimeError(f"FluidSynth failed to load SoundFont: {self._sf2_path}")
            self._synth = synth
            self._sfid = sfid

    def close(self) -> None:
        with self._lock:
            if self._synth is not None:
                try:
                    self._synth.delete()
                finally:
                    self._synth = None
                    self._sfid = None

    def send_note_on(self, channel: int, note: int, velocity: int) -> None:
        with self._lock:
            if self._synth is not None:
                self._synth.noteon(channel & 0x0F, note & 0x7F, velocity & 0x7F)

    def send_note_off(self, channel: int, note: int, velocity: int = 0) -> None:
        with self._lock:
            if self._synth is not None:
                self._synth.noteoff(channel & 0x0F, note & 0x7F)

    def send_cc(self, channel: int, controller: int, value: int) -> None:
        with self._lock:
            if self._synth is not None:
                self._synth.cc(channel & 0x0F, controller & 0x7F, value & 0x7F)

    def send_program_change(self, channel: int, program: int) -> None:
        with self._lock:
            if self._synth is not None and self._sfid is not None:
                self._synth.program_change(channel & 0x0F, program & 0x7F)

    def send_sysex(self, data: bytes) -> None:
        # FluidSynth ignores XG SysEx setup in standard GM mode.
        return

    def all_notes_off(self, channels: Iterable[int] = range(16)) -> None:
        for ch in channels:
            self.send_cc(ch, 123, 0)
            self.send_cc(ch, 64, 0)


@dataclass(frozen=True, slots=True)
class RecordedMessage:
    """Timestamped MIDI message captured by ``RecordingMidiBackend``."""

    timestamp: float
    kind: str
    channel: int | None = None
    data1: int | None = None
    data2: int | None = None
    sysex: bytes = b""


class RecordingMidiBackend:
    """Thread-safe in-memory MIDI backend for tests and headless diagnostics."""

    def __init__(self, name: str = "RecordingBackend") -> None:
        self._name = name
        self._open = False
        self._lock = threading.Lock()
        self.messages: list[RecordedMessage] = []

    @property
    def name(self) -> str:
        return self._name

    @property
    def is_open(self) -> bool:
        return self._open

    def open(self) -> None:
        self._open = True

    def close(self) -> None:
        self._open = False

    def clear(self) -> None:
        with self._lock:
            self.messages.clear()

    def _record(
        self,
        kind: str,
        channel: int | None = None,
        data1: int | None = None,
        data2: int | None = None,
        sysex: bytes = b"",
    ) -> None:
        with self._lock:
            self.messages.append(
                RecordedMessage(
                    timestamp=time.perf_counter(),
                    kind=kind,
                    channel=channel,
                    data1=data1,
                    data2=data2,
                    sysex=sysex,
                )
            )

    def send_note_on(self, channel: int, note: int, velocity: int) -> None:
        self._record("note_on", channel, note, velocity)

    def send_note_off(self, channel: int, note: int, velocity: int = 0) -> None:
        self._record("note_off", channel, note, velocity)

    def send_cc(self, channel: int, controller: int, value: int) -> None:
        self._record("cc", channel, controller, value)

    def send_program_change(self, channel: int, program: int) -> None:
        self._record("program_change", channel, program)

    def send_sysex(self, data: bytes) -> None:
        self._record("sysex", sysex=bytes(data))

    def all_notes_off(self, channels: Iterable[int] = range(16)) -> None:
        for ch in channels:
            self.send_cc(ch, 123, 0)

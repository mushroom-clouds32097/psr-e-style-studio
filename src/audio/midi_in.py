"""Live MIDI In chord listener using python-rtmidi (polling or direct message feed)."""

from __future__ import annotations

import threading
from typing import Callable

from sff1.constants import NOTE_NAMES

from .chord_detect import detect_chord
from .chord_sim import TargetChord


def list_midi_input_ports() -> list[str]:
    """Return names of available system MIDI input ports."""
    try:
        import rtmidi
    except ImportError:
        return []
    try:
        midi_in = rtmidi.MidiIn()
    except Exception:
        return []
    try:
        return list(midi_in.get_ports())
    except Exception:
        return []
    finally:
        midi_in.delete()


def format_note_name(note: int) -> str:
    """Format a MIDI note number like ``48`` as ``C3``."""
    return f"{NOTE_NAMES[note % 12]}{note // 12 - 1}"


class MidiInChordListener:
    """Listens to live MIDI In notes and detects held chords cleanly.

    Designed for safe main-thread polling via :meth:`poll` on Windows (avoids
    cross-thread callback issues with PySide6 / Python 3.14). Notes above
    ``split_max_note`` are ignored for chord detection so right-hand melodies
    can be isolated when a split point is chosen.
    """

    def __init__(
        self,
        on_chord: Callable[[TargetChord], None],
        *,
        on_activity: Callable[[str], None] | None = None,
        port_index: int = 0,
        split_max_note: int = 127,
    ) -> None:
        self._on_chord = on_chord
        self._on_activity = on_activity
        self._port_index = port_index
        self._split_max_note = split_max_note
        self._midi_in = None
        self._lock = threading.Lock()
        self._held_notes: set[int] = set()
        self._last_chord: TargetChord | None = None
        self._port_name = ""

    @property
    def is_open(self) -> bool:
        return self._midi_in is not None and bool(self._midi_in.is_port_open())

    @property
    def port_name(self) -> str:
        return self._port_name

    @property
    def held_notes(self) -> frozenset[int]:
        with self._lock:
            return frozenset(self._held_notes)

    def set_split_max_note(self, max_note: int) -> None:
        with self._lock:
            self._split_max_note = max(0, min(127, max_note))
            self._held_notes = {n for n in self._held_notes if n <= self._split_max_note}

    def open(self) -> None:
        import rtmidi

        with self._lock:
            if self.is_open:
                return
            midi_in = rtmidi.MidiIn()
            ports = list(midi_in.get_ports())
            if not ports:
                midi_in.delete()
                raise RuntimeError("No Windows MIDI input ports found")
            if not (0 <= self._port_index < len(ports)):
                midi_in.delete()
                raise RuntimeError(
                    f"MIDI input port index {self._port_index} out of range (0..{len(ports) - 1})."
                )
            midi_in.open_port(self._port_index)
            midi_in.ignore_types(sysex=True, timing=True, active_sense=True)
            self._midi_in = midi_in
            self._port_name = ports[self._port_index]
            self._held_notes.clear()
            self._last_chord = None

    def close(self) -> None:
        with self._lock:
            if self._midi_in is not None:
                try:
                    if self._midi_in.is_port_open():
                        self._midi_in.close_port()
                finally:
                    self._midi_in.delete()
                    self._midi_in = None
                    self._port_name = ""
                    self._held_notes.clear()
                    self._last_chord = None

    def poll(self) -> list[TargetChord]:
        """Drain all queued MIDI In messages and return any newly detected chords."""
        if not self.is_open:
            return []
        found: list[TargetChord] = []
        while True:
            with self._lock:
                if self._midi_in is None:
                    break
                event = self._midi_in.get_message()
            if not event:
                break
            msg, _delta = event
            chord = self.process_raw_message(msg)
            if chord is not None:
                found.append(chord)
        return found

    def process_raw_message(self, message: list[int]) -> TargetChord | None:
        """Process a single raw MIDI message (also exposed directly for unit testing)."""
        if len(message) < 3:
            return None
        status = message[0]
        msg_type = status & 0xF0
        channel = status & 0x0F
        if channel == 9:  # ignore drum channel
            return None
        if msg_type not in (0x80, 0x90):
            return None

        note = message[1] & 0x7F
        vel = message[2] & 0x7F
        is_note_on = msg_type == 0x90 and vel > 0

        detected: TargetChord | None = None
        should_emit = False
        activity_msg: str | None = None

        with self._lock:
            above_split = note > self._split_max_note
            if is_note_on:
                if above_split:
                    activity_msg = f"Ignored {format_note_name(note)} ({note}) Ch{channel + 1} [above split]"
                else:
                    self._held_notes.add(note)
                    held_str = ",".join(format_note_name(n) for n in sorted(self._held_notes))
                    detected = detect_chord(self._held_notes)
                    activity_msg = (
                        f"Key: {format_note_name(note)} Ch{channel + 1} | Held: {held_str}"
                    )
                    if detected is not None and detected != self._last_chord:
                        self._last_chord = detected
                        should_emit = True
            else:
                # Discard on release without re-triggering so lifting fingers
                # asynchronously never misfires a stray chord (e.g. F -> C).
                self._held_notes.discard(note)

        if activity_msg is not None and self._on_activity is not None:
            self._on_activity(activity_msg)
        if should_emit and detected is not None:
            self._on_chord(detected)
            return detected
        return None

"""Steady looped real-time playback clock for StyleProject auditioning."""

from __future__ import annotations

from dataclasses import dataclass
import threading
import time
from typing import Callable

from project.model import ACCOMP_CHANNELS, DRUM_CHANNELS, CasmRule, StyleProject
from sff1.constants import SYSEX_GM_ON, SYSEX_XG_ON

from .backends import MidiOutputBackend

# Optional Phase 4 hook: (channel, source_note, casm_rule) -> transposed_note or None to mute.
NoteTransform = Callable[[int, int, CasmRule], int | None]


@dataclass(frozen=True, slots=True)
class _ScheduledNoteEvent:
    tick: int
    is_on: bool
    channel: int
    note: int
    velocity: int


class StylePlayer:
    """Real-time looped playback scheduler targeting any ``MidiOutputBackend``.

    Uses ``time.perf_counter()`` with sub-2 ms wait granularity to drive steady
    loop playback over USB-TO-HOST MIDI while tracking all active notes so stop,
    loop wrap, and mute changes never leave hanging notes on the keyboard.
    """

    def __init__(
        self,
        project: StyleProject,
        backend: MidiOutputBackend,
        *,
        section_name: str | None = None,
        note_transform: NoteTransform | None = None,
        send_xg_init: bool = True,
    ) -> None:
        self.project = project
        self.backend = backend
        self._send_xg_init = send_xg_init
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._playing = False
        self._playhead_tick = 0
        self._loop_count = 0
        self._section_elapsed_ticks = 0.0
        self._note_transform = note_transform

        if section_name is not None:
            self._current_section_name = section_name
        elif project.sections:
            self._current_section_name = project.sections[0].name
        else:
            self._current_section_name = ""
        self._queued_section_name: str | None = None

        # Maps (channel, source_note) -> sounded_note so Note Off always matches Note On
        self._active_notes: dict[tuple[int, int], int] = {}
        self._events_dirty = False

    @property
    def is_playing(self) -> bool:
        return self._playing

    @property
    def current_section_name(self) -> str:
        with self._lock:
            return self._current_section_name

    @property
    def queued_section_name(self) -> str | None:
        with self._lock:
            return self._queued_section_name

    @property
    def playhead_tick(self) -> int:
        with self._lock:
            return self._playhead_tick

    @property
    def loop_count(self) -> int:
        with self._lock:
            return self._loop_count

    @property
    def section_elapsed_ticks(self) -> float:
        """Cumulative ticks played inside the current section (survives section wrap)."""
        with self._lock:
            return self._section_elapsed_ticks

    def set_project(self, project: StyleProject, *, section_name: str | None = None) -> None:
        """Swap the active ``StyleProject`` safely and rebuild events on the next tick."""
        with self._lock:
            self.project = project
            if section_name is not None:
                self._current_section_name = section_name
            elif project.sections and not any(s.name == self._current_section_name for s in project.sections):
                self._current_section_name = project.sections[0].name
            self._queued_section_name = None
            self._events_dirty = True

    def notify_notes_changed(self) -> None:
        """Request an immediate event rebuild on the next tick after live edits."""
        with self._lock:
            self._events_dirty = True

    def set_section(self, section_name: str, *, quantized: bool = False) -> None:
        """Switch to ``section_name`` immediately or queued for the next loop boundary."""
        with self._lock:
            self.project.get_section(section_name)  # validate existence
            if quantized and self._playing:
                self._queued_section_name = section_name
            else:
                self._current_section_name = section_name
                self._queued_section_name = None
                self._playhead_tick = 0
                self._section_elapsed_ticks = 0.0
                self._release_all_active_notes()

    def set_tempo(self, bpm: float) -> None:
        """Update playback tempo live (takes effect immediately on the next tick)."""
        if not (20.0 <= bpm <= 300.0):
            raise ValueError(f"Tempo BPM out of range (20..300): {bpm}")
        with self._lock:
            self.project.tempo_bpm = float(bpm)

    def set_note_transform(self, transform: NoteTransform | None) -> None:
        """Install or clear a real-time note transposition hook (used in Phase 4)."""
        with self._lock:
            self._note_transform = transform

    def send_channel_setup(self, channel: int) -> None:
        """Send Bank MSB/LSB, Program Change, and mixer CCs 7/10/91/93 for one channel."""
        with self._lock:
            cfg = self.project.channels[channel]
            msb = 127 if channel in DRUM_CHANNELS else cfg.voice.bank_msb
            lsb = 0 if channel in DRUM_CHANNELS else cfg.voice.bank_lsb
            self.backend.send_cc(channel, 0, msb)
            self.backend.send_cc(channel, 32, lsb)
            self.backend.send_program_change(channel, cfg.voice.program)
            self.backend.send_cc(channel, 7, cfg.mixer.volume)
            self.backend.send_cc(channel, 10, cfg.mixer.pan)
            self.backend.send_cc(channel, 91, cfg.mixer.reverb)
            self.backend.send_cc(channel, 93, cfg.mixer.chorus)

    def send_all_channel_setups(self, *, include_sysex: bool = True) -> None:
        """Emit Measure 1 initialization (optional GM/XG System On + all 8 channel setups)."""
        if not self.backend.is_open:
            return
        if include_sysex and self._send_xg_init:
            self.backend.send_sysex(SYSEX_GM_ON)
            self.backend.send_sysex(SYSEX_XG_ON)
            # Give real hardware keyboards (e.g. PSR-E353) time to finish XG reset
            # before sending Bank MSB/LSB, Program Change, mixer CCs, and notes.
            time.sleep(0.05)
        for ch in ACCOMP_CHANNELS:
            self.send_channel_setup(ch)
        if include_sysex and self._send_xg_init:
            time.sleep(0.02)

    def start(self, *, section_name: str | None = None, send_init: bool = True) -> None:
        """Start looped real-time playback on a background daemon thread."""
        with self._lock:
            if self._playing:
                return
            if section_name is not None:
                self.project.get_section(section_name)
                self._current_section_name = section_name
            if not self._current_section_name:
                if not self.project.sections:
                    raise ValueError("Cannot start playback: project has no sections")
                self._current_section_name = self.project.sections[0].name
            if not self.backend.is_open:
                self.backend.open()
            if send_init:
                self.send_all_channel_setups()

            self._stop_event.clear()
            self._playhead_tick = 0
            self._loop_count = 0
            self._section_elapsed_ticks = 0.0
            self._playing = True
            self._thread = threading.Thread(target=self._run_loop, name="Sff1StylePlayer", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        """Stop playback cleanly and release all active notes."""
        self._stop_event.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        with self._lock:
            self._thread = None
            self._playing = False
            self._playhead_tick = 0
            self._release_all_active_notes()
            if self.backend.is_open:
                self.backend.all_notes_off(ACCOMP_CHANNELS)

    def panic(self) -> None:
        """Emergency All Notes Off on all accompaniment channels."""
        with self._lock:
            self._release_all_active_notes()
            if self.backend.is_open:
                self.backend.all_notes_off(ACCOMP_CHANNELS)

    def _release_all_active_notes(self) -> None:
        if not self._active_notes:
            return
        for (ch, _src_note), sounded_note in list(self._active_notes.items()):
            if self.backend.is_open:
                self.backend.send_note_off(ch, sounded_note, 0)
        self._active_notes.clear()

    def _build_section_events(self, section_name: str) -> tuple[list[_ScheduledNoteEvent], int]:
        section = self.project.get_section(section_name)
        sec_len = self.project.section_length_ticks(section)
        events: list[_ScheduledNoteEvent] = []
        for ch in ACCOMP_CHANNELS:
            for note in section.tracks[ch].notes:
                if note.tick >= sec_len:
                    continue
                end_tick = min(sec_len, note.tick + note.length)
                events.append(_ScheduledNoteEvent(note.tick, True, ch, note.note, note.velocity))
                events.append(_ScheduledNoteEvent(end_tick, False, ch, note.note, 0))
        # Note Off strictly before Note On at the same tick
        events.sort(key=lambda e: (e.tick, 0 if not e.is_on else 1, e.channel, e.note))
        return events, sec_len

    def _run_loop(self) -> None:
        last_time = time.perf_counter()
        cur_tick_f = 0.0

        while not self._stop_event.is_set():
            with self._lock:
                sec_name = self._current_section_name
                events, sec_len = self._build_section_events(sec_name)
                division = self.project.division
                bpm = self.project.tempo_bpm
                audible = self.project.audible_channels()
                transform = self._note_transform
                section = self.project.get_section(sec_name)

            # Dispatch all events due at or before current tick position in this loop
            next_idx = 0
            cur_tick_f = 0.0
            last_time = time.perf_counter()

            while not self._stop_event.is_set():
                now = time.perf_counter()
                dt = now - last_time
                last_time = now

                with self._lock:
                    if self._current_section_name != sec_name:
                        # Immediate section change requested
                        break
                    if self._events_dirty:
                        self._events_dirty = False
                        self._release_all_active_notes()
                        section = self.project.get_section(sec_name)
                        events, sec_len = self._build_section_events(sec_name)
                        cur_tick_f = min(cur_tick_f, max(0.0, float(sec_len - 1)))
                        next_idx = 0
                        while next_idx < len(events) and events[next_idx].tick < int(cur_tick_f):
                            next_idx += 1
                    bpm = self.project.tempo_bpm
                    division = self.project.division
                    audible = self.project.audible_channels()
                    transform = self._note_transform
                    ticks_per_sec = (bpm / 60.0) * division
                    cur_tick_f += dt * ticks_per_sec
                    self._section_elapsed_ticks += dt * ticks_per_sec
                    cur_tick = int(cur_tick_f)
                    self._playhead_tick = min(cur_tick, sec_len)

                    # Re-check section events only when needed; dispatch due events
                    while next_idx < len(events) and events[next_idx].tick <= cur_tick:
                        ev = events[next_idx]
                        next_idx += 1
                        if ev.is_on:
                            if ev.channel not in audible:
                                continue
                            casm_rule = section.tracks[ev.channel].casm
                            sounded = ev.note
                            if transform is not None:
                                mapped = transform(ev.channel, ev.note, casm_rule)
                                if mapped is None:
                                    continue
                                sounded = max(0, min(127, mapped))
                            key = (ev.channel, ev.note)
                            if key in self._active_notes:
                                self.backend.send_note_off(ev.channel, self._active_notes[key], 0)
                            self._active_notes[key] = sounded
                            self.backend.send_note_on(ev.channel, sounded, ev.velocity)
                        else:
                            key = (ev.channel, ev.note)
                            sounded = self._active_notes.pop(key, None)
                            if sounded is not None:
                                self.backend.send_note_off(ev.channel, sounded, 0)

                    if cur_tick_f >= sec_len:
                        # End of loop: release lingering notes and swap queued section if any
                        self._release_all_active_notes()
                        self._loop_count += 1
                        if self._queued_section_name is not None:
                            self._current_section_name = self._queued_section_name
                            self._queued_section_name = None
                            self._section_elapsed_ticks = 0.0
                        self._playhead_tick = 0
                        break

                    # Compute sleep time until next event or loop end (capped at 2 ms for responsive UI/stop)
                    target_tick = events[next_idx].tick if next_idx < len(events) else sec_len
                    ticks_left = max(0.0, target_tick - cur_tick_f)
                    wait_sec = ticks_left / ticks_per_sec if ticks_per_sec > 0 else 0.002

                self._stop_event.wait(timeout=min(0.002, max(0.0005, wait_sec)))

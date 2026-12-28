"""SMF0 (MThd / MTrk) parser, event model, canonical sorter, and writer."""

from __future__ import annotations

from dataclasses import dataclass
import struct
from typing import Any

from .constants import (
    SORT_PRIORITY_CC,
    SORT_PRIORITY_END_OF_TRACK,
    SORT_PRIORITY_META,
    SORT_PRIORITY_NOTE_OFF,
    SORT_PRIORITY_NOTE_ON,
    SORT_PRIORITY_OTHER_CHANNEL,
    SORT_PRIORITY_PROGRAM_CHANGE,
    SORT_PRIORITY_SYSEX,
)
from .vlq import decode_vlq, encode_vlq

MTHD_STRUCT = struct.Struct(">HHH")


@dataclass(frozen=True, slots=True)
class MidiHeader:
    """Parsed contents of an SMF ``MThd`` header chunk."""

    format: int
    num_tracks: int
    division: int
    extra: bytes = b""

    def to_dict(self) -> dict[str, Any]:
        """Serialize header to a JSON-compatible dictionary."""
        result: dict[str, Any] = {
            "format": self.format,
            "num_tracks": self.num_tracks,
            "division": self.division,
        }
        if self.extra:
            result["extra_hex"] = self.extra.hex(" ")
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MidiHeader:
        """Deserialize header from a dictionary."""
        extra_hex = data.get("extra_hex", "")
        return cls(
            format=int(data["format"]),
            num_tracks=int(data["num_tracks"]),
            division=int(data["division"]),
            extra=bytes.fromhex(extra_hex) if extra_hex else b"",
        )


@dataclass(frozen=True, slots=True)
class MidiEvent:
    """A single SMF MIDI event anchored at an absolute tick position.

    Kinds:
        - ``meta``: ``meta_type`` (0..127), ``data`` (bytes)
        - ``sysex``: ``status`` (0xF0 or 0xF7), ``data`` (bytes)
        - ``note_off``: ``channel`` (0..15), ``note`` (0..127), ``velocity`` (0..127)
        - ``note_on``: ``channel`` (0..15), ``note`` (0..127), ``velocity`` (0..127)
        - ``poly_aftertouch``: ``channel`` (0..15), ``note`` (0..127), ``value`` (0..127)
        - ``cc``: ``channel`` (0..15), ``controller`` (0..127), ``value`` (0..127)
        - ``program_change``: ``channel`` (0..15), ``program`` (0..127)
        - ``channel_aftertouch``: ``channel`` (0..15), ``value`` (0..127)
        - ``pitch_bend``: ``channel`` (0..15), ``value`` (-8192..8191)
    """

    tick: int
    kind: str
    channel: int | None = None
    meta_type: int | None = None
    status: int | None = None
    note: int | None = None
    velocity: int | None = None
    controller: int | None = None
    program: int | None = None
    value: int | None = None
    data: bytes = b""

    def is_end_of_track(self) -> bool:
        """Return True if this event is the SMF End of Track meta event."""
        return self.kind == "meta" and self.meta_type == 0x2F

    def is_note_on_audible(self) -> bool:
        """Return True if this event triggers a note (Note On with velocity > 0)."""
        return self.kind == "note_on" and (self.velocity or 0) > 0

    def is_note_off_equivalent(self) -> bool:
        """Return True if this event releases a note (Note Off or Note On vel=0)."""
        return self.kind == "note_off" or (self.kind == "note_on" and (self.velocity or 0) == 0)

    def marker_text(self) -> str | None:
        """Return decoded ASCII text if this is a Marker (0x06) meta event."""
        if self.kind == "meta" and self.meta_type == 0x06:
            return self.data.decode("ascii", errors="replace")
        return None

    def tempo_us_per_qn(self) -> int | None:
        """Return microseconds per quarter note if this is a Set Tempo (0x51) event."""
        if self.kind == "meta" and self.meta_type == 0x51 and len(self.data) == 3:
            return int.from_bytes(self.data, "big")
        return None

    def time_signature(self) -> tuple[int, int, int, int] | None:
        """Return ``(num, denom_pow, clocks_per_click, thirty_seconds)`` if TimeSig (0x58)."""
        if self.kind == "meta" and self.meta_type == 0x58 and len(self.data) == 4:
            return (self.data[0], self.data[1], self.data[2], self.data[3])
        return None

    def to_dict(self) -> dict[str, Any]:
        """Convert event to a readable, lossless JSON-compatible dictionary."""
        out: dict[str, Any] = {"tick": self.tick, "kind": self.kind}
        if self.kind == "meta":
            out["meta_type"] = self.meta_type
            # Store lossless ASCII text for human-readable text meta events when possible.
            if self.meta_type in (0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07):
                try:
                    text = self.data.decode("ascii")
                    out["text"] = text
                    return out
                except UnicodeDecodeError:
                    pass
            elif self.meta_type == 0x51 and len(self.data) == 3:
                us = int.from_bytes(self.data, "big")
                out["us_per_qn"] = us
                out["bpm"] = round(60_000_000 / us, 3) if us > 0 else 0
                return out
            elif self.meta_type == 0x58 and len(self.data) == 4:
                out["numerator"] = self.data[0]
                out["denominator_power"] = self.data[1]
                out["clocks_per_click"] = self.data[2]
                out["thirty_seconds_per_quarter"] = self.data[3]
                return out
            out["data_hex"] = self.data.hex(" ")
            return out

        if self.kind == "sysex":
            out["status"] = self.status
            out["data_hex"] = self.data.hex(" ")
            return out

        out["channel"] = self.channel
        if self.kind in ("note_on", "note_off"):
            out["note"] = self.note
            out["velocity"] = self.velocity
        elif self.kind == "poly_aftertouch":
            out["note"] = self.note
            out["value"] = self.value
        elif self.kind == "cc":
            out["controller"] = self.controller
            out["value"] = self.value
        elif self.kind == "program_change":
            out["program"] = self.program
        elif self.kind in ("channel_aftertouch", "pitch_bend"):
            out["value"] = self.value
        else:
            out["data_hex"] = self.data.hex(" ")
        return out

    @classmethod
    def from_dict(cls, item: dict[str, Any]) -> MidiEvent:
        """Reconstruct a ``MidiEvent`` from its JSON dictionary representation."""
        tick = int(item["tick"])
        kind = str(item["kind"])
        if tick < 0:
            raise ValueError(f"Event tick must be non-negative, got {tick}")

        if kind == "meta":
            meta_type = int(item["meta_type"])
            if not (0 <= meta_type <= 0x7F):
                raise ValueError(f"Meta type out of range (0..127): {meta_type}")
            if "text" in item:
                data = str(item["text"]).encode("ascii")
            elif "us_per_qn" in item:
                data = int(item["us_per_qn"]).to_bytes(3, "big")
            elif "numerator" in item:
                data = bytes(
                    [
                        int(item["numerator"]),
                        int(item["denominator_power"]),
                        int(item["clocks_per_click"]),
                        int(item["thirty_seconds_per_quarter"]),
                    ]
                )
            else:
                hex_str = str(item.get("data_hex", ""))
                data = bytes.fromhex(hex_str) if hex_str else b""
            return cls(tick=tick, kind="meta", meta_type=meta_type, data=data)

        if kind == "sysex":
            status = int(item.get("status", 0xF0))
            if status not in (0xF0, 0xF7):
                raise ValueError(f"SysEx status must be 0xF0 or 0xF7, got {status:#x}")
            hex_str = str(item.get("data_hex", ""))
            data = bytes.fromhex(hex_str) if hex_str else b""
            return cls(tick=tick, kind="sysex", status=status, data=data)

        channel = int(item["channel"])
        if not (0 <= channel <= 15):
            raise ValueError(f"MIDI channel out of range (0..15): {channel}")

        if kind in ("note_on", "note_off"):
            note = int(item["note"])
            velocity = int(item["velocity"])
            _validate_u7(note, "note")
            _validate_u7(velocity, "velocity")
            return cls(tick=tick, kind=kind, channel=channel, note=note, velocity=velocity)

        if kind == "poly_aftertouch":
            note = int(item["note"])
            value = int(item["value"])
            _validate_u7(note, "note")
            _validate_u7(value, "poly_aftertouch value")
            return cls(tick=tick, kind=kind, channel=channel, note=note, value=value)

        if kind == "cc":
            controller = int(item["controller"])
            value = int(item["value"])
            _validate_u7(controller, "controller")
            _validate_u7(value, "cc value")
            return cls(tick=tick, kind=kind, channel=channel, controller=controller, value=value)

        if kind == "program_change":
            program = int(item["program"])
            _validate_u7(program, "program")
            return cls(tick=tick, kind=kind, channel=channel, program=program)

        if kind == "channel_aftertouch":
            value = int(item["value"])
            _validate_u7(value, "channel_aftertouch value")
            return cls(tick=tick, kind=kind, channel=channel, value=value)

        if kind == "pitch_bend":
            value = int(item["value"])
            if not (-8192 <= value <= 8191):
                raise ValueError(f"Pitch bend out of range (-8192..8191): {value}")
            return cls(tick=tick, kind=kind, channel=channel, value=value)

        raise ValueError(f"Unknown MIDI event kind: {kind!r}")


def _validate_u7(val: int, label: str) -> None:
    if not (0 <= val <= 127):
        raise ValueError(f"MIDI {label} out of range (0..127): {val}")


def event_sort_priority(event: MidiEvent) -> int:
    """Return canonical same-tick sort priority for ``event``.

    Strict order: Meta -> SysEx -> CC -> Program Change -> Note Off -> Note On
    (with other channel events after Note On and End of Track always pinned last).
    ``NoteOn`` with velocity 0 is treated as ``NoteOff``.
    """
    if event.is_end_of_track():
        return SORT_PRIORITY_END_OF_TRACK
    if event.kind == "meta":
        return SORT_PRIORITY_META
    if event.kind == "sysex":
        return SORT_PRIORITY_SYSEX
    if event.kind == "cc":
        return SORT_PRIORITY_CC
    if event.kind == "program_change":
        return SORT_PRIORITY_PROGRAM_CHANGE
    if event.kind == "note_off" or (event.kind == "note_on" and (event.velocity or 0) == 0):
        return SORT_PRIORITY_NOTE_OFF
    if event.kind == "note_on":
        return SORT_PRIORITY_NOTE_ON
    return SORT_PRIORITY_OTHER_CHANNEL


def sort_events(events: list[MidiEvent]) -> list[MidiEvent]:
    """Stably sort events by absolute tick and canonical SFF1 same-tick priority.

    Any ``End of Track`` (0x2F) event is pinned at the very end so the emitted
    track is always structurally valid.
    """
    non_eot = [ev for ev in events if not ev.is_end_of_track()]
    eot = [ev for ev in events if ev.is_end_of_track()]
    non_eot.sort(key=lambda ev: (ev.tick, event_sort_priority(ev)))
    if not eot:
        last_tick = non_eot[-1].tick if non_eot else 0
        eot = [MidiEvent(tick=last_tick, kind="meta", meta_type=0x2F, data=b"")]
    else:
        max_tick = non_eot[-1].tick if non_eot else 0
        last_eot = eot[-1]
        if last_eot.tick < max_tick:
            eot = [MidiEvent(tick=max_tick, kind="meta", meta_type=0x2F, data=b"")]
        else:
            eot = [last_eot]
    return non_eot + eot


def parse_mthd(payload: bytes) -> MidiHeader:
    """Parse an SMF ``MThd`` chunk payload (6+ bytes)."""
    if len(payload) < 6:
        raise ValueError(f"MThd payload too short: expected >= 6 bytes, got {len(payload)}")
    fmt, num_tracks, division = MTHD_STRUCT.unpack_from(payload, 0)
    if division == 0:
        raise ValueError("MThd division (PPQ) must be non-zero")
    return MidiHeader(format=fmt, num_tracks=num_tracks, division=division, extra=payload[6:])


def write_mthd(header: MidiHeader) -> bytes:
    """Serialize a ``MidiHeader`` into an SMF ``MThd`` chunk payload."""
    if header.division <= 0 or header.division > 0xFFFF:
        raise ValueError(f"Invalid MThd division: {header.division}")
    return MTHD_STRUCT.pack(header.format, header.num_tracks, header.division) + header.extra


def parse_mtrk(payload: bytes) -> list[MidiEvent]:
    """Parse an SMF ``MTrk`` chunk payload into absolute-tick ``MidiEvent`` items.

    Supports MIDI running status for channel messages (0x80..0xEF) and resets
    running status on Meta (0xFF) and SysEx (0xF0/0xF7) events per SMF 1.0.
    """
    events: list[MidiEvent] = []
    pos = 0
    total = len(payload)
    abs_tick = 0
    running_status: int | None = None

    while pos < total:
        delta, pos = decode_vlq(payload, pos)
        abs_tick += delta
        if pos >= total:
            raise ValueError(f"Truncated MIDI event status byte at MTrk offset {pos}")

        peek = payload[pos]
        if peek < 0x80:
            if running_status is None:
                raise ValueError(
                    f"Data byte 0x{peek:02X} encountered with no running status at MTrk offset {pos}"
                )
            status = running_status
        else:
            status = peek
            pos += 1
            if status < 0xF0:
                running_status = status
            elif status in (0xF0, 0xF7):
                running_status = None
            elif status == 0xFF:
                running_status = None

        if status == 0xFF:
            if pos >= total:
                raise ValueError(f"Truncated meta event type at MTrk offset {pos}")
            meta_type = payload[pos]
            pos += 1
            length, pos = decode_vlq(payload, pos)
            end = pos + length
            if end > total:
                raise ValueError(
                    f"Truncated meta event 0x{meta_type:02X} at MTrk offset {pos} "
                    f"(declared {length} bytes, {total - pos} remaining)"
                )
            events.append(
                MidiEvent(tick=abs_tick, kind="meta", meta_type=meta_type, data=payload[pos:end])
            )
            pos = end
        elif status in (0xF0, 0xF7):
            length, pos = decode_vlq(payload, pos)
            end = pos + length
            if end > total:
                raise ValueError(
                    f"Truncated SysEx 0x{status:02X} at MTrk offset {pos} "
                    f"(declared {length} bytes, {total - pos} remaining)"
                )
            events.append(
                MidiEvent(tick=abs_tick, kind="sysex", status=status, data=payload[pos:end])
            )
            pos = end
        else:
            msg_type = status & 0xF0
            channel = status & 0x0F
            if msg_type in (0xC0, 0xD0):
                if pos >= total:
                    raise ValueError(f"Truncated 1-byte channel message 0x{status:02X} at {pos}")
                d1 = payload[pos]
                pos += 1
                if msg_type == 0xC0:
                    events.append(
                        MidiEvent(tick=abs_tick, kind="program_change", channel=channel, program=d1)
                    )
                else:
                    events.append(
                        MidiEvent(tick=abs_tick, kind="channel_aftertouch", channel=channel, value=d1)
                    )
            elif msg_type in (0x80, 0x90, 0xA0, 0xB0, 0xE0):
                if pos + 2 > total:
                    raise ValueError(f"Truncated 2-byte channel message 0x{status:02X} at {pos}")
                d1 = payload[pos]
                d2 = payload[pos + 1]
                pos += 2
                if msg_type == 0x80:
                    events.append(
                        MidiEvent(tick=abs_tick, kind="note_off", channel=channel, note=d1, velocity=d2)
                    )
                elif msg_type == 0x90:
                    events.append(
                        MidiEvent(tick=abs_tick, kind="note_on", channel=channel, note=d1, velocity=d2)
                    )
                elif msg_type == 0xA0:
                    events.append(
                        MidiEvent(
                            tick=abs_tick, kind="poly_aftertouch", channel=channel, note=d1, value=d2
                        )
                    )
                elif msg_type == 0xB0:
                    events.append(
                        MidiEvent(tick=abs_tick, kind="cc", channel=channel, controller=d1, value=d2)
                    )
                else:
                    bend = ((d2 << 7) | d1) - 8192
                    events.append(
                        MidiEvent(tick=abs_tick, kind="pitch_bend", channel=channel, value=bend)
                    )
            else:
                raise ValueError(f"Unsupported MIDI status byte 0x{status:02X} at MTrk offset {pos - 1}")

    return events


def write_mtrk(
    events: list[MidiEvent],
    *,
    use_running_status: bool = True,
    apply_sort: bool = True,
) -> bytes:
    """Serialize ``MidiEvent`` items into an SMF ``MTrk`` chunk payload.

    Args:
        events: Absolute-tick MIDI events.
        use_running_status: Emit MIDI running status for consecutive channel
            messages sharing a status byte (matches Yamaha SFF1 convention and
            reduces file size for PSR-E limits).
        apply_sort: Apply strict same-tick sorting
            (``Meta -> SysEx -> CC -> Program Change -> Note Off -> Note On``).
    """
    ordered = sort_events(events) if apply_sort else events
    out = bytearray()
    prev_tick = 0
    running_status: int | None = None

    for ev in ordered:
        delta = ev.tick - prev_tick
        if delta < 0:
            raise ValueError(
                f"Events out of chronological order at tick {ev.tick} (previous tick {prev_tick})"
            )
        prev_tick = ev.tick
        out.extend(encode_vlq(delta))

        if ev.kind == "meta":
            if ev.meta_type is None:
                raise ValueError("Meta event missing meta_type")
            out.append(0xFF)
            out.append(ev.meta_type & 0x7F)
            out.extend(encode_vlq(len(ev.data)))
            out.extend(ev.data)
            running_status = None
        elif ev.kind == "sysex":
            status = ev.status if ev.status is not None else 0xF0
            if status not in (0xF0, 0xF7):
                raise ValueError(f"Invalid SysEx status: {status:#x}")
            out.append(status)
            out.extend(encode_vlq(len(ev.data)))
            out.extend(ev.data)
            running_status = None
        else:
            status, payload = _encode_channel_event(ev)
            if use_running_status and status == running_status:
                out.extend(payload)
            else:
                out.append(status)
                out.extend(payload)
                running_status = status

    return bytes(out)


def _encode_channel_event(ev: MidiEvent) -> tuple[int, bytes]:
    if ev.channel is None or not (0 <= ev.channel <= 15):
        raise ValueError(f"Invalid MIDI channel for {ev.kind}: {ev.channel}")
    ch = ev.channel
    if ev.kind == "note_off":
        return 0x80 | ch, bytes([ev.note or 0, ev.velocity or 0])
    if ev.kind == "note_on":
        return 0x90 | ch, bytes([ev.note or 0, ev.velocity or 0])
    if ev.kind == "poly_aftertouch":
        return 0xA0 | ch, bytes([ev.note or 0, ev.value or 0])
    if ev.kind == "cc":
        return 0xB0 | ch, bytes([ev.controller or 0, ev.value or 0])
    if ev.kind == "program_change":
        return 0xC0 | ch, bytes([ev.program or 0])
    if ev.kind == "channel_aftertouch":
        return 0xD0 | ch, bytes([ev.value or 0])
    if ev.kind == "pitch_bend":
        raw = (ev.value or 0) + 8192
        if not (0 <= raw <= 16383):
            raise ValueError(f"Pitch bend value out of range: {ev.value}")
        return 0xE0 | ch, bytes([raw & 0x7F, (raw >> 7) & 0x7F])
    raise ValueError(f"Cannot encode unknown MIDI event kind: {ev.kind!r}")


def ticks_per_bar(division: int, numerator: int = 4, denominator_power: int = 2) -> int:
    """Compute ticks per measure from PPQ ``division`` and MIDI time signature."""
    denom = 2**denominator_power
    return int(round(division * 4 * numerator / denom))

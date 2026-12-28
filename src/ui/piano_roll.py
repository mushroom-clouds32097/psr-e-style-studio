"""Piano roll editor widget with source-chord guide highlighting for Ch 11-16."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from audio.chord_sim import chord_pitch_classes
from project.model import NoteEvent, Section
from sff1.constants import NOTE_NAMES

KEY_WIDTH = 64
HEADER_HEIGHT = 24
ROW_HEIGHT = 16
MIN_NOTE = 24   # C1
MAX_NOTE = 84   # C6
BLACK_KEYS = frozenset({1, 3, 6, 8, 10})
RESIZE_HANDLE_PX = 7


class PianoRollWidget(QWidget):
    """Interactive piano roll with length resize, velocity shading, and chord guide."""

    notes_changed = Signal()
    preview_note = Signal(int, int, int)  # (channel, note, velocity)
    note_selected = Signal(object)  # NoteEvent | None

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._section: Section | None = None
        self._channel: int = 10
        self._division: int = 480
        self._time_sig_num: int = 4
        self._px_per_beat: float = 96.0
        self._snap_div: int = 4  # 4 = 16th notes, 2 = 8th notes, 1 = quarter notes
        self._default_length_beats: float = 0.5
        self._default_velocity: int = 96
        self._playhead_tick: int = -1
        self._accent = QColor("#58a6ff")
        self._chord_pcs: set[int] = chord_pitch_classes(0, 0x02)  # C Maj7 default
        self._chord_root: int = 0
        self._selected: NoteEvent | None = None
        self._drag_mode: str | None = None  # "move" | "resize"
        self._drag_note: NoteEvent | None = None
        self._drag_origin_tick: int = 0
        self._drag_origin_len: int = 0
        self._drag_origin_pitch: int = 0
        self._drag_start_x: float = 0.0
        self._drag_start_y: float = 0.0

        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._update_size()

    def set_context(
        self,
        section: Section | None,
        channel: int,
        division: int,
        *,
        time_sig_num: int = 4,
        accent_hex: str = "#58a6ff",
    ) -> None:
        self._section = section
        self._channel = channel
        self._division = division
        self._time_sig_num = max(1, time_sig_num)
        self._accent = QColor(accent_hex)
        self._selected = None
        self.refresh_chord_guide()
        self._update_size()
        self.update()

    def refresh_chord_guide(self) -> None:
        if self._section is None:
            self._chord_root = 0
            self._chord_pcs = chord_pitch_classes(0, 0x02)
        else:
            rule = self._section.tracks[self._channel].casm
            self._chord_root = rule.source_root % 12
            self._chord_pcs = chord_pitch_classes(self._chord_root, rule.source_chord_type)
        self.update()

    def set_snap_division(self, snap_div: int) -> None:
        self._snap_div = max(1, snap_div)

    def set_default_length_beats(self, beats: float) -> None:
        self._default_length_beats = max(0.125, beats)

    def set_default_velocity(self, velocity: int) -> None:
        self._default_velocity = max(1, min(127, velocity))
        if self._selected is not None:
            self._selected.velocity = self._default_velocity
            self.notes_changed.emit()
            self.update()

    def set_playhead_tick(self, tick: int) -> None:
        if tick != self._playhead_tick:
            self._playhead_tick = tick
            self.update()

    def delete_selected(self) -> None:
        if self._section is not None and self._selected is not None:
            notes = self._section.tracks[self._channel].notes
            if self._selected in notes:
                notes.remove(self._selected)
                self._selected = None
                self.note_selected.emit(None)
                self.notes_changed.emit()
                self.update()

    def _total_beats(self) -> int:
        bars = self._section.bars if self._section else 2
        return bars * self._time_sig_num

    def _total_ticks(self) -> int:
        return self._total_beats() * self._division

    def _snap_ticks(self) -> int:
        return max(1, self._division // self._snap_div)

    def _update_size(self) -> None:
        num_rows = MAX_NOTE - MIN_NOTE + 1
        w = int(KEY_WIDTH + self._total_beats() * self._px_per_beat + 12)
        h = HEADER_HEIGHT + num_rows * ROW_HEIGHT + 4
        self.setFixedSize(w, h)

    def _tick_to_x(self, tick: float) -> float:
        return KEY_WIDTH + (tick / self._division) * self._px_per_beat

    def _x_to_tick(self, x: float) -> int:
        raw = ((x - KEY_WIDTH) / self._px_per_beat) * self._division
        return max(0, min(self._total_ticks() - 1, int(raw)))

    def _note_to_y(self, note: int) -> float:
        return HEADER_HEIGHT + (MAX_NOTE - note) * ROW_HEIGHT

    def _y_to_note(self, y: float) -> int:
        row = int((y - HEADER_HEIGHT) // ROW_HEIGHT)
        return max(MIN_NOTE, min(MAX_NOTE, MAX_NOTE - row))

    def _snap_floor(self, tick: int) -> int:
        grid = self._snap_ticks()
        return (tick // grid) * grid

    def _hit_test(self, x: float, y: float) -> tuple[NoteEvent | None, str]:
        if self._section is None or x < KEY_WIDTH or y < HEADER_HEIGHT:
            return None, ""
        notes = self._section.tracks[self._channel].notes
        for ev in reversed(notes):
            nx = self._tick_to_x(ev.tick)
            nw = max(8.0, (ev.length / self._division) * self._px_per_beat)
            ny = self._note_to_y(ev.note)
            if nx <= x <= nx + nw and ny <= y <= ny + ROW_HEIGHT:
                if x >= nx + nw - RESIZE_HANDLE_PX:
                    return ev, "resize"
                return ev, "move"
        return None, ""

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#000000"))

        total_beats = self._total_beats()
        total_width = self.width()

        # Header
        painter.fillRect(0, 0, total_width, HEADER_HEIGHT, QColor("#090b10"))
        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QColor("#a9b3c4"))
        painter.drawText(QRectF(6, 0, KEY_WIDTH - 8, HEADER_HEIGHT), Qt.AlignVCenter, "Pitch")
        for b in range(total_beats):
            x = self._tick_to_x(b * self._division)
            if b % self._time_sig_num == 0:
                painter.setPen(QColor("#f0f3f8"))
                painter.drawText(
                    QRectF(x + 3, 0, self._px_per_beat, HEADER_HEIGHT),
                    Qt.AlignVCenter,
                    f"Bar {b // self._time_sig_num + 1}",
                )
            else:
                painter.setPen(QColor("#697387"))
                painter.drawText(
                    QRectF(x + 3, 0, 24, HEADER_HEIGHT),
                    Qt.AlignVCenter,
                    str(b % self._time_sig_num + 1),
                )

        # Horizontal pitch rows with source-chord guide highlighting
        for note in range(MAX_NOTE, MIN_NOTE - 1, -1):
            y = self._note_to_y(note)
            pc = note % 12
            is_black = pc in BLACK_KEYS
            in_chord = pc in self._chord_pcs
            is_root = pc == self._chord_root

            if is_root:
                row_bg = QColor("#142236")
            elif in_chord:
                row_bg = QColor("#0d1522")
            elif is_black:
                row_bg = QColor("#030406")
            else:
                row_bg = QColor("#090b10")
            painter.fillRect(QRectF(KEY_WIDTH, y, total_width - KEY_WIDTH, ROW_HEIGHT), row_bg)

            # Piano key sidebar
            key_bg = QColor("#1f232c") if is_black else QColor("#d0d6e0")
            key_fg = QColor("#cfd6e2") if is_black else QColor("#1e2229")
            if is_root:
                key_bg = QColor("#388bfd")
                key_fg = QColor("#ffffff")
            elif in_chord:
                key_bg = key_bg.lighter(120) if is_black else QColor("#bdd6fb")
            painter.fillRect(QRectF(0, y, KEY_WIDTH - 1, ROW_HEIGHT - 1), key_bg)
            painter.setPen(key_fg)
            octave = note // 12 - 1
            label = f"{NOTE_NAMES[pc]}{octave}"
            painter.drawText(QRectF(6, y, KEY_WIDTH - 10, ROW_HEIGHT), Qt.AlignVCenter, label)

            # Horizontal divider
            painter.setPen(QPen(QColor("#282e39"), 1.0))
            painter.drawLine(KEY_WIDTH, int(y + ROW_HEIGHT), total_width, int(y + ROW_HEIGHT))

        # Vertical grid lines
        sub_count = total_beats * self._snap_div
        for s in range(sub_count + 1):
            tick = s * self._snap_ticks()
            x = self._tick_to_x(tick)
            if s % (self._time_sig_num * self._snap_div) == 0:
                painter.setPen(QPen(QColor("#4f5a70"), 1.5))
            elif s % self._snap_div == 0:
                painter.setPen(QPen(QColor("#363d4d"), 1.0))
            else:
                painter.setPen(QPen(QColor("#232833"), 1.0))
            painter.drawLine(int(x), HEADER_HEIGHT, int(x), self.height())

        # Notes
        if self._section is not None:
            for ev in self._section.tracks[self._channel].notes:
                if ev.note < MIN_NOTE or ev.note > MAX_NOTE:
                    continue
                nx = self._tick_to_x(ev.tick)
                nw = max(8.0, (ev.length / self._division) * self._px_per_beat)
                ny = self._note_to_y(ev.note) + 1
                nh = ROW_HEIGHT - 2
                frac = max(0.25, ev.velocity / 127.0)
                fill = QColor(self._accent)
                fill.setAlpha(int(115 + 140 * frac))
                border = QColor("#ffffff") if ev is self._selected else self._accent.lighter(130)
                painter.setBrush(fill)
                painter.setPen(QPen(border, 1.8 if ev is self._selected else 1.0))
                painter.drawRoundedRect(QRectF(nx, ny, nw, nh), 3, 3)

        # Playhead
        if self._playhead_tick >= 0:
            px = self._tick_to_x(self._playhead_tick)
            if KEY_WIDTH <= px <= total_width:
                painter.setPen(QPen(QColor("#3fb950"), 2.0))
                painter.drawLine(int(px), 0, int(px), self.height())

        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._section is None:
            return
        pos = event.position()
        # Click on piano key previews pitch
        if pos.x() < KEY_WIDTH and pos.y() >= HEADER_HEIGHT:
            note = self._y_to_note(pos.y())
            self.preview_note.emit(self._channel, note, self._default_velocity)
            return

        if pos.x() < KEY_WIDTH or pos.y() < HEADER_HEIGHT:
            return

        hit, mode = self._hit_test(pos.x(), pos.y())
        notes = self._section.tracks[self._channel].notes

        if event.button() == Qt.RightButton:
            if hit is not None:
                notes.remove(hit)
                if self._selected is hit:
                    self._selected = None
                    self.note_selected.emit(None)
                self.notes_changed.emit()
                self.update()
            return

        if event.button() == Qt.LeftButton:
            if hit is not None:
                self._selected = hit
                self._drag_mode = mode
                self._drag_note = hit
                self._drag_origin_tick = hit.tick
                self._drag_origin_len = hit.length
                self._drag_origin_pitch = hit.note
                self._drag_start_x = pos.x()
                self._drag_start_y = pos.y()
                self.note_selected.emit(hit)
                self.preview_note.emit(self._channel, hit.note, hit.velocity)
                self.update()
            else:
                tick = self._snap_floor(self._x_to_tick(pos.x()))
                note = self._y_to_note(pos.y())
                length = max(20, int(self._default_length_beats * self._division))
                max_len = max(20, self._total_ticks() - tick)
                length = min(length, max_len)
                ev = NoteEvent(tick=tick, length=length, note=note, velocity=self._default_velocity)
                notes.append(ev)
                self._selected = ev
                self._drag_mode = "resize"
                self._drag_note = ev
                self._drag_origin_tick = tick
                self._drag_origin_len = length
                self._drag_origin_pitch = note
                self._drag_start_x = pos.x()
                self._drag_start_y = pos.y()
                self.note_selected.emit(ev)
                self.preview_note.emit(self._channel, note, ev.velocity)
                self.notes_changed.emit()
                self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        if self._drag_note is None or self._drag_mode is None:
            hit, mode = self._hit_test(pos.x(), pos.y())
            if hit is not None and mode == "resize":
                self.setCursor(Qt.SizeHorCursor)
            elif hit is not None:
                self.setCursor(Qt.SizeAllCursor)
            else:
                self.setCursor(Qt.ArrowCursor)
            return

        grid = self._snap_ticks()
        dticks = int(((pos.x() - self._drag_start_x) / self._px_per_beat) * self._division)
        if self._drag_mode == "resize":
            new_len = max(grid, round((self._drag_origin_len + dticks) / grid) * grid)
            new_len = min(new_len, max(grid, self._total_ticks() - self._drag_note.tick))
            if new_len != self._drag_note.length:
                self._drag_note.length = new_len
                self.notes_changed.emit()
                self.update()
        elif self._drag_mode == "move":
            new_tick = round((self._drag_origin_tick + dticks) / grid) * grid
            new_tick = max(0, min(self._total_ticks() - self._drag_note.length, new_tick))
            new_pitch = self._y_to_note(pos.y())
            changed = (new_tick != self._drag_note.tick) or (new_pitch != self._drag_note.note)
            if changed:
                self._drag_note.tick = new_tick
                self._drag_note.note = new_pitch
                self.notes_changed.emit()
                self.update()

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:
        self._drag_mode = None
        self._drag_note = None

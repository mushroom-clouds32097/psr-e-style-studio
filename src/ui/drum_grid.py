"""16-step-per-bar drum sequencer widget with velocity shading for Ch 9-10."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from project.model import NoteEvent, Section

# Standard GM / Yamaha PSR-E drum kit note mapping.
DRUM_ROWS: tuple[tuple[int, str], ...] = (
    (49, "49 Crash 1"),
    (57, "57 Crash 2"),
    (51, "51 Ride 1"),
    (53, "53 Ride Bell"),
    (55, "55 Splash"),
    (46, "46 Open HH"),
    (44, "44 Pedal HH"),
    (42, "42 Closed HH"),
    (50, "50 High Tom 1"),
    (48, "48 High Tom 2"),
    (47, "47 Mid Tom 1"),
    (45, "45 Mid Tom 2"),
    (43, "43 Low Tom 1"),
    (41, "41 Low Tom 2"),
    (56, "56 Cowbell"),
    (54, "54 Tambourine"),
    (39, "39 Hand Clap"),
    (37, "37 Side Stick"),
    (40, "40 Snare 2"),
    (38, "38 Snare 1"),
    (36, "36 Kick 1"),
)

LABEL_WIDTH = 128
HEADER_HEIGHT = 24
CELL_WIDTH = 30
ROW_HEIGHT = 24


class DrumSequencerWidget(QWidget):
    """Interactive 16-step-per-bar drum velocity grid for MIDI Ch 9-10."""

    notes_changed = Signal()
    preview_note = Signal(int, int, int)  # (channel, note, velocity)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._section: Section | None = None
        self._channel: int = 9
        self._division: int = 480
        self._time_sig_num: int = 4
        self._default_velocity: int = 108
        self._playhead_tick: int = -1
        self._dragging_step: tuple[int, int, int, int] | None = None  # (note, step_tick, start_y, start_vel)
        self._accent = QColor("#f0883e")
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
        accent_hex: str = "#f0883e",
    ) -> None:
        self._section = section
        self._channel = channel
        self._division = division
        self._time_sig_num = max(1, time_sig_num)
        self._accent = QColor(accent_hex)
        self._update_size()
        self.update()

    def set_default_velocity(self, velocity: int) -> None:
        self._default_velocity = max(1, min(127, velocity))

    def set_playhead_tick(self, tick: int) -> None:
        if tick != self._playhead_tick:
            self._playhead_tick = tick
            self.update()

    def _steps_per_bar(self) -> int:
        return self._time_sig_num * 4

    def _total_steps(self) -> int:
        bars = self._section.bars if self._section else 1
        return bars * self._steps_per_bar()

    def _step_ticks(self) -> int:
        return max(1, self._division // 4)

    def _update_size(self) -> None:
        w = LABEL_WIDTH + self._total_steps() * CELL_WIDTH + 8
        h = HEADER_HEIGHT + len(DRUM_ROWS) * ROW_HEIGHT + 8
        self.setFixedSize(w, h)

    def _find_note_at(self, note_num: int, step_tick: int) -> NoteEvent | None:
        if self._section is None:
            return None
        step_len = self._step_ticks()
        half = step_len // 2
        for ev in self._section.tracks[self._channel].notes:
            if ev.note == note_num and abs(ev.tick - step_tick) <= half:
                return ev
        return None

    def _cell_from_pos(self, x: float, y: float) -> tuple[int, int] | None:
        if x < LABEL_WIDTH or y < HEADER_HEIGHT:
            return None
        col = int((x - LABEL_WIDTH) // CELL_WIDTH)
        row = int((y - HEADER_HEIGHT) // ROW_HEIGHT)
        if 0 <= col < self._total_steps() and 0 <= row < len(DRUM_ROWS):
            return row, col
        return None

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#000000"))

        steps_per_bar = self._steps_per_bar()
        total_steps = self._total_steps()
        step_ticks = self._step_ticks()

        font = QFont("Segoe UI", 8)
        painter.setFont(font)

        # Header row with bar.beat numbering
        painter.fillRect(0, 0, self.width(), HEADER_HEIGHT, QColor("#090b10"))
        painter.setPen(QColor("#a9b3c4"))
        painter.drawText(QRectF(8, 0, LABEL_WIDTH - 12, HEADER_HEIGHT), Qt.AlignVCenter, "GM / Yamaha Kit")
        for s in range(total_steps):
            x = LABEL_WIDTH + s * CELL_WIDTH
            bar_idx = s // steps_per_bar + 1
            step_in_bar = s % steps_per_bar
            if step_in_bar == 0:
                painter.setPen(QColor("#f0f3f8"))
                painter.drawText(QRectF(x + 2, 0, CELL_WIDTH * 2, HEADER_HEIGHT), Qt.AlignVCenter, f"Bar {bar_idx}")
            elif step_in_bar % 4 == 0:
                painter.setPen(QColor("#697387"))
                painter.drawText(
                    QRectF(x, 0, CELL_WIDTH, HEADER_HEIGHT),
                    Qt.AlignCenter,
                    str(step_in_bar // 4 + 1),
                )

        # Rows & cells
        for r_idx, (note_num, label) in enumerate(DRUM_ROWS):
            y = HEADER_HEIGHT + r_idx * ROW_HEIGHT
            row_bg = QColor("#07090d") if r_idx % 2 == 0 else QColor("#030406")
            painter.fillRect(0, y, self.width(), ROW_HEIGHT, row_bg)

            # Label column
            painter.setPen(QColor("#d0d7e3"))
            painter.drawText(QRectF(8, y, LABEL_WIDTH - 12, ROW_HEIGHT), Qt.AlignVCenter, label)

            for s in range(total_steps):
                x = LABEL_WIDTH + s * CELL_WIDTH
                in_beat = (s % 4) == 0
                beat_group = ((s // 4) % 2) == 0
                cell_bg = QColor("#11151d") if beat_group else QColor("#0a0d13")
                rect = QRectF(x + 2, y + 2, CELL_WIDTH - 4, ROW_HEIGHT - 4)
                painter.fillRect(rect, cell_bg)

                # Vertical bar/beat separators
                if s % steps_per_bar == 0:
                    painter.setPen(QPen(QColor("#4a5366"), 1.5))
                    painter.drawLine(int(x), 0, int(x), self.height())
                elif in_beat:
                    painter.setPen(QPen(QColor("#323947"), 1.0))
                    painter.drawLine(int(x), HEADER_HEIGHT, int(x), self.height())

                ev = self._find_note_at(note_num, s * step_ticks)
                if ev is not None:
                    frac = max(0.15, ev.velocity / 127.0)
                    fill_h = (ROW_HEIGHT - 6) * frac
                    fill_rect = QRectF(x + 3, y + ROW_HEIGHT - 3 - fill_h, CELL_WIDTH - 6, fill_h)
                    color = QColor(self._accent)
                    color.setAlpha(int(120 + 135 * frac))
                    painter.setBrush(color)
                    painter.setPen(QPen(self._accent.lighter(120), 1.0))
                    painter.drawRoundedRect(fill_rect, 3, 3)

            # Row divider
            painter.setPen(QPen(QColor("#262b35"), 1.0))
            painter.drawLine(0, int(y + ROW_HEIGHT), self.width(), int(y + ROW_HEIGHT))

        # Playhead overlay
        if self._playhead_tick >= 0 and step_ticks > 0:
            px = LABEL_WIDTH + (self._playhead_tick / step_ticks) * CELL_WIDTH
            if LABEL_WIDTH <= px <= self.width():
                painter.setPen(QPen(QColor("#3fb950"), 2.0))
                painter.drawLine(int(px), 0, int(px), self.height())

        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._section is None:
            return
        pos = event.position()
        cell = self._cell_from_pos(pos.x(), pos.y())
        if cell is None:
            return
        row, col = cell
        note_num = DRUM_ROWS[row][0]
        step_tick = col * self._step_ticks()
        existing = self._find_note_at(note_num, step_tick)
        notes = self._section.tracks[self._channel].notes

        if event.button() == Qt.RightButton:
            if existing is not None:
                notes.remove(existing)
                self.notes_changed.emit()
                self.update()
            return

        if event.button() == Qt.LeftButton:
            if existing is not None:
                # Start velocity drag; if user clicks without dragging, toggle off on release?
                self._dragging_step = (note_num, step_tick, int(pos.y()), existing.velocity)
            else:
                ev = NoteEvent(
                    tick=step_tick,
                    length=max(20, int(self._step_ticks() * 0.75)),
                    note=note_num,
                    velocity=self._default_velocity,
                )
                notes.append(ev)
                self._dragging_step = (note_num, step_tick, int(pos.y()), self._default_velocity)
                self.preview_note.emit(self._channel, note_num, self._default_velocity)
                self.notes_changed.emit()
                self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging_step is None or self._section is None:
            return
        note_num, step_tick, start_y, start_vel = self._dragging_step
        dy = start_y - int(event.position().y())
        if abs(dy) >= 4:
            ev = self._find_note_at(note_num, step_tick)
            if ev is not None:
                ev.velocity = max(1, min(127, start_vel + dy))
                self.notes_changed.emit()
                self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._dragging_step is not None and event.button() == Qt.LeftButton:
            note_num, step_tick, start_y, _ = self._dragging_step
            dy = abs(start_y - int(event.position().y()))
            # Wait: only remove on second click if not newly added — handled cleanly via double-click or right-click
            self._dragging_step = None
            _ = (note_num, step_tick, dy)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if self._section is None or event.button() != Qt.LeftButton:
            return
        cell = self._cell_from_pos(event.position().x(), event.position().y())
        if cell is None:
            return
        row, col = cell
        existing = self._find_note_at(DRUM_ROWS[row][0], col * self._step_ticks())
        if existing is not None:
            self._section.tracks[self._channel].notes.remove(existing)
            self.notes_changed.emit()
            self.update()

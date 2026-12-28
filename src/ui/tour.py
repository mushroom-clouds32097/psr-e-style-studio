"""Interactive spotlight guided-tour overlay with pointer callouts for PSR-E Style Studio."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QKeyEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

SETTINGS_PATH = Path.home() / ".psr_e_style_studio" / "settings.json"


def has_completed_tour() -> bool:
    """Return True if the user has already completed or skipped the first-run tour."""
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        return isinstance(data, dict) and bool(data.get("tour_completed", False))
    except (OSError, ValueError):
        return False


def mark_tour_completed() -> None:
    """Persist that the first-run guided tour has been seen."""
    try:
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        data: dict = {}
        if SETTINGS_PATH.exists():
            try:
                loaded = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = loaded
            except ValueError:
                data = {}
        data["tour_completed"] = True
        SETTINGS_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


@dataclass(frozen=True, slots=True)
class TourStepDef:
    """Definition of one guided tour callout pointing at a UI widget."""

    title: str
    body: str
    target_getter: Callable[[], QWidget | None]
    before_show: Callable[[], None] | None = None


class GuidedTourOverlay(QWidget):
    """Translucent OLED mask cutting a glowing spotlight around each major button."""

    finished = Signal()

    def __init__(self, parent: QWidget, steps: list[TourStepDef]) -> None:
        super().__init__(parent)
        self._steps = steps
        self._index = 0
        self._target_rect = QRect()
        self._arrow_poly = QPolygonF()

        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.setFocusPolicy(Qt.StrongFocus)
        self.hide()

        # Floating OLED tooltip callout card
        self._card = QFrame(self)
        self._card.setFixedWidth(360)
        self._card.setStyleSheet(
            "QFrame { background-color: #0b0e15; border: 1.5px solid #4ea1ff; border-radius: 10px; }"
            "QLabel { border: none; background: transparent; }"
        )
        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(16, 14, 16, 12)
        card_layout.setSpacing(8)

        header = QHBoxLayout()
        self._step_badge = QLabel("1 / 1")
        self._step_badge.setStyleSheet(
            "color: #4ea1ff; font-size: 8.5pt; font-weight: 700; letter-spacing: 0.4px;"
        )
        header.addWidget(self._step_badge)
        header.addStretch(1)

        self._skip_btn = QPushButton("Skip Tour")
        self._skip_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; color: #8b95a7; padding: 2px 6px; font-size: 8.5pt; }"
            "QPushButton:hover { color: #f0f3f8; }"
        )
        self._skip_btn.clicked.connect(self.finish)
        header.addWidget(self._skip_btn)
        card_layout.addLayout(header)

        self._title_lbl = QLabel("")
        self._title_lbl.setWordWrap(True)
        self._title_lbl.setStyleSheet("font-size: 11.5pt; font-weight: 700; color: #ffffff;")
        card_layout.addWidget(self._title_lbl)

        self._body_lbl = QLabel("")
        self._body_lbl.setWordWrap(True)
        self._body_lbl.setStyleSheet("font-size: 9.2pt; color: #cdd5e3; line-height: 1.35;")
        card_layout.addWidget(self._body_lbl)

        btns = QHBoxLayout()
        btns.setSpacing(8)
        self._back_btn = QPushButton("← Back")
        self._back_btn.setStyleSheet(
            "QPushButton { background: #141923; border: 1px solid #2b3346; border-radius: 5px; padding: 5px 12px; color: #eef2f8; }"
            "QPushButton:hover { background: #1d2433; }"
            "QPushButton:disabled { color: #4d5668; border-color: #1a1f2b; }"
        )
        self._back_btn.clicked.connect(self.prev_step)
        btns.addWidget(self._back_btn)
        btns.addStretch(1)

        self._next_btn = QPushButton("Next →")
        self._next_btn.setStyleSheet(
            "QPushButton { background: #1f6feb; border: 1px solid #4ea1ff; border-radius: 5px; padding: 5px 16px; color: #ffffff; font-weight: 700; }"
            "QPushButton:hover { background: #2f81f7; }"
        )
        self._next_btn.clicked.connect(self.next_step)
        btns.addWidget(self._next_btn)
        card_layout.addLayout(btns)

        parent.installEventFilter(self)

    @property
    def current_index(self) -> int:
        return self._index

    @property
    def step_count(self) -> int:
        return len(self._steps)

    def start(self) -> None:
        if not self._steps:
            return
        self._index = 0
        self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()
        self.setFocus()
        self._show_step(0)

    def next_step(self) -> None:
        if self._index + 1 >= len(self._steps):
            self.finish()
        else:
            self._show_step(self._index + 1)

    def prev_step(self) -> None:
        if self._index > 0:
            self._show_step(self._index - 1)

    def finish(self) -> None:
        self.hide()
        mark_tour_completed()
        self.finished.emit()

    def eventFilter(self, obj, event) -> bool:
        if obj is self.parentWidget() and event.type() == QEvent.Resize and self.isVisible():
            self.setGeometry(self.parentWidget().rect())
            self._position_callout()
            self.update()
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key == Qt.Key_Escape:
            self.finish()
        elif key in (Qt.Key_Right, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.next_step()
        elif key == Qt.Key_Left:
            self.prev_step()
        else:
            super().keyPressEvent(event)

    def _show_step(self, index: int) -> None:
        self._index = index
        step = self._steps[index]
        if step.before_show is not None:
            step.before_show()
        # Let layout settle after switching tabs
        parent_layout = self.parentWidget().layout() if self.parentWidget() is not None else None
        if parent_layout is not None:
            parent_layout.activate()
        self._step_badge.setText(f"STEP {index + 1} OF {len(self._steps)}")
        self._title_lbl.setText(step.title)
        self._body_lbl.setText(step.body)
        self._back_btn.setEnabled(index > 0)
        self._next_btn.setText("Finish ✓" if index == len(self._steps) - 1 else "Next →")
        self._card.adjustSize()
        self.raise_()
        self._position_callout()
        self.update()

    def _position_callout(self) -> None:
        step = self._steps[self._index]
        target = step.target_getter()
        parent = self.parentWidget()
        if parent is None:
            return
        pw, ph = self.width(), self.height()
        cw = self._card.width()
        ch = self._card.sizeHint().height()
        self._card.resize(cw, ch)
        gap = 18
        margin = 16

        if target is None or not target.isVisible():
            self._target_rect = QRect()
            self._arrow_poly = QPolygonF()
            self._card.move((pw - cw) // 2, (ph - ch) // 2)
            return

        top_left = target.mapTo(parent, QPoint(0, 0))
        rect = QRect(top_left, target.size()).adjusted(-5, -5, 5, 5)
        self._target_rect = rect

        # Choose best side: below -> above -> right -> left -> fallback bottom
        cx = max(margin, min(pw - cw - margin, rect.center().x() - cw // 2))
        cy = max(margin, min(ph - ch - margin, rect.center().y() - ch // 2))

        if rect.bottom() + gap + ch + margin <= ph:
            card_x, card_y = cx, rect.bottom() + gap
            ax = max(card_x + 20, min(card_x + cw - 20, rect.center().x()))
            self._arrow_poly = QPolygonF(
                [QPointF(ax, rect.bottom() + 4), QPointF(ax - 9, card_y + 1), QPointF(ax + 9, card_y + 1)]
            )
        elif rect.top() - gap - ch - margin >= 0:
            card_x, card_y = cx, rect.top() - gap - ch
            ax = max(card_x + 20, min(card_x + cw - 20, rect.center().x()))
            self._arrow_poly = QPolygonF(
                [QPointF(ax, rect.top() - 4), QPointF(ax - 9, card_y + ch - 1), QPointF(ax + 9, card_y + ch - 1)]
            )
        elif rect.right() + gap + cw + margin <= pw:
            card_x, card_y = rect.right() + gap, cy
            ay = max(card_y + 20, min(card_y + ch - 20, rect.center().y()))
            self._arrow_poly = QPolygonF(
                [QPointF(rect.right() + 4, ay), QPointF(card_x + 1, ay - 9), QPointF(card_x + 1, ay + 9)]
            )
        elif rect.left() - gap - cw - margin >= 0:
            card_x, card_y = rect.left() - gap - cw, cy
            ay = max(card_y + 20, min(card_y + ch - 20, rect.center().y()))
            self._arrow_poly = QPolygonF(
                [QPointF(rect.left() - 4, ay), QPointF(card_x + cw - 1, ay - 9), QPointF(card_x + cw - 1, ay + 9)]
            )
        else:
            card_x = max(margin, min(pw - cw - margin, (pw - cw) // 2))
            card_y = max(margin, min(ph - ch - margin, (ph - ch) // 2))
            self._arrow_poly = QPolygonF()

        self._card.move(int(card_x), int(card_y))

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        # Dimmed mask with transparent spotlight hole around target widget
        mask = QPainterPath()
        mask.addRect(QRectF(self.rect()))
        if not self._target_rect.isEmpty():
            hole = QPainterPath()
            hole.addRoundedRect(QRectF(self._target_rect), 8.0, 8.0)
            mask = mask.subtracted(hole)
        p.fillPath(mask, QColor(0, 0, 0, 178))

        # Glowing spotlight border
        if not self._target_rect.isEmpty():
            p.setPen(QPen(QColor(78, 161, 255, 95), 6.0))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self._target_rect), 8.0, 8.0)
            p.setPen(QPen(QColor("#4ea1ff"), 2.0))
            p.drawRoundedRect(QRectF(self._target_rect), 8.0, 8.0)

        # Pointer triangle connecting tooltip card to highlighted widget
        if not self._arrow_poly.isEmpty():
            p.setBrush(QColor("#0b0e15"))
            p.setPen(QPen(QColor("#4ea1ff"), 1.6))
            p.drawPolygon(self._arrow_poly)

        p.end()

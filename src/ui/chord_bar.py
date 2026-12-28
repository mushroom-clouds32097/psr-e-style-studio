"""Phase 4 quick chord-audition simulator bar."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from audio.chord_sim import AUDITION_CHORD_TYPES, QUICK_CHORDS, TargetChord
from sff1.constants import NOTE_NAMES

from .icons import set_btn_icon


class ChordAuditionBar(QFrame):
    """Bottom bar with quick chords (C, Dm, F, G7, Am), custom selector, and live MIDI In listener."""

    chord_selected = Signal(object)  # TargetChord | None
    midi_listen_toggled = Signal(bool)
    midi_in_port_changed = Signal()
    midi_in_refresh_requested = Signal()
    split_changed = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panel")
        self._current: TargetChord | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 6, 10, 6)
        outer.setSpacing(5)

        layout = QHBoxLayout()
        layout.setSpacing(6)

        title = QLabel("Chord Audition (NTR/NTT Preview):")
        title.setStyleSheet("font-weight: 600; color: #bc8cff;")
        layout.addWidget(title)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        self.off_btn = QPushButton("Raw (No Transpose)")
        self.off_btn.setObjectName("chordBtn")
        self.off_btn.setCheckable(True)
        self.off_btn.setChecked(True)
        self.off_btn.setToolTip("Play notes exactly as written in the editor (no chord transposition)")
        self.off_btn.clicked.connect(lambda: self._emit_chord(None))
        self._group.addButton(self.off_btn)
        layout.addWidget(self.off_btn)

        self._quick_buttons: list[tuple[TargetChord, QPushButton]] = []
        for chord in QUICK_CHORDS:
            btn = QPushButton(chord.label)
            btn.setObjectName("chordBtn")
            btn.setCheckable(True)
            btn.setMinimumWidth(46)
            btn.clicked.connect(lambda _checked=False, c=chord: self._emit_chord(c))
            self._group.addButton(btn)
            layout.addWidget(btn)
            self._quick_buttons.append((chord, btn))

        layout.addSpacing(12)
        layout.addWidget(QLabel("Custom:"))

        self.root_combo = QComboBox()
        for idx, name in enumerate(NOTE_NAMES):
            self.root_combo.addItem(name, idx)
        layout.addWidget(self.root_combo)

        self.type_combo = QComboBox()
        for cid, cname in AUDITION_CHORD_TYPES:
            self.type_combo.addItem(cname, cid)
        layout.addWidget(self.type_combo)

        self.apply_btn = QPushButton("Audition")
        set_btn_icon(self.apply_btn, "play", color="#bc8cff", size=13)
        self.apply_btn.clicked.connect(self._on_custom_apply)
        layout.addWidget(self.apply_btn)

        self.active_lbl = QLabel("Active: Source")
        self.active_lbl.setStyleSheet("color: #d0d7e3; font-weight: 600; margin-left: 8px;")
        layout.addWidget(self.active_lbl)
        layout.addStretch(1)
        outer.addLayout(layout)

        # Row 2: Live MIDI In keyboard chord listener
        in_row = QHBoxLayout()
        in_row.setSpacing(6)
        in_lbl = QLabel("Keyboard Chord Input (MIDI In):")
        in_lbl.setStyleSheet("color: #a9b3c4; font-weight: 600;")
        in_row.addWidget(in_lbl)

        self.midi_in_combo = QComboBox()
        self.midi_in_combo.setMinimumWidth(210)
        self.midi_in_combo.currentIndexChanged.connect(lambda _i: self.midi_in_port_changed.emit())
        in_row.addWidget(self.midi_in_combo)

        refresh_btn = QPushButton()
        set_btn_icon(refresh_btn, "refresh", size=14)
        refresh_btn.setFixedWidth(30)
        refresh_btn.setToolTip("Refresh MIDI Input ports")
        refresh_btn.clicked.connect(self.midi_in_refresh_requested.emit)
        in_row.addWidget(refresh_btn)

        in_row.addWidget(QLabel("Split ≤:"))
        self.split_combo = QComboBox()
        for label, max_note in [
            ("Full (127)", 127),
            ("C4 (60)", 60),
            ("B3 (59)", 59),
            ("F3 (53)", 53),
            ("C3 (48)", 48),
        ]:
            self.split_combo.addItem(label, max_note)
        self.split_combo.setCurrentIndex(0)  # Full keyboard default so chords in any octave work
        self.split_combo.currentIndexChanged.connect(
            lambda _i: self.split_changed.emit(int(self.split_combo.currentData()))
        )
        in_row.addWidget(self.split_combo)

        self.listen_btn = QPushButton("Listen to Keyboard")
        self.listen_btn.setObjectName("chordBtn")
        set_btn_icon(self.listen_btn, "keyboard", color="#e6e9ef", size=15)
        self.listen_btn.setCheckable(True)
        self.listen_btn.toggled.connect(self.midi_listen_toggled.emit)
        in_row.addWidget(self.listen_btn)

        self.listen_status_lbl = QLabel("Off (enable to follow chords played on your keyboard)")
        self.listen_status_lbl.setStyleSheet("color: #7e889b; font-size: 8.5pt;")
        in_row.addWidget(self.listen_status_lbl)
        in_row.addStretch(1)
        outer.addLayout(in_row)

    @property
    def current_chord(self) -> TargetChord | None:
        return self._current

    def set_active_chord_display(self, chord: TargetChord | None, *, from_keyboard: bool = False) -> None:
        """Update button highlights & status text without re-emitting ``chord_selected``."""
        self._current = chord
        self._group.setExclusive(False)
        self.off_btn.setChecked(chord is None)
        for qc, btn in self._quick_buttons:
            btn.setChecked(chord is not None and qc == chord)
        self._group.setExclusive(True)
        if chord is None:
            self.active_lbl.setText("Active: Raw")
        else:
            src_tag = " [KB]" if from_keyboard else ""
            self.active_lbl.setText(f"Active: {chord.label}{src_tag}")

    def _emit_chord(self, chord: TargetChord | None) -> None:
        self.set_active_chord_display(chord, from_keyboard=False)
        self.chord_selected.emit(chord)

    def _on_custom_apply(self) -> None:
        root = int(self.root_combo.currentData())
        ctype = int(self.type_combo.currentData())
        self._emit_chord(TargetChord(root=root, chord_type=ctype))

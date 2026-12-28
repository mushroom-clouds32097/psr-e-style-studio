"""Searchable Voice Picker & 8-channel Mixer panel for MIDI Ch 9-16."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QCompleter,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from project.model import ACCOMP_CHANNELS, DRUM_CHANNELS, StyleProject
from project.voices import VoiceEntry, VoiceList
from sff1.constants import STYLE_CHANNEL_ROLES

from .theme import CHANNEL_COLORS


class ChannelStrip(QFrame):
    """Single accompaniment channel strip (select, voice picker, M/S, Vol/Pan/Rev/Cho)."""

    selected = Signal(int)
    voice_changed = Signal(int)
    mixer_changed = Signal(int)
    mute_solo_changed = Signal()

    def __init__(self, channel: int, voice_list: VoiceList, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.channel = channel
        self._voice_list = voice_list
        self._updating = False
        self.setObjectName("panel")

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 6, 8, 6)
        root.setSpacing(4)

        # Header row: channel selector button + M/S
        header = QHBoxLayout()
        header.setSpacing(4)
        color = CHANNEL_COLORS.get(channel, "#58a6ff")
        role_short = STYLE_CHANNEL_ROLES.get(channel, f"Ch {channel + 1}")
        self.select_btn = QPushButton(f"Ch {channel + 1} · {role_short}")
        self.select_btn.setCheckable(True)
        self.select_btn.setStyleSheet(
            f"QPushButton {{ text-align: left; border-left: 4px solid {color}; font-weight: 600; }}"
            f"QPushButton:checked {{ background-color: #29384f; border-color: {color}; color: #fff; }}"
        )
        self.select_btn.clicked.connect(lambda: self.selected.emit(self.channel))
        header.addWidget(self.select_btn, 1)

        self.mute_btn = QPushButton("M")
        self.mute_btn.setObjectName("muteBtn")
        self.mute_btn.setCheckable(True)
        self.mute_btn.setFixedWidth(28)
        self.mute_btn.toggled.connect(self._on_mute_solo)
        header.addWidget(self.mute_btn)

        self.solo_btn = QPushButton("S")
        self.solo_btn.setObjectName("soloBtn")
        self.solo_btn.setCheckable(True)
        self.solo_btn.setFixedWidth(28)
        self.solo_btn.toggled.connect(self._on_mute_solo)
        header.addWidget(self.solo_btn)
        root.addLayout(header)

        # Searchable voice dropdown
        self.voice_combo = QComboBox()
        self.voice_combo.setEditable(True)
        self.voice_combo.setInsertPolicy(QComboBox.NoInsert)
        completer = self.voice_combo.completer()
        if completer is not None:
            completer.setFilterMode(Qt.MatchContains)
            completer.setCaseSensitivity(Qt.CaseInsensitive)
            completer.setCompletionMode(QCompleter.PopupCompletion)
        self._populate_voices()
        self.voice_combo.currentIndexChanged.connect(self._on_voice_index)
        root.addWidget(self.voice_combo)

        # Compact CC sliders: Vol (7), Pan (10), Rev (91), Cho (93)
        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(2)
        self.sliders: dict[str, tuple[QSlider, QLabel]] = {}
        for row_idx, (key, label, cc_num, default) in enumerate(
            [
                ("volume", "Vol", 7, 100),
                ("pan", "Pan", 10, 64),
                ("reverb", "Rev", 91, 40),
                ("chorus", "Cho", 93, 0),
            ]
        ):
            lbl = QLabel(f"{label} ({cc_num})")
            lbl.setStyleSheet("color: #8f9ab0; font-size: 8pt;")
            slider = QSlider(Qt.Horizontal)
            slider.setRange(0, 127)
            slider.setValue(default)
            val_lbl = QLabel(str(default))
            val_lbl.setFixedWidth(24)
            val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            val_lbl.setStyleSheet("color: #c8d0de; font-size: 8pt;")
            slider.valueChanged.connect(lambda v, k=key, vl=val_lbl: self._on_slider(k, v, vl))
            grid.addWidget(lbl, row_idx, 0)
            grid.addWidget(slider, row_idx, 1)
            grid.addWidget(val_lbl, row_idx, 2)
            self.sliders[key] = (slider, val_lbl)
        root.addLayout(grid)

        self._project: StyleProject | None = None

    def set_voice_list(self, voice_list: VoiceList) -> None:
        self._voice_list = voice_list
        self._updating = True
        try:
            self._populate_voices()
        finally:
            self._updating = False
        if self._project is not None:
            self.sync_from_project(self._project)

    def _populate_voices(self) -> None:
        is_drum = self.channel in DRUM_CHANNELS
        entries = self._voice_list.search("", drums_only=True if is_drum else False)
        if not entries:
            entries = self._voice_list.entries
        self.voice_combo.clear()
        for entry in entries:
            self.voice_combo.addItem(entry.display_label(), entry)

    def sync_from_project(self, project: StyleProject) -> None:
        self._project = project
        cfg = project.channels[self.channel]
        self._updating = True
        try:
            self.mute_btn.setChecked(cfg.muted)
            self.solo_btn.setChecked(cfg.solo)
            for key in ("volume", "pan", "reverb", "chorus"):
                val = getattr(cfg.mixer, key)
                slider, val_lbl = self.sliders[key]
                slider.setValue(val)
                val_lbl.setText(str(val))
            # Match voice entry in combo box
            matched_idx = -1
            for i in range(self.voice_combo.count()):
                entry: VoiceEntry = self.voice_combo.itemData(i)
                if entry and (entry.bank_msb, entry.bank_lsb, entry.program) == (
                    cfg.voice.bank_msb,
                    cfg.voice.bank_lsb,
                    cfg.voice.program,
                ):
                    matched_idx = i
                    break
            if matched_idx >= 0:
                self.voice_combo.setCurrentIndex(matched_idx)
            else:
                self.voice_combo.setEditText(
                    f"{cfg.voice.name or 'Voice'} ({cfg.voice.bank_msb}/{cfg.voice.bank_lsb}/{cfg.voice.program})"
                )
        finally:
            self._updating = False

    def _on_voice_index(self, index: int) -> None:
        if self._updating or self._project is None or index < 0:
            return
        entry: VoiceEntry | None = self.voice_combo.itemData(index)
        if entry is None:
            return
        cfg = self._project.channels[self.channel]
        cfg.voice.bank_msb = 127 if self.channel in DRUM_CHANNELS else entry.bank_msb
        cfg.voice.bank_lsb = 0 if self.channel in DRUM_CHANNELS else entry.bank_lsb
        cfg.voice.program = entry.program
        cfg.voice.name = entry.name
        self.voice_changed.emit(self.channel)

    def _on_slider(self, key: str, value: int, val_lbl: QLabel) -> None:
        val_lbl.setText(str(value))
        if self._updating or self._project is None:
            return
        setattr(self._project.channels[self.channel].mixer, key, value)
        self.mixer_changed.emit(self.channel)

    def _on_mute_solo(self) -> None:
        if self._updating or self._project is None:
            return
        cfg = self._project.channels[self.channel]
        cfg.muted = self.mute_btn.isChecked()
        cfg.solo = self.solo_btn.isChecked()
        self.mute_solo_changed.emit()


class VoiceMixerPanel(QWidget):
    """Scrollable stack of all 8 PSR-E accompaniment channel strips."""

    channel_selected = Signal(int)
    voice_changed = Signal(int)
    mixer_changed = Signal(int)
    mute_solo_changed = Signal()

    def __init__(self, voice_list: VoiceList, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._strips: dict[int, ChannelStrip] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        for ch in ACCOMP_CHANNELS:
            strip = ChannelStrip(ch, voice_list)
            strip.selected.connect(self._on_strip_selected)
            strip.voice_changed.connect(self.voice_changed.emit)
            strip.mixer_changed.connect(self.mixer_changed.emit)
            strip.mute_solo_changed.connect(self.mute_solo_changed.emit)
            layout.addWidget(strip)
            self._strips[ch] = strip

        layout.addStretch(1)
        scroll.setWidget(container)
        outer.addWidget(scroll)

    def set_voice_list(self, voice_list: VoiceList) -> None:
        for strip in self._strips.values():
            strip.set_voice_list(voice_list)

    def sync_from_project(self, project: StyleProject, active_channel: int) -> None:
        for ch, strip in self._strips.items():
            strip.sync_from_project(project)
            strip.select_btn.setChecked(ch == active_channel)

    def set_active_channel(self, channel: int) -> None:
        for ch, strip in self._strips.items():
            strip.select_btn.setChecked(ch == channel)

    def _on_strip_selected(self, channel: int) -> None:
        self.set_active_channel(channel)
        self.channel_selected.emit(channel)

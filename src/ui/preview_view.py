"""Standalone Preview Mode player with automated arranger tour, chord buttons, and MIDI In."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from audio import (
    MidiInChordListener,
    MidiOutputBackend,
    RtMidiBackend,
    StylePlayer,
    TourStep,
    build_preview_tour,
    list_midi_input_ports,
    list_midi_output_ports,
)
from audio.chord_sim import QUICK_CHORDS, TargetChord, make_chord_transform
from converter import analyze_style
from project import StyleProject, sff1_to_project

from .icons import set_btn_icon


class PreviewModeView(QWidget):
    """Focused arranger preview player opened when double-clicking a .sty file on Windows."""

    open_in_studio = Signal(object)     # StyleProject -> Style Composer
    open_in_converter = Signal(str)     # source path -> Style Converter
    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None, *, enable_audio_hardware: bool = True) -> None:
        super().__init__(parent)
        self._enable_audio_hardware = enable_audio_hardware
        self._source_path: str | None = None
        self._sff_format: str = "SFF1"
        self._project: StyleProject | None = None
        self._tour: list[TourStep] = []
        self._tour_index: int = 0
        self._tour_active: bool = False
        self._current_section: str = ""
        self._current_chord: TargetChord | None = None
        self._backend: MidiOutputBackend | None = None
        self._midi_in_listener: MidiInChordListener | None = None
        self._player: StylePlayer | None = None
        self._section_btns: dict[str, QPushButton] = {}
        self._chord_btns: list[tuple[TargetChord | None, QPushButton]] = []
        self._tour_pills: list[QLabel] = []

        self._build_ui()
        self._refresh_midi_ports()
        self._refresh_midi_in_ports()

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(20)
        self._tick_timer.timeout.connect(self._on_tick)
        self._tick_timer.start()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        # Header card
        hdr = QFrame()
        hdr.setObjectName("panel")
        h_layout = QHBoxLayout(hdr)
        h_layout.setContentsMargins(14, 12, 14, 12)
        h_layout.setSpacing(10)

        self.open_btn = QPushButton("Open Style...")
        set_btn_icon(self.open_btn, "open")
        self.open_btn.clicked.connect(self.action_open_file)
        h_layout.addWidget(self.open_btn)

        info_col = QVBoxLayout()
        info_col.setSpacing(2)
        self.title_lbl = QLabel("Preview Mode — Open a .sty file (or double-click one in Windows)")
        self.title_lbl.setStyleSheet("font-size: 13pt; font-weight: 700; color: #e6e9ef;")
        self.meta_lbl = QLabel("Auto-plays: Intro → Main (2 bars) → Fill → Next Main (2 bars) → Fill → Ending → Stop")
        self.meta_lbl.setStyleSheet("color: #9aa4b6; font-size: 9pt;")
        info_col.addWidget(self.title_lbl)
        info_col.addWidget(self.meta_lbl)
        h_layout.addLayout(info_col, 1)

        self.format_badge = QLabel("—")
        self.format_badge.setStyleSheet(
            "background-color: #2a2f3a; color: #a9b3c4; padding: 4px 12px; border-radius: 10px; font-weight: 700;"
        )
        h_layout.addWidget(self.format_badge)

        self.open_conv_btn = QPushButton("Open in Converter")
        set_btn_icon(self.open_conv_btn, "converter", color="#bc8cff")
        self.open_conv_btn.setEnabled(False)
        self.open_conv_btn.clicked.connect(self._on_open_in_converter)
        h_layout.addWidget(self.open_conv_btn)

        self.open_studio_btn = QPushButton("Open in Studio")
        self.open_studio_btn.setObjectName("exportBtn")
        set_btn_icon(self.open_studio_btn, "composer")
        self.open_studio_btn.setEnabled(False)
        self.open_studio_btn.setToolTip("Open this style in the Style Composer editor")
        self.open_studio_btn.clicked.connect(self._on_open_in_studio)
        h_layout.addWidget(self.open_studio_btn)

        root.addWidget(hdr)

        # Transport + MIDI Out card
        transport = QFrame()
        transport.setObjectName("panel")
        t_layout = QHBoxLayout(transport)
        t_layout.setContentsMargins(14, 10, 14, 10)
        t_layout.setSpacing(10)

        self.play_tour_btn = QPushButton("Play Full Preview Tour")
        self.play_tour_btn.setObjectName("playBtn")
        set_btn_icon(self.play_tour_btn, "play", color="#3fb950")
        self.play_tour_btn.setCheckable(True)
        self.play_tour_btn.setEnabled(False)
        self.play_tour_btn.setMinimumHeight(34)
        self.play_tour_btn.clicked.connect(self._on_play_tour_clicked)
        t_layout.addWidget(self.play_tour_btn)

        self.stop_btn = QPushButton("Stop")
        set_btn_icon(self.stop_btn, "stop", color="#e6e9ef", size=14)
        self.stop_btn.setMinimumHeight(34)
        self.stop_btn.clicked.connect(self.stop_preview)
        t_layout.addWidget(self.stop_btn)

        panic_btn = QPushButton("Panic")
        set_btn_icon(panic_btn, "panic", color="#f85149")
        panic_btn.setMinimumHeight(34)
        panic_btn.clicked.connect(self._on_panic)
        t_layout.addWidget(panic_btn)

        t_layout.addSpacing(12)
        self.now_playing_lbl = QLabel("Idle")
        self.now_playing_lbl.setStyleSheet("font-weight: 700; color: #3fb950; font-size: 10pt;")
        t_layout.addWidget(self.now_playing_lbl, 1)

        t_layout.addWidget(QLabel("MIDI Out:"))
        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(210)
        self.port_combo.currentIndexChanged.connect(self._on_port_changed)
        t_layout.addWidget(self.port_combo)

        refresh_btn = QPushButton()
        set_btn_icon(refresh_btn, "refresh", size=14)
        refresh_btn.setFixedWidth(30)
        refresh_btn.clicked.connect(self._refresh_midi_ports)
        t_layout.addWidget(refresh_btn)

        root.addWidget(transport)

        # Automated Tour Timeline card
        tour_box = QGroupBox("Auto-Preview Tour Timeline")
        tour_v = QVBoxLayout(tour_box)
        self.tour_row = QHBoxLayout()
        self.tour_row.setSpacing(6)
        self.tour_row.addStretch(1)
        tour_v.addLayout(self.tour_row)

        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        self.progress.setFormat("Ready")
        self.progress.setValue(0)
        tour_v.addWidget(self.progress)
        root.addWidget(tour_box)

        # Instant Section Jump buttons
        sec_box = QGroupBox("Jump to Section Instantly (loops selected section)")
        self.sec_grid = QGridLayout(sec_box)
        self.sec_grid.setSpacing(8)
        self._sec_group = QButtonGroup(self)
        self._sec_group.setExclusive(True)
        root.addWidget(sec_box)

        # Preset chords + Live Yamaha MIDI In card
        chord_box = QGroupBox("Chord Audition & Live Yamaha Keyboard Input")
        cv = QVBoxLayout(chord_box)
        cv.setSpacing(8)

        c_row = QHBoxLayout()
        c_row.setSpacing(6)
        self._chord_group = QButtonGroup(self)
        self._chord_group.setExclusive(True)

        raw_btn = QPushButton("Raw (No Transpose)")
        raw_btn.setObjectName("chordBtn")
        raw_btn.setCheckable(True)
        raw_btn.setChecked(True)
        raw_btn.clicked.connect(lambda: self._on_chord_selected(None))
        self._chord_group.addButton(raw_btn)
        self._chord_btns.append((None, raw_btn))
        c_row.addWidget(raw_btn)

        for qc in QUICK_CHORDS:
            btn = QPushButton(qc.label)
            btn.setObjectName("chordBtn")
            btn.setCheckable(True)
            btn.setMinimumWidth(52)
            btn.clicked.connect(lambda _c=False, c=qc: self._on_chord_selected(c))
            self._chord_group.addButton(btn)
            self._chord_btns.append((qc, btn))
            c_row.addWidget(btn)

        self.active_chord_lbl = QLabel("Active: Raw")
        self.active_chord_lbl.setStyleSheet("color: #d0d7e3; font-weight: 700; margin-left: 12px;")
        c_row.addWidget(self.active_chord_lbl)
        c_row.addStretch(1)
        cv.addLayout(c_row)

        in_row = QHBoxLayout()
        in_row.setSpacing(8)
        in_row.addWidget(QLabel("MIDI In:"))
        self.midi_in_combo = QComboBox()
        self.midi_in_combo.setMinimumWidth(210)
        self.midi_in_combo.currentIndexChanged.connect(self._on_midi_in_port_changed)
        in_row.addWidget(self.midi_in_combo)

        in_ref = QPushButton()
        set_btn_icon(in_ref, "refresh", size=14)
        in_ref.setFixedWidth(30)
        in_ref.clicked.connect(self._refresh_midi_in_ports)
        in_row.addWidget(in_ref)

        in_row.addWidget(QLabel("Split ≤:"))
        self.split_combo = QComboBox()
        for label, val in [("Full (127)", 127), ("C4 (60)", 60), ("B3 (59)", 59), ("F3 (53)", 53), ("C3 (48)", 48)]:
            self.split_combo.addItem(label, val)
        self.split_combo.currentIndexChanged.connect(self._on_split_changed)
        in_row.addWidget(self.split_combo)

        self.listen_btn = QPushButton("Listen to Keyboard")
        self.listen_btn.setObjectName("chordBtn")
        set_btn_icon(self.listen_btn, "keyboard", color="#e6e9ef", size=15)
        self.listen_btn.setCheckable(True)
        self.listen_btn.toggled.connect(self._on_midi_listen_toggled)
        in_row.addWidget(self.listen_btn)

        self.listen_status_lbl = QLabel("Off")
        self.listen_status_lbl.setStyleSheet("color: #7e889b;")
        in_row.addWidget(self.listen_status_lbl, 1)
        cv.addLayout(in_row)

        root.addWidget(chord_box)
        root.addStretch(1)

    def load_style_file(self, path: str | Path, *, auto_play: bool = False) -> None:
        """Load any .sty / .prs / .pst style into Preview Mode and build its walkthrough tour."""
        self.stop_preview()
        p = Path(path)
        sff1_style, info = analyze_style(p)
        self._source_path = str(p)
        self._sff_format = info.sff_format
        self._project = sff1_to_project(sff1_style, name=p.stem)
        # Ensure MegaVoices (MSB=8), S-Series banks, and high drum kits play audibly on PSR-E keyboards
        for dst_ch, cinfo in info.channels.items():
            if dst_ch in self._project.channels and (
                cinfo.is_megavoice or cinfo.is_s_series_voice or cinfo.is_high_drum_kit
            ):
                self._project.channels[dst_ch].voice = cinfo.suggested_voice
        self._tour = build_preview_tour(self._project, main_bars=2)
        if self._project is not None:
            # Guard against styles whose Measure 1 CC 7=0 / missing volume silenced chords
            for ch in range(10, 16):
                cfg = self._project.channels[ch]
                if cfg.mixer.volume < 20:
                    cfg.mixer.volume = 90
        self._tour_index = 0

        self.title_lbl.setText(p.name)
        self.meta_lbl.setText(
            f"{info.tempo_bpm:.1f} BPM  ·  {info.time_sig_num}/{2 ** info.time_sig_denom_pow}  ·  "
            f"{len(self._project.sections)} sections  ·  {info.file_size_bytes / 1024:.1f} KB"
        )
        self.format_badge.setText(info.sff_format)
        bg = "#6e40c9" if info.sff_format == "SFF2" else "#1f6feb"
        self.format_badge.setStyleSheet(
            f"background-color: {bg}; color: #fff; padding: 4px 12px; border-radius: 10px; font-weight: 700;"
        )

        self._rebuild_tour_pills()
        self._rebuild_section_buttons()
        self.play_tour_btn.setEnabled(bool(self._tour))
        self.open_studio_btn.setEnabled(True)
        self.open_conv_btn.setEnabled(True)
        self.progress.setValue(0)
        self.progress.setFormat("Ready — click Play Full Preview Tour or any section")
        self.now_playing_lbl.setText("Ready")
        self.status_message.emit(f"Loaded {p.name} ({info.sff_format}) in Preview Mode")

        if auto_play and self._enable_audio_hardware and self.port_combo.currentData() is not None:
            self.start_tour()

    def _rebuild_tour_pills(self) -> None:
        while self.tour_row.count():
            item = self.tour_row.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._tour_pills.clear()

        for idx, step in enumerate(self._tour):
            pill = QLabel(f"{step.section_name} ({step.play_bars}b)")
            pill.setStyleSheet(
                "background-color: #0b0e14; color: #9aa6ba; padding: 5px 11px; border-radius: 12px; border: 1px solid #222836;"
            )
            self.tour_row.addWidget(pill)
            self._tour_pills.append(pill)
            if idx < len(self._tour) - 1:
                arrow = QLabel("→")
                arrow.setStyleSheet("color: #5b657a;")
                self.tour_row.addWidget(arrow)
        self.tour_row.addStretch(1)

    def _highlight_tour_pill(self, active_idx: int) -> None:
        for i, pill in enumerate(self._tour_pills):
            if i == active_idx:
                pill.setStyleSheet(
                    "background-color: #166534; color: #fff; padding: 5px 11px; border-radius: 12px; font-weight: 700; border: 1px solid #3dd68c;"
                )
            elif i < active_idx:
                pill.setStyleSheet(
                    "background-color: #0b1c12; color: #6ee7b7; padding: 5px 11px; border-radius: 12px; border: 1px solid #1e6036;"
                )
            else:
                pill.setStyleSheet(
                    "background-color: #0b0e14; color: #9aa6ba; padding: 5px 11px; border-radius: 12px; border: 1px solid #222836;"
                )

    def _rebuild_section_buttons(self) -> None:
        while self.sec_grid.count():
            item = self.sec_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                self._sec_group.removeButton(w)
                w.deleteLater()
        self._section_btns.clear()
        if self._project is None:
            return
        cols = 6
        for idx, sec in enumerate(self._project.sections):
            btn = QPushButton(f"{sec.name}\n({sec.bars} bar{'s' if sec.bars != 1 else ''})")
            btn.setCheckable(True)
            btn.setMinimumHeight(46)
            btn.clicked.connect(lambda _c=False, n=sec.name: self.jump_to_section(n))
            self._sec_group.addButton(btn)
            self.sec_grid.addWidget(btn, idx // cols, idx % cols)
            self._section_btns[sec.name] = btn

    # ------------------------------------------------------------------
    # Playback & Automated Tour
    # ------------------------------------------------------------------

    def _ensure_player(self) -> StylePlayer | None:
        if self._project is None:
            return None
        port_idx = self.port_combo.currentData()
        if port_idx is None:
            QMessageBox.warning(self, "MIDI Out Missing", "No Windows MIDI output port detected.")
            return None
        if self._backend is None or not self._backend.is_open:
            backend = RtMidiBackend(port_index=int(port_idx))
            backend.open()
            self._backend = backend
        if self._player is None:
            self._player = StylePlayer(
                self._project,
                self._backend,
                note_transform=make_chord_transform(self._current_chord),
            )
        else:
            self._player.set_project(self._project)
            self._player.set_note_transform(make_chord_transform(self._current_chord))
        return self._player

    def start_tour(self) -> None:
        """Start the automated Intro -> Main (2b) -> Fill -> Next Main (2b) -> Fill -> Ending tour."""
        if not self._tour or self._project is None:
            return
        try:
            player = self._ensure_player()
            if player is None:
                self.play_tour_btn.setChecked(False)
                return
            self._tour_active = True
            self._tour_index = 0
            first = self._tour[0]
            self._current_section = first.section_name
            self._mark_section_btn(first.section_name)
            self._highlight_tour_pill(0)
            self.play_tour_btn.setChecked(True)
            self.play_tour_btn.setText("Playing Tour...")
            set_btn_icon(self.play_tour_btn, "stop", color="#ffffff", size=14)
            if player.is_playing:
                player.set_section(first.section_name, quantized=False)
            else:
                player.start(section_name=first.section_name)
            self.now_playing_lbl.setText(f"Tour: {first.section_name}")
        except Exception as exc:
            self.stop_preview()
            QMessageBox.warning(self, "Preview Error", str(exc))

    def jump_to_section(self, section_name: str) -> None:
        """Immediately exit auto-tour and loop the clicked section."""
        if self._project is None:
            return
        try:
            player = self._ensure_player()
            if player is None:
                return
            self._tour_active = False
            self.play_tour_btn.setChecked(False)
            self.play_tour_btn.setText("Play Full Preview Tour")
            set_btn_icon(self.play_tour_btn, "play", color="#3fb950")
            self._highlight_tour_pill(-1)
            self._current_section = section_name
            self._mark_section_btn(section_name)
            if player.is_playing:
                player.set_section(section_name, quantized=False)
            else:
                player.start(section_name=section_name)
            self.now_playing_lbl.setText(f"Looping: {section_name}")
            self.progress.setFormat(f"Manual loop — {section_name}")
        except Exception as exc:
            self.stop_preview()
            QMessageBox.warning(self, "Preview Error", str(exc))

    def _on_play_tour_clicked(self, checked: bool) -> None:
        if checked:
            self.start_tour()
        else:
            self.stop_preview()

    def stop_preview(self) -> None:
        self._tour_active = False
        self.play_tour_btn.blockSignals(True)
        self.play_tour_btn.setChecked(False)
        self.play_tour_btn.setText("▶ Play Full Preview Tour")
        self.play_tour_btn.blockSignals(False)
        if self._player is not None:
            self._player.stop()
            self._player = None
        if self._backend is not None:
            self._backend.close()
            self._backend = None
        self.now_playing_lbl.setText("Stopped")
        self.progress.setValue(0)
        self.progress.setFormat("Stopped")

    def _on_panic(self) -> None:
        if self._player is not None:
            self._player.panic()
        elif self._backend is not None and self._backend.is_open:
            self._backend.all_notes_off()

    def _mark_section_btn(self, section_name: str) -> None:
        self._sec_group.setExclusive(False)
        for name, btn in self._section_btns.items():
            btn.setChecked(name == section_name)
        self._sec_group.setExclusive(True)

    def _on_tick(self) -> None:
        if self._midi_in_listener is not None and self._midi_in_listener.is_open:
            self._midi_in_listener.poll()
        if not self._tour_active or self._player is None or not self._player.is_playing or self._project is None:
            return
        if self._tour_index >= len(self._tour):
            self.stop_preview()
            return

        step = self._tour[self._tour_index]
        bar_ticks = self._project.bar_length_ticks()
        target_ticks = step.play_bars * bar_ticks
        elapsed = self._player.section_elapsed_ticks
        cur_bar = min(step.play_bars, int(elapsed // bar_ticks) + 1)

        total_steps = len(self._tour)
        overall_pct = int(((self._tour_index + min(1.0, elapsed / max(1, target_ticks))) / total_steps) * 100)
        self.progress.setValue(min(100, overall_pct))
        self.progress.setFormat(f"{step.section_name} · bar {cur_bar}/{step.play_bars}  ({self._tour_index + 1}/{total_steps})")
        self.now_playing_lbl.setText(f"Tour: {step.section_name} (bar {cur_bar}/{step.play_bars})")

        if elapsed >= target_ticks:
            nxt_idx = self._tour_index + 1
            if nxt_idx >= len(self._tour):
                self.stop_preview()
                self.now_playing_lbl.setText("Tour finished")
                self.progress.setValue(100)
                self.progress.setFormat("Preview tour complete")
                self._highlight_tour_pill(len(self._tour))
                return
            self._tour_index = nxt_idx
            nxt = self._tour[nxt_idx]
            self._current_section = nxt.section_name
            self._mark_section_btn(nxt.section_name)
            self._highlight_tour_pill(nxt_idx)
            self._player.set_section(nxt.section_name, quantized=False)

    # ------------------------------------------------------------------
    # Chords & Live MIDI In
    # ------------------------------------------------------------------

    def _on_chord_selected(self, chord: TargetChord | None, *, from_keyboard: bool = False) -> None:
        self._current_chord = chord
        self._chord_group.setExclusive(False)
        for qc, btn in self._chord_btns:
            btn.setChecked(qc == chord)
        self._chord_group.setExclusive(True)
        if self._player is not None:
            self._player.set_note_transform(make_chord_transform(chord))
        if chord is None:
            self.active_chord_lbl.setText("Active: Raw")
        else:
            tag = " [KB]" if from_keyboard else ""
            self.active_chord_lbl.setText(f"Active: {chord.label}{tag}")

    def _refresh_midi_ports(self) -> None:
        self.port_combo.blockSignals(True)
        self.port_combo.clear()
        preferred = 0
        if self._enable_audio_hardware:
            for idx, name in enumerate(list_midi_output_ports()):
                self.port_combo.addItem(f"[{idx}] {name}", idx)
                if any(k in name.lower() for k in ("digital keyboard", "psr", "yamaha")):
                    preferred = idx
        if self.port_combo.count() == 0:
            self.port_combo.addItem("(No MIDI Out ports)", None)
        self.port_combo.setCurrentIndex(preferred)
        self.port_combo.blockSignals(False)

    def _on_port_changed(self) -> None:
        if self._player is not None:
            self.stop_preview()

    def _refresh_midi_in_ports(self) -> None:
        self.midi_in_combo.blockSignals(True)
        self.midi_in_combo.clear()
        preferred = 0
        if self._enable_audio_hardware:
            for idx, name in enumerate(list_midi_input_ports()):
                self.midi_in_combo.addItem(f"[{idx}] {name}", idx)
                if any(k in name.lower() for k in ("digital keyboard", "psr", "yamaha")):
                    preferred = idx
        if self.midi_in_combo.count() == 0:
            self.midi_in_combo.addItem("(No MIDI In ports)", None)
        self.midi_in_combo.setCurrentIndex(preferred)
        self.midi_in_combo.blockSignals(False)

    def auto_enable_midi_in_if_present(self) -> None:
        if not self._enable_audio_hardware or self.listen_btn.isChecked():
            return
        if self.midi_in_combo.currentData() is None:
            return
        if any(k in self.midi_in_combo.currentText().lower() for k in ("digital keyboard", "psr", "yamaha")):
            self.listen_btn.setChecked(True)

    def stop_midi_in(self) -> None:
        if self.listen_btn.isChecked():
            self.listen_btn.blockSignals(True)
            self.listen_btn.setChecked(False)
            self.listen_btn.blockSignals(False)
        if self._midi_in_listener is not None:
            self._midi_in_listener.close()
            self._midi_in_listener = None
        self.listen_status_lbl.setText("Off")
        self.listen_status_lbl.setStyleSheet("color: #7e889b;")

    def _on_midi_in_port_changed(self) -> None:
        self.stop_midi_in()

    def _on_split_changed(self) -> None:
        if self._midi_in_listener is not None:
            self._midi_in_listener.set_split_max_note(int(self.split_combo.currentData()))

    def _on_midi_listen_toggled(self, checked: bool) -> None:
        if checked:
            port_idx = self.midi_in_combo.currentData()
            if port_idx is None:
                self.stop_midi_in()
                return
            try:
                listener = MidiInChordListener(
                    on_chord=lambda chord: self._on_chord_selected(chord, from_keyboard=True),
                    on_activity=self._on_midi_in_activity,
                    port_index=int(port_idx),
                    split_max_note=int(self.split_combo.currentData()),
                )
                listener.open()
                self._midi_in_listener = listener
                self.listen_status_lbl.setText(f"Listening on {listener.port_name}")
                self.listen_status_lbl.setStyleSheet("color: #3fb950; font-weight: 600;")
            except Exception as exc:
                self.stop_midi_in()
                QMessageBox.warning(self, "MIDI In Error", str(exc))
        else:
            self.stop_midi_in()

    def _on_midi_in_activity(self, text: str) -> None:
        self.listen_status_lbl.setText(text)
        self.listen_status_lbl.setStyleSheet("color: #58a6ff;")

    def stop_all_audio(self) -> None:
        self.stop_preview()
        self.stop_midi_in()

    # ------------------------------------------------------------------
    # File / Handoff Actions
    # ------------------------------------------------------------------

    def action_open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Yamaha Style",
            "",
            "Yamaha Styles (*.sty *.prs *.pst *.sst *.bcs *.fps);;All Files (*.*)",
        )
        if not path:
            return
        try:
            self.load_style_file(path, auto_play=False)
        except Exception as exc:
            QMessageBox.critical(self, "Open Error", str(exc))

    def _on_open_in_studio(self) -> None:
        if self._project is None:
            return
        self.stop_all_audio()
        self.open_in_studio.emit(self._project)

    def _on_open_in_converter(self) -> None:
        if not self._source_path:
            return
        self.stop_all_audio()
        self.open_in_converter.emit(self._source_path)

"""Main window for the Windows Yamaha PSR-E SFF1 Style Composer."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from audio import (
    FluidSynthBackend,
    MidiInChordListener,
    MidiOutputBackend,
    RtMidiBackend,
    StylePlayer,
    is_fluidsynth_available,
    list_midi_input_ports,
    list_midi_output_ports,
)
from audio.chord_sim import TargetChord, make_chord_transform
from project import (
    DRUM_CHANNELS,
    StyleProject,
    create_demo_rock_style,
    default_voice_list_path,
    generate_random_style,
    load_project_json,
    load_voice_list,
    project_to_sff1,
    save_project_json,
    sff1_to_project,
)
from sff1 import parse_style_file, serialize_style, validate_style
from sff1.constants import SIZE_WARNING_BYTES

from .casm_panel import CasmPanel
from .chord_bar import ChordAuditionBar
from .drum_grid import DrumSequencerWidget
from .icons import set_btn_icon
from .piano_roll import PianoRollWidget
from .theme import CHANNEL_COLORS
from .voice_mixer import VoiceMixerPanel


class ValidationDialog(QDialog):
    """Pre-export validation report dialog shown before saving a .sty file."""

    def __init__(self, title: str, summary: str, report_text: str, *, allow_save: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(560, 320)
        layout = QVBoxLayout(self)

        lbl = QLabel(summary)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-weight: 600;")
        layout.addWidget(lbl)

        text = QTextEdit()
        text.setReadOnly(True)
        text.setPlainText(report_text)
        layout.addWidget(text, 1)

        buttons = QDialogButtonBox(
            (QDialogButtonBox.Save | QDialogButtonBox.Cancel) if allow_save else QDialogButtonBox.Ok
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class MainWindow(QMainWindow):
    """Main Composer GUI tying together Sequencer, Piano Roll, Mixer, CASM, and Chord Audition."""

    keyboard_chord_detected = Signal(object)  # emitted safely from rtmidi callback thread

    def __init__(
        self,
        *,
        initial_project: StyleProject | None = None,
        enable_audio_hardware: bool = True,
    ) -> None:
        super().__init__()
        self.setWindowTitle("Yamaha PSR-E SFF1 Style Composer")
        self.resize(1380, 820)

        self._enable_audio_hardware = enable_audio_hardware
        self._project_path: Path | None = None
        self._project: StyleProject = initial_project or create_demo_rock_style()
        self._active_section_name: str = self._project.sections[0].name if self._project.sections else ""
        self._active_channel: int = 9  # Main Drum (Ch 10)
        self._backend: MidiOutputBackend | None = None
        self._midi_in_listener: MidiInChordListener | None = None
        self._player: StylePlayer | None = None
        self._sf2_path: Path | None = None
        self._current_chord: TargetChord | None = None

        vpath = default_voice_list_path()
        self._voice_list = load_voice_list(vpath) if vpath.exists() else load_voice_list_empty()

        self._build_toolbar()
        self._build_central()
        self._build_statusbar()

        self.keyboard_chord_detected.connect(self._on_keyboard_chord)
        self._refresh_midi_ports()
        self._refresh_midi_in_ports()
        self._refresh_section_bar()
        self._sync_all_views()

        # Auto-enable live keyboard listening if a Yamaha/PSR-E MIDI In port is detected
        if self._enable_audio_hardware and self.chord_bar.midi_in_combo.currentData() is not None:
            port_text = self.chord_bar.midi_in_combo.currentText().lower()
            if any(k in port_text for k in ("digital keyboard", "psr", "yamaha")):
                self.chord_bar.listen_btn.setChecked(True)

        self._playhead_timer = QTimer(self)
        self._playhead_timer.setInterval(20)
        self._playhead_timer.timeout.connect(self._on_playhead_tick)
        self._playhead_timer.start()

    def _build_toolbar(self) -> None:
        tb = QToolBar("Transport & Quick Actions")
        tb.setMovable(False)
        self.addToolBar(tb)

        self.name_edit = QLineEdit(self._project.name)
        self.name_edit.setFixedWidth(185)
        self.name_edit.setPlaceholderText("Style name")
        self.name_edit.textChanged.connect(self._on_name_changed)
        tb.addWidget(QLabel("Style:"))
        tb.addWidget(self.name_edit)

        tb.addSeparator()

        self.random_btn = QPushButton("Random Generate")
        self.random_btn.setObjectName("randomBtn")
        set_btn_icon(self.random_btn, "random")
        self.random_btn.setToolTip("Generate a random musical 2-main style (Ctrl+R)")
        self.random_btn.clicked.connect(lambda _checked=False: self.action_random_generate())
        tb.addWidget(self.random_btn)

        self.export_btn = QPushButton("Export .sty")
        self.export_btn.setObjectName("exportBtn")
        set_btn_icon(self.export_btn, "export")
        self.export_btn.setToolTip("Validate and export PSR-E .sty to PC (Ctrl+E)")
        self.export_btn.clicked.connect(self.action_export_sty)
        tb.addWidget(self.export_btn)

        tb.addSeparator()

        self.play_btn = QPushButton("Play")
        self.play_btn.setObjectName("playBtn")
        set_btn_icon(self.play_btn, "play", color="#3dd68c")
        self.play_btn.setCheckable(True)
        self.play_btn.setMinimumWidth(84)
        self.play_btn.toggled.connect(self._on_play_toggled)
        tb.addWidget(self.play_btn)

        panic_btn = QPushButton("Panic")
        set_btn_icon(panic_btn, "panic", color="#ff5d5d")
        panic_btn.clicked.connect(self._on_panic)
        tb.addWidget(panic_btn)

        tb.addWidget(QLabel("BPM:"))
        self.bpm_spin = QDoubleSpinBox()
        self.bpm_spin.setRange(20.0, 300.0)
        self.bpm_spin.setDecimals(1)
        self.bpm_spin.setValue(self._project.tempo_bpm)
        self.bpm_spin.setFixedWidth(78)
        self.bpm_spin.valueChanged.connect(self._on_bpm_changed)
        tb.addWidget(self.bpm_spin)

        tb.addSeparator()
        tb.addWidget(QLabel("MIDI Out:"))
        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(220)
        self.port_combo.currentIndexChanged.connect(self._on_port_changed)
        tb.addWidget(self.port_combo)

        refresh_ports_btn = QPushButton()
        set_btn_icon(refresh_ports_btn, "refresh", size=14)
        refresh_ports_btn.setFixedWidth(30)
        refresh_ports_btn.setToolTip("Refresh MIDI Output ports")
        refresh_ports_btn.clicked.connect(self._refresh_midi_ports)
        tb.addWidget(refresh_ports_btn)

    def _build_central(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(8, 6, 8, 6)
        root.setSpacing(6)

        # Section switcher strip
        sec_frame = QFrame()
        sec_frame.setObjectName("panel")
        sec_outer = QHBoxLayout(sec_frame)
        sec_outer.setContentsMargins(8, 5, 8, 5)
        sec_outer.setSpacing(6)

        sec_lbl = QLabel("Sections:")
        sec_lbl.setStyleSheet("font-weight: 600; color: #a9b3c4;")
        sec_outer.addWidget(sec_lbl)

        self.section_btn_layout = QHBoxLayout()
        self.section_btn_layout.setSpacing(4)
        self.section_btn_group = QButtonGroup(self)
        self.section_btn_group.setExclusive(True)
        sec_outer.addLayout(self.section_btn_layout)

        sec_outer.addStretch(1)

        sec_outer.addWidget(QLabel("Bars:"))
        self.bars_spin = QSpinBox()
        self.bars_spin.setRange(1, 16)
        self.bars_spin.valueChanged.connect(self._on_bars_changed)
        sec_outer.addWidget(self.bars_spin)

        add_sec_btn = QPushButton("Add")
        set_btn_icon(add_sec_btn, "add", size=14)
        add_sec_btn.clicked.connect(self._on_add_section)
        sec_outer.addWidget(add_sec_btn)

        dup_sec_btn = QPushButton("Duplicate")
        set_btn_icon(dup_sec_btn, "duplicate", size=14)
        dup_sec_btn.clicked.connect(self._on_duplicate_section)
        sec_outer.addWidget(dup_sec_btn)

        rm_sec_btn = QPushButton("Remove")
        set_btn_icon(rm_sec_btn, "remove", color="#f85149", size=14)
        rm_sec_btn.clicked.connect(self._on_remove_section)
        sec_outer.addWidget(rm_sec_btn)

        root.addWidget(sec_frame)

        # Main splitter: Editor (left) + Voice/Mixer/CASM tabs (right)
        splitter = QSplitter(Qt.Horizontal)

        editor_container = QWidget()
        ed_layout = QVBoxLayout(editor_container)
        ed_layout.setContentsMargins(0, 0, 0, 0)
        ed_layout.setSpacing(4)

        # Editor controls header
        ed_bar = QFrame()
        ed_bar.setObjectName("panel")
        ed_bar_layout = QHBoxLayout(ed_bar)
        ed_bar_layout.setContentsMargins(8, 4, 8, 4)
        ed_bar_layout.setSpacing(8)

        self.editor_title_lbl = QLabel("Drum Sequencer · Ch 10")
        self.editor_title_lbl.setStyleSheet("font-weight: 600;")
        ed_bar_layout.addWidget(self.editor_title_lbl)

        ed_bar_layout.addWidget(QLabel("Velocity:"))
        self.vel_slider = QSlider(Qt.Horizontal)
        self.vel_slider.setRange(1, 127)
        self.vel_slider.setValue(105)
        self.vel_slider.setFixedWidth(100)
        self.vel_val_lbl = QLabel("105")
        self.vel_val_lbl.setFixedWidth(26)
        self.vel_slider.valueChanged.connect(self._on_velocity_changed)
        ed_bar_layout.addWidget(self.vel_slider)
        ed_bar_layout.addWidget(self.vel_val_lbl)

        self.snap_lbl = QLabel("Grid:")
        self.snap_combo = QComboBox()
        self.snap_combo.addItem("1/4", 1)
        self.snap_combo.addItem("1/8", 2)
        self.snap_combo.addItem("1/16", 4)
        self.snap_combo.setCurrentIndex(2)
        self.snap_combo.currentIndexChanged.connect(self._on_snap_changed)
        ed_bar_layout.addWidget(self.snap_lbl)
        ed_bar_layout.addWidget(self.snap_combo)

        self.len_lbl = QLabel("Len:")
        self.len_combo = QComboBox()
        self.len_combo.addItem("1/16", 0.25)
        self.len_combo.addItem("1/8", 0.5)
        self.len_combo.addItem("1/4", 1.0)
        self.len_combo.addItem("1/2", 2.0)
        self.len_combo.addItem("1 bar", 4.0)
        self.len_combo.setCurrentIndex(1)
        self.len_combo.currentIndexChanged.connect(self._on_len_changed)
        ed_bar_layout.addWidget(self.len_lbl)
        ed_bar_layout.addWidget(self.len_combo)

        self.hint_lbl = QLabel("Click: add • Drag vertically: velocity • Right/double-click: erase")
        self.hint_lbl.setStyleSheet("color: #7e889b; font-size: 8pt;")
        ed_bar_layout.addWidget(self.hint_lbl)
        ed_bar_layout.addStretch(1)

        clear_btn = QPushButton("Clear Track")
        set_btn_icon(clear_btn, "clear", color="#f85149", size=14)
        clear_btn.clicked.connect(self._on_clear_track)
        ed_bar_layout.addWidget(clear_btn)

        ed_layout.addWidget(ed_bar)

        self.editor_stack = QStackedWidget()

        drum_scroll = QScrollArea()
        drum_scroll.setWidgetResizable(False)
        drum_scroll.setFrameShape(QFrame.NoFrame)
        self.drum_widget = DrumSequencerWidget()
        self.drum_widget.notes_changed.connect(self._on_notes_changed)
        self.drum_widget.preview_note.connect(self._on_preview_note)
        drum_scroll.setWidget(self.drum_widget)
        self.editor_stack.addWidget(drum_scroll)

        piano_scroll = QScrollArea()
        piano_scroll.setWidgetResizable(False)
        piano_scroll.setFrameShape(QFrame.NoFrame)
        self.piano_widget = PianoRollWidget()
        self.piano_widget.notes_changed.connect(self._on_notes_changed)
        self.piano_widget.preview_note.connect(self._on_preview_note)
        self.piano_widget.note_selected.connect(self._on_note_selected)
        piano_scroll.setWidget(self.piano_widget)
        self.editor_stack.addWidget(piano_scroll)

        ed_layout.addWidget(self.editor_stack, 1)
        splitter.addWidget(editor_container)

        # Right side tabs: Voices & Mixer | CASM Rules
        self.right_tabs = QTabWidget()
        self.right_tabs.setMinimumWidth(340)
        self.right_tabs.setMaximumWidth(420)

        self.voice_mixer = VoiceMixerPanel(self._voice_list)
        self.voice_mixer.channel_selected.connect(self._on_channel_selected)
        self.voice_mixer.voice_changed.connect(self._on_voice_changed)
        self.voice_mixer.mixer_changed.connect(self._on_mixer_changed)
        self.voice_mixer.mute_solo_changed.connect(self._on_mute_solo_changed)
        self.right_tabs.addTab(self.voice_mixer, "Voices && Mixer")

        self.casm_panel = CasmPanel()
        self.casm_panel.casm_changed.connect(self._on_casm_changed)
        self.right_tabs.addTab(self.casm_panel, "CASM Rules")

        splitter.addWidget(self.right_tabs)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        root.addWidget(splitter, 1)

        # Phase 4 Chord-Audition Bar
        self.chord_bar = ChordAuditionBar()
        self.chord_bar.chord_selected.connect(self._on_chord_selected)
        self.chord_bar.midi_listen_toggled.connect(self._on_midi_listen_toggled)
        self.chord_bar.midi_in_port_changed.connect(self._on_midi_in_port_changed)
        self.chord_bar.midi_in_refresh_requested.connect(self._refresh_midi_in_ports)
        self.chord_bar.split_changed.connect(self._on_split_changed)
        root.addWidget(self.chord_bar)

        self.setCentralWidget(central)

    def _build_statusbar(self) -> None:
        self.status_lbl = QLabel("Ready")
        self.size_lbl = QLabel("Est. .sty: —")
        self.statusBar().addWidget(self.status_lbl, 1)
        self.statusBar().addPermanentWidget(self.size_lbl)

    def _active_section(self):
        try:
            return self._project.get_section(self._active_section_name)
        except KeyError:
            return self._project.sections[0] if self._project.sections else None

    def _refresh_midi_ports(self) -> None:
        self.port_combo.blockSignals(True)
        self.port_combo.clear()
        preferred = 0
        if self._enable_audio_hardware:
            ports = list_midi_output_ports()
            for idx, name in enumerate(ports):
                self.port_combo.addItem(f"[{idx}] {name}", ("rtmidi", idx))
                if "digital keyboard" in name.lower() or "psr" in name.lower() or "yamaha" in name.lower():
                    preferred = idx
        if is_fluidsynth_available():
            self.port_combo.addItem("FluidSynth (.sf2 offline)...", ("fluidsynth", None))
        if self.port_combo.count() == 0:
            self.port_combo.addItem("(No MIDI Out ports)", ("none", None))
        self.port_combo.setCurrentIndex(preferred)
        self.port_combo.blockSignals(False)

    def _ensure_backend(self) -> MidiOutputBackend | None:
        data = self.port_combo.currentData()
        if not data or data[0] == "none":
            return None
        kind, payload = data
        if kind == "rtmidi":
            if isinstance(self._backend, RtMidiBackend) and self._backend.is_open:
                return self._backend
            backend = RtMidiBackend(port_index=int(payload))
            backend.open()
            self._backend = backend
            return backend
        if kind == "fluidsynth":
            if self._sf2_path is None:
                path, _ = QFileDialog.getOpenFileName(self, "Select GM/XG SoundFont (.sf2)", "", "SoundFont (*.sf2)")
                if not path:
                    return None
                self._sf2_path = Path(path)
            backend = FluidSynthBackend(self._sf2_path)
            backend.open()
            self._backend = backend
            return backend
        return None

    def _close_backend(self) -> None:
        if self._player is not None:
            self._player.stop()
            self._player = None
        if self._backend is not None:
            self._backend.close()
            self._backend = None

    def _refresh_section_bar(self) -> None:
        while self.section_btn_layout.count():
            item = self.section_btn_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                self.section_btn_group.removeButton(w)
                w.deleteLater()

        for sec in self._project.sections:
            btn = QPushButton(sec.name)
            btn.setCheckable(True)
            btn.setChecked(sec.name == self._active_section_name)
            btn.clicked.connect(lambda _c=False, n=sec.name: self._on_section_selected(n))
            self.section_btn_group.addButton(btn)
            self.section_btn_layout.addWidget(btn)

    def _sync_all_views(self) -> None:
        self.name_edit.blockSignals(True)
        self.name_edit.setText(self._project.name)
        self.name_edit.blockSignals(False)

        self.bpm_spin.blockSignals(True)
        self.bpm_spin.setValue(self._project.tempo_bpm)
        self.bpm_spin.blockSignals(False)

        self.voice_mixer.sync_from_project(self._project, self._active_channel)
        self._sync_active_editor()
        self._update_size_estimate()

    def _sync_active_editor(self) -> None:
        sec = self._active_section()
        ch = self._active_channel
        accent = CHANNEL_COLORS.get(ch, "#58a6ff")
        self.bars_spin.blockSignals(True)
        self.bars_spin.setValue(sec.bars if sec else 1)
        self.bars_spin.blockSignals(False)

        is_drum = ch in DRUM_CHANNELS
        self.editor_stack.setCurrentIndex(0 if is_drum else 1)
        self.snap_lbl.setVisible(not is_drum)
        self.snap_combo.setVisible(not is_drum)
        self.len_lbl.setVisible(not is_drum)
        self.len_combo.setVisible(not is_drum)

        sec_label = sec.name if sec else "—"
        if is_drum:
            self.editor_title_lbl.setText(f"Drum Sequencer · {sec_label} · Ch {ch + 1}")
            self.hint_lbl.setText("Click: add • Drag vertically: velocity • Double/right-click: erase")
            self.drum_widget.set_context(
                sec, ch, self._project.division, time_sig_num=self._project.time_sig_num, accent_hex=accent
            )
        else:
            self.editor_title_lbl.setText(f"Piano Roll · {sec_label} · Ch {ch + 1}")
            self.hint_lbl.setText("Click: add • Drag: move • Right edge: resize • Right-click: delete")
            self.piano_widget.set_context(
                sec, ch, self._project.division, time_sig_num=self._project.time_sig_num, accent_hex=accent
            )

        self.casm_panel.set_context(sec, ch)

    def _update_size_estimate(self) -> None:
        try:
            raw = serialize_style(project_to_sff1(self._project))
            kb = len(raw) / 1024
            warn = " ⚠ >50KB" if len(raw) > SIZE_WARNING_BYTES else ""
            self.size_lbl.setText(f"Est. .sty: {len(raw):,} B ({kb:.1f} KB){warn}")
        except ValueError:
            self.size_lbl.setText("Est. .sty: —")

    # ------------------------------------------------------------------
    # Slots: Transport & live monitoring
    # ------------------------------------------------------------------

    def _on_play_toggled(self, checked: bool) -> None:
        if checked:
            try:
                backend = self._ensure_backend()
                if backend is None:
                    raise RuntimeError("No MIDI output port selected.")
                if self._player is None:
                    self._player = StylePlayer(
                        self._project,
                        backend,
                        section_name=self._active_section_name,
                        note_transform=make_chord_transform(self._current_chord),
                    )
                else:
                    self._player.set_project(self._project, section_name=self._active_section_name)
                    self._player.set_note_transform(make_chord_transform(self._current_chord))
                self._player.start(section_name=self._active_section_name)
                self.play_btn.setText("Stop")
                set_btn_icon(self.play_btn, "stop", color="#ffffff")
                self.status_lbl.setText(f"Playing [{self._active_section_name}] -> {backend.name}")
            except Exception as exc:
                self.play_btn.blockSignals(True)
                self.play_btn.setChecked(False)
                self.play_btn.setText("Play")
                set_btn_icon(self.play_btn, "play", color="#3fb950")
                self.play_btn.blockSignals(False)
                QMessageBox.warning(self, "Playback Error", str(exc))
        else:
            if self._player is not None:
                self._player.stop()
            self.play_btn.setText("Play")
            set_btn_icon(self.play_btn, "play", color="#3fb950")
            self.drum_widget.set_playhead_tick(-1)
            self.piano_widget.set_playhead_tick(-1)
            self.status_lbl.setText("Stopped")

    def _on_panic(self) -> None:
        if self._player is not None:
            self._player.panic()
        elif self._backend is not None and self._backend.is_open:
            self._backend.all_notes_off()
        self.status_lbl.setText("All Notes Off sent")

    def _on_port_changed(self) -> None:
        was_playing = self.play_btn.isChecked()
        if was_playing:
            self.play_btn.setChecked(False)
        self._close_backend()

    def _on_playhead_tick(self) -> None:
        if self._midi_in_listener is not None and self._midi_in_listener.is_open:
            self._midi_in_listener.poll()
        if self._player is None or not self._player.is_playing:
            return
        tick = self._player.playhead_tick
        if self._active_channel in DRUM_CHANNELS:
            self.drum_widget.set_playhead_tick(tick)
        else:
            self.piano_widget.set_playhead_tick(tick)

    def _on_preview_note(self, channel: int, note: int, velocity: int) -> None:
        if not self._enable_audio_hardware:
            return
        if self._backend is None or not self._backend.is_open:
            return
        self._backend.send_note_on(channel, note, velocity)
        QTimer.singleShot(180, lambda ch=channel, n=note: self._backend.send_note_off(ch, n, 0) if self._backend and self._backend.is_open else None)

    def _on_bpm_changed(self, value: float) -> None:
        self._project.tempo_bpm = value
        if self._player is not None:
            self._player.set_tempo(value)

    def _on_name_changed(self, text: str) -> None:
        self._project.name = text or "Untitled"

    # ------------------------------------------------------------------
    # Slots: Editing
    # ------------------------------------------------------------------

    def _on_section_selected(self, name: str) -> None:
        self._active_section_name = name
        self._sync_active_editor()
        if self._player is not None and self._player.is_playing:
            self._player.set_section(name, quantized=False)
            self.status_lbl.setText(f"Playing [{name}]")

    def _on_bars_changed(self, bars: int) -> None:
        sec = self._active_section()
        if sec is None:
            return
        sec.bars = bars
        self._sync_active_editor()
        self._update_size_estimate()

    def _on_add_section(self) -> None:
        name, ok = QInputDialog.getText(self, "Add Section", "Section name (e.g. Break, Main C, Intro B):")
        name = name.strip()
        if not ok or not name:
            return
        try:
            self._project.add_section(name, bars=2)
            self._active_section_name = name
            self._refresh_section_bar()
            self._sync_active_editor()
            self._update_size_estimate()
        except ValueError as exc:
            QMessageBox.warning(self, "Section Error", str(exc))

    def _on_duplicate_section(self) -> None:
        sec = self._active_section()
        if sec is None:
            return
        name, ok = QInputDialog.getText(self, "Duplicate Section", f"New name for copy of '{sec.name}':")
        name = name.strip()
        if not ok or not name:
            return
        try:
            self._project.duplicate_section(sec.name, name)
            self._active_section_name = name
            self._refresh_section_bar()
            self._sync_active_editor()
            self._update_size_estimate()
        except ValueError as exc:
            QMessageBox.warning(self, "Section Error", str(exc))

    def _on_remove_section(self) -> None:
        if len(self._project.sections) <= 1:
            QMessageBox.information(self, "Remove Section", "A style must keep at least one section.")
            return
        sec = self._active_section()
        if sec is None:
            return
        self._project.remove_section(sec.name)
        self._active_section_name = self._project.sections[0].name
        self._refresh_section_bar()
        self._sync_active_editor()
        self._update_size_estimate()

    def _on_channel_selected(self, channel: int) -> None:
        self._active_channel = channel
        self._sync_active_editor()

    def _on_voice_changed(self, channel: int) -> None:
        if self._player is not None and self._backend is not None and self._backend.is_open:
            self._player.send_channel_setup(channel)
        self._update_size_estimate()

    def _on_mixer_changed(self, channel: int) -> None:
        if self._player is not None and self._backend is not None and self._backend.is_open:
            self._player.send_channel_setup(channel)
        self._update_size_estimate()

    def _on_mute_solo_changed(self) -> None:
        return

    def _on_casm_changed(self) -> None:
        self.piano_widget.refresh_chord_guide()
        self._update_size_estimate()

    def _on_velocity_changed(self, val: int) -> None:
        self.vel_val_lbl.setText(str(val))
        self.drum_widget.set_default_velocity(val)
        self.piano_widget.set_default_velocity(val)

    def _on_snap_changed(self) -> None:
        self.piano_widget.set_snap_division(int(self.snap_combo.currentData()))
        self.piano_widget.update()

    def _on_len_changed(self) -> None:
        self.piano_widget.set_default_length_beats(float(self.len_combo.currentData()))

    def _on_note_selected(self, note) -> None:
        if note is not None:
            self.vel_slider.blockSignals(True)
            self.vel_slider.setValue(note.velocity)
            self.vel_val_lbl.setText(str(note.velocity))
            self.vel_slider.blockSignals(False)

    def _on_clear_track(self) -> None:
        sec = self._active_section()
        if sec is None:
            return
        sec.tracks[self._active_channel].notes.clear()
        self._sync_active_editor()
        self._update_size_estimate()

    def _on_notes_changed(self) -> None:
        if self._player is not None and self._player.is_playing:
            self._player.notify_notes_changed()
        self._update_size_estimate()

    def _on_chord_selected(self, chord: TargetChord | None) -> None:
        self._current_chord = chord
        if self._player is not None:
            self._player.set_note_transform(make_chord_transform(chord))
        label = chord.label if chord is not None else "Source"
        self.status_lbl.setText(f"Chord audition: {label}")

    # ------------------------------------------------------------------
    # Slots: Live MIDI In Keyboard Chord Detection
    # ------------------------------------------------------------------

    def _refresh_midi_in_ports(self) -> None:
        combo = self.chord_bar.midi_in_combo
        combo.blockSignals(True)
        combo.clear()
        preferred = 0
        if self._enable_audio_hardware:
            ports = list_midi_input_ports()
            for idx, name in enumerate(ports):
                combo.addItem(f"[{idx}] {name}", idx)
                if "digital keyboard" in name.lower() or "psr" in name.lower() or "yamaha" in name.lower():
                    preferred = idx
        if combo.count() == 0:
            combo.addItem("(No MIDI In ports)", None)
        combo.setCurrentIndex(preferred)
        combo.blockSignals(False)

    def _close_midi_in(self) -> None:
        if self._midi_in_listener is not None:
            self._midi_in_listener.close()
            self._midi_in_listener = None

    def _on_midi_in_port_changed(self) -> None:
        if self.chord_bar.listen_btn.isChecked():
            self.chord_bar.listen_btn.setChecked(False)
        self._close_midi_in()

    def _on_split_changed(self, max_note: int) -> None:
        if self._midi_in_listener is not None:
            self._midi_in_listener.set_split_max_note(max_note)

    def _on_midi_listen_toggled(self, checked: bool) -> None:
        if checked:
            port_idx = self.chord_bar.midi_in_combo.currentData()
            if port_idx is None:
                self.chord_bar.listen_btn.blockSignals(True)
                self.chord_bar.listen_btn.setChecked(False)
                self.chord_bar.listen_btn.blockSignals(False)
                QMessageBox.warning(self, "MIDI In Error", "No MIDI input port detected.")
                return
            try:
                split_note = int(self.chord_bar.split_combo.currentData())
                listener = MidiInChordListener(
                    on_chord=lambda chord: self._on_keyboard_chord(chord),
                    on_activity=self._on_midi_in_activity,
                    port_index=int(port_idx),
                    split_max_note=split_note,
                )
                listener.open()
                self._midi_in_listener = listener
                self.chord_bar.listen_status_lbl.setText(
                    f"Listening on {listener.port_name} — press a chord on your keyboard"
                )
                self.chord_bar.listen_status_lbl.setStyleSheet("color: #3fb950; font-size: 8.5pt; font-weight: 600;")
                self.status_lbl.setText(f"Listening for chords on {listener.port_name}")
            except Exception as exc:
                self.chord_bar.listen_btn.blockSignals(True)
                self.chord_bar.listen_btn.setChecked(False)
                self.chord_bar.listen_btn.blockSignals(False)
                QMessageBox.warning(self, "MIDI In Error", str(exc))
        else:
            self._close_midi_in()
            self.chord_bar.listen_status_lbl.setText("Off (enable to follow chords played on your keyboard)")
            self.chord_bar.listen_status_lbl.setStyleSheet("color: #7e889b; font-size: 8.5pt;")

    def _on_midi_in_activity(self, text: str) -> None:
        self.chord_bar.listen_status_lbl.setText(text)
        self.chord_bar.listen_status_lbl.setStyleSheet("color: #58a6ff; font-size: 8.5pt;")

    def _on_keyboard_chord(self, chord: TargetChord) -> None:
        self._current_chord = chord
        self.chord_bar.set_active_chord_display(chord, from_keyboard=True)
        if self._player is not None:
            self._player.set_note_transform(make_chord_transform(chord))
        self.status_lbl.setText(f"Keyboard chord detected: {chord.label}")

    # ------------------------------------------------------------------
    # Slots: File I/O (local PC only — no USB transfer automation)
    # ------------------------------------------------------------------

    def action_new_project(self) -> None:
        self._stop_if_playing()
        self._project = StyleProject.create_default("New Style", tempo_bpm=120.0)
        self._project_path = None
        self._active_section_name = self._project.sections[0].name
        self._refresh_section_bar()
        self._sync_all_views()
        self.status_lbl.setText("Created new 2-main style project")

    def action_random_generate(self, *, seed: int | None = None) -> None:
        """Replace the current project with a fresh random musical 2-main style."""
        self._stop_if_playing()
        project, summary = generate_random_style(seed=seed)
        self._project = project
        self._project_path = None
        # Default view to Main A so user immediately sees the new main groove
        self._active_section_name = "Main A" if any(s.name == "Main A" for s in project.sections) else project.sections[0].name
        self._refresh_section_bar()
        self._sync_all_views()
        self.status_lbl.setText(f"Generated '{project.name}' — {summary}")

    def action_open_json(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open Style Project", "", "JSON Project (*.json)")
        if not path:
            return
        try:
            self._stop_if_playing()
            self._project = load_project_json(path)
            self._project_path = Path(path)
            self._active_section_name = self._project.sections[0].name if self._project.sections else ""
            self._refresh_section_bar()
            self._sync_all_views()
            self.status_lbl.setText(f"Opened {path}")
        except Exception as exc:
            QMessageBox.critical(self, "Open Error", str(exc))

    def action_import_sty(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import SFF1 Style (.sty)", "", "Yamaha Style (*.sty)")
        if not path:
            return
        try:
            self._stop_if_playing()
            sff1 = parse_style_file(path)
            self._project = sff1_to_project(sff1, name=Path(path).stem)
            self._project_path = None
            self._active_section_name = self._project.sections[0].name if self._project.sections else ""
            self._refresh_section_bar()
            self._sync_all_views()
            self.status_lbl.setText(f"Imported {path}")
        except Exception as exc:
            QMessageBox.critical(self, "Import Error", str(exc))

    def action_save_json(self) -> None:
        default_name = str(self._project_path or f"{self._project.name.lower().replace(' ', '_')}.json")
        path, _ = QFileDialog.getSaveFileName(self, "Save Style Project", default_name, "JSON Project (*.json)")
        if not path:
            return
        try:
            save_project_json(self._project, path)
            self._project_path = Path(path)
            self.status_lbl.setText(f"Saved project to {path}")
        except Exception as exc:
            QMessageBox.critical(self, "Save Error", str(exc))

    def action_export_sty(self) -> None:
        """Validate and save compiled SFF1 .sty directly to the local PC."""
        try:
            sff1 = project_to_sff1(self._project)
            raw = serialize_style(sff1)
            issues = validate_style(sff1, strict=True, output_size_bytes=len(raw))
        except Exception as exc:
            QMessageBox.critical(self, "Export Error", str(exc))
            return

        errors = [i for i in issues if i.severity == "error"]
        warnings = [i for i in issues if i.severity == "warning"]

        if errors:
            report = "\n".join(i.format() for i in issues)
            dlg = ValidationDialog(
                "Export Blocked — Validation Errors",
                f"Cannot export: {len(errors)} error(s) found.",
                report,
                allow_save=False,
                parent=self,
            )
            dlg.exec()
            return

        if warnings:
            report = "\n".join(i.format() for i in issues)
            dlg = ValidationDialog(
                "Pre-Export Validation Report",
                f"Output size: {len(raw):,} bytes ({len(raw)/1024:.1f} KB). "
                f"{len(warnings)} warning(s) found. Proceed to save .sty to PC?",
                report,
                allow_save=True,
                parent=self,
            )
            if dlg.exec() != QDialog.Accepted:
                return
        else:
            dlg = ValidationDialog(
                "Pre-Export Validation Report",
                f"All PSR-E SFF1 strict checks passed! Output size: {len(raw):,} bytes ({len(raw)/1024:.1f} KB).",
                "OK — Ready to save .sty file to PC.",
                allow_save=True,
                parent=self,
            )
            if dlg.exec() != QDialog.Accepted:
                return

        default_file = f"{self._project.name.lower().replace(' ', '_')}.sty"
        out_path, _ = QFileDialog.getSaveFileName(self, "Save Yamaha Style (.sty)", default_file, "Yamaha Style (*.sty)")
        if not out_path:
            return
        try:
            Path(out_path).write_bytes(raw)
            self.status_lbl.setText(f"Exported {out_path} ({len(raw):,} bytes)")
        except Exception as exc:
            QMessageBox.critical(self, "Save Error", str(exc))

    def action_load_voices(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load PSR-E Voice List", "", "Voice List (*.json *.csv)")
        if not path:
            return
        try:
            self._voice_list = load_voice_list(path)
            self.voice_mixer.set_voice_list(self._voice_list)
            self.status_lbl.setText(f"Loaded {len(self._voice_list)} voices from {Path(path).name}")
        except Exception as exc:
            QMessageBox.critical(self, "Voice List Error", str(exc))

    def _stop_if_playing(self) -> None:
        if self.play_btn.isChecked():
            self.play_btn.setChecked(False)

    def closeEvent(self, event) -> None:
        self._playhead_timer.stop()
        self._close_midi_in()
        self._close_backend()
        super().closeEvent(event)


def load_voice_list_empty():
    from project.voices import VoiceList

    return VoiceList([])

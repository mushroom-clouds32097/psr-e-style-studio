"""PySide6 Style Converter view (SFF2 / 4-main SFF1 -> PSR-E 2-main SFF1)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from audio import (
    MidiInChordListener,
    MidiOutputBackend,
    RtMidiBackend,
    StylePlayer,
    list_midi_input_ports,
    list_midi_output_ports,
)
from audio.chord_sim import QUICK_CHORDS, TargetChord, make_chord_transform
from converter import (
    ConversionOptions,
    PSRE_TARGET_SECTIONS,
    SourceStyleInfo,
    analyze_style,
    convert_to_psre,
    default_section_mapping,
)
from project import DRUM_CHANNELS, StyleProject, VoiceSelection, default_voice_list_path, load_voice_list, sff1_to_project
from project.voices import VoiceEntry, VoiceList
from sff1 import Sff1Style, serialize_style, validate_style
from sff1.constants import SIZE_WARNING_BYTES

from .icons import set_btn_icon


class ConverterView(QWidget):
    """Interactive converter from high-end Yamaha styles (SFF2 / 4-main) to PSR-E SFF1."""

    open_in_composer = Signal(object)  # emits StyleProject
    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None, *, enable_audio_hardware: bool = True) -> None:
        super().__init__(parent)
        self._enable_audio_hardware = enable_audio_hardware
        self._source_style: Sff1Style | None = None
        self._source_info: SourceStyleInfo | None = None
        self._section_combos: dict[str, QComboBox] = {}
        self._voice_combos: dict[int, QComboBox] = {}
        self._mute_checks: dict[int, QCheckBox] = {}
        self._preview_section_btns: dict[str, QPushButton] = {}
        self._chord_btns: list[tuple[TargetChord | None, QPushButton]] = []
        self._active_preview_section: str = "Main A"
        self._current_chord: TargetChord | None = None
        self._backend: MidiOutputBackend | None = None
        self._midi_in_listener: MidiInChordListener | None = None
        self._player: StylePlayer | None = None
        self._last_output_style: Sff1Style | None = None
        self._updating = False

        vpath = default_voice_list_path()
        self._voice_list = load_voice_list(vpath) if vpath.exists() else VoiceList([])

        self._build_ui()
        self._refresh_midi_ports()
        self._refresh_midi_in_ports()

        self._midi_poll_timer = QTimer(self)
        self._midi_poll_timer.setInterval(20)
        self._midi_poll_timer.timeout.connect(self._poll_midi_in)
        self._midi_poll_timer.start()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(8)

        # Top action bar
        top = QFrame()
        top.setObjectName("panel")
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(10, 8, 10, 8)
        top_layout.setSpacing(8)

        self.open_btn = QPushButton("Open High-End Style...")
        set_btn_icon(self.open_btn, "open")
        self.open_btn.setToolTip("Open .sty, .prs, .pst, .sst, .bcs, or .fps (SFF1 or SFF2)")
        self.open_btn.clicked.connect(self.action_open_source)
        top_layout.addWidget(self.open_btn)

        self.batch_btn = QPushButton("Batch Folder...")
        set_btn_icon(self.batch_btn, "folder_batch", color="#58a6ff")
        self.batch_btn.setToolTip("Convert an entire folder of mixed SFF1/SFF2 styles unattended")
        self.batch_btn.clicked.connect(self.action_open_batch_dialog)
        top_layout.addWidget(self.batch_btn)

        self.file_lbl = QLabel("No source style loaded — open a PSR-S, PSR-SX, Tyros, or Genos style.")
        self.file_lbl.setStyleSheet("color: #c8d0de; font-weight: 600;")
        top_layout.addWidget(self.file_lbl, 1)

        self.format_badge = QLabel("—")
        self.format_badge.setStyleSheet(
            "background-color: #2a2f3a; color: #a9b3c4; padding: 3px 10px; border-radius: 10px; font-weight: 700;"
        )
        top_layout.addWidget(self.format_badge)

        self.reset_btn = QPushButton("Reset to Default")
        set_btn_icon(self.reset_btn, "reset", color="#f2cc60", size=14)
        self.reset_btn.setToolTip("Restore section mappings, voice remaps, and options to when the style was first opened")
        self.reset_btn.setEnabled(False)
        self.reset_btn.clicked.connect(self.action_reset_defaults)
        top_layout.addWidget(self.reset_btn)

        self.send_btn = QPushButton("Open in Composer")
        self.send_btn.setObjectName("randomBtn")
        set_btn_icon(self.send_btn, "composer")
        self.send_btn.setEnabled(False)
        self.send_btn.clicked.connect(self.action_open_in_composer)
        top_layout.addWidget(self.send_btn)

        self.export_btn = QPushButton("Convert && Save PSR-E .sty")
        self.export_btn.setObjectName("exportBtn")
        set_btn_icon(self.export_btn, "export")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self.action_convert_and_save)
        top_layout.addWidget(self.export_btn)

        root.addWidget(top)

        # Warnings / summary line
        self.summary_lbl = QLabel("Detected warnings and size estimates will appear here.")
        self.summary_lbl.setWordWrap(True)
        self.summary_lbl.setStyleSheet(
            "background-color: #090b10; border: 1px solid #1d222e; border-radius: 6px; padding: 7px 12px; color: #9aa6ba;"
        )
        root.addWidget(self.summary_lbl)

        # Middle split: Section Mapper (left) | Voice Remapper (right)
        splitter = QSplitter(Qt.Horizontal)

        sec_box = QGroupBox("Section Mapping (4-Main / Multi-Intro → PSR-E 2-Main)")
        sec_form = QFormLayout(sec_box)
        sec_form.setSpacing(8)
        for target_sec in PSRE_TARGET_SECTIONS:
            combo = QComboBox()
            combo.setMinimumWidth(240)
            combo.currentIndexChanged.connect(self._on_option_changed)
            sec_form.addRow(f"{target_sec} ←", combo)
            self._section_combos[target_sec] = combo
        splitter.addWidget(sec_box)

        voice_box = QGroupBox("Voice Remapper & Track Mute (muted tracks are excluded from .sty)")
        v_layout = QVBoxLayout(voice_box)
        self.voice_table = QTableWidget(0, 5)
        self.voice_table.setHorizontalHeaderLabels(["Mute", "Channel", "Source Voice", "Flags", "PSR-E Target Voice"])
        self.voice_table.verticalHeader().setVisible(False)
        header = self.voice_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.Stretch)
        self.voice_table.setStyleSheet(
            "QTableWidget { background-color: #050608; gridline-color: #181c25; border: 1px solid #1d222e; }"
            "QHeaderView::section { background-color: #0c0e14; color: #9aa6ba; padding: 5px; border: none; border-bottom: 1px solid #1d222e; }"
        )
        v_layout.addWidget(self.voice_table)
        splitter.addWidget(voice_box)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, 1)

        # Conversion options strip
        opt_frame = QFrame()
        opt_frame.setObjectName("panel")
        opt_layout = QHBoxLayout(opt_frame)
        opt_layout.setContentsMargins(10, 6, 10, 6)
        opt_layout.setSpacing(14)

        self.strip_ots_chk = QCheckBox("Strip OTSc / extra chunks")
        self.strip_ots_chk.setChecked(True)
        self.strip_ots_chk.toggled.connect(self._on_option_changed)
        opt_layout.addWidget(self.strip_ots_chk)

        self.downsample_chk = QCheckBox("Downsample PPQ → 480")
        self.downsample_chk.setChecked(True)
        self.downsample_chk.toggled.connect(self._on_option_changed)
        opt_layout.addWidget(self.downsample_chk)

        self.guitar_chk = QCheckBox("Convert Guitar NTR → SFF1")
        self.guitar_chk.setChecked(True)
        self.guitar_chk.toggled.connect(self._on_option_changed)
        opt_layout.addWidget(self.guitar_chk)

        self.sysex_chk = QCheckBox("Strip panel SysEx")
        self.sysex_chk.setChecked(True)
        self.sysex_chk.toggled.connect(self._on_option_changed)
        opt_layout.addWidget(self.sysex_chk)

        opt_layout.addWidget(QLabel("MegaVoice Vel:"))
        self.mega_vel_combo = QComboBox()
        self.mega_vel_combo.addItem("Normalize (60..112)", "normalize")
        self.mega_vel_combo.addItem("Drop fret-noise (<32)", "drop_low")
        self.mega_vel_combo.addItem("Keep raw", "keep")
        self.mega_vel_combo.currentIndexChanged.connect(self._on_option_changed)
        opt_layout.addWidget(self.mega_vel_combo)

        opt_layout.addStretch(1)
        self.size_preview_lbl = QLabel("Output: —")
        self.size_preview_lbl.setStyleSheet("font-weight: 700; color: #3fb950;")
        opt_layout.addWidget(self.size_preview_lbl)
        root.addWidget(opt_frame)

        # Live Preview bar: audition Intro A / Main A / Fill In AA / Main B / Fill In BB / Ending A as you edit!
        prev_frame = QFrame()
        prev_frame.setObjectName("panel")
        prev_outer = QVBoxLayout(prev_frame)
        prev_outer.setContentsMargins(10, 6, 10, 6)
        prev_outer.setSpacing(5)

        prev_row1 = QHBoxLayout()
        prev_row1.setSpacing(6)
        prev_title = QLabel("Live Preview:")
        prev_title.setStyleSheet("font-weight: 700; color: #3fb950;")
        prev_row1.addWidget(prev_title)

        self.play_btn = QPushButton("Play")
        self.play_btn.setObjectName("playBtn")
        set_btn_icon(self.play_btn, "play", color="#3fb950")
        self.play_btn.setCheckable(True)
        self.play_btn.setEnabled(False)
        self.play_btn.setMinimumWidth(78)
        self.play_btn.toggled.connect(self._on_play_toggled)
        prev_row1.addWidget(self.play_btn)

        panic_btn = QPushButton("Panic")
        set_btn_icon(panic_btn, "panic", color="#f85149")
        panic_btn.clicked.connect(self._on_panic)
        prev_row1.addWidget(panic_btn)

        self._preview_sec_group = QButtonGroup(self)
        self._preview_sec_group.setExclusive(True)
        for sec_name in PSRE_TARGET_SECTIONS:
            btn = QPushButton(sec_name)
            btn.setCheckable(True)
            btn.setChecked(sec_name == self._active_preview_section)
            btn.setEnabled(False)
            btn.clicked.connect(lambda _c=False, n=sec_name: self._on_preview_section_clicked(n))
            self._preview_sec_group.addButton(btn)
            self._preview_section_btns[sec_name] = btn
            prev_row1.addWidget(btn)

        prev_row1.addStretch(1)
        prev_row1.addWidget(QLabel("MIDI Out:"))
        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(200)
        self.port_combo.currentIndexChanged.connect(self._on_port_changed)
        prev_row1.addWidget(self.port_combo)

        refresh_btn = QPushButton()
        set_btn_icon(refresh_btn, "refresh", size=14)
        refresh_btn.setFixedWidth(30)
        refresh_btn.clicked.connect(self._refresh_midi_ports)
        prev_row1.addWidget(refresh_btn)
        prev_outer.addLayout(prev_row1)

        prev_row2 = QHBoxLayout()
        prev_row2.setSpacing(6)
        chord_lbl = QLabel("Test Chords:")
        chord_lbl.setStyleSheet("color: #bc8cff; font-weight: 600;")
        prev_row2.addWidget(chord_lbl)

        self._chord_group = QButtonGroup(self)
        self._chord_group.setExclusive(True)
        self.raw_chord_btn = QPushButton("Raw")
        self.raw_chord_btn.setObjectName("chordBtn")
        self.raw_chord_btn.setCheckable(True)
        self.raw_chord_btn.setChecked(True)
        self.raw_chord_btn.clicked.connect(lambda: self._on_preview_chord(None))
        self._chord_group.addButton(self.raw_chord_btn)
        self._chord_btns.append((None, self.raw_chord_btn))
        prev_row2.addWidget(self.raw_chord_btn)

        for qc in QUICK_CHORDS:
            cbtn = QPushButton(qc.label)
            cbtn.setObjectName("chordBtn")
            cbtn.setCheckable(True)
            cbtn.setMinimumWidth(44)
            cbtn.clicked.connect(lambda _c=False, c=qc: self._on_preview_chord(c))
            self._chord_group.addButton(cbtn)
            self._chord_btns.append((qc, cbtn))
            prev_row2.addWidget(cbtn)

        self.active_chord_lbl = QLabel("Active: Raw")
        self.active_chord_lbl.setStyleSheet("color: #d0d7e3; font-weight: 600; margin-left: 8px;")
        prev_row2.addWidget(self.active_chord_lbl)

        tip = QLabel("Edits update playback live!")
        tip.setStyleSheet("color: #7e889b; font-size: 8.5pt; margin-left: 8px;")
        prev_row2.addWidget(tip)
        prev_row2.addStretch(1)
        prev_outer.addLayout(prev_row2)

        # Row 3: Live Yamaha MIDI In chord input (same experience as Style Composer!)
        prev_row3 = QHBoxLayout()
        prev_row3.setSpacing(6)
        in_lbl = QLabel("Keyboard Chord Input (MIDI In):")
        in_lbl.setStyleSheet("color: #a9b3c4; font-weight: 600;")
        prev_row3.addWidget(in_lbl)

        self.midi_in_combo = QComboBox()
        self.midi_in_combo.setMinimumWidth(200)
        self.midi_in_combo.currentIndexChanged.connect(self._on_midi_in_port_changed)
        prev_row3.addWidget(self.midi_in_combo)

        in_refresh_btn = QPushButton()
        set_btn_icon(in_refresh_btn, "refresh", size=14)
        in_refresh_btn.setFixedWidth(30)
        in_refresh_btn.setToolTip("Refresh MIDI Input ports")
        in_refresh_btn.clicked.connect(self._refresh_midi_in_ports)
        prev_row3.addWidget(in_refresh_btn)

        prev_row3.addWidget(QLabel("Split ≤:"))
        self.split_combo = QComboBox()
        for label, max_note in [
            ("Full (127)", 127),
            ("C4 (60)", 60),
            ("B3 (59)", 59),
            ("F3 (53)", 53),
            ("C3 (48)", 48),
        ]:
            self.split_combo.addItem(label, max_note)
        self.split_combo.setCurrentIndex(0)
        self.split_combo.currentIndexChanged.connect(self._on_split_changed)
        prev_row3.addWidget(self.split_combo)

        self.listen_btn = QPushButton("Listen to Keyboard")
        self.listen_btn.setObjectName("chordBtn")
        set_btn_icon(self.listen_btn, "keyboard", color="#e6e9ef", size=15)
        self.listen_btn.setCheckable(True)
        self.listen_btn.toggled.connect(self._on_midi_listen_toggled)
        prev_row3.addWidget(self.listen_btn)

        self.listen_status_lbl = QLabel("Off (enable to follow chords played on your keyboard)")
        self.listen_status_lbl.setStyleSheet("color: #7e889b; font-size: 8.5pt;")
        prev_row3.addWidget(self.listen_status_lbl)
        prev_row3.addStretch(1)
        prev_outer.addLayout(prev_row3)

        root.addWidget(prev_frame)

        # Bottom preview log
        log_box = QGroupBox("Live Conversion Report")
        log_layout = QVBoxLayout(log_box)
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMaximumHeight(165)
        self.log_text.setStyleSheet("font-family: Consolas, monospace; font-size: 8.5pt;")
        log_layout.addWidget(self.log_text)
        root.addWidget(log_box)

    def load_style_path(self, path: str | Path) -> None:
        """Analyze and display a source style file from disk."""
        src, info = analyze_style(path)
        self._source_style = src
        self._source_info = info
        self._updating = True
        try:
            self.file_lbl.setText(
                f"{Path(info.source_path).name}  ·  {info.file_size_bytes / 1024:.1f} KB  ·  "
                f"{info.tempo_bpm:.1f} BPM  ·  {info.time_sig_num}/{2 ** info.time_sig_denom_pow}  ·  {info.division} PPQ"
            )
            if info.sff_format == "SFF2":
                self.format_badge.setText("SFF2 → SFF1")
                self.format_badge.setStyleSheet(
                    "background-color: #6e40c9; color: #fff; padding: 3px 10px; border-radius: 10px; font-weight: 700;"
                )
            else:
                self.format_badge.setText("SFF1")
                self.format_badge.setStyleSheet(
                    "background-color: #1f6feb; color: #fff; padding: 3px 10px; border-radius: 10px; font-weight: 700;"
                )

            if info.warnings:
                self.summary_lbl.setText("  •  ".join(info.warnings))
                self.summary_lbl.setStyleSheet(
                    "background-color: #1a1306; border: 1px solid #8a5a08; border-radius: 6px; padding: 7px 12px; color: #f2c14e;"
                )
            else:
                self.summary_lbl.setText("Clean SFF1 source — select your 2-main section mapping and export.")
                self.summary_lbl.setStyleSheet(
                    "background-color: #08170e; border: 1px solid #1d6b3c; border-radius: 6px; padding: 7px 12px; color: #6ee7b7;"
                )

            # Populate section dropdowns with bar & note counts
            sec_names = [s.name for s in info.sections]
            defaults = default_section_mapping(sec_names)
            for target_sec, combo in self._section_combos.items():
                combo.clear()
                combo.addItem("(Empty)", None)
                for s in info.sections:
                    combo.addItem(f"{s.name}  ({s.bars:g} bars, {s.note_count} notes)", s.name)
                def_val = defaults.get(target_sec)
                idx = combo.findData(def_val)
                combo.setCurrentIndex(idx if idx >= 0 else 0)

            # Populate voice remapper table with Mute checkboxes
            self._voice_combos.clear()
            self._mute_checks.clear()
            sorted_chs = sorted(info.channels.keys())
            self.voice_table.setRowCount(len(sorted_chs))
            for row, ch in enumerate(sorted_chs):
                cinfo = info.channels[ch]

                mute_chk = QCheckBox()
                mute_chk.setToolTip("Exclude this track completely from preview and exported .sty")
                mute_chk.toggled.connect(self._on_option_changed)
                mute_wrap = QWidget()
                mw_layout = QHBoxLayout(mute_wrap)
                mw_layout.setContentsMargins(0, 0, 0, 0)
                mw_layout.setAlignment(Qt.AlignCenter)
                mw_layout.addWidget(mute_chk)
                self.voice_table.setCellWidget(row, 0, mute_wrap)
                self._mute_checks[ch] = mute_chk

                self.voice_table.setItem(row, 1, QTableWidgetItem(f"Ch {ch + 1} · {cinfo.casm_name}"))
                self.voice_table.setItem(
                    row,
                    2,
                    QTableWidgetItem(f"{cinfo.bank_msb}/{cinfo.bank_lsb}/{cinfo.program}"),
                )
                flags_text = ", ".join(cinfo.flags) if cinfo.flags else "OK"
                flag_item = QTableWidgetItem(flags_text)
                if cinfo.flags:
                    flag_item.setForeground(Qt.yellow)
                self.voice_table.setItem(row, 3, flag_item)

                vcombo = QComboBox()
                entries = self._voice_list.search("", drums_only=(ch in DRUM_CHANNELS))
                if not entries:
                    entries = self._voice_list.entries
                matched_idx = -1
                for idx, entry in enumerate(entries):
                    vcombo.addItem(entry.display_label(), entry)
                    if (entry.bank_msb, entry.bank_lsb, entry.program) == (
                        cinfo.suggested_voice.bank_msb,
                        cinfo.suggested_voice.bank_lsb,
                        cinfo.suggested_voice.program,
                    ):
                        matched_idx = idx
                if matched_idx >= 0:
                    vcombo.setCurrentIndex(matched_idx)
                vcombo.currentIndexChanged.connect(self._on_option_changed)
                self.voice_table.setCellWidget(row, 4, vcombo)
                self._voice_combos[ch] = vcombo

            self.reset_btn.setEnabled(True)
            self.send_btn.setEnabled(True)
            self.export_btn.setEnabled(True)
            self.play_btn.setEnabled(True)
            for btn in self._preview_section_btns.values():
                btn.setEnabled(True)
        finally:
            self._updating = False

        self._refresh_preview()
        self.status_message.emit(f"Loaded {Path(info.source_path).name} ({info.sff_format})")

    def action_reset_defaults(self) -> None:
        """Reset section mappings, voice remaps, and options back to initial defaults."""
        if self._source_info is None:
            return
        info = self._source_info
        self._updating = True
        try:
            # 1. Reset section mappings to smart defaults
            defaults = default_section_mapping([s.name for s in info.sections])
            for target_sec, combo in self._section_combos.items():
                idx = combo.findData(defaults.get(target_sec))
                combo.setCurrentIndex(idx if idx >= 0 else 0)

            # 2. Reset all channel target voices and unmute all tracks
            for chk in self._mute_checks.values():
                chk.setChecked(False)
            for ch, vcombo in self._voice_combos.items():
                cinfo = info.channels.get(ch)
                if cinfo is None:
                    continue
                target = cinfo.suggested_voice
                matched_idx = -1
                for i in range(vcombo.count()):
                    entry: VoiceEntry | None = vcombo.itemData(i)
                    if entry and (entry.bank_msb, entry.bank_lsb, entry.program) == (
                        target.bank_msb,
                        target.bank_lsb,
                        target.program,
                    ):
                        matched_idx = i
                        break
                if matched_idx >= 0:
                    vcombo.setCurrentIndex(matched_idx)

            # 3. Reset conversion options
            self.strip_ots_chk.setChecked(True)
            self.downsample_chk.setChecked(True)
            self.guitar_chk.setChecked(True)
            self.sysex_chk.setChecked(True)
            self.mega_vel_combo.setCurrentIndex(0)
        finally:
            self._updating = False

        self._refresh_preview()
        self.status_message.emit(f"Reset '{Path(info.source_path).name}' mappings, voices, and options to default.")

    def _build_options(self) -> ConversionOptions:
        sec_map = {t: combo.currentData() for t, combo in self._section_combos.items()}
        overrides: dict[int, VoiceSelection] = {}
        for ch, vcombo in self._voice_combos.items():
            entry: VoiceEntry | None = vcombo.currentData()
            if entry is not None:
                overrides[ch] = VoiceSelection(
                    bank_msb=127 if ch in DRUM_CHANNELS else entry.bank_msb,
                    bank_lsb=0 if ch in DRUM_CHANNELS else entry.bank_lsb,
                    program=entry.program,
                    name=entry.name,
                )
        muted = {ch for ch, chk in self._mute_checks.items() if chk.isChecked()}
        return ConversionOptions(
            section_map=sec_map,
            voice_overrides=overrides,
            strip_extra_chunks=self.strip_ots_chk.isChecked(),
            target_ppq=480 if self.downsample_chk.isChecked() else None,
            convert_guitar_ntr=self.guitar_chk.isChecked(),
            mega_velocity_mode=str(self.mega_vel_combo.currentData()),
            strip_panel_sysex=self.sysex_chk.isChecked(),
            muted_channels=muted,
        )

    def _on_option_changed(self) -> None:
        if not self._updating:
            self._refresh_preview()

    def _refresh_preview(self) -> tuple[Sff1Style, bytes] | None:
        if self._source_style is None or self._source_info is None:
            return None
        opts = self._build_options()
        out_style, log = convert_to_psre(self._source_style, self._source_info, opts)
        raw = serialize_style(out_style)
        issues = validate_style(out_style, strict=True, output_size_bytes=len(raw))
        kb = len(raw) / 1024
        ok_mark = "OK" if not issues else f"{len(issues)} issue(s)"
        color = "#3fb950" if (not issues and len(raw) <= SIZE_WARNING_BYTES) else "#f2cc60"
        self.size_preview_lbl.setText(f"Output: {len(raw):,} B ({kb:.1f} KB) · {ok_mark}")
        self.size_preview_lbl.setStyleSheet(f"font-weight: 700; color: {color};")

        lines = list(log)
        lines.append("")
        if issues:
            lines.append("Strict PSR-E Validation:")
            lines.extend(f"  {i.format()}" for i in issues)
        else:
            lines.append("Strict PSR-E Validation: PASS (0 errors, 0 warnings)")
        self.log_text.setPlainText("\n".join(lines))
        self._last_output_style = out_style
        # Live-update playback immediately whenever settings change while playing!
        # NEVER resend XG System On mid-playback or hardware keyboards mute chords during reset.
        if self._player is not None and self._player.is_playing:
            proj = sff1_to_project(out_style, name=Path(self._source_info.source_path).stem)
            self._player.set_project(proj, section_name=self._active_preview_section)
            self._player.send_all_channel_setups(include_sysex=False)
        return out_style, raw

    # ------------------------------------------------------------------
    # Live Preview Playback
    # ------------------------------------------------------------------

    def _refresh_midi_ports(self) -> None:
        self.port_combo.blockSignals(True)
        self.port_combo.clear()
        preferred = 0
        if self._enable_audio_hardware:
            ports = list_midi_output_ports()
            for idx, name in enumerate(ports):
                self.port_combo.addItem(f"[{idx}] {name}", idx)
                if any(k in name.lower() for k in ("digital keyboard", "psr", "yamaha")):
                    preferred = idx
        if self.port_combo.count() == 0:
            self.port_combo.addItem("(No MIDI Out ports)", None)
        self.port_combo.setCurrentIndex(preferred)
        self.port_combo.blockSignals(False)

    def _on_port_changed(self) -> None:
        if self.play_btn.isChecked():
            self.play_btn.setChecked(False)
        self.stop_preview()

    def stop_preview(self) -> None:
        """Stop live converter preview and release MIDI Out port cleanly."""
        if self.play_btn.isChecked():
            self.play_btn.blockSignals(True)
            self.play_btn.setChecked(False)
            self.play_btn.setText("Play")
            set_btn_icon(self.play_btn, "play", color="#3fb950")
            self.play_btn.blockSignals(False)
        if self._player is not None:
            self._player.stop()
            self._player = None
        if self._backend is not None:
            self._backend.close()
            self._backend = None

    def _on_play_toggled(self, checked: bool) -> None:
        if checked:
            if self._last_output_style is None or self._source_info is None:
                res = self._refresh_preview()
                if res is None:
                    self.play_btn.setChecked(False)
                    return
            port_idx = self.port_combo.currentData()
            if port_idx is None:
                self.play_btn.blockSignals(True)
                self.play_btn.setChecked(False)
                self.play_btn.blockSignals(False)
                QMessageBox.warning(self, "Preview Error", "No MIDI output port selected.")
                return
            try:
                if self._backend is None or not self._backend.is_open:
                    backend = RtMidiBackend(port_index=int(port_idx))
                    backend.open()
                    self._backend = backend
                proj = sff1_to_project(
                    self._last_output_style,
                    name=Path(self._source_info.source_path).stem,
                )
                self._player = StylePlayer(
                    proj,
                    self._backend,
                    section_name=self._active_preview_section,
                    note_transform=make_chord_transform(self._current_chord),
                )
                self._player.start(section_name=self._active_preview_section)
                self.play_btn.setText("Stop")
                set_btn_icon(self.play_btn, "stop", color="#ffffff")
                self.status_message.emit(
                    f"Previewing [{self._active_preview_section}] -> {self._backend.name}"
                )
            except Exception as exc:
                self.stop_preview()
                QMessageBox.warning(self, "Preview Error", str(exc))
        else:
            if self._player is not None:
                self._player.stop()
            self.play_btn.setText("Play")
            set_btn_icon(self.play_btn, "play", color="#3fb950")
            self.status_message.emit("Converter preview stopped.")

    def _on_preview_section_clicked(self, sec_name: str) -> None:
        self._active_preview_section = sec_name
        if self._player is not None and self._player.is_playing:
            self._player.set_section(sec_name, quantized=False)
            self.status_message.emit(f"Previewing [{sec_name}]")
        elif self.play_btn.isEnabled():
            self.play_btn.setChecked(True)

    def _on_preview_chord(self, chord: TargetChord | None, *, from_keyboard: bool = False) -> None:
        self._current_chord = chord
        self._chord_group.setExclusive(False)
        for qc, btn in self._chord_btns:
            btn.setChecked(qc == chord)
        self._chord_group.setExclusive(True)
        if self._player is not None:
            self._player.set_note_transform(make_chord_transform(chord))
        if chord is None:
            self.active_chord_lbl.setText("Active: Raw")
            self.status_message.emit("Converter preview chord: Raw")
        else:
            tag = " [KB]" if from_keyboard else ""
            self.active_chord_lbl.setText(f"Active: {chord.label}{tag}")
            self.status_message.emit(f"Converter preview chord: {chord.label}{tag}")

    # ------------------------------------------------------------------
    # Live Yamaha MIDI In Chord Detection
    # ------------------------------------------------------------------

    def _refresh_midi_in_ports(self) -> None:
        self.midi_in_combo.blockSignals(True)
        self.midi_in_combo.clear()
        preferred = 0
        if self._enable_audio_hardware:
            ports = list_midi_input_ports()
            for idx, name in enumerate(ports):
                self.midi_in_combo.addItem(f"[{idx}] {name}", idx)
                if any(k in name.lower() for k in ("digital keyboard", "psr", "yamaha")):
                    preferred = idx
        if self.midi_in_combo.count() == 0:
            self.midi_in_combo.addItem("(No MIDI In ports)", None)
        self.midi_in_combo.setCurrentIndex(preferred)
        self.midi_in_combo.blockSignals(False)

    def stop_midi_in(self) -> None:
        """Close the converter's MIDI In listener cleanly (used on tab switch/close)."""
        if self.listen_btn.isChecked():
            self.listen_btn.blockSignals(True)
            self.listen_btn.setChecked(False)
            self.listen_btn.blockSignals(False)
        if self._midi_in_listener is not None:
            self._midi_in_listener.close()
            self._midi_in_listener = None
        self.listen_status_lbl.setText("Off (enable to follow chords played on your keyboard)")
        self.listen_status_lbl.setStyleSheet("color: #7e889b; font-size: 8.5pt;")

    def auto_enable_midi_in_if_present(self) -> None:
        """Auto-enable keyboard listening when the Converter tab becomes active."""
        if not self._enable_audio_hardware or self.listen_btn.isChecked():
            return
        if self.midi_in_combo.currentData() is None:
            return
        port_text = self.midi_in_combo.currentText().lower()
        if any(k in port_text for k in ("digital keyboard", "psr", "yamaha")):
            self.listen_btn.setChecked(True)

    def _on_midi_in_port_changed(self) -> None:
        self.stop_midi_in()

    def _on_split_changed(self) -> None:
        if self._midi_in_listener is not None:
            self._midi_in_listener.set_split_max_note(int(self.split_combo.currentData()))

    def _on_midi_listen_toggled(self, checked: bool) -> None:
        if checked:
            port_idx = self.midi_in_combo.currentData()
            if port_idx is None:
                self.listen_btn.blockSignals(True)
                self.listen_btn.setChecked(False)
                self.listen_btn.blockSignals(False)
                QMessageBox.warning(self, "MIDI In Error", "No MIDI input port detected.")
                return
            try:
                listener = MidiInChordListener(
                    on_chord=lambda chord: self._on_preview_chord(chord, from_keyboard=True),
                    on_activity=self._on_midi_in_activity,
                    port_index=int(port_idx),
                    split_max_note=int(self.split_combo.currentData()),
                )
                listener.open()
                self._midi_in_listener = listener
                self.listen_status_lbl.setText(
                    f"Listening on {listener.port_name} — press a chord on your keyboard"
                )
                self.listen_status_lbl.setStyleSheet("color: #3fb950; font-size: 8.5pt; font-weight: 600;")
            except Exception as exc:
                self.stop_midi_in()
                QMessageBox.warning(self, "MIDI In Error", str(exc))
        else:
            self.stop_midi_in()

    def _on_midi_in_activity(self, text: str) -> None:
        self.listen_status_lbl.setText(text)
        self.listen_status_lbl.setStyleSheet("color: #58a6ff; font-size: 8.5pt;")

    def _poll_midi_in(self) -> None:
        if self._midi_in_listener is not None and self._midi_in_listener.is_open:
            self._midi_in_listener.poll()

    def stop_all_audio(self) -> None:
        """Stop both MIDI Out preview and MIDI In listener."""
        self.stop_preview()
        self.stop_midi_in()

    def _on_panic(self) -> None:
        if self._player is not None:
            self._player.panic()
        elif self._backend is not None and self._backend.is_open:
            self._backend.all_notes_off()
        self.status_message.emit("All Notes Off sent.")

    def action_open_source(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Yamaha Arranger Style",
            "",
            "Yamaha Styles (*.sty *.prs *.pst *.sst *.bcs *.fps);;All Files (*.*)",
        )
        if not path:
            return
        try:
            self.load_style_path(path)
        except Exception as exc:
            QMessageBox.critical(self, "Open Error", str(exc))

    def action_open_batch_dialog(self) -> None:
        from .batch_dialog import BatchConvertDialog

        dlg = BatchConvertDialog(self)
        dlg.exec()

    def action_open_in_composer(self) -> None:
        res = self._refresh_preview()
        if res is None or self._source_info is None:
            return
        out_style, _raw = res
        proj: StyleProject = sff1_to_project(out_style, name=Path(self._source_info.source_path).stem)
        self.open_in_composer.emit(proj)

    def action_convert_and_save(self) -> None:
        res = self._refresh_preview()
        if res is None or self._source_info is None:
            return
        out_style, raw = res
        issues = validate_style(out_style, strict=True, output_size_bytes=len(raw))
        errors = [i for i in issues if i.severity == "error"]
        if errors:
            QMessageBox.warning(
                self,
                "Conversion Validation Errors",
                "\n".join(i.format() for i in errors),
            )
            return
        stem = Path(self._source_info.source_path).stem
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Converted PSR-E Style (.sty)",
            f"{stem}_psre.sty",
            "Yamaha Style (*.sty)",
        )
        if not out_path:
            return
        try:
            Path(out_path).write_bytes(raw)
            self.status_message.emit(f"Saved converted PSR-E style: {out_path} ({len(raw):,} bytes)")
        except Exception as exc:
            QMessageBox.critical(self, "Save Error", str(exc))

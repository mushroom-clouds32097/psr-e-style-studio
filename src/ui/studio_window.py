"""Unified PSR-E Style Studio window with OLED categorized top menu bar."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from project import StyleProject

from .converter_view import ConverterView
from .icons import make_icon, set_btn_icon
from .main_window import MainWindow
from .preview_view import PreviewModeView


class StudioWindow(QMainWindow):
    """Top-level suite window switching between Composer, Converter, and Preview Mode."""

    def __init__(
        self,
        *,
        initial_project: StyleProject | None = None,
        initial_style_path: str | Path | None = None,
        enable_audio_hardware: bool = True,
    ) -> None:
        super().__init__()
        self.setWindowTitle("PSR-E Style Studio")
        self.resize(1440, 880)

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Clean OLED mode switcher bar
        nav = QFrame()
        nav.setObjectName("navBar")
        nav_layout = QHBoxLayout(nav)
        nav_layout.setContentsMargins(14, 7, 14, 7)
        nav_layout.setSpacing(6)

        brand = QLabel("PSR-E Style Studio")
        brand.setStyleSheet("font-size: 11pt; font-weight: 700; color: #ffffff; margin-right: 14px;")
        nav_layout.addWidget(brand)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)

        self.composer_tab_btn = QPushButton("Composer")
        self.composer_tab_btn.setObjectName("navBtn")
        set_btn_icon(self.composer_tab_btn, "composer", color="#4ea1ff")
        self.composer_tab_btn.setCheckable(True)
        self.composer_tab_btn.setChecked(True)
        self.composer_tab_btn.clicked.connect(self._switch_to_composer)
        self._nav_group.addButton(self.composer_tab_btn)
        nav_layout.addWidget(self.composer_tab_btn)

        self.converter_tab_btn = QPushButton("Converter (SFF2 → PSR-E)")
        self.converter_tab_btn.setObjectName("navBtn")
        set_btn_icon(self.converter_tab_btn, "converter", color="#b88cff")
        self.converter_tab_btn.setCheckable(True)
        self.converter_tab_btn.clicked.connect(self._switch_to_converter)
        self._nav_group.addButton(self.converter_tab_btn)
        nav_layout.addWidget(self.converter_tab_btn)

        self.preview_tab_btn = QPushButton("Preview Mode")
        self.preview_tab_btn.setObjectName("navBtn")
        set_btn_icon(self.preview_tab_btn, "preview", color="#3dd68c")
        self.preview_tab_btn.setCheckable(True)
        self.preview_tab_btn.clicked.connect(self._switch_to_preview)
        self._nav_group.addButton(self.preview_tab_btn)
        nav_layout.addWidget(self.preview_tab_btn)

        nav_layout.addStretch(1)
        hint = QLabel("Yamaha PSR-E SFF1 Suite")
        hint.setStyleSheet("color: #5f697d; font-size: 8.5pt; letter-spacing: 0.4px;")
        nav_layout.addWidget(hint)
        root.addWidget(nav)

        # Stacked apps
        self.stack = QStackedWidget()
        self.composer = MainWindow(
            initial_project=initial_project,
            enable_audio_hardware=enable_audio_hardware,
        )
        self.converter = ConverterView(enable_audio_hardware=enable_audio_hardware)
        self.converter.open_in_composer.connect(self._on_open_converted_in_composer)
        self.converter.status_message.connect(self.statusBar().showMessage)

        self.preview = PreviewModeView(enable_audio_hardware=enable_audio_hardware)
        self.preview.open_in_studio.connect(self._on_open_converted_in_composer)
        self.preview.open_in_converter.connect(self._on_open_preview_in_converter)
        self.preview.status_message.connect(self.statusBar().showMessage)

        self.stack.addWidget(self.composer)
        self.stack.addWidget(self.converter)
        self.stack.addWidget(self.preview)
        root.addWidget(self.stack, 1)

        self.setCentralWidget(central)
        self._build_menu_bar()
        self.statusBar().showMessage("Ready")

        if initial_style_path is not None and Path(initial_style_path).is_file():
            self._switch_to_preview()
            self.preview_tab_btn.setChecked(True)
            self.preview.load_style_file(initial_style_path, auto_play=enable_audio_hardware)

    def _build_menu_bar(self) -> None:
        mb = self.menuBar()

        # File menu
        file_menu = mb.addMenu("&File")
        self._add_action(file_menu, "New 2-Main Style", "new", self._menu_new, "Ctrl+N")
        self._add_action(file_menu, "Open Project (.json)...", "open", self._menu_open_json, "Ctrl+O")
        self._add_action(file_menu, "Save Project (.json)...", "save", self._menu_save_json, "Ctrl+S")
        file_menu.addSeparator()
        self._add_action(file_menu, "Import .sty into Composer...", "import", self._menu_import_sty)
        self._add_action(file_menu, "Open Style in Converter...", "converter", self._menu_open_converter)
        self._add_action(file_menu, "Open Style in Preview Mode...", "preview", self._menu_open_preview)
        file_menu.addSeparator()
        self._add_action(file_menu, "Export PSR-E .sty...", "export", self._menu_export_sty, "Ctrl+E")
        file_menu.addSeparator()
        self._add_action(file_menu, "Load Voice List (JSON/CSV)...", "voices", self.composer.action_load_voices)
        file_menu.addSeparator()
        self._add_action(file_menu, "Exit", "clear", self.close, "Alt+F4")

        # Tools menu
        tools_menu = mb.addMenu("&Tools")
        self._add_action(tools_menu, "Random Pattern Generate", "random", self._menu_random_generate, "Ctrl+R")
        self._add_action(tools_menu, "Batch Convert Folder...", "folder_batch", self.converter.action_open_batch_dialog)
        tools_menu.addSeparator()
        self._add_action(tools_menu, "Reset Converter to Default", "reset", self.converter.action_reset_defaults)
        tools_menu.addSeparator()
        self._add_action(tools_menu, "Add Section...", "add", self.composer._on_add_section)
        self._add_action(tools_menu, "Duplicate Section...", "duplicate", self.composer._on_duplicate_section)
        self._add_action(tools_menu, "Clear Active Track", "remove", self.composer._on_clear_track)

        # Playback menu
        play_menu = mb.addMenu("&Playback")
        self._add_action(play_menu, "Stop All Playback", "stop", self._menu_stop_all, "Esc")
        self._add_action(play_menu, "Panic (All Notes Off)", "panic", self._menu_panic, "Ctrl+P")
        play_menu.addSeparator()
        self._add_action(play_menu, "Refresh MIDI Ports", "refresh", self._menu_refresh_midi)

        # View menu
        view_menu = mb.addMenu("&View")
        self._add_action(view_menu, "Style Composer", "composer", lambda: self._select_mode(0), "Ctrl+1")
        self._add_action(view_menu, "Style Converter", "converter", lambda: self._select_mode(1), "Ctrl+2")
        self._add_action(view_menu, "Preview Mode", "preview", lambda: self._select_mode(2), "Ctrl+3")

        # Help menu
        help_menu = mb.addMenu("&Help")
        self._add_action(help_menu, "About PSR-E Style Studio", "check", self._show_about)

    def _add_action(self, menu, label: str, icon_name: str, slot, shortcut: str | None = None) -> QAction:
        act = QAction(make_icon(icon_name), label, self)
        if shortcut:
            act.setShortcut(shortcut)
        act.triggered.connect(slot)
        menu.addAction(act)
        return act

    def _select_mode(self, index: int) -> None:
        if index == 0:
            self.composer_tab_btn.setChecked(True)
            self._switch_to_composer()
        elif index == 1:
            self.converter_tab_btn.setChecked(True)
            self._switch_to_converter()
        else:
            self.preview_tab_btn.setChecked(True)
            self._switch_to_preview()

    def _menu_new(self) -> None:
        self._select_mode(0)
        self.composer.action_new_project()

    def _menu_open_json(self) -> None:
        self._select_mode(0)
        self.composer.action_open_json()

    def _menu_save_json(self) -> None:
        self._select_mode(0)
        self.composer.action_save_json()

    def _menu_import_sty(self) -> None:
        self._select_mode(0)
        self.composer.action_import_sty()

    def _menu_export_sty(self) -> None:
        if self.stack.currentIndex() == 1:
            self.converter.action_convert_and_save()
        else:
            self._select_mode(0)
            self.composer.action_export_sty()

    def _menu_open_converter(self) -> None:
        self._select_mode(1)
        self.converter.action_open_source()

    def _menu_open_preview(self) -> None:
        self._select_mode(2)
        self.preview.action_open_file()

    def _menu_random_generate(self) -> None:
        self._select_mode(0)
        self.composer.action_random_generate()

    def _menu_stop_all(self) -> None:
        self.composer._stop_if_playing()
        self.converter.stop_preview()
        self.preview.stop_preview()
        self.statusBar().showMessage("Stopped all playback")

    def _menu_panic(self) -> None:
        self.composer._on_panic()
        self.converter._on_panic()
        self.preview._on_panic()
        self.statusBar().showMessage("All Notes Off sent")

    def _menu_refresh_midi(self) -> None:
        self.composer._refresh_midi_ports()
        self.composer._refresh_midi_in_ports()
        self.converter._refresh_midi_ports()
        self.converter._refresh_midi_in_ports()
        self.preview._refresh_midi_ports()
        self.preview._refresh_midi_in_ports()
        self.statusBar().showMessage("Refreshed MIDI In/Out ports")

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            "About PSR-E Style Studio",
            "<h3>PSR-E Style Studio</h3>"
            "<p>Compose, convert (SFF2 / 4-main → PSR-E 2-main SFF1), and preview "
            "Yamaha PSR-E accompaniment styles with live USB-TO-HOST chord auditioning.</p>"
            "<p><b>Shortcuts:</b> Ctrl+1 Composer · Ctrl+2 Converter · Ctrl+3 Preview · "
            "Ctrl+R Random Style · Ctrl+E Export .sty · Esc Stop All</p>",
        )

    def _stop_other_audio(self, keep: str) -> None:
        if keep != "composer":
            self.composer._stop_if_playing()
            self.composer._close_midi_in()
            if self.composer.chord_bar.listen_btn.isChecked():
                self.composer.chord_bar.listen_btn.blockSignals(True)
                self.composer.chord_bar.listen_btn.setChecked(False)
                self.composer.chord_bar.listen_btn.blockSignals(False)
        if keep != "converter":
            self.converter.stop_all_audio()
        if keep != "preview":
            self.preview.stop_all_audio()

    def _switch_to_composer(self) -> None:
        self._stop_other_audio("composer")
        self.stack.setCurrentIndex(0)
        if self.composer._enable_audio_hardware and self.composer.chord_bar.midi_in_combo.currentData() is not None:
            if any(k in self.composer.chord_bar.midi_in_combo.currentText().lower() for k in ("digital keyboard", "psr", "yamaha")):
                self.composer.chord_bar.listen_btn.setChecked(True)

    def _switch_to_converter(self) -> None:
        self._stop_other_audio("converter")
        self.stack.setCurrentIndex(1)
        self.converter.auto_enable_midi_in_if_present()

    def _switch_to_preview(self) -> None:
        self._stop_other_audio("preview")
        self.stack.setCurrentIndex(2)
        self.preview.auto_enable_midi_in_if_present()

    def _on_open_converted_in_composer(self, project: StyleProject) -> None:
        self._stop_other_audio("composer")
        self.composer._project = project
        self.composer._project_path = None
        self.composer._active_section_name = (
            "Main A" if any(s.name == "Main A" for s in project.sections) else project.sections[0].name
        )
        self.composer._refresh_section_bar()
        self.composer._sync_all_views()
        self.composer_tab_btn.setChecked(True)
        self.stack.setCurrentIndex(0)
        self.statusBar().showMessage(f"Opened '{project.name}' in Style Composer.")

    def _on_open_preview_in_converter(self, path: str) -> None:
        self._stop_other_audio("converter")
        self.converter_tab_btn.setChecked(True)
        self.stack.setCurrentIndex(1)
        self.converter.load_style_path(path)
        self.converter.auto_enable_midi_in_if_present()

    def closeEvent(self, event) -> None:
        self.converter.stop_all_audio()
        self.preview.stop_all_audio()
        self.composer.close()
        super().closeEvent(event)

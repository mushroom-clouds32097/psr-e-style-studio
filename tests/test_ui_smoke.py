"""Headless smoke tests for the PySide6 Composer GUI (Phases 3 & 4)."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from project import create_demo_rock_style, project_to_sff1
from sff1 import serialize_style, validate_style
from ui.main_window import MainWindow


def test_main_window_switches_editors_casm_and_chord_audition() -> None:
    app = QApplication.instance() or QApplication([])
    win = MainWindow(initial_project=create_demo_rock_style(), enable_audio_hardware=False)
    try:
        # Initially Ch 10 (drum) -> Drum Sequencer (stack index 0)
        assert win.editor_stack.currentIndex() == 0
        assert "Drum Sequencer" in win.editor_title_lbl.text()

        # Switch to Ch 11 (Bass) -> Piano Roll (stack index 1)
        win._on_channel_selected(10)
        assert win.editor_stack.currentIndex() == 1
        assert "Piano Roll" in win.editor_title_lbl.text()

        # Switch section to Main B
        win._on_section_selected("Main B")
        assert win._active_section_name == "Main B"
        assert "Main B" in win.editor_title_lbl.text()

        # Trigger Phase 4 quick chord button "Dm"
        dm_btn = next(btn for chord, btn in win.chord_bar._quick_buttons if chord.label == "Dm")
        dm_btn.click()
        assert win.chord_bar.current_chord is not None
        assert win.chord_bar.current_chord.label == "Dm"
        assert "Dm" in win.chord_bar.active_lbl.text()

        # Simulate live MIDI In keyboard chord detection signal ("G7")
        from audio.chord_sim import TargetChord

        win.keyboard_chord_detected.emit(TargetChord(7, 0x13))
        app.processEvents()
        assert win.chord_bar.current_chord.label == "G7"
        assert "[KB]" in win.chord_bar.active_lbl.text()

        # Trigger Random Pattern Generate button
        win.random_btn.click()
        assert win._active_section_name == "Main A"
        assert "Generated '" in win.status_lbl.text()

        # Verify current project exports cleanly under strict PSR-E validation
        sff1 = project_to_sff1(win._project)
        raw = serialize_style(sff1)
        assert validate_style(sff1, strict=True, output_size_bytes=len(raw)) == []
        assert "KB" in win.size_lbl.text()
    finally:
        win.close()
        app.processEvents()

"""Tests for Preview Mode automated arranger tour planner and UI handoff."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from audio.sequence_plan import build_preview_tour
from project import StyleProject, create_demo_rock_style, sff1_to_project
from sff1 import parse_style_file

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def test_build_preview_tour_for_2main_style() -> None:
    proj = create_demo_rock_style()
    tour = build_preview_tour(proj, main_bars=2)
    assert [(s.section_name, s.play_bars) for s in tour] == [
        ("Intro A", 2),
        ("Main A", 2),
        ("Fill In AA", 1),
        ("Main B", 2),
        ("Fill In BB", 1),
        ("Ending A", 2),
    ]


def test_build_preview_tour_for_4main_style() -> None:
    pst = SAMPLES / "sff1_4main_ref.pst"
    if not pst.exists():
        return
    proj = sff1_to_project(parse_style_file(pst))
    tour = build_preview_tour(proj, main_bars=2)
    names = [s.section_name for s in tour]
    assert names[0] == "Intro A"
    assert names[-1] == "Ending A"
    assert names == [
        "Intro A",
        "Main A",
        "Fill In AA",
        "Main B",
        "Fill In BB",
        "Main C",
        "Fill In CC",
        "Main D",
        "Fill In DD",
        "Ending A",
    ]
    # Every Main is capped to 2 bars for tour preview
    for step in tour:
        if step.role == "main":
            assert step.play_bars == 2


def test_studio_window_launches_straight_into_preview_mode_from_file_arg() -> None:
    sty = SAMPLES / "starter_pop_rock.sty"
    if not sty.exists():
        return
    from PySide6.QtWidgets import QApplication
    from ui.studio_window import StudioWindow

    app = QApplication.instance() or QApplication([])
    win = StudioWindow(initial_style_path=sty, enable_audio_hardware=False)
    try:
        assert win.stack.currentIndex() == 2  # Preview Mode tab
        assert win.preview_tab_btn.isChecked() is True
        assert win.preview.title_lbl.text() == "starter_pop_rock.sty"
        assert len(win.preview._tour) == 6

        # Click "Open in Studio" -> lands cleanly in Style Composer
        win.preview._on_open_in_studio()
        assert win.stack.currentIndex() == 0
        assert win.composer._project.name == "starter_pop_rock"
    finally:
        win.close()
        app.processEvents()


def test_preview_mode_imports_sff2_ctb2_chords_and_remaps_megavoices() -> None:
    prs = SAMPLES / "sff2_ref.prs"
    if not prs.exists():
        return
    from PySide6.QtWidgets import QApplication
    from ui.preview_view import PreviewModeView

    app = QApplication.instance() or QApplication([])
    view = PreviewModeView(enable_audio_hardware=False)
    try:
        view.load_style_file(prs, auto_play=False)
        assert view._project is not None
        # Main A must contain accompaniment chord/bass notes (Ch 11-15), not just drums!
        main_a = view._project.get_section("Main A")
        non_drum_notes = sum(len(main_a.tracks[ch].notes) for ch in range(10, 16))
        assert non_drum_notes > 0
        # MegaVoices (bank MSB=8) must be remapped to PSR-E-safe GM bank 0
        for ch in range(10, 16):
            assert view._project.channels[ch].voice.bank_msb != 8
    finally:
        view.stop_all_audio()
        app.processEvents()

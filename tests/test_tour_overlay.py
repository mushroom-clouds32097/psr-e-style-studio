"""Headless smoke test for the interactive spotlight guided tour overlay."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import ui.tour as tour
from ui.studio_window import StudioWindow


def test_guided_tour_walks_all_steps_and_switches_tabs(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(tour, "SETTINGS_PATH", tmp_path / "settings.json")
    app = QApplication.instance() or QApplication([])
    win = StudioWindow(enable_audio_hardware=False)
    win.show()
    app.processEvents()
    try:
        overlay = win._tour_overlay
        assert overlay.step_count >= 15
        overlay.start()
        assert overlay.isVisible()
        assert overlay.current_index == 0
        assert win.stack.currentIndex() == 0  # Composer

        seen_tabs = set()
        for _ in range(overlay.step_count - 1):
            seen_tabs.add(win.stack.currentIndex())
            overlay.next_step()
        seen_tabs.add(win.stack.currentIndex())
        assert seen_tabs == {0, 1, 2}  # Walked Composer, Converter, and Preview Mode

        # Back button works
        last_idx = overlay.current_index
        overlay.prev_step()
        assert overlay.current_index == last_idx - 1

        # Next from last step finishes cleanly and hides overlay
        overlay.next_step()
        overlay.next_step()
        assert not overlay.isVisible()
        assert tour.has_completed_tour() is True
    finally:
        win.close()
        app.processEvents()


def test_first_run_auto_tour_respects_settings_and_style_arg(monkeypatch, tmp_path: Path) -> None:
    settings_file = tmp_path / "settings.json"
    monkeypatch.setattr(tour, "SETTINGS_PATH", settings_file)
    app = QApplication.instance() or QApplication([])

    # Fresh install: settings file missing -> auto tour queued and opens on show
    win_fresh = StudioWindow(enable_audio_hardware=True)
    try:
        assert win_fresh._auto_tour_pending is True
        win_fresh.show()
        QTest.qWait(350)
        assert win_fresh._auto_tour_pending is False
        assert win_fresh._tour_overlay.isVisible() is True
    finally:
        win_fresh.close()
        app.processEvents()

    # Completed tour: settings file says true -> auto tour NOT queued
    tour.mark_tour_completed()
    win_done = StudioWindow(enable_audio_hardware=True)
    try:
        assert win_done._auto_tour_pending is False
        win_done.show()
        QTest.qWait(350)
        assert win_done._tour_overlay.isVisible() is False
    finally:
        win_done.close()
        app.processEvents()

    # Fresh install opened directly with a .sty file -> Preview Mode skips auto tour
    settings_file.unlink()
    dummy_sty = tmp_path / "demo.sty"
    dummy_sty.write_bytes(b"")
    import ui.preview_view as preview_view
    monkeypatch.setattr(preview_view.PreviewModeView, "load_style_file", lambda self, path, auto_play=True: None)
    win_file = StudioWindow(initial_style_path=dummy_sty, enable_audio_hardware=False)
    try:
        assert win_file._auto_tour_pending is False
    finally:
        win_file.close()
        app.processEvents()

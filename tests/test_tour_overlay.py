"""Headless smoke test for the interactive spotlight guided tour overlay."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from ui.studio_window import StudioWindow


def test_guided_tour_walks_all_steps_and_switches_tabs() -> None:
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
    finally:
        win.close()
        app.processEvents()

"""Application launcher for PSR-E Style Studio (Composer, Converter & Preview Mode)."""

from __future__ import annotations

from pathlib import Path
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .studio_window import StudioWindow
from .theme import DARK_STYLESHEET

_STYLE_EXTS = {".sty", ".prs", ".pst", ".sst", ".bcs", ".fps"}


def _app_icon_path() -> Path | None:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parent.parent.parent
    for rel in ("assets/app_icon.ico", "assets/app_icon.png"):
        candidate = base / rel
        if candidate.exists():
            return candidate
    return None


def launch_app(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv
    app = QApplication(args)
    app.setApplicationName("PSR-E Style Studio")
    app.setStyleSheet(DARK_STYLESHEET)

    initial_style_path: str | None = None
    for arg in args[1:]:
        p = Path(arg)
        if p.is_file() and p.suffix.lower() in _STYLE_EXTS:
            initial_style_path = str(p)
            break

    icon_path = _app_icon_path()
    if icon_path is not None:
        app.setWindowIcon(QIcon(str(icon_path)))
    window = StudioWindow(initial_style_path=initial_style_path)
    if icon_path is not None:
        window.setWindowIcon(QIcon(str(icon_path)))
    window.show()
    return app.exec()

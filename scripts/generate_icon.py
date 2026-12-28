"""Generate a crisp, minimal multi-size Windows icon (.ico) and preview PNG for the app."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)


def render_icon(size: int = 512) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, True)

    s = float(size)
    margin = s * 0.04
    box = QRectF(margin, margin, s - 2 * margin, s - 2 * margin)
    radius = s * 0.22

    # Rounded dark studio squircle with subtle diagonal gradient
    bg_grad = QLinearGradient(0, 0, s, s)
    bg_grad.setColorAt(0.0, QColor("#252a36"))
    bg_grad.setColorAt(1.0, QColor("#12151c"))
    p.setBrush(bg_grad)
    p.setPen(QPen(QColor("#3d4658"), s * 0.02))
    p.drawRoundedRect(box, radius, radius)

    # Top glowing sequencer bars (matching our app's amber/cyan/green/purple theme)
    bar_colors = ("#f0883e", "#3fb950", "#58a6ff", "#bc8cff")
    bar_heights = (0.20, 0.30, 0.24, 0.16)
    bar_w = s * 0.125
    gap = s * 0.045
    total_w = len(bar_colors) * bar_w + (len(bar_colors) - 1) * gap
    start_x = (s - total_w) / 2.0
    baseline_y = s * 0.50

    for i, (hex_col, frac) in enumerate(zip(bar_colors, bar_heights)):
        x = start_x + i * (bar_w + gap)
        h = s * frac
        rect = QRectF(x, baseline_y - h, bar_w, h)
        grad = QLinearGradient(x, baseline_y - h, x, baseline_y)
        col = QColor(hex_col)
        grad.setColorAt(0.0, col.lighter(120))
        grad.setColorAt(1.0, col.darker(115))
        p.setBrush(grad)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(rect, s * 0.035, s * 0.035)

    # Crisp minimal piano keyboard strip along the lower third
    kb_x = s * 0.16
    kb_w = s * 0.68
    kb_y = s * 0.57
    kb_h = s * 0.27
    kb_rect = QRectF(kb_x, kb_y, kb_w, kb_h)

    clip = QPainterPath()
    clip.addRoundedRect(kb_rect, s * 0.04, s * 0.04)
    p.setClipPath(clip)

    # 4 white keys
    white_w = kb_w / 4.0
    p.setBrush(QColor("#eef2f8"))
    p.setPen(QPen(QColor("#1c2029"), s * 0.014))
    for i in range(4):
        p.drawRect(QRectF(kb_x + i * white_w, kb_y, white_w, kb_h))

    # 3 black keys (C#, D#, F# minimal motif)
    black_w = white_w * 0.58
    black_h = kb_h * 0.60
    p.setBrush(QColor("#171a22"))
    p.setPen(Qt.NoPen)
    for idx in (0, 1, 2):
        if idx == 2:
            # Subtle spacing evoking real piano grouping
            continue
        bx = kb_x + (idx + 1) * white_w - black_w / 2.0
        p.drawRoundedRect(QRectF(bx, kb_y - s * 0.01, black_w, black_h), s * 0.02, s * 0.02)

    p.setClipping(False)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#4a556a"), s * 0.015))
    p.drawRoundedRect(kb_rect, s * 0.04, s * 0.04)

    p.end()
    return img


def main() -> None:
    _app = QGuiApplication.instance() or QGuiApplication([])
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    png_path = ASSETS_DIR / "app_icon.png"
    ico_path = ASSETS_DIR / "app_icon.ico"

    img = render_icon(512)
    img.save(str(png_path), "PNG")

    pil_img = Image.open(png_path).convert("RGBA")
    pil_img.save(
        ico_path,
        format="ICO",
        sizes=[(sz, sz) for sz in ICON_SIZES],
    )
    print(f"Wrote {png_path} and {ico_path} ({ico_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()

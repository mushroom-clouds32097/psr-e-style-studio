"""Crisp resolution-independent vector button icons painted with QPainter."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton

_ICON_CACHE: dict[tuple[str, str, int], QIcon] = {}


def set_btn_icon(btn: QAbstractButton, name: str, *, color: str = "#e6e9ef", size: int = 16) -> None:
    """Attach a crisp icon right before ``btn``'s text label."""
    btn.setIcon(make_icon(name, color=color, size=size))
    btn.setIconSize(QSize(size, size))


def make_icon(name: str, *, color: str = "#e6e9ef", size: int = 16) -> QIcon:
    """Return a cached QIcon drawn on a 24x24 virtual canvas."""
    key = (name, color, size)
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached

    # Render at 2x for razor-sharp HiDPI edges
    px = size * 2
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.scale(px / 24.0, px / 24.0)

    col = QColor(color)
    pen = QPen(col, 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    if name == "play":
        path = QPainterPath()
        path.moveTo(6.5, 4.5)
        path.lineTo(19.5, 12.0)
        path.lineTo(6.5, 19.5)
        path.closeSubpath()
        p.setBrush(col)
        p.setPen(Qt.NoPen)
        p.drawPath(path)

    elif name == "stop":
        p.setBrush(col)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(5.5, 5.5, 13.0, 13.0), 2.0, 2.0)

    elif name == "panic":
        p.drawEllipse(QRectF(3.5, 3.5, 17.0, 17.0))
        p.drawLine(QPointF(12.0, 7.5), QPointF(12.0, 13.0))
        p.setBrush(col)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(12.0, 16.5), 1.3, 1.3)

    elif name == "new":
        p.drawRoundedRect(QRectF(5.0, 3.0, 14.0, 18.0), 2.0, 2.0)
        p.drawLine(QPointF(12.0, 8.5), QPointF(12.0, 15.5))
        p.drawLine(QPointF(8.5, 12.0), QPointF(15.5, 12.0))

    elif name == "open":
        path = QPainterPath()
        path.moveTo(3.0, 7.0)
        path.lineTo(9.0, 7.0)
        path.lineTo(11.0, 9.5)
        path.lineTo(21.0, 9.5)
        path.lineTo(21.0, 19.0)
        path.lineTo(3.0, 19.0)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "folder_batch":
        p.drawRoundedRect(QRectF(5.5, 4.5, 15.5, 11.5), 1.5, 1.5)
        path = QPainterPath()
        path.moveTo(3.0, 8.0)
        path.lineTo(3.0, 19.5)
        path.lineTo(18.0, 19.5)
        p.drawPath(path)

    elif name == "import":
        p.drawLine(QPointF(12.0, 4.0), QPointF(12.0, 15.0))
        p.drawLine(QPointF(7.5, 10.5), QPointF(12.0, 15.0))
        p.drawLine(QPointF(16.5, 10.5), QPointF(12.0, 15.0))
        p.drawLine(QPointF(4.0, 19.5), QPointF(20.0, 19.5))

    elif name == "save":
        p.drawRoundedRect(QRectF(4.0, 4.0, 16.0, 16.0), 2.0, 2.0)
        p.drawRect(QRectF(8.0, 4.0, 8.0, 5.5))
        p.drawRect(QRectF(7.5, 13.0, 9.0, 7.0))

    elif name == "export":
        p.drawLine(QPointF(12.0, 15.0), QPointF(12.0, 4.0))
        p.drawLine(QPointF(7.5, 8.5), QPointF(12.0, 4.0))
        p.drawLine(QPointF(16.5, 8.5), QPointF(12.0, 4.0))
        p.drawLine(QPointF(4.0, 19.5), QPointF(20.0, 19.5))

    elif name == "random":
        p.drawRoundedRect(QRectF(4.0, 4.0, 16.0, 16.0), 3.0, 3.0)
        p.setBrush(col)
        p.setPen(Qt.NoPen)
        for cx, cy in ((8.5, 8.5), (15.5, 8.5), (12.0, 12.0), (8.5, 15.5), (15.5, 15.5)):
            p.drawEllipse(QPointF(cx, cy), 1.4, 1.4)

    elif name == "voices":
        p.drawLine(QPointF(9.0, 16.5), QPointF(9.0, 5.5))
        p.drawLine(QPointF(9.0, 5.5), QPointF(19.0, 4.0))
        p.drawLine(QPointF(19.0, 4.0), QPointF(19.0, 15.0))
        p.setBrush(col)
        p.drawEllipse(QPointF(7.0, 17.5), 2.5, 2.0)
        p.drawEllipse(QPointF(17.0, 16.0), 2.5, 2.0)

    elif name == "refresh":
        p.drawArc(QRectF(4.5, 4.5, 15.0, 15.0), 30 * 16, 290 * 16)
        p.drawLine(QPointF(17.5, 4.0), QPointF(18.5, 9.0))
        p.drawLine(QPointF(18.5, 9.0), QPointF(13.5, 8.5))

    elif name == "reset":
        p.drawArc(QRectF(4.5, 4.5, 15.0, 15.0), -140 * 16, -280 * 16)
        p.drawLine(QPointF(5.5, 4.5), QPointF(5.0, 9.5))
        p.drawLine(QPointF(5.0, 9.5), QPointF(10.0, 9.5))

    elif name == "add":
        p.drawLine(QPointF(12.0, 5.0), QPointF(12.0, 19.0))
        p.drawLine(QPointF(5.0, 12.0), QPointF(19.0, 12.0))

    elif name == "duplicate":
        p.drawRoundedRect(QRectF(8.0, 8.0, 12.0, 12.0), 2.0, 2.0)
        path = QPainterPath()
        path.moveTo(6.0, 16.0)
        path.lineTo(4.5, 16.0)
        path.lineTo(4.5, 4.5)
        path.lineTo(16.0, 4.5)
        path.lineTo(16.0, 6.0)
        p.drawPath(path)

    elif name == "remove":
        p.drawLine(QPointF(5.0, 7.0), QPointF(19.0, 7.0))
        p.drawLine(QPointF(9.5, 4.5), QPointF(14.5, 4.5))
        p.drawRoundedRect(QRectF(7.0, 7.0, 10.0, 13.0), 1.5, 1.5)
        p.drawLine(QPointF(10.3, 10.5), QPointF(10.3, 16.5))
        p.drawLine(QPointF(13.7, 10.5), QPointF(13.7, 16.5))

    elif name == "clear":
        p.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
        p.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))

    elif name == "composer":
        p.drawRoundedRect(QRectF(3.5, 6.0, 17.0, 12.0), 2.0, 2.0)
        p.drawLine(QPointF(9.0, 6.0), QPointF(9.0, 18.0))
        p.drawLine(QPointF(15.0, 6.0), QPointF(15.0, 18.0))
        p.setBrush(col)
        p.setPen(Qt.NoPen)
        p.drawRect(QRectF(7.3, 6.0, 3.4, 7.0))
        p.drawRect(QRectF(13.3, 6.0, 3.4, 7.0))

    elif name == "converter":
        p.drawLine(QPointF(4.0, 8.5), QPointF(19.0, 8.5))
        p.drawLine(QPointF(15.0, 4.5), QPointF(19.0, 8.5))
        p.drawLine(QPointF(15.0, 12.5), QPointF(19.0, 8.5))
        p.drawLine(QPointF(20.0, 16.0), QPointF(5.0, 16.0))
        p.drawLine(QPointF(9.0, 12.0), QPointF(5.0, 16.0))
        p.drawLine(QPointF(9.0, 20.0), QPointF(5.0, 16.0))

    elif name == "preview":
        p.drawArc(QRectF(4.5, 4.5, 15.0, 14.0), 0, 180 * 16)
        p.setBrush(col)
        p.drawRoundedRect(QRectF(3.5, 11.5, 4.0, 7.5), 1.5, 1.5)
        p.drawRoundedRect(QRectF(16.5, 11.5, 4.0, 7.5), 1.5, 1.5)

    elif name == "keyboard":
        p.drawRoundedRect(QRectF(3.0, 6.5, 18.0, 11.0), 2.0, 2.0)
        p.drawLine(QPointF(7.5, 6.5), QPointF(7.5, 17.5))
        p.drawLine(QPointF(12.0, 6.5), QPointF(12.0, 17.5))
        p.drawLine(QPointF(16.5, 6.5), QPointF(16.5, 17.5))
        p.setBrush(col)
        p.setPen(Qt.NoPen)
        p.drawRect(QRectF(6.2, 6.5, 2.6, 6.0))
        p.drawRect(QRectF(10.7, 6.5, 2.6, 6.0))

    elif name == "arrow_right":
        p.drawLine(QPointF(4.5, 12.0), QPointF(19.0, 12.0))
        p.drawLine(QPointF(13.5, 6.5), QPointF(19.0, 12.0))
        p.drawLine(QPointF(13.5, 17.5), QPointF(19.0, 12.0))

    elif name == "cancel":
        p.drawEllipse(QRectF(3.5, 3.5, 17.0, 17.0))
        p.drawLine(QPointF(8.5, 8.5), QPointF(15.5, 15.5))
        p.drawLine(QPointF(15.5, 8.5), QPointF(8.5, 15.5))

    elif name == "check":
        p.drawLine(QPointF(5.0, 12.5), QPointF(9.5, 17.0))
        p.drawLine(QPointF(9.5, 17.0), QPointF(19.0, 7.0))

    p.end()
    icon = QIcon(pm)
    _ICON_CACHE[key] = icon
    return icon

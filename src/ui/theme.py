"""OLED black studio theme stylesheet and channel colors for PSR-E Style Studio."""

from __future__ import annotations

CHANNEL_COLORS: dict[int, str] = {
    8: "#f0a03e",   # Ch 9 Sub Rhythm (amber)
    9: "#ff8c42",   # Ch 10 Main Drum (orange)
    10: "#4ea1ff",  # Ch 11 Bass (sky blue)
    11: "#3dd68c",  # Ch 12 Chord 1 (emerald)
    12: "#4fd1d9",  # Ch 13 Chord 2 (teal)
    13: "#b88cff",  # Ch 14 Pad (lavender)
    14: "#ff72b6",  # Ch 15 Phrase 1 (rose)
    15: "#f2c14e",  # Ch 16 Phrase 2 (gold)
}

DARK_STYLESHEET = """
QMainWindow, QDialog, QWidget {
    background-color: #000000;
    color: #f0f3f8;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 9pt;
}
QMenuBar {
    background-color: #050608;
    color: #e6ebf2;
    border-bottom: 1px solid #1b1f29;
    padding: 3px 8px;
    spacing: 4px;
}
QMenuBar::item {
    padding: 4px 10px;
    border-radius: 4px;
    background: transparent;
}
QMenuBar::item:selected {
    background-color: #161b26;
    color: #ffffff;
}
QMenu {
    background-color: #0b0d12;
    color: #eef2f8;
    border: 1px solid #242a38;
    border-radius: 6px;
    padding: 4px;
}
QMenu::item {
    padding: 6px 24px 6px 12px;
    border-radius: 4px;
}
QMenu::item:selected {
    background-color: #1a2438;
    color: #ffffff;
}
QMenu::separator {
    height: 1px;
    background: #1e2330;
    margin: 4px 8px;
}
QToolBar {
    background-color: #07080b;
    border-bottom: 1px solid #1a1e28;
    spacing: 8px;
    padding: 6px 12px;
}
QFrame#panel, QGroupBox {
    background-color: #090b0f;
    border: 1px solid #1d222e;
    border-radius: 7px;
}
QFrame#navBar {
    background-color: #040507;
    border-bottom: 1px solid #1a1e28;
}
QGroupBox {
    margin-top: 12px;
    padding: 12px 10px 10px 10px;
    font-weight: 600;
    color: #9aa6ba;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    background-color: #000000;
    border-radius: 3px;
}
QPushButton {
    background-color: #10131a;
    color: #eef2f8;
    border: 1px solid #242a38;
    border-radius: 5px;
    padding: 5px 11px;
}
QPushButton:hover {
    background-color: #181d28;
    border-color: #364056;
}
QPushButton:pressed {
    background-color: #0d1016;
}
QPushButton:disabled {
    color: #4f5766;
    background-color: #08090c;
    border-color: #161922;
}
QPushButton:checked {
    background-color: #163b6e;
    border-color: #4ea1ff;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#navBtn {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 5px 14px;
    color: #9aa6ba;
}
QPushButton#navBtn:hover {
    background-color: #11151e;
    color: #f0f3f8;
}
QPushButton#navBtn:checked {
    background-color: #141c2c;
    border-color: #355180;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#playBtn:checked {
    background-color: #155c35;
    border-color: #3dd68c;
    color: #ffffff;
}
QPushButton#exportBtn {
    background-color: #166534;
    border-color: #3dd68c;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#exportBtn:hover {
    background-color: #1d7e42;
}
QPushButton#randomBtn {
    background-color: #4c2889;
    border-color: #b88cff;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#randomBtn:hover {
    background-color: #5f34ab;
}
QPushButton#muteBtn:checked {
    background-color: #8f1d21;
    border-color: #ff5d5d;
}
QPushButton#soloBtn:checked {
    background-color: #805506;
    border-color: #f2c14e;
}
QPushButton#chordBtn:checked {
    background-color: #5b2d9e;
    border-color: #b88cff;
}
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QTextEdit {
    background-color: #050608;
    color: #f0f3f8;
    border: 1px solid #222836;
    border-radius: 5px;
    padding: 4px 8px;
}
QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover {
    border-color: #343e54;
}
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {
    border-color: #4ea1ff;
}
QComboBox QAbstractItemView {
    background-color: #0a0c10;
    color: #f0f3f8;
    border: 1px solid #242a38;
    selection-background-color: #1a2c4a;
}
QCheckBox {
    spacing: 6px;
    color: #d6dce6;
}
QSlider::groove:horizontal {
    height: 4px;
    background: #1d222e;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #4ea1ff;
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
}
QProgressBar {
    background-color: #0b0d12;
    border: 1px solid #1f2532;
    border-radius: 5px;
    text-align: center;
    color: #eef2f8;
    height: 20px;
}
QProgressBar::chunk {
    background-color: #238636;
    border-radius: 4px;
}
QScrollBar:horizontal, QScrollBar:vertical {
    background: #040507;
    border: none;
    width: 10px;
    height: 10px;
}
QScrollBar::handle:horizontal, QScrollBar::handle:vertical {
    background: #232938;
    border-radius: 5px;
    min-width: 28px;
    min-height: 28px;
}
QScrollBar::handle:horizontal:hover, QScrollBar::handle:vertical:hover {
    background: #353f56;
}
QScrollBar::add-line, QScrollBar::sub-line {
    width: 0;
    height: 0;
}
QScrollArea {
    background: #000000;
    border: none;
}
QTabWidget::pane {
    border: 1px solid #1d222e;
    border-radius: 6px;
    background: #090b0f;
}
QTabBar::tab {
    background: #06070a;
    color: #8b95a7;
    border: 1px solid #1d222e;
    padding: 6px 14px;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
    margin-right: 2px;
}
QTabBar::tab:selected {
    background: #090b0f;
    color: #ffffff;
    border-bottom-color: #090b0f;
    font-weight: 600;
}
QTableWidget {
    background-color: #050608;
    alternate-background-color: #090b10;
    gridline-color: #181c25;
    border: 1px solid #1d222e;
    border-radius: 5px;
}
QHeaderView::section {
    background-color: #0c0e14;
    color: #9aa6ba;
    padding: 6px;
    border: none;
    border-bottom: 1px solid #1d222e;
    font-weight: 600;
}
QSplitter::handle {
    background-color: #12151d;
    width: 4px;
}
QStatusBar {
    background-color: #040507;
    color: #8b95a7;
    border-top: 1px solid #1a1e28;
    padding: 2px 8px;
}
QLabel {
    background: transparent;
}
"""

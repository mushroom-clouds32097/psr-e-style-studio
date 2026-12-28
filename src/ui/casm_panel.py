"""CASM per-section, per-channel transposition rule editor panel."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from project.model import Section
from sff1.constants import CHORD_TYPE_NAMES, NOTE_NAMES, NTR_NAMES, NTT_NAMES, RTR_NAMES, STYLE_CHANNEL_ROLES


class CasmPanel(QWidget):
    """Form widget to edit the active section & channel's CASM Ctab parameters."""

    casm_changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._section: Section | None = None
        self._channel: int = 10
        self._updating = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        self.header_lbl = QLabel("CASM Rule")
        self.header_lbl.setStyleSheet("font-weight: 600; font-size: 10pt; color: #58a6ff;")
        layout.addWidget(self.header_lbl)

        box = QGroupBox("Transposition Parameters (27-byte Ctab)")
        form = QFormLayout(box)
        form.setSpacing(8)

        self.name_edit = QLineEdit()
        self.name_edit.setMaxLength(8)
        self.name_edit.textChanged.connect(self._on_edit)
        form.addRow("Track Name (8ch):", self.name_edit)

        self.src_root_combo = QComboBox()
        for idx, note_name in enumerate(NOTE_NAMES):
            self.src_root_combo.addItem(note_name, idx)
        self.src_root_combo.currentIndexChanged.connect(self._on_edit)
        form.addRow("Source Root:", self.src_root_combo)

        self.src_chord_combo = QComboBox()
        for cid, cname in sorted(CHORD_TYPE_NAMES.items()):
            self.src_chord_combo.addItem(f"{cname} (0x{cid:02X})", cid)
        self.src_chord_combo.currentIndexChanged.connect(self._on_edit)
        form.addRow("Source Chord:", self.src_chord_combo)

        self.ntr_combo = QComboBox()
        for nid, nname in sorted(NTR_NAMES.items()):
            self.ntr_combo.addItem(f"{nid} · {nname}", nid)
        self.ntr_combo.currentIndexChanged.connect(self._on_edit)
        form.addRow("NTR Rule:", self.ntr_combo)

        self.ntt_combo = QComboBox()
        for nid, nname in sorted(NTT_NAMES.items()):
            self.ntt_combo.addItem(f"{nid} · {nname}", nid)
        self.ntt_combo.currentIndexChanged.connect(self._on_edit)
        form.addRow("NTT Table:", self.ntt_combo)

        self.rtr_combo = QComboBox()
        for rid, rname in sorted(RTR_NAMES.items()):
            self.rtr_combo.addItem(f"{rid} · {rname}", rid)
        self.rtr_combo.currentIndexChanged.connect(self._on_edit)
        form.addRow("RTR Retrigger:", self.rtr_combo)

        self.high_key_combo = QComboBox()
        for idx, note_name in enumerate(NOTE_NAMES):
            self.high_key_combo.addItem(note_name, idx)
        self.high_key_combo.currentIndexChanged.connect(self._on_edit)
        form.addRow("High Key:", self.high_key_combo)

        self.note_low_spin = QSpinBox()
        self.note_low_spin.setRange(0, 127)
        self.note_low_spin.valueChanged.connect(self._on_edit)
        form.addRow("Note Low Limit:", self.note_low_spin)

        self.note_high_spin = QSpinBox()
        self.note_high_spin.setRange(0, 127)
        self.note_high_spin.valueChanged.connect(self._on_edit)
        form.addRow("Note High Limit:", self.note_high_spin)

        layout.addWidget(box)

        help_lbl = QLabel(
            "Tip: Write melodic patterns in C Major (0x00) or C Maj7 (0x02). "
            "Set Bass to NTR=Root Trans, NTT=Bass. Set Drums to NTR=Root Fixed, NTT=Bypass."
        )
        help_lbl.setWordWrap(True)
        help_lbl.setStyleSheet("color: #8f9ab0; font-size: 8.5pt;")
        layout.addWidget(help_lbl)
        layout.addStretch(1)

    def set_context(self, section: Section | None, channel: int) -> None:
        self._section = section
        self._channel = channel
        role = STYLE_CHANNEL_ROLES.get(channel, f"Ch {channel + 1}")
        sec_name = section.name if section else "—"
        self.header_lbl.setText(f"{sec_name} · Ch {channel + 1} ({role})")
        if section is None:
            return
        rule = section.tracks[channel].casm
        self._updating = True
        try:
            self.name_edit.setText(rule.name.rstrip())
            self._select_data(self.src_root_combo, rule.source_root)
            self._select_data(self.src_chord_combo, rule.source_chord_type)
            self._select_data(self.ntr_combo, rule.ntr)
            self._select_data(self.ntt_combo, rule.ntt & 0x7F)
            self._select_data(self.rtr_combo, rule.rtr)
            self._select_data(self.high_key_combo, rule.high_key)
            self.note_low_spin.setValue(rule.note_low)
            self.note_high_spin.setValue(rule.note_high)
        finally:
            self._updating = False

    def _select_data(self, combo: QComboBox, value: int) -> None:
        idx = combo.findData(value)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def _on_edit(self) -> None:
        if self._updating or self._section is None:
            return
        rule = self._section.tracks[self._channel].casm
        rule.name = self.name_edit.text()[:8].ljust(8, " ")
        rule.source_root = int(self.src_root_combo.currentData())
        rule.source_chord_type = int(self.src_chord_combo.currentData())
        rule.ntr = int(self.ntr_combo.currentData())
        # Preserve Bass On flag bit 7 if set
        rule.ntt = (rule.ntt & 0x80) | int(self.ntt_combo.currentData())
        rule.rtr = int(self.rtr_combo.currentData())
        rule.high_key = int(self.high_key_combo.currentData())
        low = self.note_low_spin.value()
        high = self.note_high_spin.value()
        if low > high:
            high = low
            self._updating = True
            self.note_high_spin.setValue(high)
            self._updating = False
        rule.note_low = low
        rule.note_high = high
        self.casm_changed.emit()

"""Dialog for unattended batch folder conversion (mixed SFF1/SFF2 -> PSR-E)."""

from __future__ import annotations

from pathlib import Path
import threading

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from converter import (
    BatchFileResult,
    BatchOptions,
    DEFAULT_BATCH_PREFERRED_MAP,
    PSRE_TARGET_SECTIONS,
    batch_convert_folder,
)

from .icons import set_btn_icon

SOURCE_SECTION_CHOICES: dict[str, tuple[str, ...]] = {
    "Intro A": ("Intro A", "Intro B", "Intro C"),
    "Main A": ("Main A", "Main B", "Main C", "Main D"),
    "Fill In AA": ("Fill In AA", "Fill In BA", "Fill In BB", "Fill In CC", "Fill In DD", "Break"),
    "Main B": ("Main D", "Main C", "Main B", "Main A"),
    "Fill In BB": ("Fill In DD", "Fill In CC", "Fill In BB", "Fill In AA", "Fill In BA", "Break"),
    "Ending A": ("Ending A", "Ending B", "Ending C"),
}


class _BatchWorker(QThread):
    progress = Signal(int, int, object)  # (done, total, BatchFileResult)
    finished_all = Signal(list)
    failed = Signal(str)

    def __init__(self, in_dir: str, out_dir: str, options: BatchOptions) -> None:
        super().__init__()
        self._in_dir = in_dir
        self._out_dir = out_dir
        self._options = options
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        try:
            results = batch_convert_folder(
                self._in_dir,
                self._out_dir,
                self._options,
                on_progress=lambda done, total, res: self.progress.emit(done, total, res),
                is_cancelled=self._cancel.is_set,
            )
            self.finished_all.emit(results)
        except Exception as exc:
            self.failed.emit(str(exc))


class BatchConvertDialog(QDialog):
    """Unattended batch converter dialog with section-assignment template and fallback rules."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Batch Convert Folder — SFF1/SFF2 → PSR-E")
        self.resize(860, 640)
        self._worker: _BatchWorker | None = None
        self._map_combos: dict[str, QComboBox] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(10)

        # Folder selectors
        folder_box = QGroupBox("Folders")
        f_form = QFormLayout(folder_box)
        f_form.setSpacing(6)

        in_row = QHBoxLayout()
        self.in_edit = QLineEdit()
        self.in_edit.setPlaceholderText("Folder containing mixed .sty / .prs / .pst / .sst / .bcs / .fps styles...")
        in_btn = QPushButton("Browse...")
        set_btn_icon(in_btn, "open", size=14)
        in_btn.clicked.connect(self._browse_in)
        in_row.addWidget(self.in_edit, 1)
        in_row.addWidget(in_btn)
        f_form.addRow("Input Folder:", in_row)

        out_row = QHBoxLayout()
        self.out_edit = QLineEdit()
        self.out_edit.setPlaceholderText("Destination folder for converted PSR-E .sty files...")
        out_btn = QPushButton("Browse...")
        set_btn_icon(out_btn, "open", size=14)
        out_btn.clicked.connect(self._browse_out)
        out_row.addWidget(self.out_edit, 1)
        out_row.addWidget(out_btn)
        f_form.addRow("Output Folder:", out_row)

        self.recursive_chk = QCheckBox("Include subfolders (preserves folder structure in output)")
        self.recursive_chk.setChecked(True)
        f_form.addRow("", self.recursive_chk)
        root.addWidget(folder_box)

        # Section assignment template for the entire batch
        map_box = QGroupBox("Section Assignment Template (for all files)")
        map_layout = QVBoxLayout(map_box)
        hint = QLabel(
            "Choose which source section goes into each PSR-E slot. If a file doesn't have the "
            "chosen section, it automatically falls back to the previous one "
            "(e.g. Main D → C → B → A, Intro C → B → A, Ending C → B → A)."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #9aa4b6; font-size: 8.5pt;")
        map_layout.addWidget(hint)

        grid_row = QHBoxLayout()
        left_form = QFormLayout()
        right_form = QFormLayout()
        for idx, target in enumerate(PSRE_TARGET_SECTIONS):
            combo = QComboBox()
            for choice in SOURCE_SECTION_CHOICES[target]:
                combo.addItem(choice, choice)
            combo.addItem("(Leave Empty)", None)
            def_val = DEFAULT_BATCH_PREFERRED_MAP.get(target)
            found = combo.findData(def_val)
            if found >= 0:
                combo.setCurrentIndex(found)
            self._map_combos[target] = combo
            if idx < 3:
                left_form.addRow(f"{target} ←", combo)
            else:
                right_form.addRow(f"{target} ←", combo)
        grid_row.addLayout(left_form)
        grid_row.addSpacing(24)
        grid_row.addLayout(right_form)
        map_layout.addLayout(grid_row)
        root.addWidget(map_box)

        # Conversion options
        opt_row = QHBoxLayout()
        self.strip_ots_chk = QCheckBox("Strip OTSc / extra chunks")
        self.strip_ots_chk.setChecked(True)
        self.downsample_chk = QCheckBox("Downsample PPQ → 480")
        self.downsample_chk.setChecked(True)
        self.guitar_chk = QCheckBox("Convert Guitar NTR → SFF1")
        self.guitar_chk.setChecked(True)
        self.sysex_chk = QCheckBox("Strip panel SysEx")
        self.sysex_chk.setChecked(True)
        opt_row.addWidget(self.strip_ots_chk)
        opt_row.addWidget(self.downsample_chk)
        opt_row.addWidget(self.guitar_chk)
        opt_row.addWidget(self.sysex_chk)
        opt_row.addWidget(QLabel("MegaVoice Vel:"))
        self.mega_combo = QComboBox()
        self.mega_combo.addItem("Normalize (60..112)", "normalize")
        self.mega_combo.addItem("Drop fret-noise (<32)", "drop_low")
        self.mega_combo.addItem("Keep raw", "keep")
        opt_row.addWidget(self.mega_combo)
        opt_row.addStretch(1)
        root.addLayout(opt_row)

        # Progress bar + buttons
        ctrl_row = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        ctrl_row.addWidget(self.progress_bar, 1)

        self.start_btn = QPushButton("Start Batch Convert")
        self.start_btn.setObjectName("exportBtn")
        set_btn_icon(self.start_btn, "play", color="#ffffff", size=14)
        self.start_btn.clicked.connect(self._on_start)
        ctrl_row.addWidget(self.start_btn)

        self.cancel_btn = QPushButton("Cancel")
        set_btn_icon(self.cancel_btn, "cancel", color="#f85149", size=14)
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._on_cancel)
        ctrl_row.addWidget(self.cancel_btn)

        close_btn = QPushButton("Close")
        set_btn_icon(close_btn, "clear", size=14)
        close_btn.clicked.connect(self.close)
        ctrl_row.addWidget(close_btn)
        root.addLayout(ctrl_row)

        self.summary_lbl = QLabel("Pick input and output folders, then click Start Batch Convert.")
        self.summary_lbl.setStyleSheet("color: #c8d0de; font-weight: 600;")
        root.addWidget(self.summary_lbl)

        # Results table
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["File", "Format", "Size", "Fallbacks", "Status"])
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.setStyleSheet(
            "QTableWidget { background-color: #050608; gridline-color: #181c25; border: 1px solid #1d222e; }"
            "QHeaderView::section { background-color: #0c0e14; color: #9aa6ba; padding: 5px; border: none; border-bottom: 1px solid #1d222e; }"
        )
        root.addWidget(self.table, 1)

    def _browse_in(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Source Styles Folder")
        if folder:
            self.in_edit.setText(folder)
            if not self.out_edit.text().strip():
                self.out_edit.setText(str(Path(folder) / "psre_converted"))

    def _browse_out(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Output Folder for PSR-E Styles")
        if folder:
            self.out_edit.setText(folder)

    def _build_options(self) -> BatchOptions:
        pref_map = {t: c.currentData() for t, c in self._map_combos.items()}
        return BatchOptions(
            preferred_map=pref_map,
            recursive=self.recursive_chk.isChecked(),
            strip_extra_chunks=self.strip_ots_chk.isChecked(),
            target_ppq=480 if self.downsample_chk.isChecked() else None,
            convert_guitar_ntr=self.guitar_chk.isChecked(),
            mega_velocity_mode=str(self.mega_combo.currentData()),
            strip_panel_sysex=self.sysex_chk.isChecked(),
        )

    def _on_start(self) -> None:
        in_dir = self.in_edit.text().strip()
        out_dir = self.out_edit.text().strip()
        if not in_dir or not Path(in_dir).is_dir():
            QMessageBox.warning(self, "Input Folder Missing", "Please choose a valid input folder.")
            return
        if not out_dir:
            QMessageBox.warning(self, "Output Folder Missing", "Please choose an output folder.")
            return

        self.table.setRowCount(0)
        self.progress_bar.setValue(0)
        self.start_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.summary_lbl.setText("Converting...")

        worker = _BatchWorker(in_dir, out_dir, self._build_options())
        worker.progress.connect(self._on_progress)
        worker.finished_all.connect(self._on_finished)
        worker.failed.connect(self._on_failed)
        self._worker = worker
        worker.start()

    def _on_cancel(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self.cancel_btn.setEnabled(False)
            self.summary_lbl.setText("Cancelling after current file...")

    def _on_progress(self, done: int, total: int, res: BatchFileResult) -> None:
        self.progress_bar.setMaximum(max(1, total))
        self.progress_bar.setValue(done)
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(Path(res.source_path).name))
        self.table.setItem(row, 1, QTableWidgetItem(res.sff_format))
        size_txt = (
            f"{res.size_in / 1024:.1f}K → {res.size_out / 1024:.1f}K"
            if res.size_out
            else f"{res.size_in / 1024:.1f}K → —"
        )
        self.table.setItem(row, 2, QTableWidgetItem(size_txt))
        self.table.setItem(row, 3, QTableWidgetItem(", ".join(res.fallbacks) if res.fallbacks else "—"))
        st_item = QTableWidgetItem(res.status.upper() if res.status != "error" else f"ERR: {res.message[:40]}")
        if res.status == "ok":
            st_item.setForeground(QColor("#3fb950"))
        elif res.status == "warning":
            st_item.setForeground(QColor("#f2cc60"))
        else:
            st_item.setForeground(QColor("#f85149"))
        self.table.setItem(row, 4, st_item)
        self.table.scrollToBottom()
        self.summary_lbl.setText(f"Processed {done} / {total}...")

    def _on_finished(self, results: list[BatchFileResult]) -> None:
        self.start_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self._worker = None
        ok_cnt = sum(1 for r in results if r.status == "ok")
        warn_cnt = sum(1 for r in results if r.status == "warning")
        err_cnt = sum(1 for r in results if r.status == "error")
        self.summary_lbl.setText(
            f"Done! {len(results)} file(s): {ok_cnt} OK, {warn_cnt} warnings/fallbacks, {err_cnt} errors. "
            f"Report saved to batch_report.txt."
        )

    def _on_failed(self, msg: str) -> None:
        self.start_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self._worker = None
        QMessageBox.critical(self, "Batch Error", msg)

    def closeEvent(self, event) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(2000)
        super().closeEvent(event)

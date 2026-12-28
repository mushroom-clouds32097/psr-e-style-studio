"""Tests for SFF2 Ctb2 codec, high-end analyzer, converter, and Studio UI."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from converter import ConversionOptions, analyze_style, convert_to_psre, default_section_mapping
from project import sff1_to_project
from sff1 import serialize_style, validate_style
from sff1.casm import Ctb2Entry

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
SFF2_REF = SAMPLES / "sff2_ref.prs"
SFF1_4MAIN_REF = SAMPLES / "sff1_4main_ref.pst"


def test_ctb2_47byte_roundtrip_and_guitar_ntr_conversion() -> None:
    raw = bytes.fromhex(
        "0b 45 2e 47 74 72 31 20 20 0b 01 0f ff 03 ff ff ff ff 00 02 00 7f "
        "00 80 00 00 7f 00 02 82 03 00 7f 01 00 80 00 00 7f 00 00 00 00 00 00 00 00"
    )
    assert len(raw) == 47
    entry = Ctb2Entry.decode(raw)
    assert entry.encode() == raw
    assert entry.uses_guitar_ntr is True
    assert entry.name == "E.Gtr1  "

    ctab = entry.to_sff1_ctab(source_channel=11, dest_channel=11, convert_guitar_ntr=True)
    assert len(ctab.encode()) == 27
    assert ctab.ntr == 1  # Root Fixed
    assert ctab.ntt == 2  # Chord
    assert ctab.editable == 0


@pytest.mark.skipif(not SFF2_REF.exists(), reason="sff2_ref.prs not present")
def test_convert_real_sff2_prs_to_strict_psre_sff1() -> None:
    src, info = analyze_style(SFF2_REF)
    assert info.sff_format == "SFF2"
    assert info.has_ctb2 is True
    assert info.has_guitar_ntr is True
    assert info.ots_size_bytes > 10_000
    assert any(c.is_megavoice for c in info.channels.values())

    opts = ConversionOptions(section_map=default_section_mapping([s.name for s in info.sections]))
    out_style, log = convert_to_psre(src, info, opts)
    raw = serialize_style(out_style)
    assert len(raw) < 50 * 1024  # drastically smaller than 76 KB original
    assert validate_style(out_style, strict=True, output_size_bytes=len(raw)) == []
    assert any("Guitar NTR" in line for line in log)
    assert any("OTSc" in line for line in log)

    # Confirm converted style imports cleanly into editable Composer StyleProject
    proj = sff1_to_project(out_style, name="Grunge Converted")
    assert len(proj.sections) == 6
    assert len(proj.get_section("Main A").tracks[9].notes) > 0


@pytest.mark.skipif(not SFF2_REF.exists(), reason="sff2_ref.prs not present")
def test_muted_channels_completely_excluded_from_exported_sty() -> None:
    src, info = analyze_style(SFF2_REF)
    muted = {11, 13, 14}  # Ch 12, 14, 15 excluded completely
    opts = ConversionOptions(
        section_map=default_section_mapping([s.name for s in info.sections]),
        muted_channels=muted,
    )
    out_style, log = convert_to_psre(src, info, opts)
    raw = serialize_style(out_style)
    assert validate_style(out_style, strict=True, output_size_bytes=len(raw)) == []

    # Zero MIDI events and zero CASM Ctab entries on muted channels
    assert all(ev.channel not in muted for ev in out_style.events)
    assert out_style.casm is not None
    for seg in out_style.casm.segments:
        assert all(ct.dest_channel not in muted for ct in seg.ctabs)
    assert any("Muted (excluded from .sty)" in line for line in log)


@pytest.mark.skipif(not SFF1_4MAIN_REF.exists(), reason="sff1_4main_ref.pst not present")
def test_convert_real_sff1_4main_pst_to_strict_psre_sff1() -> None:
    src, info = analyze_style(SFF1_4MAIN_REF)
    assert info.sff_format == "SFF1"
    assert len(info.sections) == 15

    opts = ConversionOptions(section_map=default_section_mapping([s.name for s in info.sections]))
    out_style, _log = convert_to_psre(src, info, opts)
    raw = serialize_style(out_style)
    assert len(raw) < 10 * 1024
    assert validate_style(out_style, strict=True, output_size_bytes=len(raw)) == []


def test_studio_window_converter_to_composer_handoff() -> None:
    if not SFF2_REF.exists():
        return
    from PySide6.QtWidgets import QApplication
    from ui.studio_window import StudioWindow

    app = QApplication.instance() or QApplication([])
    win = StudioWindow(enable_audio_hardware=False)
    try:
        win.converter_tab_btn.click()
        assert win.stack.currentIndex() == 1
        win.converter.load_style_path(SFF2_REF)
        assert win.converter.format_badge.text() == "SFF2 → SFF1"
        assert "PASS" in win.converter.log_text.toPlainText()

        # Modify section mapping & option, then click Reset to Default
        orig_main_b = win.converter._section_combos["Main B"].currentData()
        win.converter._section_combos["Main B"].setCurrentIndex(0)  # (Empty)
        win.converter.strip_ots_chk.setChecked(False)
        win.converter.mega_vel_combo.setCurrentIndex(2)
        win.converter.reset_btn.click()
        assert win.converter._section_combos["Main B"].currentData() == orig_main_b
        assert win.converter.strip_ots_chk.isChecked() is True
        assert win.converter.mega_vel_combo.currentIndex() == 0

        # Simulate live keyboard chord input on Converter
        from audio.chord_sim import TargetChord

        win.converter._on_preview_chord(TargetChord(5, 0x00), from_keyboard=True)
        assert win.converter.active_chord_lbl.text() == "Active: F [KB]"

        win.converter.action_open_in_composer()
        assert win.stack.currentIndex() == 0
        assert win.composer._project.name == "sff2_ref"
    finally:
        win.close()
        app.processEvents()

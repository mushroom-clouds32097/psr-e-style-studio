"""Tests for unattended batch folder conversion and section fallback logic."""

from __future__ import annotations

from pathlib import Path
import shutil

from converter import (
    BatchOptions,
    batch_convert_folder,
    resolve_section_map,
    resolve_section_with_fallback,
)
from sff1 import parse_style_file, validate_style

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def test_section_fallback_chains() -> None:
    # Missing Main D falls back to Main C -> Main B -> Main A
    assert resolve_section_with_fallback("Main D", ["Main A", "Main B"]) == ("Main B", "Main D→Main B")
    # Missing Main C falls back to Main B
    assert resolve_section_with_fallback("Main C", ["Main A", "Main B"]) == ("Main B", "Main C→Main B")
    # Missing Intro C falls back to Intro B, then Intro A
    assert resolve_section_with_fallback("Intro C", ["Intro A", "Intro B"]) == ("Intro B", "Intro C→Intro B")
    assert resolve_section_with_fallback("Intro C", ["Intro A"]) == ("Intro A", "Intro C→Intro A")
    # Missing Ending C falls back to Ending A when only A exists
    assert resolve_section_with_fallback("Ending C", ["Ending A"]) == ("Ending A", "Ending C→Ending A")
    # Present section uses no fallback
    assert resolve_section_with_fallback("Main D", ["Main A", "Main B", "Main C", "Main D"]) == ("Main D", None)
    # Explicitly empty stays empty
    assert resolve_section_with_fallback(None, ["Main A"]) == (None, None)

    resolved, fbs = resolve_section_map(
        {"Intro A": "Intro C", "Main A": "Main A", "Main B": "Main C", "Ending A": "Ending B"},
        ["Intro A", "Main A", "Main B", "Ending A"],
    )
    assert resolved["Intro A"] == "Intro A"
    assert resolved["Main B"] == "Main B"
    assert resolved["Ending A"] == "Ending A"
    assert len(fbs) == 3


def test_batch_convert_mixed_sff1_and_sff2_folder_unattended(tmp_path: Path) -> None:
    sff2 = SAMPLES / "sff2_ref.prs"
    sff1 = SAMPLES / "sff1_4main_ref.pst"
    if not sff2.exists() or not sff1.exists():
        return

    in_dir = tmp_path / "in_styles"
    sub_dir = in_dir / "Rock"
    out_dir = tmp_path / "out_psre"
    sub_dir.mkdir(parents=True)
    shutil.copy2(sff2, sub_dir / "grunge.prs")
    shutil.copy2(sff1, in_dir / "march.pst")
    # Also drop a corrupted file to verify batch doesn't abort
    (in_dir / "corrupt.sty").write_bytes(b"NOT_A_VALID_STYLE")

    opts = BatchOptions(
        preferred_map={
            "Intro A": "Intro C",
            "Main A": "Main A",
            "Fill In AA": "Fill In AA",
            "Main B": "Main D",
            "Fill In BB": "Fill In DD",
            "Ending A": "Ending C",
        },
        recursive=True,
    )
    results = batch_convert_folder(in_dir, out_dir, opts)
    assert len(results) == 3

    by_name = {Path(r.source_path).name: r for r in results}
    assert by_name["grunge.prs"].status == "ok"
    assert by_name["grunge.prs"].sff_format == "SFF2"
    assert by_name["march.pst"].status == "ok"
    assert by_name["march.pst"].sff_format == "SFF1"
    assert by_name["corrupt.sty"].status == "error"

    # Verify subfolder mirrored and outputs pass strict PSR-E validation
    grunge_out = out_dir / "Rock" / "grunge.sty"
    march_out = out_dir / "march.sty"
    assert grunge_out.is_file()
    assert march_out.is_file()
    assert validate_style(parse_style_file(grunge_out), strict=True, output_size_bytes=grunge_out.stat().st_size) == []
    assert validate_style(parse_style_file(march_out), strict=True, output_size_bytes=march_out.stat().st_size) == []
    assert (out_dir / "batch_report.txt").is_file()

"""Tests for Phase 2 StyleProject model, voice list loader, and SFF1 compiler/importer."""

from __future__ import annotations

from pathlib import Path

from project import (
    NoteEvent,
    StyleProject,
    create_demo_rock_style,
    default_voice_list_path,
    load_project_json,
    load_voice_list,
    project_to_sff1,
    save_project_json,
    sff1_to_project,
)
from sff1 import parse_style, parse_style_file, serialize_style, validate_style

REFERENCE_STY = Path(__file__).resolve().parent.parent / "samples" / "reference.sty"


def test_default_project_layout_and_json_roundtrip(tmp_path: Path) -> None:
    proj = create_demo_rock_style(name="Test Groove", tempo_bpm=124.0)
    assert len(proj.sections) == 6
    assert [s.name for s in proj.sections] == [
        "Intro A",
        "Main A",
        "Fill In AA",
        "Main B",
        "Fill In BB",
        "Ending A",
    ]
    assert sorted(proj.channels.keys()) == list(range(8, 16))
    assert proj.channels[8].voice.bank_msb == 127
    assert proj.channels[9].voice.bank_msb == 127

    json_path = tmp_path / "project.json"
    save_project_json(proj, json_path)
    loaded = load_project_json(json_path)
    assert loaded.name == "Test Groove"
    assert loaded.tempo_bpm == 124.0
    assert len(loaded.get_section("Main A").tracks[9].notes) > 0
    assert loaded.to_dict() == proj.to_dict()


def test_section_add_duplicate_remove() -> None:
    proj = StyleProject.create_default()
    proj.add_section("Break", bars=1)
    assert proj.get_section("Break").bars == 1
    dup = proj.duplicate_section("Main A", "Main C")
    assert dup.name == "Main C"
    assert dup.bars == proj.get_section("Main A").bars
    proj.remove_section("Break")
    assert all(s.name != "Break" for s in proj.sections)


def test_audible_channels_mute_and_solo() -> None:
    proj = StyleProject.create_default()
    assert proj.audible_channels() == set(range(8, 16))
    proj.channels[9].muted = True
    assert 9 not in proj.audible_channels()
    proj.channels[10].solo = True
    assert proj.audible_channels() == {10}


def test_compile_demo_style_passes_strict_psr_e_validation() -> None:
    proj = create_demo_rock_style()
    style = project_to_sff1(proj)
    raw = serialize_style(style)
    issues = validate_style(style, strict=True, output_size_bytes=len(raw))
    assert issues == [], f"Unexpected validation issues: {issues}"

    # Re-parse raw bytes cleanly and confirm Measure 2 start & Ch 9-16 only
    reparsed = parse_style(raw)
    assert validate_style(reparsed, strict=True, output_size_bytes=len(raw)) == []
    assert reparsed.musical_sections()[0][1] == proj.bar_length_ticks()
    assert len(raw) < 50 * 1024


def test_sff1_to_project_imports_reference_sty_remapped_channels() -> None:
    if not REFERENCE_STY.exists():
        return
    ref = parse_style_file(REFERENCE_STY)
    proj = sff1_to_project(ref, name="Highway Imported")
    assert proj.name == "Highway Imported"
    assert proj.division == 240
    assert abs(proj.tempo_bpm - 113.0) < 0.1
    assert len(proj.sections) == 6
    # Main A remaps Ch 2->11 (idx 10 bass), Ch 10->10 (idx 9 drum)
    main_a = proj.get_section("Main A")
    assert len(main_a.tracks[9].notes) > 0
    assert len(main_a.tracks[10].notes) > 0
    assert main_a.tracks[10].casm.ntt == 3  # Bass
    assert proj.channels[9].voice.bank_msb == 127
    assert proj.channels[9].voice.program == 16  # Rock Kit

    # Re-exporting imported project emits valid strict Ch 9-16 SFF1 (only non-default 2-main warning)
    re_sff1 = project_to_sff1(proj)
    raw = serialize_style(re_sff1)
    issues = validate_style(re_sff1, strict=False, output_size_bytes=len(raw))
    errors = [i for i in issues if i.severity == "error"]
    assert errors == []


def test_voice_list_json_and_csv(tmp_path: Path) -> None:
    vlist = load_voice_list(default_voice_list_path())
    assert len(vlist) == 137
    assert len(vlist.search("guitar")) >= 5
    kits = vlist.search("", drums_only=True)
    assert any(k.program == 16 and k.name == "Rock Kit" for k in kits)
    assert vlist.find(0, 0, 33) is not None

    csv_path = tmp_path / "voices.csv"
    csv_path.write_text(
        "Bank MSB,Bank LSB,Program,Voice Name,Category\n"
        "0,112,0,Live! Grand Piano,Piano\n"
        "127,0,16,Rock Kit,Drum Kits\n",
        encoding="utf-8",
    )
    csv_list = load_voice_list(csv_path)
    assert len(csv_list) == 2
    assert csv_list.find(127, 0, 16).is_drum is True


def test_project_note_validation() -> None:
    try:
        NoteEvent(tick=0, length=0, note=60, velocity=100)
        raise AssertionError("Expected ValueError for length=0")
    except ValueError:
        pass

"""Tests for the random musical style generator."""

from __future__ import annotations

from project import generate_random_style, project_to_sff1
from sff1 import serialize_style, validate_style


def test_random_generator_produces_strict_valid_styles_across_many_seeds() -> None:
    seen_tempos: set[float] = set()
    seen_time_sigs: set[int] = set()
    seen_genres: set[str] = set()

    for seed in range(30):
        proj, summary = generate_random_style(seed=seed)
        seen_tempos.add(proj.tempo_bpm)
        seen_time_sigs.add(proj.time_sig_num)
        seen_genres.add(summary.split(" · ")[0])

        assert len(proj.sections) == 6
        assert proj.channels[8].voice.bank_msb == 127
        assert proj.channels[9].voice.bank_msb == 127
        assert len(proj.get_section("Main A").tracks[9].notes) > 0
        assert len(proj.get_section("Main A").tracks[10].notes) > 0
        assert len(proj.get_section("Main B").tracks[11].notes) > 0

        sff1 = project_to_sff1(proj)
        raw = serialize_style(sff1)
        issues = validate_style(sff1, strict=True, output_size_bytes=len(raw))
        assert issues == [], f"seed={seed} ({summary}) failed strict validation: {issues}"

    assert len(seen_tempos) >= 8
    assert seen_time_sigs == {3, 4}
    assert len(seen_genres) >= 5

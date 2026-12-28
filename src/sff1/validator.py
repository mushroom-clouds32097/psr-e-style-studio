"""PSR-E SFF1 style validator enforcing structural and hardware constraints."""

from __future__ import annotations

from dataclasses import dataclass

from .casm import CtabEntry
from .constants import (
    DEFAULT_2MAIN_SECTIONS,
    KNOWN_SECTION_MARKERS,
    SIZE_WARNING_BYTES,
)
from .model import Sff1Style


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """A single validation finding (``error`` or ``warning``)."""

    severity: str  # "error" or "warning"
    code: str
    message: str

    def format(self) -> str:
        return f"[{self.severity.upper()}] {self.code}: {self.message}"


def validate_style(
    style: Sff1Style,
    *,
    strict: bool = False,
    output_size_bytes: int | None = None,
) -> list[ValidationIssue]:
    """Validate an ``Sff1Style`` against SFF1 and PSR-E authoring constraints.

    Args:
        style: Parsed or constructed ``Sff1Style``.
        strict: When ``True``, promote PSR-E authoring constraints (MIDI Ch 9-16
            only, drum bank select on Ch 9-10, 2-main layout) to errors so
            non-conforming authored files fail validation. When ``False``,
            round-trip styles that remap source Ch 1-8 via ``CASM`` still pass
            with actionable warnings.
        output_size_bytes: Optional compiled byte size to check against the
            ~50 KB PSR-E warning threshold.
    """
    issues: list[ValidationIssue] = []
    authoring_sev = "error" if strict else "warning"

    # 1. SMF header checks
    if style.header.format != 0:
        issues.append(
            ValidationIssue("error", "SMF_FORMAT", f"Expected SMF format 0, got {style.header.format}")
        )
    if style.header.num_tracks != 1:
        issues.append(
            ValidationIssue("error", "SMF_TRACKS", f"Expected 1 track in MTrk, got {style.header.num_tracks}")
        )
    if style.header.division <= 0:
        issues.append(
            ValidationIssue("error", "SMF_DIVISION", f"Invalid PPQ division: {style.header.division}")
        )

    bar_ticks = style.bar_length_ticks()
    markers = style.section_markers()
    marker_names = [name for _, name in markers]
    measure1_markers = {name for tick, name in markers if tick < bar_ticks}

    # 2. Measure 1 markers & no-note reservation
    if "SFF1" not in measure1_markers:
        issues.append(
            ValidationIssue("error", "MISSING_SFF1_MARKER", "Measure 1 must contain the 'SFF1' marker")
        )
    if "SInt" not in measure1_markers:
        issues.append(
            ValidationIssue("error", "MISSING_SINT_MARKER", "Measure 1 must contain the 'SInt' marker")
        )

    measure1_notes = [
        ev for ev in style.events if ev.tick < bar_ticks and ev.is_note_on_audible()
    ]
    if measure1_notes:
        first_tick = measure1_notes[0].tick
        issues.append(
            ValidationIssue(
                "error",
                "MEASURE1_NOTES",
                f"Measure 1 is reserved for initialization, found {len(measure1_notes)} note(s) "
                f"(first at tick {first_tick}, bar length={bar_ticks} ticks)",
            )
        )

    # 3. Section markers & default 2-main layout check
    musical_markers = [name for name in marker_names if name not in ("SFF1", "SFF2", "SInt")]
    if not musical_markers:
        issues.append(
            ValidationIssue("error", "NO_SECTIONS", "Style contains no musical section markers")
        )
    for name in musical_markers:
        if name not in KNOWN_SECTION_MARKERS:
            issues.append(
                ValidationIssue("warning", "UNKNOWN_SECTION", f"Unrecognized SFF1 section marker: {name!r}")
            )
    missing_2main = [s for s in DEFAULT_2MAIN_SECTIONS if s not in musical_markers]
    if missing_2main:
        issues.append(
            ValidationIssue(
                authoring_sev,
                "NON_DEFAULT_2MAIN",
                "Missing default PSR-E 2-main section(s): " + ", ".join(missing_2main),
            )
        )

    # 4. Channel checks (accompaniment Ch 9-16 / 0-indexed 8..15)
    used_channels = sorted(
        {ev.channel for ev in style.events if ev.channel is not None}
    )
    non_accomp = [ch for ch in used_channels if not (8 <= ch <= 15)]
    if non_accomp:
        human = ", ".join(f"Ch {ch + 1} (idx {ch})" for ch in non_accomp)
        issues.append(
            ValidationIssue(
                authoring_sev,
                "NON_ACCOMP_CHANNEL",
                f"Events found outside PSR-E accompaniment channels 9-16: {human}",
            )
        )

    # 5. Drum bank select check (Ch 9-10 / 0-indexed 8, 9)
    drum_bank: dict[int, dict[int, int]] = {}
    for ev in style.events:
        if ev.kind == "cc" and ev.channel in (8, 9) and ev.controller in (0, 32):
            drum_bank.setdefault(ev.channel, {})[ev.controller] = ev.value or 0
    for ch in (8, 9):
        if ch in used_channels:
            cc_map = drum_bank.get(ch, {})
            msb = cc_map.get(0)
            lsb = cc_map.get(32)
            if msb != 127 or lsb != 0:
                issues.append(
                    ValidationIssue(
                        authoring_sev,
                        "DRUM_BANK_SELECT",
                        f"Drum channel Ch {ch + 1} (idx {ch}) should use CC 0=127 and CC 32=0 "
                        f"(found CC 0={msb}, CC 32={lsb})",
                    )
                )

    # 6. CASM presence, section coverage, and Ctab bounds
    if style.casm is None:
        issues.append(ValidationIssue("error", "MISSING_CASM", "Style is missing mandatory CASM chunk"))
    else:
        casm_sections: set[str] = set()
        for seg in style.casm.segments:
            casm_sections.update(seg.section_names)
            for ctab in seg.ctabs:
                issues.extend(_validate_ctab(ctab, seg.section_names))
        missing_casm_secs = [s for s in musical_markers if s not in casm_sections]
        if missing_casm_secs:
            issues.append(
                ValidationIssue(
                    "warning",
                    "MISSING_CASM_SECTION",
                    "Section marker(s) missing from CASM CSEG/Sdec: " + ", ".join(missing_casm_secs),
                )
            )
        orphan_casm_secs = sorted(s for s in casm_sections if s not in musical_markers)
        if orphan_casm_secs:
            issues.append(
                ValidationIssue(
                    "warning",
                    "ORPHAN_CASM_SECTION",
                    "CASM references section(s) not present as MTrk markers: " + ", ".join(orphan_casm_secs),
                )
            )

    # 7. Size limit check (~50 KB typical PSR-E limit)
    if output_size_bytes is not None and output_size_bytes > SIZE_WARNING_BYTES:
        issues.append(
            ValidationIssue(
                "warning",
                "SIZE_EXCEEDS_50KB",
                f"Output size {output_size_bytes:,} bytes exceeds typical ~50 KB "
                f"({SIZE_WARNING_BYTES:,} bytes) limit for older/entry PSR-E models",
            )
        )

    return issues


def _validate_ctab(ctab: CtabEntry, section_names: list[str]) -> list[ValidationIssue]:
    sec_label = ",".join(section_names) or "<unnamed>"
    if not ctab.is_standard:
        return [
            ValidationIssue(
                "warning",
                "NON_STANDARD_CTAB",
                f"Ctab in {sec_label!r} is non-standard length ({len(ctab.raw_bytes or b'')} bytes)",
            )
        ]

    issues: list[ValidationIssue] = []
    if not (0 <= ctab.source_channel <= 15):
        issues.append(
            ValidationIssue(
                "error", "CTAB_SRC_CH", f"{sec_label}: source_channel out of range (0..15): {ctab.source_channel}"
            )
        )
    if not (0 <= ctab.dest_channel <= 15):
        issues.append(
            ValidationIssue(
                "error", "CTAB_DEST_CH", f"{sec_label}: dest_channel out of range (0..15): {ctab.dest_channel}"
            )
        )
    if not (0 <= ctab.source_root <= 11):
        issues.append(
            ValidationIssue(
                "error", "CTAB_SRC_ROOT", f"{sec_label}: source_root out of range (0..11): {ctab.source_root}"
            )
        )
    if not (0 <= ctab.high_key <= 11):
        issues.append(
            ValidationIssue(
                "error", "CTAB_HIGH_KEY", f"{sec_label}: high_key out of range (0..11): {ctab.high_key}"
            )
        )
    if not (0 <= ctab.note_low <= 127) or not (0 <= ctab.note_high <= 127):
        issues.append(
            ValidationIssue(
                "error",
                "CTAB_NOTE_LIMIT",
                f"{sec_label}: note limits out of range (0..127): low={ctab.note_low}, high={ctab.note_high}",
            )
        )
    elif ctab.note_low > ctab.note_high:
        issues.append(
            ValidationIssue(
                "error",
                "CTAB_NOTE_ORDER",
                f"{sec_label}: note_low ({ctab.note_low}) exceeds note_high ({ctab.note_high})",
            )
        )
    return issues

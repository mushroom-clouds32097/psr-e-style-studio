"""Arranger walkthrough tour planner for Preview Mode."""

from __future__ import annotations

from dataclasses import dataclass

from project.model import StyleProject

_INTRO_ORDER: tuple[str, ...] = ("Intro A", "Intro B", "Intro C", "Intro D")
_MAIN_FILL_PAIRS: tuple[tuple[str, str], ...] = (
    ("Main A", "Fill In AA"),
    ("Main B", "Fill In BB"),
    ("Main C", "Fill In CC"),
    ("Main D", "Fill In DD"),
)
_ENDING_ORDER: tuple[str, ...] = ("Ending A", "Ending B", "Ending C", "Ending D")


@dataclass(frozen=True, slots=True)
class TourStep:
    """One step in an automated Preview Mode walkthrough."""

    section_name: str
    play_bars: int
    role: str  # "intro" | "main" | "fill" | "ending"


def build_preview_tour(project: StyleProject, *, main_bars: int = 2) -> list[TourStep]:
    """Build the ordered Preview Mode walkthrough for ``project``.

    Order:
        1. First available Intro (played once, full section length)
        2. Each Main in order for ``main_bars`` bars, followed by its matching Fill
           (if present, played once) — e.g. Main A -> Fill In AA -> Main B -> Fill In BB ...
        3. First available Ending (played once, full section length), then stop.
    """
    by_name = {s.name: s for s in project.sections}
    steps: list[TourStep] = []

    # 1. Intro (first available)
    for intro_name in _INTRO_ORDER:
        if intro_name in by_name:
            steps.append(TourStep(intro_name, max(1, by_name[intro_name].bars), "intro"))
            break

    # 2. Mains & matching Fills
    present_pairs = [(m, f) for m, f in _MAIN_FILL_PAIRS if m in by_name]
    for idx, (main_name, fill_name) in enumerate(present_pairs):
        steps.append(TourStep(main_name, max(1, main_bars), "main"))
        if fill_name in by_name:
            steps.append(TourStep(fill_name, max(1, by_name[fill_name].bars), "fill"))
        elif idx < len(present_pairs) - 1:
            # Optional fallback fill between mains if exact fill is absent
            for alt in ("Fill In BA", "Break"):
                if alt in by_name:
                    steps.append(TourStep(alt, max(1, by_name[alt].bars), "fill"))
                    break

    # Fallback if style uses unusual section names with no Main A-D
    if not present_pairs:
        for sec in project.sections:
            if sec.name not in _INTRO_ORDER and sec.name not in _ENDING_ORDER:
                steps.append(TourStep(sec.name, max(1, min(main_bars, sec.bars)), "main"))

    # 3. Ending (first available)
    for end_name in _ENDING_ORDER:
        if end_name in by_name:
            steps.append(TourStep(end_name, max(1, by_name[end_name].bars), "ending"))
            break

    return steps

"""Unattended batch folder converter (mixed SFF1/SFF2 -> PSR-E 2-main SFF1)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from sff1 import serialize_style, validate_style

from .analyzer import analyze_style
from .engine import convert_to_psre
from .model import ConversionOptions, PSRE_TARGET_SECTIONS

STYLE_EXTENSIONS: frozenset[str] = frozenset({".sty", ".prs", ".pst", ".sst", ".bcs", ".fps"})

# Ordered fallback chains: if the user's preferred section is absent, try the previous one.
SECTION_FALLBACK_CHAINS: dict[str, tuple[str, ...]] = {
    "Main D": ("Main D", "Main C", "Main B", "Main A"),
    "Main C": ("Main C", "Main B", "Main A", "Main D"),
    "Main B": ("Main B", "Main A", "Main C", "Main D"),
    "Main A": ("Main A", "Main B", "Main C", "Main D"),
    "Intro C": ("Intro C", "Intro B", "Intro A"),
    "Intro B": ("Intro B", "Intro A", "Intro C"),
    "Intro A": ("Intro A", "Intro B", "Intro C"),
    "Ending C": ("Ending C", "Ending B", "Ending A"),
    "Ending B": ("Ending B", "Ending A", "Ending C"),
    "Ending A": ("Ending A", "Ending B", "Ending C"),
    "Fill In DD": ("Fill In DD", "Fill In CC", "Fill In BB", "Fill In AA", "Fill In BA", "Break"),
    "Fill In CC": ("Fill In CC", "Fill In BB", "Fill In AA", "Fill In DD", "Fill In BA", "Break"),
    "Fill In BB": ("Fill In BB", "Fill In AA", "Fill In CC", "Fill In DD", "Fill In BA", "Break"),
    "Fill In AA": ("Fill In AA", "Fill In BA", "Fill In BB", "Break"),
    "Fill In BA": ("Fill In BA", "Fill In BB", "Fill In AA", "Break"),
    "Break": ("Break", "Fill In AA", "Fill In BB", "Fill In CC", "Fill In DD"),
}

DEFAULT_BATCH_PREFERRED_MAP: dict[str, str | None] = {
    "Intro A": "Intro A",
    "Main A": "Main A",
    "Fill In AA": "Fill In AA",
    "Main B": "Main C",
    "Fill In BB": "Fill In CC",
    "Ending A": "Ending A",
}


def resolve_section_with_fallback(
    preferred: str | None,
    available: list[str] | set[str],
) -> tuple[str | None, str | None]:
    """Resolve ``preferred`` against ``available`` sections, falling back to previous sections.

    Returns ``(chosen_section_or_none, fallback_note_or_none)``.
    """
    if not preferred:
        return None, None
    avail_set = set(available)
    if preferred in avail_set:
        return preferred, None

    chain = SECTION_FALLBACK_CHAINS.get(preferred, (preferred,))
    for candidate in chain:
        if candidate in avail_set:
            return candidate, f"{preferred}→{candidate}"
    return None, f"{preferred}→(empty)"


def resolve_section_map(
    preferred_map: dict[str, str | None],
    available: list[str],
) -> tuple[dict[str, str | None], list[str]]:
    """Resolve all 6 PSR-E target slots with automatic previous-section fallback."""
    resolved: dict[str, str | None] = {}
    fallbacks: list[str] = []
    for target in PSRE_TARGET_SECTIONS:
        pref = preferred_map.get(target)
        chosen, note = resolve_section_with_fallback(pref, available)
        resolved[target] = chosen
        if note:
            fallbacks.append(f"{target}: {note}")
    return resolved, fallbacks


@dataclass(slots=True)
class BatchOptions:
    """Configuration applied uniformly across a batch folder conversion."""

    preferred_map: dict[str, str | None] = field(default_factory=lambda: dict(DEFAULT_BATCH_PREFERRED_MAP))
    recursive: bool = True
    strip_extra_chunks: bool = True
    target_ppq: int | None = 480
    convert_guitar_ntr: bool = True
    mega_velocity_mode: str = "normalize"
    strip_panel_sysex: bool = True


@dataclass(slots=True)
class BatchFileResult:
    """Per-file outcome from a batch conversion run."""

    source_path: str
    output_path: str
    status: str  # "ok" | "warning" | "error"
    sff_format: str
    size_in: int
    size_out: int
    fallbacks: list[str] = field(default_factory=list)
    message: str = ""


def discover_style_files(input_dir: str | Path, *, recursive: bool = True) -> list[Path]:
    """Return all Yamaha style files inside ``input_dir`` sorted deterministically."""
    root = Path(input_dir)
    if not root.is_dir():
        raise NotADirectoryError(f"Input folder does not exist: {root}")
    iterator = root.rglob("*") if recursive else root.iterdir()
    files = [p for p in iterator if p.is_file() and p.suffix.lower() in STYLE_EXTENSIONS]
    files.sort(key=lambda p: str(p).lower())
    return files


def batch_convert_folder(
    input_dir: str | Path,
    output_dir: str | Path,
    options: BatchOptions | None = None,
    *,
    on_progress: Callable[[int, int, BatchFileResult], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> list[BatchFileResult]:
    """Convert every style in ``input_dir`` into PSR-E SFF1 ``.sty`` files in ``output_dir``."""
    opts = options or BatchOptions()
    in_root = Path(input_dir).resolve()
    out_root = Path(output_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    sources = discover_style_files(in_root, recursive=opts.recursive)
    results: list[BatchFileResult] = []
    total = len(sources)

    for idx, src_path in enumerate(sources, start=1):
        if is_cancelled is not None and is_cancelled():
            break

        # Mirror relative subfolder layout so identically named files don't collide.
        rel_parent = src_path.relative_to(in_root).parent
        target_dir = out_root / rel_parent
        target_dir.mkdir(parents=True, exist_ok=True)
        out_path = target_dir / f"{src_path.stem}.sty"

        try:
            source_style, info = analyze_style(src_path)
            available = [s.name for s in info.sections]
            resolved_map, fallbacks = resolve_section_map(opts.preferred_map, available)

            conv_opts = ConversionOptions(
                section_map=resolved_map,
                strip_extra_chunks=opts.strip_extra_chunks,
                target_ppq=opts.target_ppq,
                convert_guitar_ntr=opts.convert_guitar_ntr,
                mega_velocity_mode=opts.mega_velocity_mode,
                strip_panel_sysex=opts.strip_panel_sysex,
            )
            out_style, _log = convert_to_psre(source_style, info, conv_opts)
            raw = serialize_style(out_style)
            issues = validate_style(out_style, strict=True, output_size_bytes=len(raw))
            errors = [i for i in issues if i.severity == "error"]
            warnings = [i for i in issues if i.severity == "warning"]

            if errors:
                res = BatchFileResult(
                    source_path=str(src_path),
                    output_path="",
                    status="error",
                    sff_format=info.sff_format,
                    size_in=info.file_size_bytes,
                    size_out=0,
                    fallbacks=fallbacks,
                    message="; ".join(e.message for e in errors),
                )
            else:
                out_path.write_bytes(raw)
                status = "warning" if (warnings or fallbacks) else "ok"
                msg = "; ".join(w.message for w in warnings) if warnings else "OK"
                res = BatchFileResult(
                    source_path=str(src_path),
                    output_path=str(out_path),
                    status=status,
                    sff_format=info.sff_format,
                    size_in=info.file_size_bytes,
                    size_out=len(raw),
                    fallbacks=fallbacks,
                    message=msg,
                )
        except Exception as exc:
            res = BatchFileResult(
                source_path=str(src_path),
                output_path="",
                status="error",
                sff_format="?",
                size_in=src_path.stat().st_size if src_path.exists() else 0,
                size_out=0,
                fallbacks=[],
                message=str(exc),
            )

        results.append(res)
        if on_progress is not None:
            on_progress(idx, total, res)

    _write_batch_report(out_root / "batch_report.txt", in_root, out_root, opts, results)
    return results


def _write_batch_report(
    report_path: Path,
    in_root: Path,
    out_root: Path,
    opts: BatchOptions,
    results: list[BatchFileResult],
) -> None:
    ok_cnt = sum(1 for r in results if r.status == "ok")
    warn_cnt = sum(1 for r in results if r.status == "warning")
    err_cnt = sum(1 for r in results if r.status == "error")
    lines = [
        "=== PSR-E Style Studio — Batch Conversion Report ===",
        f"Input folder:  {in_root}",
        f"Output folder: {out_root}",
        f"Mapping: {opts.preferred_map}",
        f"Total: {len(results)} | OK: {ok_cnt} | Warnings/Fallbacks: {warn_cnt} | Errors: {err_cnt}",
        "",
    ]
    for r in results:
        fb = f" [fallbacks: {', '.join(r.fallbacks)}]" if r.fallbacks else ""
        sz = f"{r.size_in / 1024:.1f}KB -> {r.size_out / 1024:.1f}KB" if r.size_out else f"{r.size_in / 1024:.1f}KB -> FAILED"
        lines.append(f"[{r.status.upper():7s}] {r.sff_format:4s} | {sz:20s} | {Path(r.source_path).name}{fb} | {r.message}")
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

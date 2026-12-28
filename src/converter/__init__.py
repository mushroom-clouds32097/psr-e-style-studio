"""SFF2 / 4-main SFF1 to PSR-E 2-main SFF1 style converter package."""

from .analyzer import analyze_style, default_section_mapping
from .batch import (
    BatchFileResult,
    BatchOptions,
    DEFAULT_BATCH_PREFERRED_MAP,
    STYLE_EXTENSIONS,
    batch_convert_folder,
    discover_style_files,
    resolve_section_map,
    resolve_section_with_fallback,
)
from .engine import convert_to_psre
from .model import (
    ConversionOptions,
    PSRE_TARGET_SECTIONS,
    SourceChannelInfo,
    SourceSectionInfo,
    SourceStyleInfo,
)

__all__ = [
    "BatchFileResult",
    "BatchOptions",
    "ConversionOptions",
    "DEFAULT_BATCH_PREFERRED_MAP",
    "PSRE_TARGET_SECTIONS",
    "STYLE_EXTENSIONS",
    "SourceChannelInfo",
    "SourceSectionInfo",
    "SourceStyleInfo",
    "analyze_style",
    "batch_convert_folder",
    "convert_to_psre",
    "default_section_mapping",
    "discover_style_files",
    "resolve_section_map",
    "resolve_section_with_fallback",
]

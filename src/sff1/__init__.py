"""Yamaha SFF1 (.sty) binary engine for PSR-E accompaniment styles."""

from .casm import CasmChunk, CsegEntry, CtabEntry, RawSubChunk, decode_casm, encode_casm
from .chunks import Chunk, read_chunks, write_chunk, write_chunks
from .diff import DiffReport, diff_styles, format_diff_report
from .inspector import inspect_style
from .model import (
    Sff1Style,
    load_style_json,
    parse_style,
    parse_style_file,
    save_style_json,
    serialize_style,
    style_from_dict,
    style_to_dict,
)
from .smf import MidiEvent, MidiHeader, parse_mtrk, parse_mthd, sort_events, write_mtrk, write_mthd
from .validator import ValidationIssue, validate_style
from .vlq import decode_vlq, encode_vlq

__all__ = [
    "CasmChunk",
    "Chunk",
    "CsegEntry",
    "CtabEntry",
    "DiffReport",
    "MidiEvent",
    "MidiHeader",
    "RawSubChunk",
    "Sff1Style",
    "ValidationIssue",
    "decode_casm",
    "decode_vlq",
    "diff_styles",
    "encode_casm",
    "encode_vlq",
    "format_diff_report",
    "inspect_style",
    "load_style_json",
    "parse_mtrk",
    "parse_mthd",
    "parse_style",
    "parse_style_file",
    "read_chunks",
    "save_style_json",
    "serialize_style",
    "sort_events",
    "style_from_dict",
    "style_to_dict",
    "validate_style",
    "write_chunk",
    "write_chunks",
    "write_mtrk",
    "write_mthd",
]

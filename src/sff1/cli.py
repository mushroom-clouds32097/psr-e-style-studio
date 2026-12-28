"""CLI interface for `python -m sff1`."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence

from .diff import diff_styles, format_diff_report
from .inspector import inspect_style_file
from .model import load_style_json, parse_style_file, save_style_json, serialize_style
from .validator import validate_style


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m sff1",
        description="Yamaha PSR-E SFF1 (.sty) parser, inspector, round-trip converter, and diff CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="Dump MIDI header, Measure 1 setup, sections, channels, and CASM.")
    p_inspect.add_argument("file", help="Path to .sty file")

    p_decode = sub.add_parser("decode", help="Export editable JSON representation of a .sty file.")
    p_decode.add_argument("input_sty", help="Input .sty file")
    p_decode.add_argument("output_json", help="Output .json file")

    p_encode = sub.add_parser("encode", help="Compile JSON style back into an SFF1 .sty file.")
    p_encode.add_argument("input_json", help="Input .json file")
    p_encode.add_argument("output_sty", help="Output .sty file")
    p_encode.add_argument(
        "--strict",
        action="store_true",
        help="Treat PSR-E authoring rules (Ch 9-16 only, drum bank select, 2-main layout) as errors.",
    )
    p_encode.add_argument(
        "--no-running-status",
        action="store_true",
        help="Emit explicit status byte on every channel message.",
    )
    p_encode.add_argument(
        "--preserve-event-order",
        action="store_true",
        help="Skip canonical same-tick sorting (for exact byte-level round-trip diagnostics).",
    )

    p_diff = sub.add_parser("diff", help="Report byte-level and semantic MIDI/CASM differences.")
    p_diff.add_argument("file_a", help="First .sty file")
    p_diff.add_argument("file_b", help="Second .sty file")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "inspect":
            print(inspect_style_file(args.file))
            return 0

        if args.command == "decode":
            style = parse_style_file(args.input_sty)
            save_style_json(style, args.output_json)
            print(f"Decoded {args.input_sty} -> {args.output_json} ({len(style.events)} events)")
            return 0

        if args.command == "encode":
            style = load_style_json(args.input_json)
            data = serialize_style(
                style,
                use_running_status=not args.no_running_status,
                apply_sort=not args.preserve_event_order,
            )
            issues = validate_style(
                style,
                strict=args.strict,
                output_size_bytes=len(data),
            )
            errors = [i for i in issues if i.severity == "error"]
            for issue in issues:
                print(issue.format(), file=sys.stderr)
            if errors:
                print(
                    f"Aborted: {len(errors)} validation error(s). Output file was not written.",
                    file=sys.stderr,
                )
                return 1
            out_path = Path(args.output_sty)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(data)
            print(f"Encoded {args.input_json} -> {args.output_sty} ({len(data):,} bytes)")
            return 0

        if args.command == "diff":
            report = diff_styles(args.file_a, args.file_b)
            print(format_diff_report(report))
            return 0

    except (OSError, ValueError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 1

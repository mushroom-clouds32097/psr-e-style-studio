"""Minimal CLI for listing Windows MIDI ports and auditioning styles live."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time
from typing import Sequence

from project import load_project_json, sff1_to_project
from sff1.model import parse_style_file

from .backends import RtMidiBackend, is_fluidsynth_available, list_midi_output_ports
from .player import StylePlayer


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m audio", description="MIDI output & live audition CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("ports", help="List available Windows MIDI Out ports and FluidSynth status")

    p_aud = sub.add_parser("audition", help="Loop a style/project section over MIDI Out")
    p_aud.add_argument("input_file", help="Path to .json project or .sty file")
    p_aud.add_argument("--port", type=int, default=0, help="MIDI output port index")
    p_aud.add_argument("--section", default="Main A", help="Section name to audition")
    p_aud.add_argument("--seconds", type=float, default=8.0, help="Duration to play before stopping")
    p_aud.add_argument("--bpm", type=float, default=None, help="Optional tempo override")

    args = parser.parse_args(argv)
    if args.command == "ports":
        ports = list_midi_output_ports()
        print("MIDI Out Ports:")
        if not ports:
            print("  (none detected)")
        for idx, name in enumerate(ports):
            print(f"  [{idx}] {name}")
        print(f"FluidSynth available: {is_fluidsynth_available()}")
        return 0

    if args.command == "audition":
        path = Path(args.input_file)
        if path.suffix.lower() == ".sty":
            project = sff1_to_project(parse_style_file(path))
        else:
            project = load_project_json(path)
        if args.bpm is not None:
            project.tempo_bpm = args.bpm
        backend = RtMidiBackend(port_index=args.port)
        player = StylePlayer(project, backend, section_name=args.section)
        print(f"Playing {project.name!r} [{args.section}] at {project.tempo_bpm} BPM on port {args.port}...")
        try:
            player.start()
            time.sleep(max(0.1, args.seconds))
        finally:
            player.stop()
            backend.close()
        print("Stopped.")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())

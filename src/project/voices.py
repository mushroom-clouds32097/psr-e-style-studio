"""External JSON/CSV Voice List loader for PSR-E voice selection."""

from __future__ import annotations

import csv
from dataclasses import dataclass
import json
from pathlib import Path


@dataclass(frozen=True, slots=True)
class VoiceEntry:
    """A single selectable keyboard voice or drum kit."""

    bank_msb: int
    bank_lsb: int
    program: int
    name: str
    category: str = ""
    is_drum: bool = False

    def display_label(self) -> str:
        prefix = "[KIT] " if self.is_drum else ""
        return f"{prefix}{self.name} ({self.bank_msb}/{self.bank_lsb}/{self.program})"


class VoiceList:
    """Searchable collection of PSR-E voices loaded from JSON or CSV."""

    def __init__(self, entries: list[VoiceEntry]) -> None:
        self.entries = list(entries)

    def __len__(self) -> int:
        return len(self.entries)

    def search(self, query: str = "", *, drums_only: bool | None = None) -> list[VoiceEntry]:
        """Filter voices by case-insensitive substring match on name/category."""
        q = query.strip().lower()
        results: list[VoiceEntry] = []
        for entry in self.entries:
            if drums_only is not None and entry.is_drum != drums_only:
                continue
            if not q or q in entry.name.lower() or q in entry.category.lower():
                results.append(entry)
        return results

    def find(self, bank_msb: int, bank_lsb: int, program: int) -> VoiceEntry | None:
        """Return first voice matching ``(bank_msb, bank_lsb, program)``."""
        for entry in self.entries:
            if (entry.bank_msb, entry.bank_lsb, entry.program) == (bank_msb, bank_lsb, program):
                return entry
        return None


def default_voice_list_path() -> Path:
    """Return path to the bundled starter GM/PSR-E voice table (source or PyInstaller)."""
    import sys

    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidate = Path(sys._MEIPASS) / "data" / "voices_gm_psre.json"
        if candidate.exists():
            return candidate
    return Path(__file__).resolve().parent.parent.parent / "data" / "voices_gm_psre.json"


def load_voice_list(path: str | Path) -> VoiceList:
    """Load a ``VoiceList`` from either JSON or CSV.

    CSV columns (case-insensitive): ``Bank MSB``, ``Bank LSB``, ``Program``,
    ``Voice Name`` (optional: ``Category``, ``Is Drum``).
    """
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".json":
        raw = json.loads(p.read_text(encoding="utf-8"))
        items = raw["voices"] if isinstance(raw, dict) and "voices" in raw else raw
        entries = [
            VoiceEntry(
                bank_msb=int(item["bank_msb"]),
                bank_lsb=int(item["bank_lsb"]),
                program=int(item["program"]),
                name=str(item["name"]),
                category=str(item.get("category", "")),
                is_drum=bool(item.get("is_drum", int(item["bank_msb"]) == 127)),
            )
            for item in items
        ]
        return VoiceList(entries)

    if suffix == ".csv":
        entries = []
        with p.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                norm = {k.strip().lower(): (v.strip() if v is not None else "") for k, v in row.items() if k}
                msb = int(norm.get("bank msb") or norm.get("bank_msb") or norm["msb"])
                lsb = int(norm.get("bank lsb") or norm.get("bank_lsb") or norm["lsb"])
                prg = int(norm.get("program") or norm["pc"])
                name = norm.get("voice name") or norm.get("voice_name") or norm["name"]
                cat = norm.get("category", "")
                drum_raw = norm.get("is drum") or norm.get("is_drum") or ""
                is_drum = drum_raw.lower() in ("1", "true", "yes") if drum_raw else (msb == 127)
                entries.append(
                    VoiceEntry(
                        bank_msb=msb,
                        bank_lsb=lsb,
                        program=prg,
                        name=name,
                        category=cat,
                        is_drum=is_drum,
                    )
                )
        return VoiceList(entries)

    raise ValueError(f"Unsupported voice list format {suffix!r} (expected .json or .csv)")

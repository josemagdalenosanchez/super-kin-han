"""Adaptador de Xenia: una linea por mando en gamecontrollerdb.txt.

Xenia lee los mandos por SDL. El archivo `gamecontrollerdb.txt` tiene una
linea por mando, con este formato:

    <guid>,<nombre>,a:b0,b:b1,...,platform:Windows,

El programa escribe la linea del mando del jugador 1 y la del jugador 2.
Dos mandos iguales tienen el mismo GUID: comparten linea.
"""
from __future__ import annotations

from pathlib import Path

from .. import sdl
from ..pads.model import PadInfo
from ..safeio import WriteResult, write_with_backup
from .base import EmulatorAdapter

# Orden de las funciones en la linea (el mismo que usa SDL).
KEYS = (
    "a", "b", "x", "y", "back", "start", "guide",
    "leftshoulder", "rightshoulder", "lefttrigger", "righttrigger",
    "leftstick", "rightstick",
    "dpup", "dpdown", "dpleft", "dpright",
    "leftx", "lefty", "rightx", "righty",
)

HEADER_LINES = (
    "# Linea puesta por KINHAN Pad Manager. Si el mando no funciona en Xenia,",
    "# borra esta linea y vuelve a abrir Xenia.",
)
HEADER = "\n".join(HEADER_LINES) + "\n"


def mapping_line(mapped: sdl.SdlPad) -> str | None:
    """Linea de gamecontrollerdb para un mando de SDL."""
    if not mapped.guid:
        return None
    parts = []
    for key in KEYS:
        value = mapped.token(key)
        if value:
            parts.append(f"{key}:{value}")
    if not parts:
        return None
    text = ",".join([mapped.guid, mapped.name] + parts + ["platform:Windows"])
    return text + ","


def same_pad(line: str, mapped: sdl.SdlPad) -> bool:
    """La linea es de este mando (por GUID o por nombre)."""
    head = line.split(",", 2)
    if len(head) < 2:
        return False
    if mapped.guid and head[0].strip().lower() == mapped.guid:
        return True
    return head[1].strip() == mapped.name


class XeniaAdapter(EmulatorAdapter):
    slug = "xenia-canary"
    title = "Xenia"
    systems = ("Microsoft XBOX 360",)
    exe_name = "xenia_canary.exe"

    def __init__(self, install_dir: Path) -> None:
        super().__init__(install_dir)
        self.skipped: list[str] = []

    @classmethod
    def locate(cls, arcade_root: Path) -> Path | None:
        """Busca la carpeta de Xenia; prefiere xenia-canary."""
        base = Path(arcade_root) / "Emulators"
        if not base.is_dir():
            return None
        found: list[Path] = []
        for child in sorted(base.iterdir()):
            if child.is_dir() and child.name.lower().startswith("xenia"):
                if (child / "gamecontrollerdb.txt").is_file():
                    found.append(child)
        for folder in found:
            if "canary" in folder.name.lower():
                return folder
        return found[0] if found else None

    def config_files(self) -> list[Path]:
        return [self.db_path]

    @property
    def db_path(self) -> Path:
        return self.install_dir / "gamecontrollerdb.txt"

    def can_map(self, pad: PadInfo) -> bool:
        return True

    def build_text(self, pads: list[PadInfo], original: str) -> tuple[str, list[str]]:
        """Devuelve el texto nuevo y los mandos que SDL no conoce."""
        lines = original.splitlines()
        missing: list[str] = []
        ours: list[str] = []
        for pad in pads[:2]:
            mapped = sdl.find_pad(pad, self.install_dir)
            if mapped is None:
                missing.append(f"{pad.name}: SDL no da su nombre.")
                continue
            line = mapping_line(mapped)
            if line is None:
                missing.append(f"{pad.name}: SDL no da botones para este mando.")
                continue
            if line not in ours:
                ours.append(line)
            lines = [line_ for line_ in lines
                     if not same_pad(line_, mapped)
                     and line_.strip() not in HEADER_LINES]
        if not ours:
            return original, missing
        while lines and not lines[-1].strip():
            lines.pop()
        text = "\n".join(lines + [HEADER.rstrip("\n")] + ours) + "\n"
        return text, missing

    def write_pads(self, pads: list[PadInfo],
                   bindings: dict[str, dict[str, object]],
                   target_dir: Path | None = None) -> list[WriteResult]:
        self.skipped = []
        note = self.capacity_note(pads, 2)
        if note:
            self.skipped.append(note)
        if not self.db_path.is_file():
            self.skipped.append("No encuentro gamecontrollerdb.txt de Xenia.")
            return []
        original = self.db_path.read_text(encoding="utf-8-sig", errors="replace")
        text, missing = self.build_text(pads, original)
        self.skipped = missing
        if text == original:
            return []
        path = (Path(target_dir) / self.db_path.name
                if target_dir else self.db_path)
        return [write_with_backup(
            path, text, note="KINHAN Pad Manager: mandos de Xbox 360 (Xenia).")]

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, object]]) -> str:
        if not self.db_path.is_file():
            return ""
        original = self.db_path.read_text(encoding="utf-8-sig", errors="replace")
        text, missing = self.build_text(pads, original)
        if text == original:
            return "(sin cambios)"
        result = "Linea que se anade al final de gamecontrollerdb.txt:\n"
        result += "\n".join(line for line in text.splitlines()
                            if line and not line.startswith("#"))[-2000:]
        if missing:
            result += "\n\n" + "\n".join(f"AVISO: {m}" for m in missing)
        return result

    def describe(self) -> str:
        return f"{self.title}: {self.install_dir} | {self.db_path}"

"""Adaptador de PCSX2 2.x: los mandos se mapean por SDL en `inis/PCSX2.ini`.

PCSX2 1.x usaba el plugin LilyPad y `PAD.ini`. La version nueva usa SDL, el
mismo sistema que RPCS3, y distingue dos mandos iguales: cada mando es
`SDL-<numero>` y los botones van por su sitio (FaceSouth = abajo).

Se escribe lo mismo que hace el boton "Automatic Mapping" de PCSX2.
"""
from __future__ import annotations

import re
from pathlib import Path

from ..pads.model import Binding, PadInfo
from ..safeio import WriteResult, write_with_backup
from .base import EmulatorAdapter
from .inifile import read_lines

SECTION = re.compile(r"^\[(.+?)\]\s*$")

PAD_TYPE = "DualShock2"

# Boton de PlayStation -> nombre del boton de SDL (por posicion, no por letra).
BUTTONS = (
    ("Cross", "FaceSouth"),
    ("Circle", "FaceEast"),
    ("Square", "FaceWest"),
    ("Triangle", "FaceNorth"),
    ("Select", "Back"),
    ("Start", "Start"),
    ("L1", "LeftShoulder"),
    ("R1", "RightShoulder"),
    ("L3", "LeftStick"),
    ("R3", "RightStick"),
    ("Up", "DPadUp"),
    ("Down", "DPadDown"),
    ("Left", "DPadLeft"),
    ("Right", "DPadRight"),
)

# Gatillos: SDL los da como eje completo.
TRIGGERS = (("L2", "FullLeftTrigger"), ("R2", "FullRightTrigger"))

# Palancas: medio eje. SDL cuenta la Y hacia abajo, por eso arriba es "-".
AXES = (
    ("LUp", "-LeftY"), ("LDown", "+LeftY"),
    ("LLeft", "-LeftX"), ("LRight", "+LeftX"),
    ("RUp", "-RightY"), ("RDown", "+RightY"),
    ("RLeft", "-RightX"), ("RRight", "+RightX"),
)


def pad_body(number: int) -> list[str]:
    """Lineas de la seccion [PadN] con el mapeo completo."""
    tag = f"SDL-{number}"
    body = [f"Type = {PAD_TYPE}"]
    for key, button in BUTTONS:
        body.append(f"{key} = {tag}/{button}")
    for key, trigger in TRIGGERS:
        body.append(f"{key} = {tag}/{trigger}")
    for key, axis in AXES:
        body.append(f"{key} = {tag}/{axis}")
    return body


def section_bounds(lines: list[str], name: str) -> tuple[int, int] | None:
    """Linea del titulo de la seccion y linea donde termina."""
    start = None
    for index, line in enumerate(lines):
        match = SECTION.match(line.strip())
        if match and match.group(1).lower() == name.lower():
            start = index
        elif match and start is not None:
            return start, index
    if start is not None:
        return start, len(lines)
    return None


def set_pad_section(lines: list[str], section: str, body: list[str]) -> list[str]:
    """Pone el mapeo en [PadN] y conserva el resto de claves de esa seccion.

    Deadzone, AxisScale o InvertL no se tocan: el usuario puede tenerlos
    ajustados a mano.
    """
    keys = {line.split("=", 1)[0].strip().lower() for line in body}
    bounds = section_bounds(lines, section)
    if bounds is None:
        out = list(lines)
        while out and not out[-1].strip():
            out.pop()
        out.append(f"[{section}]")
        out.extend(body)
        return out
    start, end = bounds
    kept = []
    for line in lines[start + 1:end]:
        if not line.strip():
            continue
        key = line.split("=", 1)[0].strip().lower() if "=" in line else ""
        if key and key in keys:
            continue
        kept.append(line)
    return lines[:start + 1] + kept + body + lines[end:]


def is_qt_install(folder: Path) -> bool:
    """True si esa carpeta es PCSX2 2.x (configuración nueva, SDL)."""
    return (Path(folder) / "inis" / "PCSX2.ini").is_file()


class PCSX2QtAdapter(EmulatorAdapter):
    slug = "Sony PlayStation 2"
    title = "PCSX2"
    systems = ("PlayStation 2",)
    exe_name = "pcsx2.exe"
    capacity = 2

    def config_files(self) -> list[Path]:
        return [self.config_path]

    @property
    def config_path(self) -> Path:
        return self.install_dir / "inis" / "PCSX2.ini"

    def can_map(self, pad: PadInfo) -> bool:
        return True

    def build_lines(self, pads: list[PadInfo], original: list[str]
                    ) -> tuple[list[str], list[str]]:
        """Lineas nuevas y avisos de lo que no se pudo mapear."""
        missing: list[str] = []
        if len(pads) > self.capacity:
            extra = ", ".join(pad.name for pad in pads[self.capacity:])
            missing.append(f"El jugador 3 en adelante ({extra}) se queda sin "
                           "mando: PCSX2 usa dos.")
        if not pads:
            missing.append("No hay mandos que mapear.")
            return list(original), missing
        result = list(original)
        for player in range(1, min(len(pads), self.capacity) + 1):
            result = set_pad_section(result, f"Pad{player}", pad_body(player - 1))
        return result, missing

    def write_pads(self, pads: list[PadInfo],
                   bindings: dict[str, dict[str, Binding]],
                   target_dir: Path | None = None) -> list[WriteResult]:
        self.skipped: list[str] = []
        busy = self.busy_note()
        if busy:
            self.skipped.append(busy)
            return []
        lines = read_lines(self.config_path)
        if not lines:
            self.skipped.append(
                "No encuentro inis/PCSX2.ini. Abre PCSX2 una vez y repite.")
            return []
        result, missing = self.build_lines(pads, lines)
        self.skipped = missing
        if result == lines:
            return []
        path = (Path(target_dir) / self.config_path.name
                if target_dir else self.config_path)
        return [write_with_backup(
            path, "\n".join(result) + "\n",
            note="KINHAN Pad Manager: mandos de PlayStation 2 (PCSX2 2.x, SDL).",
            encoding="utf-8")]

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, Binding]]) -> str:
        lines = read_lines(self.config_path)
        if not lines:
            return "No encuentro inis/PCSX2.ini."
        chunks = []
        for player, pad in enumerate(pads[:self.capacity], start=1):
            chunks.append(f"jugador {player} (puerto {player}): {pad.name} "
                          f"-> SDL-{player - 1}")
        return "\n".join(chunks) or "(sin mandos)"

    def describe(self) -> str:
        return f"{self.title} 2.x: {self.install_dir} | {self.config_path}"

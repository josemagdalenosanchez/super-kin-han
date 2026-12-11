"""Adaptador de PCSX2 (LilyPad): escribe los Binding de un mando en PAD.ini.

Formato de una linea de LilyPad:
    Binding N=uid, puerto, comando, sensibilidad, rapidFire, slot, deadZone, skipDeadZone, padtype

- uid = 0x00200000 + indice del boton del mando
- comando = boton de PlayStation (la tabla de abajo)
- padtype 1 = Dualshock 2
"""
from __future__ import annotations

import re
from pathlib import Path

from ..mapping import button_number, pad_bindings
from ..pads.model import Binding, PadInfo
from ..safeio import WriteResult, write_with_backup
from .base import EmulatorAdapter
from .inifile import read_lines

SENSITIVITY = 65536
PADTYPE_DS2 = 1
# LilyPad: sensibilidad de eje y zona muerta por defecto (201/1000).
ANALOG_SENSITIVITY = 87183
DEADZONE = 13172

# Prefijo del uid segun la API del dispositivo. LilyPad lo escribe asi:
# 0x0004xxxx = DirectInput, 0x0020xxxx = XInput, 0x0003xxxx = raw.
UID_BY_API = {1: 0x0004, 2: 0x0002, 3: 0x0003, 4: 0x0020}

# D-pad como hat (POV), segun InputManager.h de LilyPad:
#   uid = UID_POV_<dir> | (POV << 16) | id del hat
# (UID_POV, bit 30, solo va en el control base del POV, no en las
#  direcciones que se enlazan; ponerlo rompe el mapeo del D-pad.)
POV_TYPE = 16
POV_DIRECTION = {"up": 0x03, "right": 0x04, "down": 0x05, "left": 0x06}

# Codigo de boton de PlayStation en LilyPad.
COMMANDS = {
    "select": 0x10, "l3": 0x11, "r3": 0x12, "start": 0x13,
    "up": 0x14, "right": 0x15, "down": 0x16, "left": 0x17,
    "l2": 0x18, "r2": 0x19, "l": 0x1A, "r": 0x1B,
    # Correspondencia pedida: X=triangulo, Y=cuadrado, B=cruz, A=circulo.
    "x": 0x1C, "a": 0x1D, "y": 0x1E, "b": 0x1F,
}

# Eje del mando -> comandos LilyPad (positivo, negativo).
# 0/1 = palanca izquierda; 2/3 = palanca derecha (DualShock 2).
STICK_COMMANDS = (
    (0, (33, 35)), (1, (34, 32)),
    (2, (37, 39)), (3, (36, 38)),
)

SECTION = re.compile(r"^\[(.+?)\]\s*$")
BINDING_LINE = re.compile(r"^Binding\s+(\d+)\s*=\s*(.+)$", re.IGNORECASE)


def _section_bounds(lines: list[str], name: str) -> tuple[int, int] | None:
    start = None
    for index, line in enumerate(lines):
        match = SECTION.match(line.strip())
        if match and match.group(1) == name:
            start = index
        elif match and start is not None:
            return start, index
    if start is not None:
        return start, len(lines)
    return None


def find_device_sections(lines: list[str], pad: PadInfo) -> list[str]:
    """Todas las secciones [Device N] cuyo Display Name es este mando.

    Dos mandos iguales tienen dos secciones con el mismo nombre.
    """
    wanted = pad.name.strip().lower()
    found: list[str] = []
    if not wanted:
        return found
    current = None
    for line in lines:
        match = SECTION.match(line.strip())
        if match:
            current = match.group(1)
            continue
        if current and current.startswith("Device") and line.strip().lower().startswith("display name"):
            value = line.split("=", 1)[1].strip()
            if value and (wanted in value.lower() or value.lower() in wanted):
                if current not in found:
                    found.append(current)
    return found


def find_device_section(lines: list[str], pad: PadInfo) -> str | None:
    """La primera seccion [Device N] de este mando."""
    found = find_device_sections(lines, pad)
    return found[0] if found else None


def parse_binding(line: str) -> list[str] | None:
    """Campos de una linea Binding, o None si la linea no lo es."""
    match = BINDING_LINE.match(line.strip())
    if not match:
        return None
    return [field.strip() for field in match.group(2).split(",")]


def binding_padtype(line: str) -> int:
    fields = parse_binding(line)
    if fields is None:
        return 0
    if len(fields) < 9:
        return PADTYPE_DS2
    try:
        return int(fields[8])
    except ValueError:
        return PADTYPE_DS2


def renumber_bindings(body: list[str]) -> list[str]:
    """Numera otra vez las lineas Binding de una seccion, sin huecos."""
    out: list[str] = []
    count = 0
    for line in body:
        match = BINDING_LINE.match(line.strip())
        if match:
            out.append(f"Binding {count}={match.group(2).strip()}")
            count += 1
        else:
            out.append(line)
    return out


def replace_ds2(lines: list[str], section: str, new_lines: list[str]) -> list[str]:
    """Cambia solo el mapeo DualShock 2 (padtype 1) de una seccion.

    El resto (teclado, raton, otros tipos de mando, force feedback) se
    queda igual. Asi no se pierde lo que el usuario ya tenia.
    """
    bounds = _section_bounds(lines, section)
    if bounds is None:
        return lines
    start, end = bounds
    body = [line for line in lines[start + 1:end]
            if binding_padtype(line) != PADTYPE_DS2]
    while body and not body[-1].strip():
        body.pop()
    body += [line for line in new_lines if line.strip()]
    return lines[:start + 1] + renumber_bindings(body) + lines[end:]


def uid_prefix(lines: list[str], section: str) -> int:
    """Prefijo del uid: se copia de una linea Binding del propio mando.

    Si el mando aun no tiene ninguna, se usa la API de su seccion.
    """
    bounds = _section_bounds(lines, section)
    api = 0
    if bounds:
        start, end = bounds
        for line in lines[start:end]:
            stripped = line.strip()
            if stripped.lower().startswith("binding") and "=" in stripped:
                value = stripped.split("=", 1)[1].split(",")[0].strip()
                try:
                    uid = int(value, 16)
                except ValueError:
                    continue
                # Solo un boton (0x0004, 0x0020...). No un eje (0x01..) ni
                # un hat (0x43..), que el programa tambien escribe.
                if 0 < (uid >> 16) <= 0x0040:
                    return uid >> 16
            if stripped.lower().startswith("api="):
                try:
                    api = int(stripped.split("=", 1)[1])
                except ValueError:
                    api = 0
    return UID_BY_API.get(api, 0x0004)


class PCSX2Adapter(EmulatorAdapter):
    slug = "Sony PlayStation 2"
    title = "PCSX2"
    systems = ("PlayStation 2",)
    exe_name = "pcsx2.exe"

    def __init__(self, install_dir: Path) -> None:
        super().__init__(install_dir)
        self.skipped: list[str] = []

    def config_files(self) -> list[Path]:
        return [self.config_path]

    @property
    def config_path(self) -> Path:
        return self.install_dir / "inis" / "PAD.ini"

    def can_map(self, pad: PadInfo) -> bool:
        return True

    @staticmethod
    def pov_uid(direction: str, hat: int = 0) -> int:
        return ((POV_DIRECTION[direction] << 24)
                | (POV_TYPE << 16) | hat)

    def binding_lines(self, port: int, pad: PadInfo,
                      bindings: dict[str, Binding], prefix: int = 0x0004) -> list[str]:
        lines: list[str] = []
        count = 0
        for name, command in COMMANDS.items():
            binding = bindings.get(name)
            if binding is None:
                continue
            if binding.kind == "btn":
                uid = (prefix << 16) | binding.index
            elif binding.kind == "hat" and name in POV_DIRECTION:
                uid = self.pov_uid(name, binding.index)
            else:
                continue
            lines.append(
                f"Binding {count}=0x{uid:08X}, {port}, {command}, {SENSITIVITY}, "
                f"0, 0, 0, 0, {PADTYPE_DS2}")
            count += 1
        for line in self.stick_lines(port, pad):
            lines.append(line.replace("Binding X=", f"Binding {count}="))
            count += 1
        return lines

    @staticmethod
    def stick_lines(port: int, pad: PadInfo) -> list[str]:
        """Palancas: ejes 0/1 (izquierda) y 2/3 (derecha).

        Comandos de LilyPad: 33/35 y 32/34 (izquierda), 37/39 y 36/38 (derecha).
        uid de eje: UID_AXIS | UID_AXIS_POS/NEG | (ABSAXIS << 16) | eje
        """
        out = []
        for axis, (pos_cmd, neg_cmd) in STICK_COMMANDS:
            if pad.axes <= axis:
                continue
            for flag, command in ((0x01000000, pos_cmd), (0x02000000, neg_cmd)):
                uid = flag | (2 << 16) | axis
                out.append(
                    f"Binding X=0x{uid:08X}, {port}, {command}, {ANALOG_SENSITIVITY}, "
                    f"0, 0, {DEADZONE}, 1, {PADTYPE_DS2}")
        return out

    def build_lines(self, pads: list[PadInfo],
                    bindings: dict[str, dict[str, Binding]],
                    original: list[str]) -> tuple[list[str], list[str]]:
        """Devuelve las lineas nuevas y la lista de mapeos no posibles."""
        result = list(original)
        missing: list[str] = []
        used: list[str] = []
        for player, pad in enumerate(pads[:2], start=1):
            sections = [name for name in find_device_sections(result, pad)
                        if name not in used]
            if not sections:
                missing.append(
                    f"{pad.name}: PCSX2 todavia no conoce este mando (o no "
                    "tiene otra seccion libre para un segundo mando igual). "
                    "Abre PCSX2 una vez con el mando conectado y repite.")
                continue
            section = sections[0]
            used.append(section)
            mapping = bindings.get(pad.uid) or pad_bindings(pad)
            prefix = uid_prefix(result, section)
            # El puerto de LilyPad es el jugador: el primero de la lista
            # es el jugador 1 (puerto 0).
            new_bindings = self.binding_lines(player - 1, pad, mapping, prefix)
            result = replace_ds2(result, section, new_bindings)
        return result, missing

    def write_pads(self, pads: list[PadInfo],
                   bindings: dict[str, dict[str, Binding]],
                   target_dir: Path | None = None) -> list[WriteResult]:
        self.skipped = []
        note = self.capacity_note(pads, 2)
        if note:
            self.skipped.append(note)
        lines = read_lines(self.config_path)
        if not lines:
            self.skipped.append("No encuentro el archivo PAD.ini de PCSX2.")
            return []
        result, missing = self.build_lines(pads, bindings, lines)
        self.skipped = missing
        if result == lines:
            return []
        path = (Path(target_dir) / self.config_path.name
                if target_dir else self.config_path)
        return [write_with_backup(
            path, "\n".join(result) + "\n",
            note="KINHAN Pad Manager: mandos de PlayStation 2 (PCSX2/LilyPad).")]

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, Binding]]) -> str:
        lines = read_lines(self.config_path)
        if not lines:
            return ""
        chunks = []
        _edits, missing = self.build_lines(pads, bindings, lines)
        for player, pad in enumerate(pads[:2], start=1):
            sections = find_device_sections(lines, pad)
            if player - 1 >= len(sections):
                continue
            section = sections[player - 1]
            mapping = bindings.get(pad.uid) or pad_bindings(pad)
            prefix = uid_prefix(lines, section)
            chunks.append(
                f"{section} ({pad.name}) -> jugador {player} (puerto {player - 1})\n"
                + "\n".join(
                    self.binding_lines(player - 1, pad, mapping, prefix)))
        text = "\n\n".join(chunks) or "(sin cambios)"
        text += ("\n\nLos demas tipos de mando y el force feedback de la "
                 "seccion no se tocan.")
        if missing:
            text += "\n\n" + "\n".join(f"AVISO: {m}" for m in missing)
        return text

    def describe(self) -> str:
        return f"{self.title}: {self.install_dir} | {self.config_path}"
